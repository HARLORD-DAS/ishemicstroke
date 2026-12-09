"""Lesion volume estimation from actual 3D binary masks and physical voxel spacing.

Formula: Volume (mm^3) = Segmented Voxel Count * (dx * dy * dz)
         Volume (mL)   = Volume (mm^3) / 1000.0
Never hardcodes sample volumes.
"""

from pathlib import Path
from typing import Dict, List, Literal, Optional
import nibabel as nib
import numpy as np
from scipy import ndimage

from app.schemas.mri import LesionVolumeMetrics


def compute_lesion_volume(
    mask_path: Path,
    mask_source: Literal["ai_predicted", "expert_annotated"],
) -> LesionVolumeMetrics:
    """Calculate exact lesion volume and connected component count from a NIfTI mask."""
    img = nib.load(str(mask_path))
    data = np.asarray(img.get_fdata())
    binary_mask = data > 0.5

    zooms = [float(z) for z in img.header.get_zooms()[:3]]
    if len(zooms) < 3:
        raise ValueError("Mask volume must be 3D with valid voxel spacing.")

    voxel_volume_mm3 = float(zooms[0] * zooms[1] * zooms[2])
    voxel_count = int(np.count_nonzero(binary_mask))
    volume_mm3 = float(voxel_count * voxel_volume_mm3)
    volume_ml = float(volume_mm3 / 1000.0)

    # 26-connectivity connected components for discrete lesion count
    structure = np.ones((3, 3, 3), dtype=np.int32)
    _, num_components = ndimage.label(binary_mask, structure=structure)

    bbox: Optional[Dict[str, List[int]]] = None
    if voxel_count > 0:
        coords = np.argwhere(binary_mask)
        min_c = coords.min(axis=0).tolist()
        max_c = coords.max(axis=0).tolist()
        bbox = {"min_ijk": [int(v) for v in min_c], "max_ijk": [int(v) for v in max_c]}

    return LesionVolumeMetrics(
        mask_source=mask_source,
        voxel_count=voxel_count,
        voxel_spacing_mm=[round(z, 4) for z in zooms],
        voxel_volume_mm3=round(voxel_volume_mm3, 6),
        volume_mm3=round(volume_mm3, 3),
        volume_ml=round(volume_ml, 4),
        lesion_component_count=int(num_components),
        bounding_box_voxel=bbox,
    )
