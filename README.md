# Cerebra — AI-Powered Ischemic Stroke Lesion Detection and Assessment Platform

Cerebra is an MSc-level medical imaging research application implementing the 7-stage ischemic stroke lesion detection and clinical assessment workflow using **ISLES 2022**, **ezequieldlrosa/DeepIsles**, **FastAPI**, **React + Vite + Three.js**, and **Supabase**.

## 7-Stage Workflow
1. **Brain MRI Scan:** Accepts DWI, ADC, and FLAIR (`.nii`, `.nii.gz`, `.mha`) from ISLES 2022 or user uploads.
2. **MRI Preprocessing:** Validation, 4D-to-3D DWI handling, RAS canonicalization, SimpleITK spatial alignment to DWI grid, intensity statistics, and metadata preservation.
3. **Pretrained DeepISLES Model:** Official `ezequieldlrosa/DeepIsles` ensemble integration (local Linux/CUDA or Google Colab T4 GPU remote worker).
4. **AI-Predicted Lesion Mask:** Strictly separated from expert-annotated reference masks.
5. **Lesion Analysis:** Synchronized 2D Axial/Coronal/Sagittal slice viewer, Three.js 3D Marching Cubes lesion reconstruction, and exact lesion volume estimation (`voxel_count * voxel_volume`).
6. **Integrated MRI & Clinical Parameter Analysis:** Blood pressure, ECG, Blood glucose, CBC, and Lipid profile with validated reference ranges and WHO 2019 CVD framework suitability evaluation.
7. **Segmentation Evaluation:** Dice Similarity Coefficient, Sensitivity, Precision, and 26-connectivity Lesion-wise F1 score.

## Directory Layout
- `frontend/` — React + Vite + Three.js + Supabase JS dashboard
- `backend/` — Python + FastAPI + NiBabel + SimpleITK + scikit-image API & pytest suite
- `model/DeepIsles/` — Cloned `ezequieldlrosa/DeepIsles` repository
- `model/colab/` — Google Colab T4 GPU remote DeepISLES worker notebook & FastAPI server
- `supabase/` — Complete PostgreSQL schema, RLS policies, migrations, and storage bucket config
- `scripts/` — Reproducible ISLES 2022 Zenodo (`7960856`) downloader
- `docs/` — Setup, dataset, model integration, and user documentation

See [docs/setup.md](docs/setup.md) for Windows installation and execution instructions.
