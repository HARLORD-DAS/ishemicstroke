"""FastAPI routes for Cerebra ischemic stroke lesion detection & assessment."""

from dataclasses import asdict
from pathlib import Path
import shutil
from typing import Any, Dict, Literal, Optional
import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status

from app.core.config import get_settings
from app.core.security import (
    AuthUser,
    assert_resource_owner,
    optional_research_user,
    require_auth_user,
)
from app.core.supabase_client import SupabaseClient
from app.services.supabase_sync import (
    sync_analysis_record,
    sync_mri_case,
    sync_segmentation_result,
)
from app.schemas.clinical import ClinicalAnalysisResponse, ClinicalParametersInput
from app.schemas.evaluation import EvaluationRequest, SegmentationEvaluationResponse
from app.schemas.mri import (
    CaseRegistrationRequest,
    Mesh3DResponse,
    PreprocessRequest,
    SegmentRequest,
)
from app.services.case_store import CaseStore
from app.services.clinical_service import analyze_clinical_parameters
from app.services.dataset_service import DatasetIndexer
from app.services.deepisles_service import DeepIslesService, DeepIslesUnavailableError
from app.services.evaluation_service import evaluate_segmentation
from app.services.mri_service import (
    build_3d_lesion_mesh,
    build_3d_preview_mesh,
    compute_mri_dataset_interpretation,
    is_supported_mri_filename,
    render_slice_base64,
)

router = APIRouter(prefix="/api", tags=["Cerebra"])


def _get_store() -> CaseStore:
    return CaseStore(get_settings())


def _get_indexer() -> DatasetIndexer:
    return DatasetIndexer(get_settings())


def _get_deepisles() -> DeepIslesService:
    return DeepIslesService(get_settings())


@router.get("/health")
async def health_check() -> Dict[str, Any]:
    settings = get_settings()
    supa = SupabaseClient(settings)
    supa_status = await supa.check_connection()
    deep_status = _get_deepisles().get_status()
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "hardware_mode": "cpu_compatible",
        "supabase": supa_status,
        "deepisles_ready": deep_status["local_inference_ready"] or deep_status["remote_inference_configured"],
    }


@router.get("/auth/me")
async def get_authenticated_user(user: AuthUser = Depends(require_auth_user)) -> Dict[str, Any]:
    """Protected route returning the verified Supabase Auth user."""
    return {
        "user_id": user.user_id,
        "email": user.email,
        "role": user.role,
        "verified_via": user.verified_via,
    }


@router.get("/model/status")
async def model_status() -> Dict[str, Any]:
    svc = _get_deepisles()
    status_info = svc.get_status()
    status_info["remote_worker"] = await svc.check_remote_worker_health()
    return status_info


@router.get("/datasets")
async def list_datasets() -> Dict[str, Any]:
    datasets = _get_indexer().list_datasets()
    return {"datasets": [d.model_dump() for d in datasets]}


@router.get("/datasets/{dataset_id}/cases")
async def list_dataset_cases(dataset_id: str) -> Dict[str, Any]:
    if dataset_id not in ("isles-2022", "deepisles-sample"):
        raise HTTPException(status_code=404, detail=f"Unknown dataset '{dataset_id}'.")
    cases = _get_indexer().get_dataset_cases(dataset_id)
    return {"dataset_id": dataset_id, "total_cases": len(cases), "cases": [c.model_dump() for c in cases]}


@router.post("/cases/activate")
async def activate_dataset_case(
    req: CaseRegistrationRequest,
    user: AuthUser = Depends(optional_research_user),
) -> Dict[str, Any]:
    store = _get_store()
    try:
        record = store.activate_dataset_case(req.dataset_case_id, user_id=user.user_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to activate case: {exc}") from exc

    record_dict = asdict(record)
    await sync_mri_case(user, record_dict)
    return {"case": record_dict}


@router.get("/cases/{case_id}")
async def get_case(
    case_id: str,
    user: AuthUser = Depends(optional_research_user),
) -> Dict[str, Any]:
    store = _get_store()
    record = store.get_case(case_id)
    if record is not None:
        assert_resource_owner(record.user_id, user)
        results = [asdict(r) for r in store.list_results_for_case(case_id)]
        return {"case": asdict(record), "segmentation_results": results}

    # Also allow inspecting an indexed dataset case directly
    indexed = _get_indexer().get_internal_case(case_id)
    if indexed is not None:
        cases = _get_indexer().get_dataset_cases(indexed.dataset_id)
        for c in cases:
            if c.case_id == case_id:
                return {"dataset_case": c.model_dump()}
    raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")


@router.get("/cases/{case_id}/interpret")
async def interpret_case_with_dataset(
    case_id: str,
    user: AuthUser = Depends(optional_research_user),
) -> Dict[str, Any]:
    """Return quantitative MRI intensity/geometry interpretation and ISLES 2022 cohort comparison."""
    store = _get_store()
    case = store.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    assert_resource_owner(case.user_id, user)

    indexer = _get_indexer()
    ref_cases = [c.model_dump() for c in indexer.get_dataset_cases("isles-2022")]
    if not ref_cases:
        ref_cases = [c.model_dump() for c in indexer.get_dataset_cases("deepisles-sample")]

    return compute_mri_dataset_interpretation(
        case_id=case_id,
        case_label=case.case_label,
        dwi_path=store.get_modality_path(case_id, "dwi", preprocessed=True),
        adc_path=store.get_modality_path(case_id, "adc", preprocessed=True),
        flair_path=store.get_modality_path(case_id, "flair", preprocessed=True),
        expert_mask_path=store.get_modality_path(case_id, "expert_mask", preprocessed=True),
        indexed_reference_cases=ref_cases,
    )


@router.post("/mri/upload")
async def upload_mri_case(
    case_label: str = Form("Uploaded Stroke Case"),
    dwi: Optional[UploadFile] = File(default=None),
    adc: Optional[UploadFile] = File(default=None),
    flair: Optional[UploadFile] = File(default=None),
    expert_mask: Optional[UploadFile] = File(default=None),
    user: AuthUser = Depends(optional_research_user),
) -> Dict[str, Any]:
    if not any(f is not None and f.filename for f in (dwi, adc, flair)):
        raise HTTPException(
            status_code=400,
            detail="Please upload at least one brain MRI scan (DWI, ADC, or FLAIR).",
        )
    uploads = {"dwi": dwi, "adc": adc, "flair": flair, "expert_mask": expert_mask}
    for mod, f in uploads.items():
        if f is not None and f.filename and not is_supported_mri_filename(f.filename):
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file format for {mod}. Expected .nii, .nii.gz, .mha, .dcm, or DICOM .zip.",
            )

    settings = get_settings()
    tmp_dir = settings.upload_dir_path / "_staging" / str(uuid.uuid4())
    tmp_dir.mkdir(parents=True, exist_ok=True)
    raw_files: Dict[str, Path] = {}

    try:
        for mod, f in uploads.items():
            if f is None or not f.filename:
                continue
            lower = f.filename.lower()
            if lower.endswith(".nii.gz"):
                ext = ".nii.gz"
            elif lower.endswith(".mha"):
                ext = ".mha"
            elif lower.endswith(".dcm"):
                ext = ".dcm"
            elif lower.endswith(".zip"):
                ext = ".zip"
            else:
                ext = ".nii"
            dst = tmp_dir / f"{mod}{ext}"
            content = await f.read()
            if len(content) == 0:
                raise HTTPException(status_code=400, detail=f"Uploaded file for {mod} is empty.")
            dst.write_bytes(content)
            raw_files[mod] = dst

        store = _get_store()
        record = store.register_uploaded_case(
            user_id=user.user_id,
            case_label=case_label.strip() or "Uploaded Stroke Case",
            raw_files=raw_files,
        )
        case_raw_dir = store.case_dir(record.case_id) / "raw"
        case_raw_dir.mkdir(parents=True, exist_ok=True)
        for mod, src in raw_files.items():
            shutil.move(str(src), str(case_raw_dir / src.name))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"MRI validation/preprocessing failed: {exc}") from exc
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    record_dict = asdict(record)
    await sync_mri_case(user, record_dict)
    return {"case": record_dict}


@router.post("/mri/preprocess")
async def preprocess_case(
    req: PreprocessRequest,
    user: AuthUser = Depends(optional_research_user),
) -> Dict[str, Any]:
    store = _get_store()
    existing = store.get_case(req.case_id)
    if existing is None:
        raise HTTPException(status_code=404, detail=f"Case '{req.case_id}' not found.")
    assert_resource_owner(existing.user_id, user)
    try:
        record = store.run_preprocess(req.case_id, align_to_dwi=req.align_to_dwi)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Preprocessing failed: {exc}") from exc
    return {"case": asdict(record)}


@router.post("/mri/segment")
async def segment_case(
    req: SegmentRequest,
    user: AuthUser = Depends(optional_research_user),
) -> Dict[str, Any]:
    store = _get_store()
    case = store.get_case(req.case_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case '{req.case_id}' not found.")
    assert_resource_owner(case.user_id, user)

    dwi_path = store.get_modality_path(req.case_id, "dwi", preprocessed=True)
    adc_path = store.get_modality_path(req.case_id, "adc", preprocessed=True)
    flair_path = store.get_modality_path(req.case_id, "flair", preprocessed=True)
    if dwi_path is None:
        raise HTTPException(status_code=400, detail="DWI scan is required for DeepISLES inference.")

    svc = _get_deepisles()
    tmp_out = get_settings().output_dir_path / "_tmp_infer" / str(uuid.uuid4())
    try:
        infer = await svc.run_segmentation(
            dwi_path=dwi_path,
            adc_path=adc_path,
            flair_path=flair_path,
            output_dir=tmp_out,
            skull_strip=req.skull_strip,
            fast=req.fast,
            execution_mode=req.execution_mode,
        )
        result = store.save_segmentation_result(
            case_id=req.case_id,
            user_id=user.user_id,
            raw_pred_mask_path=infer["output_mask_path"],
            execution_mode=infer["execution_mode"],
            inference_time_ms=infer["inference_time_ms"],
            model_metadata=infer["model_metadata"],
        )
        result_dict = asdict(result)
        await sync_segmentation_result(user, result_dict)
        return {"result": result_dict}
    except DeepIslesUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error": "deepisles_unavailable",
                "message": str(exc),
                "blockers": exc.blockers,
                "remote_colab_available": exc.status_snapshot.get("remote_colab_notebook_available", True),
                "simulated_predictions_used": False,
            },
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"DeepISLES inference error: {exc}") from exc


@router.post("/mri/import-prediction")
async def import_deepisles_prediction(
    case_id: str = Form(...),
    source_mode: Literal["remote_colab", "imported_deepisles"] = Form("imported_deepisles"),
    predicted_mask: UploadFile = File(...),
    user: AuthUser = Depends(optional_research_user),
) -> Dict[str, Any]:
    """Import an authentic DeepISLES-generated .nii/.nii.gz mask (e.g. from Colab or Grand Challenge)."""
    store = _get_store()
    case = store.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    assert_resource_owner(case.user_id, user)
    if not predicted_mask.filename or not is_supported_mri_filename(predicted_mask.filename):
        raise HTTPException(status_code=400, detail="Predicted mask must be .nii, .nii.gz, or .mha.")

    tmp_dir = get_settings().output_dir_path / "_tmp_import" / str(uuid.uuid4())
    tmp_dir.mkdir(parents=True, exist_ok=True)
    ext = ".nii.gz" if predicted_mask.filename.lower().endswith(".nii.gz") else ".nii"
    tmp_file = tmp_dir / f"imported_mask{ext}"
    tmp_file.write_bytes(await predicted_mask.read())

    try:
        result = store.save_segmentation_result(
            case_id=case_id,
            user_id=user.user_id,
            raw_pred_mask_path=tmp_file,
            execution_mode=source_mode,
            inference_time_ms=None,
            model_metadata={"imported_filename": predicted_mask.filename, "source": source_mode},
        )
        result_dict = asdict(result)
        await sync_segmentation_result(user, result_dict)
        return {"result": result_dict}
    finally:
        tmp_file.unlink(missing_ok=True)
        tmp_dir.rmdir()


@router.get("/mri/results/{result_id}")
async def get_segmentation_result(
    result_id: str,
    user: AuthUser = Depends(optional_research_user),
) -> Dict[str, Any]:
    store = _get_store()
    result = store.get_result(result_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Segmentation result '{result_id}' not found.")
    assert_resource_owner(result.user_id, user)
    return {"result": asdict(result)}


@router.get("/mri/slice")
async def get_mri_slice(
    case_id: str = Query(...),
    modality: Literal["dwi", "adc", "flair"] = Query("dwi"),
    plane: Literal["axial", "coronal", "sagittal"] = Query("axial"),
    slice_index: int = Query(0, ge=0),
    result_id: Optional[str] = Query(default=None),
    show_expert: bool = Query(True),
    show_ai: bool = Query(True),
    show_diffusion_preview: bool = Query(False),
    overlay_opacity: float = Query(0.45, ge=0.0, le=1.0),
    user: AuthUser = Depends(optional_research_user),
) -> Dict[str, Any]:
    store = _get_store()
    case = store.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    assert_resource_owner(case.user_id, user)
    mod_path = store.get_modality_path(case_id, modality, preprocessed=True)
    if mod_path is None or not mod_path.exists():
        raise HTTPException(status_code=404, detail=f"Modality '{modality}' not available for case '{case_id}'.")

    expert_path = store.get_modality_path(case_id, "expert_mask", preprocessed=True)
    ai_path = store.get_predicted_mask_path(result_id) if result_id else None
    dwi_path = store.get_modality_path(case_id, "dwi", preprocessed=True)
    adc_path = store.get_modality_path(case_id, "adc", preprocessed=True)

    return render_slice_base64(
        modality_path=mod_path,
        plane=plane,
        slice_index=slice_index,
        expert_mask_path=expert_path,
        ai_mask_path=ai_path,
        dwi_path=dwi_path,
        adc_path=adc_path,
        show_expert=show_expert,
        show_ai=show_ai,
        show_diffusion_preview=show_diffusion_preview,
        overlay_opacity=overlay_opacity,
    )


@router.get("/mri/mesh3d", response_model=Mesh3DResponse)
async def get_3d_lesion_mesh(
    case_id: str = Query(...),
    mask_source: Literal["ai_predicted", "expert_annotated", "dwi_adc_preview"] = Query("dwi_adc_preview"),
    result_id: Optional[str] = Query(default=None),
    user: AuthUser = Depends(optional_research_user),
) -> Mesh3DResponse:
    store = _get_store()
    case = store.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    assert_resource_owner(case.user_id, user)

    dwi_path = store.get_modality_path(case_id, "dwi", preprocessed=True)
    adc_path = store.get_modality_path(case_id, "adc", preprocessed=True)
    flair_path = store.get_modality_path(case_id, "flair", preprocessed=True)
    brain_ref = dwi_path or adc_path or flair_path

    if mask_source == "dwi_adc_preview":
        if brain_ref is None or not brain_ref.exists():
            raise HTTPException(status_code=404, detail="No MRI volume available for 3D reconstruction.")
        return build_3d_preview_mesh(
            case_id=case_id,
            ref_mri_path=brain_ref,
            dwi_path=dwi_path,
            adc_path=adc_path,
        )

    if mask_source == "expert_annotated":
        mask_path = store.get_modality_path(case_id, "expert_mask", preprocessed=True)
        if mask_path is None or not mask_path.exists():
            raise HTTPException(status_code=404, detail="Expert-annotated mask is not available for this case.")
    else:
        if not result_id:
            raise HTTPException(status_code=400, detail="result_id is required for AI-predicted 3D reconstruction.")
        mask_path = store.get_predicted_mask_path(result_id)
        if mask_path is None or not mask_path.exists():
            raise HTTPException(status_code=404, detail="AI-predicted mask is not available.")

    return build_3d_lesion_mesh(
        case_id=case_id,
        mask_path=mask_path,
        mask_source=mask_source,
        brain_ref_path=brain_ref,
    )


@router.post("/clinical/analyze", response_model=ClinicalAnalysisResponse)
async def analyze_clinical(
    payload: ClinicalParametersInput,
    user: AuthUser = Depends(optional_research_user),
) -> ClinicalAnalysisResponse:
    return analyze_clinical_parameters(payload)


@router.post("/evaluation/compute", response_model=SegmentationEvaluationResponse)
async def compute_evaluation(
    req: EvaluationRequest,
    user: AuthUser = Depends(optional_research_user),
) -> SegmentationEvaluationResponse:
    store = _get_store()
    case = store.get_case(req.case_id)
    if case is None:
        raise HTTPException(status_code=404, detail=f"Case '{req.case_id}' not found.")
    assert_resource_owner(case.user_id, user)

    expert_path = store.get_modality_path(req.case_id, "expert_mask", preprocessed=True)
    if expert_path is None or not expert_path.exists():
        raise HTTPException(
            status_code=400,
            detail="Expert-annotated mask is not available for this case; ground-truth evaluation cannot be computed.",
        )

    result_id = req.result_id
    if not result_id:
        results = store.list_results_for_case(req.case_id)
        if not results:
            raise HTTPException(
                status_code=400,
                detail="No AI-predicted segmentation mask exists for this case yet.",
            )
        result = results[0]
        result_id = result.result_id
    else:
        result = store.get_result(result_id)
        if result is None:
            raise HTTPException(status_code=404, detail=f"Segmentation result '{result_id}' not found.")

    pred_path = store.get_predicted_mask_path(result_id)
    if pred_path is None or not pred_path.exists():
        raise HTTPException(status_code=404, detail="Predicted mask file not found.")

    return evaluate_segmentation(
        evaluation_id=str(uuid.uuid4()),
        case_id=req.case_id,
        case_identifier=case.case_label,
        result_id=result_id,
        prediction_source=f"DeepISLES ({result.execution_mode})",
        predicted_mask_path=pred_path,
        expert_mask_path=expert_path,
    )


@router.get("/analyses")
async def list_analyses(user: AuthUser = Depends(optional_research_user)) -> Dict[str, Any]:
    store = _get_store()
    return {"analyses": store.list_analysis_snapshots(user.user_id)}


@router.post("/analyses")
async def save_analysis(
    payload: Dict[str, Any],
    user: AuthUser = Depends(optional_research_user),
) -> Dict[str, Any]:
    store = _get_store()
    saved = store.save_analysis_snapshot(user.user_id, payload)
    await sync_analysis_record(user, saved)
    return {"analysis": saved}
