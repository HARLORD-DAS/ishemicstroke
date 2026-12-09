# DeepISLES Model Integration Documentation

- **Official Repository:** https://github.com/ezequieldlrosa/DeepIsles (cloned into `model/DeepIsles/`)
- **Publication:** de la Rosa et al., *Nature Communications* (2025)
- **Pretrained Ensemble:** Majority voting across **SEALS** (nnU-Net), **NVAUTO** (MONAI Auto3DSeg), and **SWAN/FACTORIZER**.
- **Weights Archive:** https://zenodo.org/records/14026715 (`stroke_ensemble_weights.7z`)

## Verified Environment & Hardware Requirements
Inspecting `model/DeepIsles/Dockerfile`, `requirements.txt`, and `src/isles22_ensemble.py` confirms:
1. Full local ensemble execution targets Linux + CUDA 11.8 (`isleschallenge/deepisles`), Python **3.8.0**, PyTorch 1.11, `SimpleITK-SimpleElastix`, `nnUNet`, `FACTORIZER`, `HD-BET`, and `nnunet_launcher.sh` (bash).
2. On Windows laptops with **Intel integrated graphics** (CPU-only, no NVIDIA CUDA GPU, Python 3.10):
   - Dataset browsing, NIfTI/MHA loading, RAS canonicalization, SimpleITK alignment, 2D slice viewing, 3D Three.js Marching Cubes reconstruction, lesion volume estimation, clinical analysis, and segmentation evaluation all run locally on CPU.
   - Full `IslesEnsemble` inference cannot run natively without CUDA + Linux + downloaded Zenodo weights.

## Supported Execution Options
1. **Remote GPU Inference (Recommended on Intel Laptops):** Run `model/colab/DeepISLES_Colab_Worker.ipynb` on Google Colab T4 GPU and set `DEEPISLES_REMOTE_URL` in `.env`.
2. **Import Authentic DeepISLES Predictions:** Run DeepISLES via Docker or Grand Challenge (`https://grand-challenge.org/algorithms/deepisles/`) and upload the resulting `lesion_msk.nii.gz` via the Cerebra UI (`POST /api/mri/import-prediction`).
3. **Zero-Fake Guarantee:** Cerebra never generates simulated AI masks when DeepISLES is unavailable.
