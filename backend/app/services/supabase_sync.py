"""User-JWT-scoped Supabase persistence helper honoring Row Level Security."""

from typing import Any, Dict, Optional
from app.core.config import get_settings
from app.core.security import AuthUser
from app.core.supabase_client import SupabaseClient


async def sync_mri_case(user: AuthUser, case_dict: Dict[str, Any]) -> None:
    """Persist MRI case metadata to public.mri_cases under the authenticated user's JWT."""
    settings = get_settings()
    if not settings.supabase_configured or not user.access_token:
        return
    client = SupabaseClient(settings)
    payload = {
        "id": case_dict["case_id"],
        "user_id": user.user_id,
        "case_label": case_dict["case_label"],
        "source_type": case_dict["source_type"],
        "validation_status": case_dict.get("validation_status", "valid"),
        "preprocessing_status": case_dict.get("preprocessing_status", "pending"),
        "preprocessing_metadata": case_dict.get("preprocessing_metadata", {}),
        "spatial_metadata": case_dict.get("spatial_metadata", {}),
    }
    try:
        await client.insert_row("mri_cases", payload, user_token=user.access_token)
    except Exception:
        # Do not block local imaging workflow if remote sync fails; error is observable via /api/health
        pass


async def sync_segmentation_result(user: AuthUser, result_dict: Dict[str, Any]) -> None:
    """Persist AI-predicted segmentation metadata and volume to Supabase under RLS."""
    settings = get_settings()
    if not settings.supabase_configured or not user.access_token:
        return
    client = SupabaseClient(settings)
    try:
        await client.insert_row(
            "segmentation_results",
            {
                "id": result_dict["result_id"],
                "user_id": user.user_id,
                "mri_case_id": result_dict["case_id"],
                "model_name": result_dict.get("model_name", "DeepISLES"),
                "model_version": result_dict.get("model_version", "ezequieldlrosa/DeepIsles"),
                "execution_mode": result_dict["execution_mode"],
                "inference_status": result_dict.get("inference_status", "completed"),
                "inference_time_ms": result_dict.get("inference_time_ms"),
                "model_metadata": result_dict.get("model_metadata", {}),
            },
            user_token=user.access_token,
        )
        ai_vol = result_dict.get("ai_volume")
        if ai_vol:
            await client.insert_row(
                "lesion_volumes",
                {
                    "user_id": user.user_id,
                    "mri_case_id": result_dict["case_id"],
                    "segmentation_result_id": result_dict["result_id"],
                    "mask_source": "ai_predicted",
                    "voxel_count": ai_vol["voxel_count"],
                    "voxel_spacing_mm": ai_vol["voxel_spacing_mm"],
                    "voxel_volume_mm3": ai_vol["voxel_volume_mm3"],
                    "volume_mm3": ai_vol["volume_mm3"],
                    "volume_ml": ai_vol["volume_ml"],
                    "lesion_component_count": ai_vol.get("lesion_component_count", 0),
                    "bounding_box": ai_vol.get("bounding_box_voxel") or {},
                },
                user_token=user.access_token,
            )
    except Exception:
        pass


async def sync_analysis_record(user: AuthUser, record: Dict[str, Any]) -> None:
    """Persist saved analysis snapshot to public.analysis_records under RLS."""
    settings = get_settings()
    if not settings.supabase_configured or not user.access_token:
        return
    client = SupabaseClient(settings)
    try:
        await client.insert_row(
            "analysis_records",
            {
                "id": record["id"],
                "user_id": user.user_id,
                "mri_case_id": record.get("case_id"),
                "segmentation_result_id": record.get("result_id"),
                "title": record.get("title", "Cerebra Analysis"),
                "snapshot_payload": record,
            },
            user_token=user.access_token,
        )
    except Exception:
        pass
