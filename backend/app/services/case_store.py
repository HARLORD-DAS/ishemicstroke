"""Workspace case and segmentation result registry.

Maps opaque UUIDs (case_id, result_id) to local workspace files while ensuring
internal filesystem paths are never leaked in API payloads.
"""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional
import uuid

from app.core.config import Settings, get_settings
from app.services.dataset_service import DatasetIndexer
from app.services.mri_service import (
    compute_intensity_stats,
    convert_to_canonical_nifti,
    preprocess_case_volumes,
)
from app.services.volume_service import compute_lesion_volume


@dataclass
class WorkspaceCase:
    case_id: str
    user_id: str
    case_label: str
    source_type: str  # isles_2022 | deepisles_sample | user_upload
    dataset_case_id: Optional[str] = None
    has_dwi: bool = False
    has_adc: bool = False
    has_flair: bool = False
    has_expert_mask: bool = False
    validation_status: str = "valid"
    preprocessing_status: str = "pending"
    preprocessing_metadata: Dict[str, Any] = field(default_factory=dict)
    spatial_metadata: Dict[str, Any] = field(default_factory=dict)
    expert_volume: Optional[Dict[str, Any]] = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class WorkspaceResult:
    result_id: str
    case_id: str
    user_id: str
    model_name: str
    model_version: str
    execution_mode: str
    inference_status: str
    inference_time_ms: Optional[int] = None
    model_metadata: Dict[str, Any] = field(default_factory=dict)
    ai_volume: Optional[Dict[str, Any]] = None
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class CaseStore:
    """File-backed local workspace manager scoped by opaque case/result IDs."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self.cases_dir = self.settings.upload_dir_path / "cases"
        self.results_dir = self.settings.output_dir_path / "results"
        self.analyses_dir = self.settings.output_dir_path / "analyses"
        self.cases_dir.mkdir(parents=True, exist_ok=True)
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.analyses_dir.mkdir(parents=True, exist_ok=True)
        self.indexer = DatasetIndexer(self.settings)

    def case_dir(self, case_id: str) -> Path:
        safe_id = Path(case_id).name
        return self.cases_dir / safe_id

    def result_dir(self, result_id: str) -> Path:
        safe_id = Path(result_id).name
        return self.results_dir / safe_id

    def _save_case_meta(self, record: WorkspaceCase) -> None:
        cdir = self.case_dir(record.case_id)
        cdir.mkdir(parents=True, exist_ok=True)
        (cdir / "metadata.json").write_text(json.dumps(asdict(record), indent=2), encoding="utf-8")

    def get_case(self, case_id: str) -> Optional[WorkspaceCase]:
        meta_file = self.case_dir(case_id) / "metadata.json"
        if not meta_file.exists():
            return None
        data = json.loads(meta_file.read_text(encoding="utf-8"))
        return WorkspaceCase(**data)

    def _save_result_meta(self, record: WorkspaceResult) -> None:
        rdir = self.result_dir(record.result_id)
        rdir.mkdir(parents=True, exist_ok=True)
        (rdir / "metadata.json").write_text(json.dumps(asdict(record), indent=2), encoding="utf-8")

    def get_result(self, result_id: str) -> Optional[WorkspaceResult]:
        meta_file = self.result_dir(result_id) / "metadata.json"
        if not meta_file.exists():
            return None
        data = json.loads(meta_file.read_text(encoding="utf-8"))
        return WorkspaceResult(**data)

    def list_results_for_case(self, case_id: str) -> List[WorkspaceResult]:
        items: List[WorkspaceResult] = []
        for meta_file in sorted(self.results_dir.glob("*/metadata.json"), reverse=True):
            data = json.loads(meta_file.read_text(encoding="utf-8"))
            if data.get("case_id") == case_id:
                items.append(WorkspaceResult(**data))
        return items

    def activate_dataset_case(self, dataset_case_id: str, user_id: str) -> WorkspaceCase:
        """Copy/canonicalize a dataset case into an isolated workspace case and preprocess it."""
        indexed = self.indexer.get_internal_case(dataset_case_id)
        if indexed is None:
            raise KeyError(f"Dataset case '{dataset_case_id}' was not found in the local index.")

        case_id = str(uuid.uuid4())
        cdir = self.case_dir(case_id)
        raw_dir = cdir / "raw"
        raw_dir.mkdir(parents=True, exist_ok=True)

        dwi_dst = raw_dir / "dwi.nii.gz" if indexed.dwi_path else None
        adc_dst = raw_dir / "adc.nii.gz" if indexed.adc_path else None
        flair_dst = raw_dir / "flair.nii.gz" if indexed.flair_path else None
        msk_dst = raw_dir / "expert_mask.nii.gz" if indexed.expert_mask_path else None

        if indexed.dwi_path and dwi_dst:
            shutil.copy2(indexed.dwi_path, dwi_dst)
        if indexed.adc_path and adc_dst:
            shutil.copy2(indexed.adc_path, adc_dst)
        if indexed.flair_path and flair_dst:
            shutil.copy2(indexed.flair_path, flair_dst)
        if indexed.expert_mask_path and msk_dst:
            shutil.copy2(indexed.expert_mask_path, msk_dst)

        prep = preprocess_case_volumes(
            workspace_dir=cdir,
            dwi_src=dwi_dst,
            adc_src=adc_dst,
            flair_src=flair_dst,
            expert_mask_src=msk_dst,
            align_to_dwi=True,
        )

        expert_vol = None
        exp_aligned = self.get_modality_path(case_id, "expert_mask", preprocessed=True)
        if exp_aligned and exp_aligned.exists():
            expert_vol = compute_lesion_volume(exp_aligned, "expert_annotated").model_dump()

        source_type = "isles_2022" if indexed.dataset_id == "isles-2022" else "deepisles_sample"
        record = WorkspaceCase(
            case_id=case_id,
            user_id=user_id,
            case_label=indexed.case_identifier,
            source_type=source_type,
            dataset_case_id=dataset_case_id,
            has_dwi=dwi_dst is not None,
            has_adc=adc_dst is not None,
            has_flair=flair_dst is not None,
            has_expert_mask=msk_dst is not None,
            validation_status="valid",
            preprocessing_status="completed",
            preprocessing_metadata=prep,
            spatial_metadata=prep.get("reference_spatial_metadata", {}),
            expert_volume=expert_vol,
        )
        self._save_case_meta(record)
        return record

    def register_uploaded_case(
        self,
        user_id: str,
        case_label: str,
        raw_files: Dict[str, Path],
    ) -> WorkspaceCase:
        """Validate, canonicalize, and preprocess user-uploaded DWI/ADC/FLAIR/optional expert mask."""
        case_id = str(uuid.uuid4())
        cdir = self.case_dir(case_id)
        prep = preprocess_case_volumes(
            workspace_dir=cdir,
            dwi_src=raw_files.get("dwi"),
            adc_src=raw_files.get("adc"),
            flair_src=raw_files.get("flair"),
            expert_mask_src=raw_files.get("expert_mask"),
            align_to_dwi=True,
        )
        expert_vol = None
        exp_aligned = self.get_modality_path(case_id, "expert_mask", preprocessed=True)
        if exp_aligned and exp_aligned.exists():
            expert_vol = compute_lesion_volume(exp_aligned, "expert_annotated").model_dump()

        record = WorkspaceCase(
            case_id=case_id,
            user_id=user_id,
            case_label=case_label,
            source_type="user_upload",
            has_dwi="dwi" in raw_files,
            has_adc="adc" in raw_files,
            has_flair="flair" in raw_files,
            has_expert_mask="expert_mask" in raw_files,
            validation_status="valid",
            preprocessing_status="completed",
            preprocessing_metadata=prep,
            spatial_metadata=prep.get("reference_spatial_metadata", {}),
            expert_volume=expert_vol,
        )
        self._save_case_meta(record)
        return record

    def run_preprocess(self, case_id: str, align_to_dwi: bool = True) -> WorkspaceCase:
        record = self.get_case(case_id)
        if record is None:
            raise KeyError(f"Case '{case_id}' not found.")
        cdir = self.case_dir(case_id)
        raw_dir = cdir / "raw"
        prep = preprocess_case_volumes(
            workspace_dir=cdir,
            dwi_src=self._find_raw(raw_dir, "dwi"),
            adc_src=self._find_raw(raw_dir, "adc"),
            flair_src=self._find_raw(raw_dir, "flair"),
            expert_mask_src=self._find_raw(raw_dir, "expert_mask"),
            align_to_dwi=align_to_dwi,
        )
        record.preprocessing_status = "completed"
        record.preprocessing_metadata = prep
        record.spatial_metadata = prep.get("reference_spatial_metadata", {})
        exp_aligned = self.get_modality_path(case_id, "expert_mask", preprocessed=True)
        if exp_aligned and exp_aligned.exists():
            record.expert_volume = compute_lesion_volume(exp_aligned, "expert_annotated").model_dump()
        self._save_case_meta(record)
        return record

    def _find_raw(self, raw_dir: Path, mod: str) -> Optional[Path]:
        for ext in (".nii.gz", ".nii", ".mha", ".dcm", ".zip"):
            p = raw_dir / f"{mod}{ext}"
            if p.exists():
                return p
        return None

    def get_modality_path(self, case_id: str, modality: str, preprocessed: bool = True) -> Optional[Path]:
        cdir = self.case_dir(case_id)
        prep_dir = cdir / "preprocessed"
        if preprocessed and prep_dir.exists():
            candidates = {
                "dwi": [prep_dir / "dwi_canonical.nii.gz"],
                "adc": [prep_dir / "adc_aligned.nii.gz", prep_dir / "adc_canonical.nii.gz"],
                "flair": [prep_dir / "flair_aligned.nii.gz", prep_dir / "flair_canonical.nii.gz"],
                "expert_mask": [
                    prep_dir / "expert_mask_aligned.nii.gz",
                    prep_dir / "expert_mask_canonical.nii.gz",
                ],
            }
            for p in candidates.get(modality, []):
                if p.exists():
                    return p
        return self._find_raw(cdir / "raw", modality)

    def save_segmentation_result(
        self,
        case_id: str,
        user_id: str,
        raw_pred_mask_path: Path,
        execution_mode: str,
        inference_time_ms: Optional[int],
        model_metadata: Dict[str, Any],
    ) -> WorkspaceResult:
        result_id = str(uuid.uuid4())
        rdir = self.result_dir(result_id)
        rdir.mkdir(parents=True, exist_ok=True)

        # Canonicalize & align predicted mask to DWI reference grid for accurate viewing & metrics
        canon_pred = rdir / "predicted_mask_canonical.nii.gz"
        convert_to_canonical_nifti(raw_pred_mask_path, canon_pred, is_mask=True)

        dwi_ref = self.get_modality_path(case_id, "dwi", preprocessed=True)
        final_pred = rdir / "predicted_mask_aligned.nii.gz"
        if dwi_ref and dwi_ref.exists():
            from app.services.mri_service import resample_to_reference

            resample_to_reference(canon_pred, dwi_ref, final_pred, is_mask=True)
        else:
            shutil.copy2(canon_pred, final_pred)

        ai_vol = compute_lesion_volume(final_pred, "ai_predicted").model_dump()
        record = WorkspaceResult(
            result_id=result_id,
            case_id=case_id,
            user_id=user_id,
            model_name="DeepISLES",
            model_version="ezequieldlrosa/DeepIsles",
            execution_mode=execution_mode,
            inference_status="completed",
            inference_time_ms=inference_time_ms,
            model_metadata=model_metadata,
            ai_volume=ai_vol,
        )
        self._save_result_meta(record)
        return record

    def get_predicted_mask_path(self, result_id: str) -> Optional[Path]:
        rdir = self.result_dir(result_id)
        for name in ("predicted_mask_aligned.nii.gz", "predicted_mask_canonical.nii.gz"):
            p = rdir / name
            if p.exists():
                return p
        return None

    def save_analysis_snapshot(self, user_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        analysis_id = str(uuid.uuid4())
        record = {
            "id": analysis_id,
            "user_id": user_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            **payload,
        }
        (self.analyses_dir / f"{analysis_id}.json").write_text(
            json.dumps(record, indent=2), encoding="utf-8"
        )
        return record

    def list_analysis_snapshots(self, user_id: str) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for f in sorted(self.analyses_dir.glob("*.json"), reverse=True):
            data = json.loads(f.read_text(encoding="utf-8"))
            if data.get("user_id") == user_id or user_id == "local-research-session":
                rows.append(data)
        return rows
