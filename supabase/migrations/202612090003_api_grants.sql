-- ============================================================================
-- Migration 0003: Explicit Data API Role Grants
-- Grants authenticated users table privileges (enforced by RLS) and
-- service_role backend privileges, while keeping anon denied on private tables.
-- ============================================================================

GRANT USAGE ON SCHEMA public TO authenticated, service_role;

GRANT SELECT ON public.datasets, public.dataset_cases TO authenticated;

GRANT SELECT, INSERT, UPDATE ON public.profiles TO authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON
    public.mri_cases,
    public.segmentation_results,
    public.lesion_volumes,
    public.clinical_parameters,
    public.segmentation_evaluations,
    public.analysis_records
TO authenticated;

GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO service_role;
