"""Authentication and request security helpers for Supabase Auth (JWKS + /auth/v1/user).

Supports:
- Local asymmetric JWT verification via Supabase JWKS (/.well-known/jwks.json) for ES256/RS256 tokens
- Fallback / strict session validation via Supabase Auth /auth/v1/user (for HS256 or revocation checks)
- Fail-closed 401/403 enforcement when Supabase is configured
"""

from dataclasses import dataclass
import time
from typing import Any, Dict, Optional
import httpx
import jwt
from fastapi import Header, HTTPException, status

from app.core.config import Settings, get_settings


@dataclass
class AuthUser:
    """Authenticated user context extracted from Supabase Auth."""

    user_id: str
    email: str
    role: str = "authenticated"
    access_token: Optional[str] = None
    is_anonymous_local: bool = False
    verified_via: str = "local"


_JWKS_CACHE: Dict[str, Any] = {"url": "", "keys": None, "expires_at": 0.0}


async def _fetch_jwks(supabase_url: str) -> Dict[str, Any]:
    jwks_url = f"{supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
    now = time.time()
    if _JWKS_CACHE["url"] == jwks_url and _JWKS_CACHE["keys"] and _JWKS_CACHE["expires_at"] > now:
        return _JWKS_CACHE["keys"]

    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(jwks_url)
    if resp.status_code != 200:
        raise RuntimeError(f"JWKS fetch failed with HTTP {resp.status_code}")
    jwks = resp.json()
    _JWKS_CACHE["url"] = jwks_url
    _JWKS_CACHE["keys"] = jwks
    _JWKS_CACHE["expires_at"] = now + 3600.0
    return jwks


async def _verify_via_jwks(token: str, settings: Settings) -> Optional[AuthUser]:
    """Verify asymmetric Supabase JWT locally using cached JWKS public keys."""
    unverified_header = jwt.get_unverified_header(token)
    alg = unverified_header.get("alg", "")
    kid = unverified_header.get("kid")
    if alg.startswith("HS") or not kid:
        return None

    jwks = await _fetch_jwks(settings.supabase_url)
    matching_jwk = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
    if not matching_jwk:
        _JWKS_CACHE["expires_at"] = 0.0
        jwks = await _fetch_jwks(settings.supabase_url)
        matching_jwk = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
        if not matching_jwk:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Signing key (kid) not found in Supabase JWKS.",
            )

    jwk_obj = jwt.PyJWK.from_dict(matching_jwk)
    issuer = f"{settings.supabase_url.rstrip('/')}/auth/v1"
    payload = jwt.decode(
        token,
        jwk_obj.key,
        algorithms=[alg],
        audience="authenticated",
        issuer=issuer,
    )

    if payload.get("is_anonymous") is True:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Anonymous sessions are not permitted on protected Cerebra routes.",
        )

    return AuthUser(
        user_id=payload["sub"],
        email=payload.get("email", ""),
        role=payload.get("role", "authenticated"),
        access_token=token,
        verified_via="jwks",
    )


async def _verify_via_auth_server(token: str, settings: Settings) -> AuthUser:
    """Verify token directly against Supabase Auth /auth/v1/user (checks live session/revocation)."""
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/user"
    headers = {
        "Authorization": f"Bearer {token}",
        "apikey": settings.supabase_anon_key,
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url, headers=headers)

    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid, expired, or revoked Supabase session token.",
        )

    data = resp.json()
    if data.get("is_anonymous") is True:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Anonymous sessions are not permitted on protected Cerebra routes.",
        )

    return AuthUser(
        user_id=data["id"],
        email=data.get("email", ""),
        role=data.get("role", "authenticated"),
        access_token=token,
        verified_via="auth_server",
    )


async def verify_supabase_token(
    authorization: Optional[str] = Header(default=None),
    strict_revocation_check: bool = False,
) -> Optional[AuthUser]:
    """Verify a Supabase Bearer JWT using JWKS (asymmetric) or /auth/v1/user."""
    if not authorization:
        return None
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header format. Expected Bearer token.",
        )
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty Bearer token.",
        )

    settings: Settings = get_settings()
    if not settings.supabase_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase credentials are not configured on the backend.",
        )

    if not strict_revocation_check:
        try:
            jwks_user = await _verify_via_jwks(token, settings)
            if jwks_user is not None:
                return jwks_user
        except jwt.ExpiredSignatureError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Supabase access token has expired.",
            ) from exc
        except jwt.InvalidTokenError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid Supabase JWT: {exc}",
            ) from exc
        except HTTPException:
            raise
        except Exception:
            pass

    return await _verify_via_auth_server(token, settings)


async def require_auth_user(
    authorization: Optional[str] = Header(default=None),
) -> AuthUser:
    """Strictly require an authenticated Supabase user (used by /api/auth/me and strictly auth-only routes)."""
    user = await verify_supabase_token(authorization=authorization, strict_revocation_check=True)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Sign in via Supabase Auth.",
        )
    return user


async def optional_research_user(
    authorization: Optional[str] = Header(default=None),
) -> AuthUser:
    """Enforce Supabase authentication whenever Supabase is configured; allow local mode only when unconfigured."""
    settings = get_settings()
    if settings.supabase_configured:
        user = await verify_supabase_token(authorization=authorization)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Supabase session token required for this protected endpoint.",
            )
        return user

    return AuthUser(
        user_id="local-research-session",
        email="researcher@local.cerebra",
        access_token=None,
        is_anonymous_local=True,
        verified_via="local_unconfigured",
    )


def assert_resource_owner(resource_user_id: str, user: AuthUser) -> None:
    """Prevent IDOR/BOLA on local workspace files by verifying ownership."""
    if user.is_anonymous_local:
        return
    if resource_user_id != user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this MRI record.",
        )
