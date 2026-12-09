# ISLES 2022 Dataset Integration

- **Official Source:** https://zenodo.org/records/7960856
- **DOI:** `10.5281/zenodo.7960856`
- **Reference:** Hernandez Petzsche et al., *Scientific Data* 9(1), 762 (2022).

## BIDS Structure Expected by Cerebra Indexer
Cerebra's `DatasetIndexer` (`backend/app/services/dataset_service.py`) scans `data/ISLES-2022/` dynamically without assuming fixed dimensions, spacing, or slice counts:
- `sub-*/ses-*/anat/*_FLAIR.nii.gz`
- `sub-*/ses-*/dwi/*_dwi.nii.gz`
- `sub-*/ses-*/dwi/*_adc.nii.gz`
- `sub-*/ses-*/dwi/*_msk.nii.gz` (expert consensus lesion mask)
- Accompanying `.json` DICOM metadata sidecars.

## Bundled DeepISLES Example Case
`model/DeepIsles/data/` contains one real ISLES'22 case (`sub-strokecase0001_ses-0001` DWI, ADC, FLAIR — no expert mask) which Cerebra automatically indexes under `deepisles-sample`.

## Reproducible Download Procedure
```powershell
python scripts/download_isles2022.py
```
This queries Zenodo record `7960856`, verifies MD5 checksums, and extracts subjects into `data/ISLES-2022/`.
