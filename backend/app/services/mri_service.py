"""MRI validation, preprocessing, spatial alignment, 2D slicing, and 3D mesh reconstruction."""

import base64
from io import BytesIO
from pathlib import Path
import shutil
import tempfile
from typing import Any, Dict, List, Literal, Optional, Tuple
import zipfile
import nibabel as nib
import numpy as np
from PIL import Image
from scipy import ndimage
import SimpleITK as sitk
from skimage import measure

from app.schemas.mri import LesionVolumeMetrics, Mesh3DResponse, SpatialMetadata
from app.services.volume_service import compute_lesion_volume


ALLOWED_EXTENSIONS = (".nii.gz", ".nii", ".mha", ".dcm", ".zip")


def is_supported_mri_filename(filename: str) -> bool:
    lower = filename.lower()
    return any(lower.endswith(ext) for ext in ALLOWED_EXTENSIONS)


def _read_sitk_to_nifti(src_path: Path, tmp_nii: Path) -> nib.Nifti1Image:
    """Convert .mha, .dcm, or zipped DICOM series to a NIfTI image via SimpleITK."""
    lower = src_path.name.lower()
    if lower.endswith(".zip"):
        extract_dir = Path(tempfile.mkdtemp(prefix="cerebra_dcm_"))
        try:
            with zipfile.ZipFile(src_path, "r") as zf:
                zf.extractall(extract_dir)
            reader = sitk.ImageSeriesReader()
            dicom_names = reader.GetGDCMSeriesFileNames(str(extract_dir))
            if not dicom_names:
                dcm_files = sorted(str(p) for p in extract_dir.rglob("*.dcm"))
                if not dcm_files:
                    raise ValueError("ZIP archive contains no readable DICOM (.dcm) slices.")
                dicom_names = dcm_files
            if len(dicom_names) == 1:
                sitk_img = sitk.ReadImage(dicom_names[0])
            else:
                reader.SetFileNames(dicom_names)
                sitk_img = reader.Execute()
            sitk.WriteImage(sitk_img, str(tmp_nii))
        finally:
            shutil.rmtree(extract_dir, ignore_errors=True)
    else:
        sitk_img = sitk.ReadImage(str(src_path))
        sitk.WriteImage(sitk_img, str(tmp_nii))
    return nib.load(str(tmp_nii))


def convert_to_canonical_nifti(src_path: Path, dst_nii_gz: Path, is_mask: bool = False) -> SpatialMetadata:
    """Load .nii/.nii.gz/.mha/.dcm/.zip, handle 2D/4D volumes, reorient to RAS, and save .nii.gz."""
    dst_nii_gz.parent.mkdir(parents=True, exist_ok=True)
    lower = src_path.name.lower()

    if lower.endswith((".mha", ".dcm", ".zip")):
        tmp_nii = dst_nii_gz.with_name(dst_nii_gz.stem + "_tmp.nii.gz")
        img = _read_sitk_to_nifti(src_path, tmp_nii)
        data = np.asarray(img.get_fdata())
        affine = img.affine.copy()
        tmp_nii.unlink(missing_ok=True)
    else:
        img = nib.load(str(src_path))
        data = np.asarray(img.get_fdata())
        affine = img.affine.copy()

    is_4d_collapsed = False
    if data.ndim == 2:
        data = data[:, :, np.newaxis]
    elif data.ndim == 4:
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

    clean_img = nib.Nifti1Image(data, affine)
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
    """Resample moving volume onto reference grid using SimpleITK world coordinates."""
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
            "reason": "Already aligned to reference grid",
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
    """Stage 2 preprocessing: validate, canonicalize, align modalities, preserve spatial metadata."""
    prep_dir = workspace_dir / "preprocessed"
    prep_dir.mkdir(parents=True, exist_ok=True)

    # Prefer DWI as reference grid; fall back cleanly to ADC or FLAIR if single-modality upload
    sources = [("dwi", dwi_src), ("adc", adc_src), ("flair", flair_src)]
    available = [(name, p) for name, p in sources if p is not None and p.exists()]
    if not available:
        raise ValueError("At least one brain MRI scan (DWI, ADC, or FLAIR) is required.")

    ref_name, ref_src = available[0]
    ref_out = prep_dir / f"{ref_name}_canonical.nii.gz"
    ref_meta = convert_to_canonical_nifti(ref_src, ref_out, is_mask=False)
    stats: Dict[str, Any] = {ref_name: compute_intensity_stats(ref_out)}
    alignment: Dict[str, Any] = {ref_name: {"reference": True, "dimensions": ref_meta.dimensions}}

    for mod_name, mod_src in available[1:]:
        canon_path = prep_dir / f"{mod_name}_canonical.nii.gz"
        convert_to_canonical_nifti(mod_src, canon_path, is_mask=False)
        if align_to_dwi:
            aligned_path = prep_dir / f"{mod_name}_aligned.nii.gz"
            alignment[mod_name] = resample_to_reference(canon_path, ref_out, aligned_path, is_mask=False)
        else:
            aligned_path = canon_path
        stats[mod_name] = compute_intensity_stats(aligned_path)

    if expert_mask_src and expert_mask_src.exists():
        msk_canon = prep_dir / "expert_mask_canonical.nii.gz"
        convert_to_canonical_nifti(expert_mask_src, msk_canon, is_mask=True)
        if align_to_dwi:
            msk_aligned = prep_dir / "expert_mask_aligned.nii.gz"
            alignment["expert_mask"] = resample_to_reference(msk_canon, ref_out, msk_aligned, is_mask=True)

    return {
        "status": "completed",
        "reference_modality": ref_name,
        "canonical_orientation": "RAS",
        "reference_spatial_metadata": ref_meta.model_dump(),
        "alignment": alignment,
        "intensity_normalization_stats": stats,
    }


def compute_diffusion_screening_mask(
    dwi_path: Optional[Path],
    adc_path: Optional[Path],
) -> Tuple[Optional[np.ndarray], Dict[str, Any]]:
    """Compute a descriptive DWI-hyperintense / ADC-hypointense screening mask from actual intensities.

    Strictly a quantitative intensity-quantile observation, NOT an AI segmentation mask.
    """
    if not dwi_path or not dwi_path.exists():
        return None, {}

    dwi_img = nib.load(str(dwi_path))
    dwi_arr = np.asarray(dwi_img.get_fdata(), dtype=np.float32)
    fg_mask = dwi_arr > 0
    fg_count = int(np.count_nonzero(fg_mask))
    if fg_count == 0:
        return None, {}

    dwi_p98 = float(np.percentile(dwi_arr[fg_mask], 98))
    if adc_path and adc_path.exists():
        adc_arr = np.asarray(nib.load(str(adc_path)).get_fdata(), dtype=np.float32)
        if adc_arr.shape == dwi_arr.shape:
            adc_p15 = float(np.percentile(adc_arr[fg_mask], 15))
            raw_mask = fg_mask & (dwi_arr >= dwi_p98) & (adc_arr <= adc_p15)
            mode = "dwi_adc_concordance"
        else:
            adc_p15 = None
            raw_mask = fg_mask & (dwi_arr >= dwi_p98)
            mode = "dwi_hyperintensity_only"
    else:
        adc_p15 = None
        raw_mask = fg_mask & (dwi_arr >= dwi_p98)
        mode = "dwi_hyperintensity_only"

    # Keep clusters of >= 4 connected voxels to suppress isolated single-voxel noise
    labeled, n_comp = ndimage.label(raw_mask, structure=np.ones((3, 3, 3), dtype=np.int32))
    if n_comp > 0:
        counts = np.bincount(labeled.ravel())
        keep = counts >= 4
        keep[0] = False
        clean_mask = keep[labeled]
    else:
        clean_mask = raw_mask

    zooms = [float(z) for z in dwi_img.header.get_zooms()[:3]]
    vox_vol_mm3 = float(zooms[0] * zooms[1] * zooms[2])
    vox_count = int(np.count_nonzero(clean_mask))

    peak_slices = {
        "axial": int(np.argmax(clean_mask.sum(axis=(0, 1)))) if vox_count > 0 else dwi_arr.shape[2] // 2,
        "coronal": int(np.argmax(clean_mask.sum(axis=(0, 2)))) if vox_count > 0 else dwi_arr.shape[1] // 2,
        "sagittal": int(np.argmax(clean_mask.sum(axis=(1, 2)))) if vox_count > 0 else dwi_arr.shape[0] // 2,
    }
    _, clean_comp = ndimage.label(clean_mask, structure=np.ones((3, 3, 3), dtype=np.int32))

    info = {
        "mode": mode,
        "dwi_p98_threshold": round(dwi_p98, 3),
        "adc_p15_threshold": round(adc_p15, 3) if adc_p15 is not None else None,
        "concordant_hyper_dwi_hypo_adc_voxels": vox_count,
        "concordant_volume_ml": round((vox_count * vox_vol_mm3) / 1000.0, 4),
        "concordant_volume_mm3": round(vox_count * vox_vol_mm3, 3),
        "cluster_count": int(clean_comp),
        "brain_foreground_voxels": fg_count,
        "peak_slices": peak_slices,
    }
    return clean_mask, info


def _extract_2d_plane(vol: np.ndarray, plane: str, slice_idx: int) -> Tuple[np.ndarray, int]:
    """Extract a 2D slice in anatomical orientation (superior/anterior up) and clamp index."""
    if plane == "axial":
        max_idx = vol.shape[2] - 1
        idx = max(0, min(slice_idx, max_idx))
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
    dwi_path: Optional[Path] = None,
    adc_path: Optional[Path] = None,
    show_expert: bool = True,
    show_ai: bool = True,
    show_diffusion_preview: bool = False,
    overlay_opacity: float = 0.45,
) -> Dict[str, Any]:
    """Render a 2D MRI slice with color-coded overlays for Expert, AI, and Diffusion Screening."""
    img = nib.load(str(modality_path))
    vol = np.asarray(img.get_fdata(), dtype=np.float32)
    zooms = [float(z) for z in img.header.get_zooms()[:3]]

    sl, max_idx = _extract_2d_plane(vol, plane, slice_index)
    idx = max(0, min(slice_index, max_idx))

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

    # Optional pre-segmentation diffusion-restriction screening highlight: Amber (#F59E0B)
    preview_pixels = 0
    if show_diffusion_preview and dwi_path and dwi_path.exists():
        diff_mask, _ = compute_diffusion_screening_mask(dwi_path, adc_path)
        if diff_mask is not None and diff_mask.shape == vol.shape:
            p_sl, _ = _extract_2d_plane(diff_mask, plane, idx)
            preview_pixels = int(np.count_nonzero(p_sl))
            if preview_pixels > 0:
                color = np.array([245.0, 158.0, 11.0], dtype=np.float32)
                rgb[p_sl] = (1.0 - alpha) * rgb[p_sl] + alpha * color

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

    # AI-predicted mask overlay: Red (#EF4444)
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
        "diffusion_preview_pixels_on_slice": preview_pixels,
        "image_base64_png": b64,
    }


def _extract_surface_arrays(
    binary_vol: np.ndarray,
    zooms: Tuple[float, float, float],
    center_mm: Optional[np.ndarray] = None,
    step_size: int = 1,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Run marching cubes on a 3D binary mask and return vertices, normals, faces, centroid_mm."""
    padded = np.pad(binary_vol.astype(np.float32), pad_width=1, mode="constant", constant_values=0.0)
    verts, faces, normals, _ = measure.marching_cubes(
        padded,
        level=0.5,
        spacing=zooms,
        step_size=step_size,
        allow_degenerate=False,
    )
    verts = verts - np.array(zooms, dtype=np.float32)
    centroid = verts.mean(axis=0) if center_mm is None else center_mm
    centered = verts - centroid
    return centered, normals, faces, centroid


def build_3d_lesion_mesh(
    case_id: str,
    mask_path: Path,
    mask_source: Literal["ai_predicted", "expert_annotated"],
    brain_ref_path: Optional[Path] = None,
) -> Mesh3DResponse:
    """Reconstruct actual 3D lesion surface geometry (and optional patient brain envelope)."""
    vol_metrics: LesionVolumeMetrics = compute_lesion_volume(mask_path, mask_source)
    img = nib.load(str(mask_path))
    data = (np.asarray(img.get_fdata()) > 0.5).astype(np.float32)
    zooms = tuple(float(z) for z in img.header.get_zooms()[:3])

    if vol_metrics.voxel_count == 0 or np.max(data) < 0.5 or min(data.shape) < 2:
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

    centered_verts, normals, faces, centroid = _extract_surface_arrays(data, zooms)

    brain_v, brain_n, brain_f = None, None, None
    if brain_ref_path and brain_ref_path.exists():
        b_img = nib.load(str(brain_ref_path))
        b_data = np.asarray(b_img.get_fdata(), dtype=np.float32) > 0
        if b_data.shape == data.shape and np.count_nonzero(b_data) > 64 and min(b_data.shape) >= 6:
            bv, bn, bf, _ = _extract_surface_arrays(b_data, zooms, center_mm=centroid, step_size=2)
            brain_v = [round(float(v), 3) for v in bv.ravel()]
            brain_n = [round(float(n), 3) for n in bn.ravel()]
            brain_f = [int(f) for f in bf.ravel()]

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
            "min": [round(float(v), 3) for v in centered_verts.min(axis=0).tolist()],
            "max": [round(float(v), 3) for v in centered_verts.max(axis=0).tolist()],
        },
        volume=vol_metrics,
        brain_vertices=brain_v,
        brain_normals=brain_n,
        brain_faces=brain_f,
    )


def build_3d_preview_mesh(
    case_id: str,
    ref_mri_path: Path,
    dwi_path: Optional[Path] = None,
    adc_path: Optional[Path] = None,
) -> Mesh3DResponse:
    """Reconstruct patient-specific 3D brain surface + DWI/ADC diffusion-restricted preview."""
    img = nib.load(str(ref_mri_path))
    vol = np.asarray(img.get_fdata(), dtype=np.float32)
    zooms = tuple(float(z) for z in img.header.get_zooms()[:3])
    vox_vol = float(zooms[0] * zooms[1] * zooms[2])

    brain_mask = vol > 0
    diff_mask, info = compute_diffusion_screening_mask(dwi_path or ref_mri_path, adc_path)
    if diff_mask is None:
        diff_mask = np.zeros_like(brain_mask, dtype=bool)

    vox_count = int(np.count_nonzero(diff_mask))
    vol_metrics = LesionVolumeMetrics(
        mask_source="dwi_adc_preview",
        voxel_count=vox_count,
        voxel_spacing_mm=[round(z, 4) for z in zooms],
        voxel_volume_mm3=round(vox_vol, 6),
        volume_mm3=round(vox_count * vox_vol, 3),
        volume_ml=round((vox_count * vox_vol) / 1000.0, 4),
        lesion_component_count=int(info.get("cluster_count", 0)),
        bounding_box_voxel=None,
    )

    if np.count_nonzero(brain_mask) < 32 or min(brain_mask.shape) < 4:
        return Mesh3DResponse(
            case_id=case_id,
            mask_source="dwi_adc_preview",
            vertex_count=0,
            face_count=0,
            vertices=[],
            normals=[],
            faces=[],
            centroid_mm=[0.0, 0.0, 0.0],
            bounds_mm={"min": [0.0, 0.0, 0.0], "max": [0.0, 0.0, 0.0]},
            volume=vol_metrics,
        )

    step = 2 if min(brain_mask.shape) >= 24 else 1
    brain_v, brain_n, brain_f, brain_center = _extract_surface_arrays(brain_mask, zooms, step_size=step)

    if vox_count > 0 and min(diff_mask.shape) >= 2:
        verts, normals, faces, _ = _extract_surface_arrays(diff_mask, zooms, center_mm=brain_center)
    else:
        verts = np.empty((0, 3), dtype=np.float32)
        normals = np.empty((0, 3), dtype=np.float32)
        faces = np.empty((0, 3), dtype=np.int32)

    return Mesh3DResponse(
        case_id=case_id,
        mask_source="dwi_adc_preview",
        vertex_count=int(verts.shape[0]),
        face_count=int(faces.shape[0]),
        vertices=[round(float(v), 3) for v in verts.ravel()],
        normals=[round(float(n), 3) for n in normals.ravel()],
        faces=[int(f) for f in faces.ravel()],
        centroid_mm=[round(float(c), 3) for c in brain_center.tolist()],
        bounds_mm={
            "min": [round(float(v), 3) for v in brain_v.min(axis=0).tolist()],
            "max": [round(float(v), 3) for v in brain_v.max(axis=0).tolist()],
        },
        volume=vol_metrics,
        brain_vertices=[round(float(v), 3) for v in brain_v.ravel()],
        brain_normals=[round(float(n), 3) for n in brain_n.ravel()],
        brain_faces=[int(f) for f in brain_f.ravel()],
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
    """Compute real quantitative MRI findings and compare geometry against ISLES 2022 cases."""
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
        if ref_shape is None:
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

    _, diffusion_observation = compute_diffusion_screening_mask(dwi_path, adc_path)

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

    # Plain-English findings summary for clinicians/researchers
    findings_summary: List[str] = []
    loaded_mods = [m.upper() for m in ("dwi", "adc", "flair") if m in modality_profiles]
    findings_summary.append(
        f"Validated and aligned {len(loaded_mods)} MRI sequence(s): {', '.join(loaded_mods)} "
        f"(matrix {ref_shape[0]}×{ref_shape[1]}×{ref_shape[2]}, spacing {ref_spacing[0]}×{ref_spacing[1]}×{ref_spacing[2]} mm)."
        if ref_shape and ref_spacing
        else "MRI sequence validated."
    )
    if diffusion_observation:
        vol_ml = diffusion_observation["concordant_volume_ml"]
        clusters = diffusion_observation["cluster_count"]
        pk = diffusion_observation["peak_slices"]
        if diffusion_observation["mode"] == "dwi_adc_concordance":
            findings_summary.append(
                f"Detected {clusters} focal region(s) showing concurrent high DWI signal and low ADC values "
                f"(suspected diffusion restriction totaling {vol_ml:.2f} mL; strongest around Axial slice {pk['axial']}, "
                f"Coronal {pk['coronal']}, Sagittal {pk['sagittal']})."
            )
        else:
            findings_summary.append(
                f"Detected {clusters} focal hyperintense DWI region(s) totaling {vol_ml:.2f} mL "
                f"(peak Axial slice {pk['axial']}). Upload an ADC map to confirm true diffusion restriction."
            )
    if not isles_ready:
        findings_summary.append(
            "Both DWI and ADC scans are required to run full DeepISLES stroke lesion segmentation."
        )

    return {
        "case_id": case_id,
        "case_label": case_label,
        "findings_summary": findings_summary,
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
        "diffusion_observation": diffusion_observation or None,
        "dataset_reference_comparison": dataset_comparisons,
    }
