# Cerebra User Guide

1. **Authenticate / Start Session:** Sign in via Supabase Auth (`Account & Auth` tab) or continue in local CPU research mode when Supabase env vars are pending.
2. **Stage 1 — Brain MRI Scan:** Select a case from **Dataset Selection** or upload the DWI and ADC MRI volumes (`.nii`, `.nii.gz`, or `.mha`). FLAIR is optional; an expert reference mask is only needed for quantitative evaluation.
3. **Stage 2 — MRI Preprocessing:** Review spatial dimensions, voxel spacing, RAS orientation, SimpleITK DWI-grid alignment, and foreground intensity statistics.
4. **Stage 3 & 4 — Lesion Segmentation:** Check model readiness, run the required DeepISLES model through the configured local or remote GPU environment, or import its authentic `lesion_msk.nii.gz` output.
5. **Stage 5 — Lesion Analysis:** Inspect synchronized Axial/Coronal/Sagittal 2D views (zoom, pan, separate Expert/AI overlays), Three.js 3D Marching Cubes lesion mesh, and exact lesion volumes (`voxel_count * voxel_volume`).
6. **Stage 6 — Optional Clinical Context:** Enter available BP, ECG, glucose, CBC, or lipid results if relevant. These fields are supplementary and are not prerequisites for MRI segmentation.
7. **Stage 7 — Segmentation Evaluation & Report:** Compute Dice, Sensitivity, Precision, and Lesion-wise F1 against expert masks, save snapshots, and print the Research Report.
