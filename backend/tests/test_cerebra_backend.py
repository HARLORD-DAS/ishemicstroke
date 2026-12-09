"""Comprehensive test suite for Cerebra backend services and FastAPI endpoints."""

from pathlib import Path
import sys
import nibabel as nib
import numpy as np
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings
from app.main import create_app
from app.schemas.clinical import ClinicalParametersInput
from app.services.clinical_service import analyze_clinical_parameters
from app.services.dataset_service import DatasetIndexer
from app.services.deepisles_service import DeepIslesService
from app.services.evaluation_service import evaluate_segmentation
from app.services.mri_service import (
    build_3d_lesion_mesh,
    convert_to_canonical_nifti,
    preprocess_case_volumes,
    render_slice_base64,
)
from app.services.volume_service import compute_lesion_volume


def _write_synthetic_nifti(path: Path, data: np.ndarray, spacing=(2.0, 2.0, 2.0)) -> Path:
    affine = np.diag([spacing[0], spacing[1], spacing[2], 1.0])
    img = nib.Nifti1Image(data, affine)
    path.parent.mkdir(parents=True, exist_ok=True)
    nib.save(img, str(path))
    return path


def test_dataset_discovery_real_sample_and_bids(tmp_path: Path):
    # Create a BIDS case in temp ISLES-2022 root
    sub_dwi = tmp_path / "ISLES-2022" / "sub-strokecase9999" / "ses-0001" / "dwi"
    sub_anat = tmp_path / "ISLES-2022" / "sub-strokecase9999" / "ses-0001" / "anat"
    vol = np.zeros((16, 16, 10), dtype=np.float32)
    _write_synthetic_nifti(sub_dwi / "sub-strokecase9999_ses-0001_dwi.nii.gz", vol)
    _write_synthetic_nifti(sub_dwi / "sub-strokecase9999_ses-0001_adc.nii.gz", vol)
    _write_synthetic_nifti(sub_dwi / "sub-strokecase9999_ses-0001_msk.nii.gz", (vol > 0).astype(np.uint8))
    _write_synthetic_nifti(sub_anat / "sub-strokecase9999_ses-0001_FLAIR.nii.gz", vol)

    settings = Settings(
        cerebra_data_dir=str(tmp_path / "ISLES-2022"),
        cerebra_upload_dir=str(tmp_path / "uploads"),
        cerebra_output_dir=str(tmp_path / "outputs"),
    )
    indexer = DatasetIndexer(settings)
    datasets = {d.id: d for d in indexer.list_datasets()}

    assert datasets["isles-2022"].is_downloaded is True
    assert datasets["isles-2022"].total_cases == 1
    assert datasets["deepisles-sample"].is_downloaded is True
    assert datasets["deepisles-sample"].total_cases >= 1

    cases = indexer.get_dataset_cases("isles-2022")
    assert len(cases) == 1
    assert cases[0].modalities.dwi is True
    assert cases[0].modalities.adc is True
    assert cases[0].modalities.flair is True
    assert cases[0].modalities.expert_mask is True


def test_mri_loading_preprocessing_alignment_and_3d_mesh(tmp_path: Path):
    # 4D DWI (2 volumes: b0 + b1000) and FLAIR at different grid resolution (32x32x20, 1x1x1mm)
    dwi_4d = np.random.rand(16, 16, 10, 2).astype(np.float32) * 100.0
    adc_3d = np.random.rand(16, 16, 10).astype(np.float32) * 50.0
    flair_3d = np.random.rand(32, 32, 20).astype(np.float32) * 200.0

    mask = np.zeros((16, 16, 10), dtype=np.uint8)
    mask[4:8, 5:9, 3:6] = 1  # 4 * 4 * 3 = 48 voxels

    dwi_p = _write_synthetic_nifti(tmp_path / "dwi.nii.gz", dwi_4d, spacing=(2.0, 2.0, 2.0))
    adc_p = _write_synthetic_nifti(tmp_path / "adc.nii.gz", adc_3d, spacing=(2.0, 2.0, 2.0))
    flair_p = _write_synthetic_nifti(tmp_path / "flair.nii.gz", flair_3d, spacing=(1.0, 1.0, 1.0))
    msk_p = _write_synthetic_nifti(tmp_path / "msk.nii.gz", mask, spacing=(2.0, 2.0, 2.0))

    prep = preprocess_case_volumes(
        workspace_dir=tmp_path / "ws",
        dwi_src=dwi_p,
        adc_src=adc_p,
        flair_src=flair_p,
        expert_mask_src=msk_p,
        align_to_dwi=True,
    )

    assert prep["status"] == "completed"
    assert prep["reference_spatial_metadata"]["dimensions"] == [16, 16, 10]
    assert prep["reference_spatial_metadata"]["is_4d_dwi_collapsed"] is True
    assert prep["alignment"]["flair"]["resampled"] is True
    assert prep["alignment"]["flair"]["output_size"] == [16, 16, 10]

    # Lesion volume check: 48 voxels * (2*2*2 = 8 mm3) = 384 mm3 = 0.384 mL
    aligned_mask = tmp_path / "ws" / "preprocessed" / "expert_mask_aligned.nii.gz"
    vol_metrics = compute_lesion_volume(aligned_mask, "expert_annotated")
    assert vol_metrics.voxel_count == 48
    assert vol_metrics.voxel_volume_mm3 == pytest.approx(8.0)
    assert vol_metrics.volume_mm3 == pytest.approx(384.0)
    assert vol_metrics.volume_ml == pytest.approx(0.384)
    assert vol_metrics.lesion_component_count == 1

    # 3D Marching Cubes mesh check
    mesh = build_3d_lesion_mesh("test-case", aligned_mask, "expert_annotated")
    assert mesh.vertex_count > 0
    assert mesh.face_count > 0
    assert len(mesh.vertices) == mesh.vertex_count * 3
    assert len(mesh.faces) == mesh.face_count * 3

    # 2D slice rendering check
    sl = render_slice_base64(
        modality_path=tmp_path / "ws" / "preprocessed" / "dwi_canonical.nii.gz",
        plane="axial",
        slice_index=4,
        expert_mask_path=aligned_mask,
    )
    assert sl["expert_mask_pixels_on_slice"] == 16
    assert len(sl["image_base64_png"]) > 100


def test_segmentation_evaluation_metrics_and_empty_masks(tmp_path: Path):
    exp = np.zeros((16, 16, 10), dtype=np.uint8)
    exp[2:5, 2:5, 2:4] = 1   # lesion 1 (18 voxels)
    exp[10:12, 10:12, 6:8] = 1  # lesion 2 (8 voxels)

    pred = np.zeros((16, 16, 10), dtype=np.uint8)
    pred[2:5, 2:5, 2:4] = 1  # matches lesion 1 (TP=18)
    # misses lesion 2 (FN=8), adds false positive lesion 3 (FP=4)
    pred[1:3, 12:14, 1:2] = 1

    exp_p = _write_synthetic_nifti(tmp_path / "exp.nii.gz", exp)
    pred_p = _write_synthetic_nifti(tmp_path / "pred.nii.gz", pred)

    res = evaluate_segmentation(
        evaluation_id="eval-1",
        case_id="case-1",
        case_identifier="sub-test",
        result_id="res-1",
        prediction_source="DeepISLES (test)",
        predicted_mask_path=pred_p,
        expert_mask_path=exp_p,
    )

    # TP=18, FP=4, FN=8 -> Dice = 36 / (36+4+8) = 0.75; Sens = 18/26; Prec = 18/22
    # Lesions: exp=2, pred=2, TP_L=1, FP_L=1, FN_L=1 -> Lesion F1 = 2*1 / (2+1+1) = 0.5
    assert res.dice_similarity == pytest.approx(0.75, abs=1e-4)
    assert res.sensitivity == pytest.approx(18 / 26, abs=1e-4)
    assert res.precision_score == pytest.approx(18 / 22, abs=1e-4)
    assert res.lesion_wise_f1 == pytest.approx(0.5, abs=1e-4)
    assert res.lesion_counts["tp_lesions"] == 1
    assert res.lesion_counts["fp_lesions"] == 1
    assert res.lesion_counts["fn_lesions"] == 1

    # Both masks empty
    empty_p = _write_synthetic_nifti(tmp_path / "empty.nii.gz", np.zeros((16, 16, 10), dtype=np.uint8))
    empty_res = evaluate_segmentation("e2", "c", "id", "r", "src", empty_p, empty_p)
    assert empty_res.dice_similarity == 1.0
    assert empty_res.lesion_wise_f1 == 1.0
    assert empty_res.empty_mask_notes["both_masks_empty"] is True


def test_clinical_analysis_and_who_cvd_suitability():
    # Invalid BP order raises ValueError
    with pytest.raises(ValueError):
        ClinicalParametersInput(systolic_bp=80, diastolic_bp=90)

    payload = ClinicalParametersInput(
        patient_age_years=64,
        patient_sex="male",
        smoking_status="current",
        diabetes_history=True,
        prior_cvd_or_stroke=True,
        who_gbd_region="South Asia",
        systolic_bp=158,
        diastolic_bp=94,
        heart_rate=108,
        ecg_rhythm="Atrial fibrillation",
        glucose_value=8.5,
        glucose_unit="mmol/L",
        glucose_fasting_status="fasting",
        hemoglobin=14.1,
        wbc_count=12.4,
        total_cholesterol=248,
        ldl_cholesterol=168,
        hdl_cholesterol=34,
        triglycerides=210,
    )
    out = analyze_clinical_parameters(payload)
    assert out.abnormal_count >= 6
    assert out.normalized_values["glucose_mg_dl"] == pytest.approx(153.15, abs=0.1)
    assert out.who_cvd_framework.is_applicable_to_current_record is False
    assert out.who_cvd_framework.is_stroke_prediction_model is False
    assert out.who_cvd_framework.applicable_regions_count == 21


def test_deepisles_status_never_simulates():
    svc = DeepIslesService()
    status = svc.get_status()
    assert status["repo_cloned"] is True
    assert status["simulated_predictions_enabled"] is False
    assert status["weights"]["all_weights_present"] is False
    assert len(status["blockers"]) > 0


def test_fastapi_end_to_end_real_sample_and_upload(tmp_path: Path, monkeypatch):
    # Isolate upload/output dirs so test doesn't pollute workspace data/
    monkeypatch.setenv("CEREBRA_UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("CEREBRA_OUTPUT_DIR", str(tmp_path / "outputs"))
    monkeypatch.setenv("SUPABASE_URL", "")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "")

    from app.core.config import get_settings

    get_settings.cache_clear()
    app = create_app()
    client = TestClient(app)

    # 1. Health & Model Status
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    ms = client.get("/api/model/status")
    assert ms.status_code == 200
    assert ms.json()["repo_cloned"] is True

    # 2. Datasets & Real DeepISLES sample activation (sub-strokecase0001)
    ds = client.get("/api/datasets")
    assert ds.status_code == 200
    cases = client.get("/api/datasets/deepisles-sample/cases")
    assert cases.status_code == 200
    sample_cases = cases.json()["cases"]
    assert len(sample_cases) == 1
    sample_id = sample_cases[0]["case_id"]

    act = client.post("/api/cases/activate", json={"dataset_case_id": sample_id})
    assert act.status_code == 200
    case_id = act.json()["case"]["case_id"]
    assert act.json()["case"]["has_dwi"] is True
    assert act.json()["case"]["preprocessing_status"] == "completed"

    # 3. Slice rendering, 3D preview & dataset interpretation on real sub-strokecase0001
    sl = client.get(
        "/api/mri/slice",
        params={"case_id": case_id, "modality": "dwi", "plane": "axial", "slice_index": 30, "show_diffusion_preview": True},
    )
    assert sl.status_code == 200
    assert len(sl.json()["image_base64_png"]) > 200

    mesh_prev = client.get("/api/mri/mesh3d", params={"case_id": case_id, "mask_source": "dwi_adc_preview"})
    assert mesh_prev.status_code == 200
    assert len(mesh_prev.json()["brain_vertices"]) > 0

    interp = client.get(f"/api/cases/{case_id}/interpret")
    assert interp.status_code == 200
    assert "dwi" in interp.json()["modality_profiles"]
    assert interp.json()["diffusion_observation"]["concordant_hyper_dwi_hypo_adc_voxels"] >= 0
    assert len(interp.json()["findings_summary"]) >= 1
    assert len(interp.json()["dataset_reference_comparison"]) >= 1

    # 4. Segmentation returns honest 503 when weights/GPU/Linux runtime unavailable
    seg = client.post("/api/mri/segment", json={"case_id": case_id})
    assert seg.status_code == 503
    assert seg.json()["detail"]["error"] == "deepisles_unavailable"
    assert seg.json()["detail"]["simulated_predictions_used"] is False

    # 5. Upload synthetic case with expert mask + import prediction mask + evaluate
    dwi_vol = np.random.rand(12, 12, 8).astype(np.float32) * 100
    exp_vol = np.zeros((12, 12, 8), dtype=np.uint8)
    exp_vol[3:6, 3:6, 2:5] = 1
    pred_vol = np.zeros((12, 12, 8), dtype=np.uint8)
    pred_vol[3:6, 3:6, 2:4] = 1

    dwi_f = _write_synthetic_nifti(tmp_path / "u_dwi.nii.gz", dwi_vol)
    exp_f = _write_synthetic_nifti(tmp_path / "u_exp.nii.gz", exp_vol)
    pred_f = _write_synthetic_nifti(tmp_path / "u_pred.nii.gz", pred_vol)

    with dwi_f.open("rb") as fd, exp_f.open("rb") as fe:
        up = client.post(
            "/api/mri/upload",
            data={"case_label": "Pytest Synthetic Case"},
            files={"dwi": ("dwi.nii.gz", fd, "application/gzip"), "expert_mask": ("msk.nii.gz", fe, "application/gzip")},
        )
    assert up.status_code == 200
    up_case_id = up.json()["case"]["case_id"]

    with pred_f.open("rb") as fp:
        imp = client.post(
            "/api/mri/import-prediction",
            data={"case_id": up_case_id, "source_mode": "imported_deepisles"},
            files={"predicted_mask": ("lesion_msk.nii.gz", fp, "application/gzip")},
        )
    assert imp.status_code == 200
    res_id = imp.json()["result"]["result_id"]

    ev = client.post("/api/evaluation/compute", json={"case_id": up_case_id, "result_id": res_id})
    assert ev.status_code == 200
    assert 0.7 < ev.json()["dice_similarity"] < 0.9
    assert ev.json()["lesion_wise_f1"] == 1.0

    # 6. Clinical & Analyses persistence
    clin = client.post("/api/clinical/analyze", json={"mri_case_id": up_case_id, "systolic_bp": 142, "diastolic_bp": 88})
    assert clin.status_code == 200
    assert clin.json()["abnormal_count"] == 2

    save_a = client.post("/api/analyses", json={"title": "Test Stroke Case", "case_id": up_case_id})
    assert save_a.status_code == 200
    lst_a = client.get("/api/analyses")
    assert lst_a.status_code == 200
    assert len(lst_a.json()["analyses"]) == 1


def test_supabase_protected_routes_jwks_and_idor(tmp_path: Path, monkeypatch):
    import json
    import time
    from cryptography.hazmat.primitives.asymmetric import rsa
    import jwt as pyjwt
    from app.core import security
    from app.core.config import get_settings

    # Configure Supabase env vars to enable strict protected-route enforcement
    monkeypatch.setenv("CEREBRA_UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("CEREBRA_OUTPUT_DIR", str(tmp_path / "outputs"))
    monkeypatch.setenv("SUPABASE_URL", "https://example-project.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon-test-key")
    get_settings.cache_clear()

    # Generate RSA test keypair and mock JWKS cache
    priv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk = json.loads(pyjwt.algorithms.RSAAlgorithm.to_jwk(priv_key.public_key()))
    pub_jwk["kid"] = "test-kid-1"
    pub_jwk["alg"] = "RS256"
    pub_jwk["use"] = "sig"

    security._JWKS_CACHE["url"] = "https://example-project.supabase.co/auth/v1/.well-known/jwks.json"
    security._JWKS_CACHE["keys"] = {"keys": [pub_jwk]}
    security._JWKS_CACHE["expires_at"] = time.time() + 3600

    def make_token(user_id: str, email: str) -> str:
        now = int(time.time())
        return pyjwt.encode(
            {
                "sub": user_id,
                "email": email,
                "role": "authenticated",
                "aud": "authenticated",
                "iss": "https://example-project.supabase.co/auth/v1",
                "iat": now,
                "exp": now + 300,
            },
            priv_key,
            algorithm="RS256",
            headers={"kid": "test-kid-1"},
        )

    app = create_app()
    client = TestClient(app)

    # 1. Unauthenticated access to protected routes must return 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/analyses").status_code == 401
    assert client.post("/api/clinical/analyze", json={"systolic_bp": 120, "diastolic_bp": 80}).status_code == 401

    # 2. User A uploads a case using a valid JWKS-signed JWT
    token_a = make_token("user-uuid-aaa", "alice@cerebra.edu")
    token_b = make_token("user-uuid-bbb", "bob@cerebra.edu")

    dwi_vol = np.random.rand(10, 10, 8).astype(np.float32) * 50
    dwi_f = _write_synthetic_nifti(tmp_path / "a_dwi.nii.gz", dwi_vol)
    with dwi_f.open("rb") as fd:
        up = client.post(
            "/api/mri/upload",
            headers={"Authorization": f"Bearer {token_a}"},
            data={"case_label": "Alice Protected Case"},
            files={"dwi": ("dwi.nii.gz", fd, "application/gzip")},
        )
    assert up.status_code == 200
    alice_case_id = up.json()["case"]["case_id"]

    # User A can inspect own case
    own_get = client.get(
        f"/api/cases/{alice_case_id}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert own_get.status_code == 200

    # 3. User B attempting to access User A's case or slice must receive 403 Forbidden (IDOR blocked)
    idor_case = client.get(
        f"/api/cases/{alice_case_id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert idor_case.status_code == 403

    idor_slice = client.get(
        "/api/mri/slice",
        headers={"Authorization": f"Bearer {token_b}"},
        params={"case_id": alice_case_id, "modality": "dwi", "plane": "axial", "slice_index": 2},
    )
    assert idor_slice.status_code == 403

