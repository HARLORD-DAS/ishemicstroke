-- ============================================================================
-- Migration 0002: Private Supabase Storage Buckets & RLS Policies
-- Keeps user-uploaded MRI volumes and AI segmentation outputs private per user.
-- Never upload the full ISLES 2022 dataset into Storage automatically.
-- ============================================================================

INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES
    (
        'cerebra-mri-uploads',
        'cerebra-mri-uploads',
        FALSE,
        104857600, -- 100 MB per MRI file limit (adjust per Supabase plan)
        ARRAY['application/gzip', 'application/x-gzip', 'application/octet-stream']
    ),
    (
        'cerebra-segmentation-outputs',
        'cerebra-segmentation-outputs',
        FALSE,
        52428800, -- 50 MB per mask file
        ARRAY['application/gzip', 'application/x-gzip', 'application/octet-stream', 'image/png']
    )
ON CONFLICT (id) DO NOTHING;

-- Note: Upsert requires SELECT + INSERT + UPDATE permissions.
-- Objects must be stored under `<user_id>/<case_id>/<filename>`.

CREATE POLICY "cerebra_mri_uploads_select_own"
    ON storage.objects FOR SELECT
    TO authenticated
    USING (
        bucket_id = 'cerebra-mri-uploads'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );

CREATE POLICY "cerebra_mri_uploads_insert_own"
    ON storage.objects FOR INSERT
    TO authenticated
    WITH CHECK (
        bucket_id = 'cerebra-mri-uploads'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );

CREATE POLICY "cerebra_mri_uploads_update_own"
    ON storage.objects FOR UPDATE
    TO authenticated
    USING (
        bucket_id = 'cerebra-mri-uploads'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    )
    WITH CHECK (
        bucket_id = 'cerebra-mri-uploads'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );

CREATE POLICY "cerebra_mri_uploads_delete_own"
    ON storage.objects FOR DELETE
    TO authenticated
    USING (
        bucket_id = 'cerebra-mri-uploads'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );

CREATE POLICY "cerebra_seg_outputs_select_own"
    ON storage.objects FOR SELECT
    TO authenticated
    USING (
        bucket_id = 'cerebra-segmentation-outputs'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );

CREATE POLICY "cerebra_seg_outputs_insert_own"
    ON storage.objects FOR INSERT
    TO authenticated
    WITH CHECK (
        bucket_id = 'cerebra-segmentation-outputs'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );

CREATE POLICY "cerebra_seg_outputs_update_own"
    ON storage.objects FOR UPDATE
    TO authenticated
    USING (
        bucket_id = 'cerebra-segmentation-outputs'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    )
    WITH CHECK (
        bucket_id = 'cerebra-segmentation-outputs'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );

CREATE POLICY "cerebra_seg_outputs_delete_own"
    ON storage.objects FOR DELETE
    TO authenticated
    USING (
        bucket_id = 'cerebra-segmentation-outputs'
        AND (storage.foldername(name))[1] = (select auth.uid())::text
    );
