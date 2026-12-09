# Cerebra Supabase Storage & Database Setup

## 1. Database Schema & RLS
1. Open your existing Supabase project's **SQL Editor** (or apply via the Supabase MCP once authenticated).
2. Run `supabase/schema.sql`.
3. Run `supabase/migrations/202612090002_storage_buckets.sql`.

> Note: `202612090001_initial_schema.sql` uses `\i` for `psql`. If pasting into the Supabase Dashboard SQL Editor, paste `supabase/schema.sql` directly.

## 2. Private Storage Buckets
Two **private** buckets are configured:
- `cerebra-mri-uploads`: User-uploaded DWI, ADC, FLAIR `.nii` / `.nii.gz` / `.mha` scans (scoped to `<user_id>/<case_id>/...`).
- `cerebra-segmentation-outputs`: AI-predicted lesion masks (`.nii.gz`) and optional QC thumbnails (scoped to `<user_id>/<case_id>/...`).

### Storage Limits & Best Practices
- On Supabase Free Tier, single-file uploads are capped at **50 MB** (or up to 5 GB on Pro). The bucket definition sets 100 MB / 50 MB limits; if your plan enforces a 50 MB ceiling, Cerebra automatically keeps compressed `.nii.gz` user uploads under limit and stores large local ISLES 2022 research volumes on disk (`data/ISLES-2022/`) rather than uploading the entire dataset to Storage.
- Original research dataset metadata (`datasets`, `dataset_cases`) is stored separately from user-uploaded MRI records (`mri_cases`).
- `SUPABASE_SERVICE_ROLE_KEY` is used **only** by the FastAPI backend when explicitly required and is never exposed in `frontend/.env` or `VITE_*` variables.
