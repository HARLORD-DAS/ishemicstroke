"""Remote DeepISLES GPU Worker (designed for Google Colab T4 / Linux CUDA environments).

Run inside Google Colab after cloning DeepIsles and downloading weights from Zenodo 14026715.
"""

import os
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Optional
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse

DEEPISLES_PATH = os.environ.get("DEEPISLES_REPO_PATH", "/content/DeepIsles")
WEIGHTS_DIR = os.environ.get("DEEPISLES_WEIGHTS_DIR", "/content/DeepIsles/weights")
API_KEY = os.environ.get("CEREBRA_REMOTE_KEY", "")

app = FastAPI(title="Cerebra DeepISLES Remote GPU Worker")


def _check_auth(x_cerebra_key: Optional[str]) -> None:
    if API_KEY and x_cerebra_key != API_KEY:
        raise HTTPException(status_code=401, detail="Invalid X-Cerebra-Key header.")


@app.get("/health")
def health(x_cerebra_key: Optional[str] = Header(default=None)):
    _check_auth(x_cerebra_key)
    import torch

    return {
        "status": "ok",
        "cuda_available": torch.cuda.is_available(),
        "device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else "cpu",
        "weights_present": Path(WEIGHTS_DIR).exists(),
    }


@app.post("/predict")
async def predict(
    dwi: UploadFile = File(...),
    adc: UploadFile = File(...),
    flair: Optional[UploadFile] = File(default=None),
    skull_strip: str = Form("false"),
    fast: str = Form("false"),
    x_cerebra_key: Optional[str] = Header(default=None),
):
    _check_auth(x_cerebra_key)
    if DEEPISLES_PATH not in sys.path:
        sys.path.insert(0, DEEPISLES_PATH)
    from src.isles22_ensemble import IslesEnsemble

    work_dir = Path(tempfile.mkdtemp(prefix="cerebra_colab_"))
    try:
        dwi_p = work_dir / "dwi.nii.gz"
        adc_p = work_dir / "adc.nii.gz"
        dwi_p.write_bytes(await dwi.read())
        adc_p.write_bytes(await adc.read())

        flair_p = None
        if flair is not None:
            flair_p = work_dir / "flair.nii.gz"
            flair_p.write_bytes(await flair.read())

        out_dir = work_dir / "output"
        out_dir.mkdir(parents=True, exist_ok=True)

        ensemble = IslesEnsemble()
        ensemble.predict_ensemble(
            ensemble_path=DEEPISLES_PATH,
            input_dwi_path=str(dwi_p),
            input_adc_path=str(adc_p),
            input_flair_path=str(flair_p) if flair_p else None,
            output_path=str(out_dir),
            skull_strip=skull_strip.lower() == "true",
            fast=fast.lower() == "true",
            save_team_outputs=False,
            results_mni=False,
            parallelize=True,
            weights_dir=WEIGHTS_DIR,
        )
        mask_file = out_dir / "lesion_msk.nii.gz"
        if not mask_file.exists():
            raise HTTPException(status_code=500, detail="DeepISLES finished without lesion_msk.nii.gz")

        final_copy = Path(tempfile.gettempdir()) / f"pred_{work_dir.name}.nii.gz"
        shutil.copy2(mask_file, final_copy)
        return FileResponse(str(final_copy), media_type="application/gzip", filename="lesion_msk.nii.gz")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
