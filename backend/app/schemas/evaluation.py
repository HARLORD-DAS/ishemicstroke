"""Pydantic schemas for segmentation evaluation metrics."""

from typing import Dict, Optional
from pydantic import BaseModel


class EvaluationRequest(BaseModel):
    case_id: str
    result_id: Optional[str] = None


class SegmentationEvaluationResponse(BaseModel):
    evaluation_id: str
    case_id: str
    case_identifier: str
    result_id: str
    prediction_source: str
    reference_source: str
    evaluation_method: str
    dice_similarity: float
    sensitivity: float
    precision_score: float
    lesion_wise_f1: float
    voxel_confusion: Dict[str, int]
    lesion_counts: Dict[str, int]
    empty_mask_notes: Dict[str, bool]
    external_validation_claimed: bool = False
    disclaimer: str
