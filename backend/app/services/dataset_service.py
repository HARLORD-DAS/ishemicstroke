"""Reliable ISLES 2022 & DeepISLES sample dataset indexer.

Never assumes fixed filenames, folder structures, image dimensions, or voxel spacing.
Never fabricates missing MRI scans, expert masks, or dataset records.
"""

from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional
import nibabel as nib

from app.core.config import Settings, get_settings
from app.schemas.mri import (
    DatasetCaseItem,
    DatasetSummary,
    ModalityAvailability,
    SpatialMetadata,
)


@dataclass
class IndexedCasePaths:
    """Internal-only path mapping (never serialized to API clients)."""

    case_id: str
    dataset_id: str
    case_identifier: str
    subject_id: str
    session_id: Optional[str]
    dwi_path: Optional[Path]
    adc_path: Optional[Path]
    flair_path: Optional[Path]
    expert_mask_path: Optional[Path]
    bids_metadata: Dict[str, Any]


def _extract_spatial_metadata(nifti_path: Optional[Path]) -> Optional[SpatialMetadata]:
    if not nifti_path or not nifti_path.exists():
        return None
    try:
        img = nib.load(str(nifti_path))
        shape = [int(x) for x in img.shape]
        zooms = [float(z) for z in img.header.get_zooms()[:3]]
        voxel_vol = float(zooms[0] * zooms[1] * zooms[2]) if len(zooms) == 3 else 0.0
        ornt = list(nib.aff2axcodes(img.affine))
        affine = [[float(v) for v in row] for row in img.affine.tolist()]
        return SpatialMetadata(
            dimensions=shape,
            voxel_spacing_mm=zooms,
            voxel_volume_mm3=round(voxel_vol, 6),
            orientation_codes=ornt,
            affine=affine,
            dtype=str(img.get_data_dtype()),
            is_4d_dwi_collapsed=(len(shape) == 4),
        )
    except Exception:
        return None


def _match_modality(filename: str) -> Optional[str]:
    lower = filename.lower()
    if not (lower.endswith(".nii.gz") or lower.endswith(".nii") or lower.endswith(".mha")):
        return None
    stem = re.sub(r"(\.nii\.gz|\.nii|\.mha)$", "", lower)
    if stem.endswith("_dwi") or stem == "dwi" or "_dwi_" in stem:
        return "dwi"
    if stem.endswith("_adc") or stem == "adc" or "_adc_" in stem:
        return "adc"
    if stem.endswith("_flair") or stem == "flair" or "_flair_" in stem:
        return "flair"
    if stem.endswith("_msk") or stem.endswith("_mask") or "lesion" in stem or stem == "msk":
        return "expert_mask"
    return None


def _load_json_sidecars(directory: Path) -> Dict[str, Any]:
    metadata: Dict[str, Any] = {}
    for jf in sorted(directory.rglob("*.json")):
        try:
            with jf.open("r", encoding="utf-8") as fh:
                metadata[jf.stem] = json.load(fh)
        except Exception:
            continue
    return metadata


class DatasetIndexer:
    """Discovers and indexes ISLES 2022 BIDS cases and bundled DeepISLES sample cases."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self._case_cache: Dict[str, IndexedCasePaths] = {}

    def _scan_bids_root(self, root: Path, dataset_id: str) -> List[IndexedCasePaths]:
        if not root.exists():
            return []

        results: List[IndexedCasePaths] = []
        subject_dirs = sorted([p for p in root.iterdir() if p.is_dir() and p.name.startswith("sub-")])

        # Also support derivatives or nested ISLES-2022 extraction folders
        if not subject_dirs:
            for candidate in root.iterdir():
                if candidate.is_dir():
                    nested_subs = sorted([p for p in candidate.iterdir() if p.is_dir() and p.name.startswith("sub-")])
                    if nested_subs:
                        subject_dirs = nested_subs
                        break

        for sub_dir in subject_dirs:
            subject_id = sub_dir.name
            # Group by session if ses-* exists, else treat subject as one case
            files = [p for p in sub_dir.rglob("*") if p.is_file()]
            sessions: Dict[Optional[str], List[Path]] = {}
            for f in files:
                ses_match = re.search(r"(ses-[A-Za-z0-9]+)", f.name)
                ses_id = ses_match.group(1) if ses_match else None
                sessions.setdefault(ses_id, []).append(f)

            for ses_id, ses_files in sorted(sessions.items(), key=lambda x: x[0] or ""):
                mods: Dict[str, Optional[Path]] = {"dwi": None, "adc": None, "flair": None, "expert_mask": None}
                for f in sorted(ses_files):
                    m = _match_modality(f.name)
                    if m and mods[m] is None:
                        mods[m] = f
                if any(mods.values()):
                    ident = f"{subject_id}_{ses_id}" if ses_id else subject_id
                    cid = f"{dataset_id}__{ident}"
                    results.append(
                        IndexedCasePaths(
                            case_id=cid,
                            dataset_id=dataset_id,
                            case_identifier=ident,
                            subject_id=subject_id,
                            session_id=ses_id,
                            dwi_path=mods["dwi"],
                            adc_path=mods["adc"],
                            flair_path=mods["flair"],
                            expert_mask_path=mods["expert_mask"],
                            bids_metadata=_load_json_sidecars(sub_dir),
                        )
                    )
        return results

    def _scan_flat_sample(self, root: Path, dataset_id: str) -> List[IndexedCasePaths]:
        """Index flat folder samples such as DeepIsles/data/sub-strokecase0001_ses-0001_*.nii.gz."""
        if not root.exists():
            return []
        grouped: Dict[str, Dict[str, Optional[Path]]] = {}
        for f in sorted(root.iterdir()):
            if not f.is_file():
                continue
            m = _match_modality(f.name)
            if not m:
                continue
            sub_match = re.search(r"(sub-[A-Za-z0-9]+)", f.name)
            ses_match = re.search(r"(ses-[A-Za-z0-9]+)", f.name)
            ident = (
                f"{sub_match.group(1)}_{ses_match.group(1)}"
                if sub_match and ses_match
                else (sub_match.group(1) if sub_match else f.stem.split("_")[0])
            )
            grouped.setdefault(ident, {"dwi": None, "adc": None, "flair": None, "expert_mask": None})
            grouped[ident][m] = f

        cases: List[IndexedCasePaths] = []
        for ident, mods in sorted(grouped.items()):
            sub_match = re.search(r"(sub-[A-Za-z0-9]+)", ident)
            ses_match = re.search(r"(ses-[A-Za-z0-9]+)", ident)
            cases.append(
                IndexedCasePaths(
                    case_id=f"{dataset_id}__{ident}",
                    dataset_id=dataset_id,
                    case_identifier=ident,
                    subject_id=sub_match.group(1) if sub_match else ident,
                    session_id=ses_match.group(1) if ses_match else None,
                    dwi_path=mods["dwi"],
                    adc_path=mods["adc"],
                    flair_path=mods["flair"],
                    expert_mask_path=mods["expert_mask"],
                    bids_metadata={"source": "DeepISLES repository sample (without ground-truth mask)"},
                )
            )
        return cases

    def refresh_index(self) -> Dict[str, IndexedCasePaths]:
        cache: Dict[str, IndexedCasePaths] = {}
        isles_cases = self._scan_bids_root(self.settings.data_dir_path, "isles-2022")
        for c in isles_cases:
            cache[c.case_id] = c

        sample_dir = self.settings.deepisles_repo / "data"
        sample_cases = self._scan_flat_sample(sample_dir, "deepisles-sample")
        for c in sample_cases:
            cache[c.case_id] = c

        self._case_cache = cache
        return cache

    def list_datasets(self) -> List[DatasetSummary]:
        cache = self.refresh_index()
        isles_count = sum(1 for c in cache.values() if c.dataset_id == "isles-2022")
        sample_count = sum(1 for c in cache.values() if c.dataset_id == "deepisles-sample")

        datasets = [
            DatasetSummary(
                id="isles-2022",
                name="ISLES 2022 (Ischemic Stroke Lesion Segmentation)",
                version="Zenodo Record 7960856",
                source_url="https://zenodo.org/records/7960856",
                doi="10.5281/zenodo.7960856",
                description=(
                    "Official multi-center ischemic stroke MRI dataset (DWI, ADC, FLAIR, and expert "
                    "lesion segmentation masks) in BIDS format."
                ),
                is_downloaded=isles_count > 0,
                total_cases=isles_count,
                download_instructions=(
                    None
                    if isles_count > 0
                    else "ISLES 2022 is not downloaded yet. Run `python scripts/download_isles2022.py` "
                    "or extract the Zenodo record (https://zenodo.org/records/7960856) into data/ISLES-2022/."
                ),
            ),
            DatasetSummary(
                id="deepisles-sample",
                name="DeepISLES Bundled ISLES'22 Example Case",
                version="ezequieldlrosa/DeepIsles main",
                source_url="https://github.com/ezequieldlrosa/DeepIsles/tree/main/data",
                doi="10.1038/s41467-025-62373-x",
                description=(
                    "Single real ISLES'22 example case (sub-strokecase0001_ses-0001: DWI, ADC, FLAIR) "
                    "included in the official DeepISLES repository. Note: expert mask is not included in this sample."
                ),
                is_downloaded=sample_count > 0,
                total_cases=sample_count,
            ),
        ]
        return datasets

    def get_dataset_cases(self, dataset_id: str) -> List[DatasetCaseItem]:
        cache = self.refresh_index()
        items: List[DatasetCaseItem] = []
        for c in cache.values():
            if c.dataset_id != dataset_id:
                continue
            ref_path = c.dwi_path or c.adc_path or c.flair_path
            items.append(
                DatasetCaseItem(
                    case_id=c.case_id,
                    dataset_id=c.dataset_id,
                    case_identifier=c.case_identifier,
                    subject_id=c.subject_id,
                    session_id=c.session_id,
                    modalities=ModalityAvailability(
                        dwi=c.dwi_path is not None,
                        adc=c.adc_path is not None,
                        flair=c.flair_path is not None,
                        expert_mask=c.expert_mask_path is not None,
                    ),
                    spatial_metadata=_extract_spatial_metadata(ref_path),
                    bids_metadata=c.bids_metadata,
                )
            )
        return items

    def get_internal_case(self, case_id: str) -> Optional[IndexedCasePaths]:
        if case_id not in self._case_cache:
            self.refresh_index()
        return self._case_cache.get(case_id)
