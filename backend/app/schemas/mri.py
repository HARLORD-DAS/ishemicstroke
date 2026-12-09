"""Pydantic schemas for MRI cases, preprocessing, segmentation, and visualization."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class SpatialMetadata(BaseModel):
    dimensions: List[int]
    voxel_spacing_mm: List[float]
    voxel_volume_mm3: float
    orientation_codes: List[str]
    affine: List[List[float]]
    dtype: str
    is_4d_dwi_collapsed: bool = False


class ModalityAvailability(BaseModel):
    dwi: bool = False
    adc: bool = False
    flair: bool = False
    expert_mask: bool = False


class DatasetSummary(BaseModel):
    id: str
    name: str
    version: str
    source_url: str
    doi: Optional[str] = None
    description: str
    is_downloaded: bool
    total_cases: int
    download_instructions: Optional[str] = None


class DatasetCaseItem(BaseModel):
    case_id: str
    dataset_id: str
    case_identifier: str
    subject_id: str
    session_id: Optional[str] = None
    modalities: ModalityAvailability
    spatial_metadata: Optional[SpatialMetadata] = None
    bids_metadata: Dict[str, Any] = Field(default_factory=dict)


class CaseRegistrationRequest(BaseModel):
    dataset_case_id: str


class SegmentRequest(BaseModel):
    case_id: str
    skull_strip: bool = False
    fast: bool = False
    execution_mode: Literal["auto", "local", "remote"] = "auto"


class PreprocessRequest(BaseModel):
    case_id: str
    align_to_dwi: bool = True
    normalize_intensity: bool = True


class LesionVolumeMetrics(BaseModel):
    mask_source: Literal["ai_predicted", "expert_annotated", "dwi_adc_preview"]
    voxel_count: int
    voxel_spacing_mm: List[float]
    voxel_volume_mm3: float
    volume_mm3: float
    volume_ml: float
    lesion_component_count: int
    bounding_box_voxel: Optional[Dict[str, List[int]]] = None


class Mesh3DResponse(BaseModel):
    case_id: str
    mask_source: Literal["ai_predicted", "expert_annotated", "dwi_adc_preview"]
    vertex_count: int
    face_count: int
    vertices: List[float]
    normals: List[float]
    faces: List[int]
    centroid_mm: List[float]
    bounds_mm: Dict[str, List[float]]
    volume: LesionVolumeMetrics
    brain_vertices: Optional[List[float]] = None
    brain_normals: Optional[List[float]] = None
    brain_faces: Optional[List[int]] = None
