"""MRI validation, preprocessing, spatial alignment, 2D slicing, and 3D mesh reconstruction."""

import base64
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple
import nibabel as nib
import numpy as np
from PIL import Image
import SimpleITK as sitk
from skimage import measure

from app.schemas.mri import LesionVolumeMetrics, Mesh3DResponse, SpatialMetadata
from app.services.volume_service import compute_lesion_volume


ALLOWED_EXTENSIONS = (".nii.gz", ".nii", ".mha")


def is_supported_mri_filename(filename: str) -> bool:
    lower = filename.lower()
    return any(lower.endswith(ext) for ext in ALLOWED_EXTENSIONS)


def convert_to_canonical_nifti(src_path: Path, dst_nii_gz: Path, is_mask: bool = False) -> SpatialMetadata:
    """Load .nii/.nii.gz/.mha, handle 4D DWI, reorient to RAS canonical space, and save .nii.gz."""
    dst_nii_gz.parent.mkdir(parents=True, exist_ok=True)
    lower = src_path.name.lower()

    if lower.endswith(".mha"):
        sitk_img = sitk.ReadImage(str(src_path))
        tmp_nii = dst_nii_gz.with_name(dst_nii_gz.stem + "_tmp.nii.gz")
        sitk.WriteImage(sitk_img, str(tmp_nii))
        img = nib.load(str(tmp_nii))
        tmp_nii.unlink(missing_ok=True)
    else:
        img = nib.load(str(src_path))

    data = np.asarray(img.get_fdata())
    is_4d_collapsed = False

    if data.ndim == 4:
        if data.shape[-1] in (1, 2):
            data = data[..., -1]
            is_4d_collapsed = True
        else:
            raise ValueError(f"Expected 3D MRI volume or 2-volume 4D DWI, got shape {data.shape}.")
    elif data.ndim != 3:
        raise ValueError(f"Expected 3D MRI volume, got {data.ndim}D shape {data.shape}.")

    if is_mask:
        data = (data > 0.5).astype(np.uint8)
    else:
        data = data.astype(np.float32)

    clean_img = nib.Nifti1Image(data, img.affine)
    canonical = nib.as_closest_canonical(clean_img)
    canon_data = np.asarray(canonical.get_fdata())
    if is_mask:
        canon_data = (canon_data > 0.5).astype(np.uint8)
        out_img = nib.Nifti1Image(canon_data, canonical.affine)
        out_img.set_data_dtype(np.uint8)
    else:
        out_img = nib.Nifti1Image(canon_data.astype(np.float32), canonical.affine)
        out_img.set_data_dtype(np.float32)

    nib.save(out_img, str(dst_nii_gz))

    zooms = [float(z) for z in out_img.header.get_zooms()[:3]]
    return SpatialMetadata(
        dimensions=[int(d) for d in out_img.shape[:3]],
        voxel_spacing_mm=[round(z, 4) for z in zooms],
        voxel_volume_mm3=round(float(zooms[0] * zooms[1] * zooms[2]), 6),
        orientation_codes=list(nib.aff2axcodes(out_img.affine)),
        affine=[[float(v) for v in row] for row in out_img.affine.tolist()],
        dtype=str(out_img.get_data_dtype()),
        is_4d_dwi_collapsed=is_4d_collapsed,
    )


def resample_to_reference(
    moving_path: Path,
    reference_path: Path,
    output_path: Path,
    is_mask: bool = False,
) -> Dict[str, Any]:
    """Resample moving volume onto reference DWI physical grid using SimpleITK world coordinates."""
    fixed = sitk.ReadImage(str(reference_path))
    moving = sitk.ReadImage(str(moving_path))

    same_grid = (
        fixed.GetSize() == moving.GetSize()
        and np.allclose(fixed.GetSpacing(), moving.GetSpacing(), atol=1e-3)
        and np.allclose(fixed.GetOrigin(), moving.GetOrigin(), atol=1e-3)
        and np.allclose(fixed.GetDirection(), moving.GetDirection(), atol=1e-3)
    )

    if same_grid:
        if moving_path != output_path:
            sitk.WriteImage(moving, str(output_path))
        return {
            "resampled": False,
            "reason": "Already aligned to reference DWI grid",
            "output_size": list(fixed.GetSize()),
            "output_spacing_mm": [round(float(s), 4) for s in fixed.GetSpacing()],
        }

    interpolator = sitk.sitkNearestNeighbor if is_mask else sitk.sitkLinear
    resampled = sitk.Resample(
        moving,
        fixed,
        sitk.Transform(),
        interpolator,
        0.0,
        moving.GetPixelID(),
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(resampled, str(output_path))
    return {
        "resampled": True,
        "interpolator": "nearest_neighbor" if is_mask else "linear",
        "original_size": list(moving.GetSize()),
        "output_size": list(fixed.GetSize()),
        "output_spacing_mm": [round(float(s), 4) for s in fixed.GetSpacing()],
    }


def compute_intensity_stats(nifti_path: Path) -> Dict[str, float]:
    """Compute foreground z-score and robust percentile statistics without mutating raw values."""
    img = nib.load(str(nifti_path))
    data = np.asarray(img.get_fdata(), dtype=np.float32)
    fg = data[data > 0]
    if fg.size == 0:
        fg = data.ravel()
    return {
        "min": round(float(np.min(data)), 4),
        "max": round(float(np.max(data)), 4),
        "p01": round(float(np.percentile(fg, 1)), 4),
        "p99": round(float(np.percentile(fg, 99)), 4),
        "fg_mean": round(float(np.mean(fg)), 4),
        "fg_std": round(float(np.std(fg) + 1e-8), 4),
    }


def preprocess_case_volumes(
    workspace_dir: Path,
    dwi_src: Optional[Path],
    adc_src: Optional[Path],
    flair_src: Optional[Path],
    expert_mask_src: Optional[Path],
    align_to_dwi: bool = True,
) -> Dict[str, Any]:
    """Stage 2 preprocessing: validate, canonicalize, align to DWI, preserve spatial metadata."""
    prep_dir = workspace_dir / "preprocessed"
    prep_dir.mkdir(parents=True, exist_ok=True)

    if dwi_src is None or not dwi_src.exists():
        raise ValueError("DWI MRI volume is required for ischemic stroke preprocessing.")

    dwi_out = prep_dir / "dwi_canonical.nii.gz"
    dwi_meta = convert_to_canonical_nifti(dwi_src, dwi_out, is_mask=False)
    stats: Dict[str, Any] = {"dwi": compute_intensity_stats(dwi_out)}
    alignment: Dict[str, Any] = {"dwi": {"reference": True, "dimensions": dwi_meta.dimensions}}

    if adc_src and adc_src.exists():
        adc_canon = prep_dir / "adc_canonical.nii.gz"
        convert_to_canonical_nifti(adc_src, adc_canon, is_mask=False)
        if align_to_dwi:
            adc_aligned = prep_dir / "adc_aligned.nii.gz"
            alignment["adc"] = resample_to_reference(adc_canon, dwi_out, adc_aligned, is_mask=False)
        else:
            adc_aligned = adc_canon
        stats["adc"] = compute_intensity_stats(adc_aligned)

    if flair_src and flair_src.exists():
        flair_canon = prep_dir / "flair_canonical.nii.gz"
        convert_to_canonical_nifti(flair_src, flair_canon, is_mask=False)
        if align_to_dwi:
            flair_aligned = prep_dir / "flair_aligned.nii.gz"
            alignment["flair"] = resample_to_reference(flair_canon, dwi_out, flair_aligned, is_mask=False)
        else:
            flair_aligned = flair_canon
        stats["flair"] = compute_intensity_stats(flair_aligned)

    if expert_mask_src and expert_mask_src.exists():
        msk_canon = prep_dir / "expert_mask_canonical.nii.gz"
        convert_to_canonical_nifti(expert_mask_src, msk_canon, is_mask=True)
        if align_to_dwi:
            msk_aligned = prep_dir / "expert_mask_aligned.nii.gz"
            alignment["expert_mask"] = resample_to_reference(msk_canon, dwi_out, msk_aligned, is_mask=True)

    return {
        "status": "completed",
        "canonical_orientation": "RAS",
        "reference_spatial_metadata": dwi_meta.model_dump(),
        "alignment": alignment,
        "intensity_normalization_stats": stats,
    }


def _extract_2d_plane(vol: np.ndarray, plane: str, slice_idx: int) -> Tuple[np.ndarray, int]:
    """Extract a 2D slice in anatomical orientation (superior/anterior up) and clamp index."""
    if plane == "axial":
        max_idx = vol.shape[2] - 1
        idx = max(0, min(slice_idx, max_idx))
        # RAS: x=R, y=A -> rotate 90 deg CCW so Anterior is up and Left/Right is standard
        sl = np.rot90(vol[:, :, idx], k=1)
        return sl, max_idx
    if plane == "coronal":
        max_idx = vol.shape[1] - 1
        idx = max(0, min(slice_idx, max_idx))
        sl = np.rot90(vol[:, idx, :], k=1)
        return sl, max_idx
    if plane == "sagittal":
        max_idx = vol.shape[0] - 1
        idx = max(0, min(slice_idx, max_idx))
        sl = np.rot90(vol[idx, :, :], k=1)
        return sl, max_idx
    raise ValueError(f"Unsupported plane: {plane}")


def render_slice_base64(
    modality_path: Path,
    plane: Literal["axial", "coronal", "sagittal"],
    slice_index: int,
    expert_mask_path: Optional[Path] = None,
    ai_mask_path: Optional[Path] = None,
    show_expert: bool = True,
    show_ai: bool = True,
    overlay_opacity: float = 0.45,
) -> Dict[str, Any]:
    """Render a 2D MRI slice with separate color-coded overlays for Expert and AI masks."""
    img = nib.load(str(modality_path))
    vol = np.asarray(img.get_fdata(), dtype=np.float32)
    zooms = [float(z) for z in img.header.get_zooms()[:3]]

    sl, max_idx = _extract_2d_plane(vol, plane, slice_index)
    idx = max(0, min(slice_index, max_idx))

    # Robust contrast windowing (1st-99.5th percentile on nonzero brain tissue)
    fg = vol[vol > 0]
    if fg.size > 16:
        lo = float(np.percentile(fg, 1.0))
        hi = float(np.percentile(fg, 99.5))
    else:
        lo, hi = float(np.min(vol)), float(np.max(vol))

    denom = max(hi - lo, 1e-6)
    norm = np.clip((sl - lo) / denom, 0.0, 1.0)
    gray_u8 = (norm * 255.0).astype(np.uint8)
    rgb = np.stack([gray_u8, gray_u8, gray_u8], axis=-1).astype(np.float32)

    alpha = float(np.clip(overlay_opacity, 0.0, 1.0))

    # Expert-annotated mask overlay: Emerald Green (#10B981)
    expert_pixels = 0
    if show_expert and expert_mask_path and expert_mask_path.exists():
        m_vol = np.asarray(nib.load(str(expert_mask_path)).get_fdata()) > 0.5
        if m_vol.shape == vol.shape:
            m_sl, _ = _extract_2d_plane(m_vol, plane, idx)
            expert_pixels = int(np.count_nonzero(m_sl))
            if expert_pixels > 0:
                color = np.array([16.0, 185.0, 129.0], dtype=np.float32)
                rgb[m_sl] = (1.0 - alpha) * rgb[m_sl] + alpha * color

    # AI-predicted mask overlay: Cobalt/Crimson-Amber (#EF4444) so overlap shows distinct blend
    ai_pixels = 0
    if show_ai and ai_mask_path and ai_mask_path.exists():
        a_vol = np.asarray(nib.load(str(ai_mask_path)).get_fdata()) > 0.5
        if a_vol.shape == vol.shape:
            a_sl, _ = _extract_2d_plane(a_vol, plane, idx)
            ai_pixels = int(np.count_nonzero(a_sl))
            if ai_pixels > 0:
                color = np.array([239.0, 68.0, 68.0], dtype=np.float32)
                rgb[a_sl] = (1.0 - alpha) * rgb[a_sl] + alpha * color

    pil_img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB")

    # Adjust physical pixel aspect ratio for non-isotropic slices (e.g. thick Z slices)
    if plane == "axial":
        aspect = zooms[1] / max(zooms[0], 1e-6)
    elif plane == "coronal":
        aspect = zooms[2] / max(zooms[0], 1e-6)
    else:
        aspect = zooms[2] / max(zooms[1], 1e-6)

    if abs(aspect - 1.0) > 0.05:
        new_w = pil_img.width
        new_h = max(1, int(round(pil_img.height * aspect)))
        pil_img = pil_img.resize((new_w, new_h), Image.Resampling.BILINEAR)

    buf = BytesIO()
    pil_img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    return {
        "plane": plane,
        "slice_index": idx,
        "max_slice_index": max_idx,
        "dimensions": [int(d) for d in vol.shape[:3]],
        "voxel_spacing_mm": [round(z, 4) for z in zooms],
        "expert_mask_pixels_on_slice": expert_pixels,
        "ai_mask_pixels_on_slice": ai_pixels,
        "image_base64_png": b64,
    }


def build_3d_lesion_mesh(
    case_id: str,
    mask_path: Path,
    mask_source: Literal["ai_predicted", "expert_annotated"],
) -> Mesh3DResponse:
    """Reconstruct actual 3D lesion surface geometry via Marching Cubes on binary mask."""
    vol_metrics: LesionVolumeMetrics = compute_lesion_volume(mask_path, mask_source)
    img = nib.load(str(mask_path))
    data = (np.asarray(img.get_fdata()) > 0.5).astype(np.float32)
    zooms = tuple(float(z) for z in img.header.get_zooms()[:3])

    if vol_metrics.voxel_count == 0 or np.max(data) < 0.5:
        return Mesh3DResponse(
            case_id=case_id,
            mask_source=mask_source,
            vertex_count=0,
            face_count=0,
            vertices=[],
            normals=[],
            faces=[],
            centroid_mm=[0.0, 0.0, 0.0],
            bounds_mm={"min": [0.0, 0.0, 0.0], "max": [0.0, 0.0, 0.0]},
            volume=vol_metrics,
        )

    # Pad volume by 1 voxel on all sides so boundary lesions always form closed surfaces
    padded = np.pad(data, pad_width=1, mode="constant", constant_values=0.0)
    verts, faces, normals, _ = measure.marching_cubes(
        padded,
        level=0.5,
        spacing=zooms,
        allow_degenerate=False,
    )
    # Remove 1-voxel padding offset
    verts = verts - np.array(zooms, dtype=np.float32)
    centroid = verts.mean(axis=0)
    centered_verts = verts - centroid

    bounds_min = centered_verts.min(axis=0).tolist()
    bounds_max = centered_verts.max(axis=0).tolist()

    return Mesh3DResponse(
        case_id=case_id,
        mask_source=mask_source,
        vertex_count=int(centered_verts.shape[0]),
        face_count=int(faces.shape[0]),
        vertices=[round(float(v), 4) for v in centered_verts.ravel()],
        normals=[round(float(n), 4) for n in normals.ravel()],
        faces=[int(f) for f in faces.ravel()],
        centroid_mm=[round(float(c), 3) for c in centroid.tolist()],
        bounds_mm={
            "min": [round(float(v), 3) for v in bounds_min],
            "max": [round(float(v), 3) for v in bounds_max],
        },
        volume=vol_metrics,
    )


def compute_mri_dataset_interpretation(
    case_id: str,
    case_label: str,
    dwi_path: Optional[Path],
    adc_path: Optional[Path],
    flair_path: Optional[Path],
    expert_mask_path: Optional[Path],
    indexed_reference_cases: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute real quantitative MRI descriptors and compare geometry against ISLES 2022 reference cases.

    Does NOT synthesize or fabricate lesion segmentation masks.
    """
    modality_profiles: Dict[str, Any] = {}
    ref_shape: Optional[List[int]] = None
    ref_spacing: Optional[List[float]] = None

    for mod_name, mod_path in (("dwi", dwi_path), ("adc", adc_path), ("flair", flair_path)):
        if not mod_path or not mod_path.exists():
            continue
        img = nib.load(str(mod_path))
        arr = np.asarray(img.get_fdata(), dtype=np.float32)
        zooms = [round(float(z), 4) for z in img.header.get_zooms()[:3]]
        shape = [int(d) for d in arr.shape[:3]]
        if mod_name == "dwi":
            ref_shape = shape
            ref_spacing = zooms
        fg = arr[arr > 0]
        if fg.size == 0:
            fg = arr.ravel()
        modality_profiles[mod_name] = {
            "dimensions": shape,
            "voxel_spacing_mm": zooms,
            "orientation": list(nib.aff2axcodes(img.affine)),
            "foreground_voxels": int(np.count_nonzero(arr > 0)),
            "median": round(float(np.median(fg)), 3),
            "p95": round(float(np.percentile(fg, 95)), 3),
            "p99": round(float(np.percentile(fg, 99)), 3),
            "max": round(float(np.max(arr)), 3),
        }

    # Real cross-modality diffusion restriction overlap descriptor (DWI high + ADC low within foreground)
    # Note: Reported strictly as an intensity-quantile observation, NOT an AI lesion segmentation.
    diffusion_observation: Optional[Dict[str, Any]] = None
    if dwi_path and dwi_path.exists() and adc_path and adc_path.exists():
        dwi_arr = np.asarray(nib.load(str(dwi_path)).get_fdata(), dtype=np.float32)
        adc_arr = np.asarray(nib.load(str(adc_path)).get_fdata(), dtype=np.float32)
        if dwi_arr.shape == adc_arr.shape:
            fg_mask = dwi_arr > 0
            fg_count = int(np.count_nonzero(fg_mask))
            if fg_count > 0:
                dwi_p98 = float(np.percentile(dwi_arr[fg_mask], 98))
                adc_fg = adc_arr[fg_mask]
                adc_p15 = float(np.percentile(adc_fg, 15))
                concordant_voxels = int(np.count_nonzero(fg_mask & (dwi_arr >= dwi_p98) & (adc_arr <= adc_p15)))
                zooms = [float(z) for z in nib.load(str(dwi_path)).header.get_zooms()[:3]]
                vox_vol_ml = float(zooms[0] * zooms[1] * zooms[2]) / 1000.0
                diffusion_observation = {
                    "dwi_p98_threshold": round(dwi_p98, 3),
                    "adc_p15_threshold": round(adc_p15, 3),
                    "concordant_hyper_dwi_hypo_adc_voxels": concordant_voxels,
                    "concordant_volume_ml": round(concordant_voxels * vox_vol_ml, 4),
                    "brain_foreground_voxels": fg_count,
                    "note": (
                        "Descriptive DWI (top 2% foreground) / ADC (bottom 15% foreground) concordance "
                        "computed from actual voxel intensities; not a DeepISLES segmentation mask."
                    ),
                }

    # Dataset geometry comparison against indexed ISLES 2022 / sample cases
    dataset_comparisons: List[Dict[str, Any]] = []
    for ref in indexed_reference_cases[:10]:
        sp = ref.get("spatial_metadata") or {}
        ref_dims = sp.get("dimensions")
        ref_sp = sp.get("voxel_spacing_mm")
        spacing_delta = None
        if ref_spacing and ref_sp and len(ref_sp) >= 3:
            spacing_delta = round(
                sum(abs(a - b) for a, b in zip(ref_spacing, ref_sp[:3])) / 3.0,
                4,
            )
        dataset_comparisons.append(
            {
                "case_identifier": ref.get("case_identifier"),
                "dataset_id": ref.get("dataset_id"),
                "dimensions": ref_dims,
                "voxel_spacing_mm": ref_sp,
                "mean_spacing_diff_mm": spacing_delta,
                "has_expert_mask": bool(ref.get("modalities", {}).get("expert_mask")),
            }
        )

    isles_ready = bool(dwi_path and dwi_path.exists() and adc_path and adc_path.exists())
    ensemble_ready = bool(isles_ready and flair_path and flair_path.exists())

    return {
        "case_id": case_id,
        "case_label": case_label,
        "deepisles_input_compatibility": {
            "dwi_present": bool(dwi_path and dwi_path.exists()),
            "adc_present": bool(adc_path and adc_path.exists()),
            "flair_present": bool(flair_path and flair_path.exists()),
            "expert_mask_present": bool(expert_mask_path and expert_mask_path.exists()),
            "single_model_ready": isles_ready,
            "full_ensemble_ready": ensemble_ready,
            "reference_dimensions": ref_shape,
            "reference_spacing_mm": ref_spacing,
        },
        "modality_profiles": modality_profiles,
        "diffusion_observation": diffusion_observation,
        "dataset_reference_comparison": dataset_comparisons,
    }
