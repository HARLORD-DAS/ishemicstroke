# Cerebra — AI-Powered Ischemic Stroke Lesion Detection and Assessment Platform

Cerebra is an MSc-level research application for ischemic stroke lesion segmentation and analysis. It uses ISLES 2022 data, the required DeepISLES model, FastAPI, React, Three.js, and Supabase.

## 7-Stage Workflow
1. **MRI Input:** Load an ISLES 2022 case or upload DWI and ADC volumes; FLAIR is optional and used when supported by the selected inference configuration.
2. **MRI Preprocessing:** Validation, 4D-to-3D DWI handling, RAS canonicalization, SimpleITK spatial alignment to DWI grid, intensity statistics, and metadata preservation.
3. **Lesion Segmentation:** Required DeepISLES integration, executed locally in a compatible Linux/CUDA environment or through the configured remote GPU worker.
4. **AI-Predicted Lesion Mask:** Strictly separated from expert-annotated reference masks.
5. **Lesion Analysis:** Synchronized 2D Axial/Coronal/Sagittal slice viewer, Three.js 3D Marching Cubes lesion reconstruction, and exact lesion volume estimation (`voxel_count * voxel_volume`).
6. **Optional Clinical Context:** Clinical measurements may be entered separately; they are not required to upload MRI or run lesion segmentation.
7. **Segmentation Evaluation:** Dice Similarity Coefficient, Sensitivity, Precision, and 26-connectivity Lesion-wise F1 score.

## Directory Layout
- `frontend/` — React + Vite + Three.js + Supabase JS dashboard
- `backend/` — Python + FastAPI + NiBabel + SimpleITK + scikit-image API & pytest suite
- `model/DeepIsles/` — DeepISLES model source (required for local inference)
- `model/colab/` — Google Colab T4 GPU remote DeepISLES worker notebook & FastAPI server
- `supabase/` — Complete PostgreSQL schema, RLS policies, migrations, and storage bucket config
- `scripts/` — Reproducible ISLES 2022 Zenodo (`7960856`) downloader
- `docs/` — Setup, dataset, model integration, and user documentation

See [docs/setup.md](docs/setup.md) for Windows installation and execution instructions.
