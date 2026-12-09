"""Supabase REST, Auth, and Storage client for backend operations.

Uses PostgREST and Supabase Storage HTTP APIs directly via httpx so it remains
lightweight, deterministic, and honors user-scoped JWTs + RLS by default.
"""

from typing import Any, Dict, List, Optional
import httpx

from app.core.config import Settings, get_settings


class SupabaseClient:
    """Thin async client for Supabase PostgREST and Storage APIs."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    @property
    def is_configured(self) -> bool:
        return self.settings.supabase_configured

    def _headers(self, user_token: Optional[str] = None, use_service_role: bool = False) -> Dict[str, str]:
        if use_service_role:
            if not self.settings.supabase_service_role_key:
                raise RuntimeError("SUPABASE_SERVICE_ROLE_KEY is not configured.")
            key = self.settings.supabase_service_role_key
            bearer = key
        else:
            key = self.settings.supabase_anon_key
            bearer = user_token or self.settings.supabase_anon_key
        return {
            "apikey": key,
            "Authorization": f"Bearer {bearer}",
            "Content-Type": "application/json",
        }

    async def check_connection(self) -> Dict[str, Any]:
        """Verify connectivity to Supabase REST and Auth endpoints."""
        if not self.is_configured:
            return {
                "configured": False,
                "connected": False,
                "message": "SUPABASE_URL and SUPABASE_ANON_KEY are not set in .env.",
            }
        base = self.settings.supabase_url.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                auth_resp = await client.get(
                    f"{base}/auth/v1/settings",
                    headers={"apikey": self.settings.supabase_anon_key},
                )
                rest_resp = await client.get(
                    f"{base}/rest/v1/datasets?select=id&limit=1",
                    headers=self._headers(use_service_role=bool(self.settings.supabase_service_role_key)),
                )
            return {
                "configured": True,
                "connected": auth_resp.status_code == 200,
                "auth_status": auth_resp.status_code,
                "schema_ready": rest_resp.status_code in (200, 401),
                "rest_status": rest_resp.status_code,
                "message": "Connected to Supabase." if auth_resp.status_code == 200 else "Supabase unreachable.",
            }
        except Exception as exc:
            return {
                "configured": True,
                "connected": False,
                "message": f"Supabase connection check failed: {type(exc).__name__}",
            }

    async def insert_row(
        self,
        table: str,
        payload: Dict[str, Any],
        user_token: Optional[str] = None,
        use_service_role: bool = False,
    ) -> Optional[Dict[str, Any]]:
        if not self.is_configured:
            return None
        base = self.settings.supabase_url.rstrip("/")
        headers = self._headers(user_token=user_token, use_service_role=use_service_role)
        headers["Prefer"] = "return=representation"
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(f"{base}/rest/v1/{table}", headers=headers, json=payload)
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Supabase insert into {table} failed ({resp.status_code}): {resp.text}")
        rows = resp.json()
        return rows[0] if isinstance(rows, list) and rows else None

    async def select_rows(
        self,
        table: str,
        params: Optional[Dict[str, str]] = None,
        user_token: Optional[str] = None,
        use_service_role: bool = False,
    ) -> List[Dict[str, Any]]:
        if not self.is_configured:
            return []
        base = self.settings.supabase_url.rstrip("/")
        headers = self._headers(user_token=user_token, use_service_role=use_service_role)
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get(f"{base}/rest/v1/{table}", headers=headers, params=params or {})
        if resp.status_code != 200:
            raise RuntimeError(f"Supabase select from {table} failed ({resp.status_code}): {resp.text}")
        return resp.json()

    async def upload_file(
        self,
        bucket: str,
        object_path: str,
        file_bytes: bytes,
        content_type: str = "application/gzip",
        user_token: Optional[str] = None,
        use_service_role: bool = False,
    ) -> Optional[str]:
        if not self.is_configured:
            return None
        base = self.settings.supabase_url.rstrip("/")
        headers = self._headers(user_token=user_token, use_service_role=use_service_role)
        headers["Content-Type"] = content_type
        headers["x-upsert"] = "true"
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{base}/storage/v1/object/{bucket}/{object_path}",
                headers=headers,
                content=file_bytes,
            )
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Supabase Storage upload failed ({resp.status_code}): {resp.text}")
        return f"{bucket}/{object_path}"
