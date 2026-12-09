-- ============================================================================
-- Cerebra: AI-Powered Ischemic Stroke Lesion Detection & Assessment Platform
-- Complete PostgreSQL / Supabase Schema + Row Level Security (RLS)
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ----------------------------------------------------------------------------
-- 1. User Profiles (linked 1:1 to auth.users)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    full_name TEXT,
    institution TEXT,
    research_role TEXT DEFAULT 'researcher',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;

CREATE POLICY "profiles_select_own"
    ON public.profiles FOR SELECT
    TO authenticated
    USING ((select auth.uid()) = id);

CREATE POLICY "profiles_insert_own"
    ON public.profiles FOR INSERT
    TO authenticated
    WITH CHECK ((select auth.uid()) = id);

CREATE POLICY "profiles_update_own"
    ON public.profiles FOR UPDATE
    TO authenticated
    USING ((select auth.uid()) = id)
    WITH CHECK ((select auth.uid()) = id);

-- Trigger to provision profile automatically on new user signup
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    INSERT INTO public.profiles (id, email, full_name)
    VALUES (
        NEW.id,
        COALESCE(NEW.email, ''),
        COALESCE(NEW.raw_user_meta_data ->> 'full_name', '')
    )
    ON CONFLICT (id) DO NOTHING;
    RETURN NEW;
END;
$$;

REVOKE ALL ON FUNCTION public.handle_new_user() FROM PUBLIC;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

-- ----------------------------------------------------------------------------
-- 2. Reference Datasets (separated from user-uploaded MRI records)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.datasets (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    version TEXT NOT NULL,
    source_url TEXT NOT NULL,
    doi TEXT,
    description TEXT,
    total_cases_indexed INTEGER NOT NULL DEFAULT 0,
    is_downloaded BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.datasets ENABLE ROW LEVEL SECURITY;

CREATE POLICY "datasets_read_authenticated"
    ON public.datasets FOR SELECT
    TO authenticated
    USING (TRUE);

CREATE TABLE IF NOT EXISTS public.dataset_cases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id TEXT NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
    case_identifier TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    session_id TEXT,
    has_dwi BOOLEAN NOT NULL DEFAULT FALSE,
    has_adc BOOLEAN NOT NULL DEFAULT FALSE,
    has_flair BOOLEAN NOT NULL DEFAULT FALSE,
    has_expert_mask BOOLEAN NOT NULL DEFAULT FALSE,
    dwi_rel_path TEXT,
    adc_rel_path TEXT,
    flair_rel_path TEXT,
    expert_mask_rel_path TEXT,
    spatial_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    bids_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (dataset_id, case_identifier)
);

CREATE INDEX IF NOT EXISTS idx_dataset_cases_dataset_id ON public.dataset_cases(dataset_id);
CREATE INDEX IF NOT EXISTS idx_dataset_cases_identifier ON public.dataset_cases(case_identifier);

ALTER TABLE public.dataset_cases ENABLE ROW LEVEL SECURITY;

CREATE POLICY "dataset_cases_read_authenticated"
    ON public.dataset_cases FOR SELECT
    TO authenticated
    USING (TRUE);

-- ----------------------------------------------------------------------------
-- 3. MRI Case Metadata (User Analysis Sessions / Uploads or Dataset Selections)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.mri_cases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    case_label TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK (source_type IN ('isles_2022', 'deepisles_sample', 'user_upload')),
    dataset_case_id UUID REFERENCES public.dataset_cases(id) ON DELETE SET NULL,
    dwi_storage_path TEXT,
    adc_storage_path TEXT,
    flair_storage_path TEXT,
    expert_mask_storage_path TEXT,
    validation_status TEXT NOT NULL DEFAULT 'pending' CHECK (validation_status IN ('pending', 'valid', 'invalid')),
    preprocessing_status TEXT NOT NULL DEFAULT 'pending' CHECK (preprocessing_status IN ('pending', 'completed', 'failed')),
    preprocessing_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    spatial_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_mri_cases_user_id ON public.mri_cases(user_id);
CREATE INDEX IF NOT EXISTS idx_mri_cases_dataset_case_id ON public.mri_cases(dataset_case_id);

ALTER TABLE public.mri_cases ENABLE ROW LEVEL SECURITY;

CREATE POLICY "mri_cases_select_own"
    ON public.mri_cases FOR SELECT
    TO authenticated
    USING ((select auth.uid()) = user_id);

CREATE POLICY "mri_cases_insert_own"
    ON public.mri_cases FOR INSERT
    TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "mri_cases_update_own"
    ON public.mri_cases FOR UPDATE
    TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "mri_cases_delete_own"
    ON public.mri_cases FOR DELETE
    TO authenticated
    USING ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 4. AI Segmentation Results (Strictly separated from Expert Masks)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.segmentation_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    mri_case_id UUID NOT NULL REFERENCES public.mri_cases(id) ON DELETE CASCADE,
    model_name TEXT NOT NULL DEFAULT 'DeepISLES',
    model_version TEXT NOT NULL DEFAULT 'ezequieldlrosa/DeepIsles',
    execution_mode TEXT NOT NULL CHECK (execution_mode IN ('local_gpu', 'local_cpu', 'remote_colab', 'imported_deepisles')),
    inference_status TEXT NOT NULL DEFAULT 'pending' CHECK (inference_status IN ('pending', 'running', 'completed', 'unavailable', 'failed')),
    predicted_mask_storage_path TEXT,
    inference_time_ms INTEGER,
    model_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_seg_results_user_id ON public.segmentation_results(user_id);
CREATE INDEX IF NOT EXISTS idx_seg_results_mri_case_id ON public.segmentation_results(mri_case_id);

ALTER TABLE public.segmentation_results ENABLE ROW LEVEL SECURITY;

CREATE POLICY "segmentation_results_select_own"
    ON public.segmentation_results FOR SELECT
    TO authenticated
    USING ((select auth.uid()) = user_id);

CREATE POLICY "segmentation_results_insert_own"
    ON public.segmentation_results FOR INSERT
    TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "segmentation_results_update_own"
    ON public.segmentation_results FOR UPDATE
    TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "segmentation_results_delete_own"
    ON public.segmentation_results FOR DELETE
    TO authenticated
    USING ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 5. Lesion Volume Measurements (AI-predicted & Expert kept distinct)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.lesion_volumes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    mri_case_id UUID NOT NULL REFERENCES public.mri_cases(id) ON DELETE CASCADE,
    segmentation_result_id UUID REFERENCES public.segmentation_results(id) ON DELETE CASCADE,
    mask_source TEXT NOT NULL CHECK (mask_source IN ('ai_predicted', 'expert_annotated')),
    voxel_count BIGINT NOT NULL CHECK (voxel_count >= 0),
    voxel_spacing_mm JSONB NOT NULL,
    voxel_volume_mm3 DOUBLE PRECISION NOT NULL CHECK (voxel_volume_mm3 > 0),
    volume_mm3 DOUBLE PRECISION NOT NULL CHECK (volume_mm3 >= 0),
    volume_ml DOUBLE PRECISION NOT NULL CHECK (volume_ml >= 0),
    lesion_component_count INTEGER NOT NULL DEFAULT 0,
    bounding_box JSONB NOT NULL DEFAULT '{}'::jsonb,
    computed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_lesion_volumes_user_id ON public.lesion_volumes(user_id);
CREATE INDEX IF NOT EXISTS idx_lesion_volumes_mri_case_id ON public.lesion_volumes(mri_case_id);

ALTER TABLE public.lesion_volumes ENABLE ROW LEVEL SECURITY;

CREATE POLICY "lesion_volumes_select_own"
    ON public.lesion_volumes FOR SELECT
    TO authenticated
    USING ((select auth.uid()) = user_id);

CREATE POLICY "lesion_volumes_insert_own"
    ON public.lesion_volumes FOR INSERT
    TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "lesion_volumes_update_own"
    ON public.lesion_volumes FOR UPDATE
    TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "lesion_volumes_delete_own"
    ON public.lesion_volumes FOR DELETE
    TO authenticated
    USING ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 6. Clinical Parameter Records (Separated from MRI Segmentation)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.clinical_parameters (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    mri_case_id UUID REFERENCES public.mri_cases(id) ON DELETE SET NULL,
    patient_age_years INTEGER CHECK (patient_age_years IS NULL OR (patient_age_years >= 0 AND patient_age_years <= 125)),
    patient_sex TEXT CHECK (patient_sex IS NULL OR patient_sex IN ('male', 'female', 'other', 'unknown')),
    systolic_bp DOUBLE PRECISION CHECK (systolic_bp IS NULL OR (systolic_bp > 30 AND systolic_bp < 350)),
    diastolic_bp DOUBLE PRECISION CHECK (diastolic_bp IS NULL OR (diastolic_bp > 20 AND diastolic_bp < 250)),
    heart_rate DOUBLE PRECISION CHECK (heart_rate IS NULL OR (heart_rate > 15 AND heart_rate < 300)),
    ecg_rhythm TEXT,
    ecg_findings TEXT,
    glucose_value DOUBLE PRECISION CHECK (glucose_value IS NULL OR glucose_value >= 0),
    glucose_unit TEXT NOT NULL DEFAULT 'mg/dL' CHECK (glucose_unit IN ('mg/dL', 'mmol/L')),
    glucose_fasting_status TEXT CHECK (glucose_fasting_status IS NULL OR glucose_fasting_status IN ('fasting', 'random')),
    hemoglobin DOUBLE PRECISION CHECK (hemoglobin IS NULL OR hemoglobin >= 0),
    rbc_count DOUBLE PRECISION CHECK (rbc_count IS NULL OR rbc_count >= 0),
    wbc_count DOUBLE PRECISION CHECK (wbc_count IS NULL OR wbc_count >= 0),
    platelet_count DOUBLE PRECISION CHECK (platelet_count IS NULL OR platelet_count >= 0),
    total_cholesterol DOUBLE PRECISION CHECK (total_cholesterol IS NULL OR total_cholesterol >= 0),
    ldl_cholesterol DOUBLE PRECISION CHECK (ldl_cholesterol IS NULL OR ldl_cholesterol >= 0),
    hdl_cholesterol DOUBLE PRECISION CHECK (hdl_cholesterol IS NULL OR hdl_cholesterol >= 0),
    triglycerides DOUBLE PRECISION CHECK (triglycerides IS NULL OR triglycerides >= 0),
    abnormal_flags JSONB NOT NULL DEFAULT '[]'::jsonb,
    clinical_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    who_cvd_assessment_note JSONB NOT NULL DEFAULT '{}'::jsonb,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_clinical_params_user_id ON public.clinical_parameters(user_id);
CREATE INDEX IF NOT EXISTS idx_clinical_params_mri_case_id ON public.clinical_parameters(mri_case_id);

ALTER TABLE public.clinical_parameters ENABLE ROW LEVEL SECURITY;

CREATE POLICY "clinical_parameters_select_own"
    ON public.clinical_parameters FOR SELECT
    TO authenticated
    USING ((select auth.uid()) = user_id);

CREATE POLICY "clinical_parameters_insert_own"
    ON public.clinical_parameters FOR INSERT
    TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "clinical_parameters_update_own"
    ON public.clinical_parameters FOR UPDATE
    TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "clinical_parameters_delete_own"
    ON public.clinical_parameters FOR DELETE
    TO authenticated
    USING ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 7. Segmentation Evaluation Metrics (AI vs Expert Mask)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.segmentation_evaluations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    mri_case_id UUID NOT NULL REFERENCES public.mri_cases(id) ON DELETE CASCADE,
    segmentation_result_id UUID NOT NULL REFERENCES public.segmentation_results(id) ON DELETE CASCADE,
    case_identifier TEXT NOT NULL,
    evaluation_method TEXT NOT NULL,
    dice_similarity DOUBLE PRECISION NOT NULL CHECK (dice_similarity >= 0 AND dice_similarity <= 1),
    sensitivity DOUBLE PRECISION NOT NULL CHECK (sensitivity >= 0 AND sensitivity <= 1),
    precision_score DOUBLE PRECISION NOT NULL CHECK (precision_score >= 0 AND precision_score <= 1),
    lesion_wise_f1 DOUBLE PRECISION NOT NULL CHECK (lesion_wise_f1 >= 0 AND lesion_wise_f1 <= 1),
    true_positive_lesions INTEGER NOT NULL DEFAULT 0,
    false_positive_lesions INTEGER NOT NULL DEFAULT 0,
    false_negative_lesions INTEGER NOT NULL DEFAULT 0,
    empty_mask_notes JSONB NOT NULL DEFAULT '{}'::jsonb,
    evaluated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_seg_eval_user_id ON public.segmentation_evaluations(user_id);
CREATE INDEX IF NOT EXISTS idx_seg_eval_mri_case_id ON public.segmentation_evaluations(mri_case_id);

ALTER TABLE public.segmentation_evaluations ENABLE ROW LEVEL SECURITY;

CREATE POLICY "segmentation_evaluations_select_own"
    ON public.segmentation_evaluations FOR SELECT
    TO authenticated
    USING ((select auth.uid()) = user_id);

CREATE POLICY "segmentation_evaluations_insert_own"
    ON public.segmentation_evaluations FOR INSERT
    TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "segmentation_evaluations_update_own"
    ON public.segmentation_evaluations FOR UPDATE
    TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "segmentation_evaluations_delete_own"
    ON public.segmentation_evaluations FOR DELETE
    TO authenticated
    USING ((select auth.uid()) = user_id);

-- ----------------------------------------------------------------------------
-- 8. Saved Analysis Reports / History
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.analysis_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    mri_case_id UUID REFERENCES public.mri_cases(id) ON DELETE SET NULL,
    segmentation_result_id UUID REFERENCES public.segmentation_results(id) ON DELETE SET NULL,
    clinical_parameter_id UUID REFERENCES public.clinical_parameters(id) ON DELETE SET NULL,
    evaluation_id UUID REFERENCES public.segmentation_evaluations(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    research_notes TEXT,
    snapshot_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_analysis_records_user_id ON public.analysis_records(user_id);
CREATE INDEX IF NOT EXISTS idx_analysis_records_mri_case_id ON public.analysis_records(mri_case_id);

ALTER TABLE public.analysis_records ENABLE ROW LEVEL SECURITY;

CREATE POLICY "analysis_records_select_own"
    ON public.analysis_records FOR SELECT
    TO authenticated
    USING ((select auth.uid()) = user_id);

CREATE POLICY "analysis_records_insert_own"
    ON public.analysis_records FOR INSERT
    TO authenticated
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "analysis_records_update_own"
    ON public.analysis_records FOR UPDATE
    TO authenticated
    USING ((select auth.uid()) = user_id)
    WITH CHECK ((select auth.uid()) = user_id);

CREATE POLICY "analysis_records_delete_own"
    ON public.analysis_records FOR DELETE
    TO authenticated
    USING ((select auth.uid()) = user_id);

-- Seed reference dataset metadata (ISLES 2022)
INSERT INTO public.datasets (id, name, version, source_url, doi, description, is_downloaded)
VALUES (
    'isles-2022',
    'ISLES 2022 (Ischemic Stroke Lesion Segmentation)',
    'Zenodo Record 7960856',
    'https://zenodo.org/records/7960856',
    '10.5281/zenodo.7960856',
    'Multi-center ischemic stroke MRI dataset (DWI, ADC, FLAIR, and expert consensus lesion masks) in BIDS format.',
    FALSE
)
ON CONFLICT (id) DO NOTHING;

-- ----------------------------------------------------------------------------
-- Explicit Data API Role Grants (RLS enforces row ownership per user)
-- ----------------------------------------------------------------------------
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
