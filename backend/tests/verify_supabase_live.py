"""Live Supabase connectivity, schema, and RLS verification script.

Run after filling in .env with SUPABASE_URL, SUPABASE_ANON_KEY, and SUPABASE_SERVICE_ROLE_KEY:
    python backend/tests/verify_supabase_live.py
"""

import asyncio
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.core.supabase_client import SupabaseClient


async def main() -> int:
    settings = get_settings()
    client = SupabaseClient(settings)
    status = await client.check_connection()
    print("Supabase Connection Status:", status)
    if not status.get("configured") or not status.get("connected"):
        print("FAILED: Configure SUPABASE_URL and SUPABASE_ANON_KEY in .env and apply supabase/schema.sql.")
        return 1

    # Verify RLS / privilege isolation: unauthenticated anon request to user-owned mri_cases must expose 0 rows
    try:
        anon_rows = await client.select_rows("mri_cases", params={"select": "id"})
        assert len(anon_rows) == 0, f"Unexpected anon visibility: {anon_rows}"
        print("Anon mri_cases visible count (expected 0 under RLS): 0")
    except RuntimeError as exc:
        if "401" in str(exc) or "403" in str(exc) or "42501" in str(exc):
            print("Anon mri_cases access denied at table privilege level (401/42501) - secure.")
        else:
            raise

    # Verify datasets catalog via service role if available
    if settings.supabase_service_role_key:
        ds_rows = await client.select_rows("datasets", params={"select": "id,name"}, use_service_role=True)
        print("Datasets table rows:", ds_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
