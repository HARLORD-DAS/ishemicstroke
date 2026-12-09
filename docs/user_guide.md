# Cerebra User Guide

1. **Authenticate / Start Session:** Sign in via Supabase Auth (`Account & Auth` tab) or continue in local CPU research mode when Supabase env vars are pending.
2. **Stage 1 — Brain MRI Scan:** Select a case from **Dataset Selection** (`ISLES 2022` or `DeepISLES Sample`) or upload `.nii` / `.nii.gz` / `.mha` files in **MRI Upload**.
3. **Stage 2 — MRI Preprocessing:** Review spatial dimensions, voxel spacing, RAS orientation, SimpleITK DWI-grid alignment, and foreground intensity statistics.
4. **Stage 3 & 4 — DeepISLES Inference:** Inspect hardware/weight readiness, run DeepISLES via Remote Colab GPU worker (or local GPU Linux), or import an authentic `lesion_msk.nii.gz`.
5. **Stage 5 — Lesion Analysis:** Inspect synchronized Axial/Coronal/Sagittal 2D views (zoom, pan, separate Expert/AI overlays), Three.js 3D Marching Cubes lesion mesh, and exact lesion volumes (`voxel_count * voxel_volume`).
6. **Stage 6 — Clinical Parameter Analysis:** Record BP, ECG, Blood Glucose, CBC, and Lipid Profile; review guideline-referenced abnormal flags and WHO 2019 CVD framework suitability notes.
7. **Stage 7 — Segmentation Evaluation & Report:** Compute Dice, Sensitivity, Precision, and Lesion-wise F1 against expert masks, save snapshots, and print the Research Report.
