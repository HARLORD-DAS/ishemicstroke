"""Segmentation evaluation metrics comparing AI-predicted masks against expert masks.

Computes:
- Dice Similarity Coefficient (DSC)
- Sensitivity (Recall / TPR)
- Precision (PPV)
- Lesion-wise F1 Score (26-connectivity 3D connected component matching)

Handles empty masks and division-by-zero cleanly.
"""

from pathlib import Path
from typing import Dict
import nibabel as nib
import numpy as np
from scipy import ndimage
import SimpleITK as sitk

from app.schemas.evaluation import SegmentationEvaluationResponse


def _load_aligned_binary_masks(pred_path: Path, expert_path: Path) -> tuple[np.ndarray, np.ndarray, bool]:
    """Load both masks; resample prediction to expert grid with nearest-neighbor if shapes differ."""
    exp_img = nib.load(str(expert_path))
    pred_img = nib.load(str(pred_path))

    exp_bin = np.asarray(exp_img.get_fdata()) > 0.5
    pred_bin = np.asarray(pred_img.get_fdata()) > 0.5

    if exp_bin.shape == pred_bin.shape and np.allclose(exp_img.affine, pred_img.affine, atol=1e-2):
        return pred_bin, exp_bin, False

    fixed = sitk.ReadImage(str(expert_path))
    moving = sitk.ReadImage(str(pred_path))
    resampled = sitk.Resample(
        moving,
        fixed,
        sitk.Transform(),
        sitk.sitkNearestNeighbor,
        0.0,
        moving.GetPixelID(),
    )
    arr = sitk.GetArrayFromImage(resampled)
    # Convert SimpleITK (z, y, x) back to (x, y, z) to match nibabel orientation
    arr_xyz = np.transpose(arr, (2, 1, 0)) > 0.5
    if arr_xyz.shape != exp_bin.shape:
        raise ValueError(f"Resampled prediction shape {arr_xyz.shape} does not match expert {exp_bin.shape}.")
    return arr_xyz, exp_bin, True


def evaluate_segmentation(
    evaluation_id: str,
    case_id: str,
    case_identifier: str,
    result_id: str,
    prediction_source: str,
    predicted_mask_path: Path,
    expert_mask_path: Path,
) -> SegmentationEvaluationResponse:
    """Compute voxel-level and lesion-wise metrics between AI-predicted and expert masks."""
    pred, expert, resampled = _load_aligned_binary_masks(predicted_mask_path, expert_mask_path)

    tp = int(np.count_nonzero(pred & expert))
    fp = int(np.count_nonzero(pred & ~expert))
    fn = int(np.count_nonzero(~pred & expert))
    tn = int(np.count_nonzero(~pred & ~expert))

    pred_empty = (tp + fp) == 0
    expert_empty = (tp + fn) == 0
    both_empty = pred_empty and expert_empty

    if both_empty:
        dice = 1.0
        sensitivity = 1.0
        precision = 1.0
    else:
        dice = (2.0 * tp) / (2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else 0.0
        sensitivity = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0

    # Lesion-wise F1 (26-connectivity connected components, standard ISLES'22 definition:
    # an expert lesion is TP if overlapped by >=1 predicted voxel; a predicted lesion is FP if
    # it overlaps zero expert voxels).
    structure = np.ones((3, 3, 3), dtype=np.int32)
    exp_labels, n_exp = ndimage.label(expert, structure=structure)
    pred_labels, n_pred = ndimage.label(pred, structure=structure)

    if both_empty:
        tp_lesions = 0
        fp_lesions = 0
        fn_lesions = 0
        lesion_f1 = 1.0
    else:
        tp_lesions = 0
        for lbl in range(1, n_exp + 1):
            if np.any(pred[exp_labels == lbl]):
                tp_lesions += 1
        fn_lesions = int(n_exp - tp_lesions)

        fp_lesions = 0
        for lbl in range(1, n_pred + 1):
            if not np.any(expert[pred_labels == lbl]):
                fp_lesions += 1

        denom = 2 * tp_lesions + fp_lesions + fn_lesions
        lesion_f1 = (2.0 * tp_lesions / denom) if denom > 0 else 0.0

    return SegmentationEvaluationResponse(
        evaluation_id=evaluation_id,
        case_id=case_id,
        case_identifier=case_identifier,
        result_id=result_id,
        prediction_source=prediction_source,
        reference_source="ISLES 2022 Expert Consensus Segmentation Mask",
        evaluation_method=(
            "3D Voxel Overlap + 26-Connectivity Lesion-wise F1 (ISLES'22 protocol)"
            + (" [Prediction resampled to expert grid]" if resampled else "")
        ),
        dice_similarity=round(float(dice), 5),
        sensitivity=round(float(sensitivity), 5),
        precision_score=round(float(precision), 5),
        lesion_wise_f1=round(float(lesion_f1), 5),
        voxel_confusion={"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        lesion_counts={
            "expert_lesions": int(n_exp),
            "predicted_lesions": int(n_pred),
            "tp_lesions": int(tp_lesions),
            "fp_lesions": int(fp_lesions),
            "fn_lesions": int(fn_lesions),
        },
        empty_mask_notes={
            "predicted_mask_empty": pred_empty,
            "expert_mask_empty": expert_empty,
            "both_masks_empty": both_empty,
        },
        external_validation_claimed=False,
        disclaimer=(
            "Evaluation computed solely on the selected case comparing DeepISLES predictions "
            "against available reference annotations. Not an external clinical validation study."
        ),
    )
