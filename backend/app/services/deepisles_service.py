"""DeepISLES model status verification and inference adapter (Local + Remote Colab).

Integrates the genuine repository at https://github.com/ezequieldlrosa/DeepIsles.
Never fabricates or simulates AI segmentation predictions.
"""

import importlib.util
from pathlib import Path
import platform
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional
import httpx

from app.core.config import Settings, get_settings


class DeepIslesUnavailableError(RuntimeError):
    """Raised when neither local DeepISLES runtime/weights nor remote inference is available."""

    def __init__(self, message: str, blockers: List[str], status_snapshot: Dict[str, Any]) -> None:
        super().__init__(message)
        self.blockers = blockers
        self.status_snapshot = status_snapshot


class DeepIslesService:
    """Checks DeepISLES readiness and executes genuine local or remote Colab GPU inference."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    def _has_package(self, pkg: str) -> bool:
        return importlib.util.find_spec(pkg) is not None

    def _check_cuda(self) -> Dict[str, Any]:
        torch_installed = self._has_package("torch")
        cuda_available = False
        device_name = None
        if torch_installed:
            import torch  # type: ignore

            cuda_available = bool(torch.cuda.is_available())
            if cuda_available:
                device_name = torch.cuda.get_device_name(0)
        return {
            "torch_installed": torch_installed,
            "cuda_available": cuda_available,
            "gpu_device": device_name,
        }

    def _check_weights(self) -> Dict[str, Any]:
        wdir = self.settings.deepisles_weights
        submodels = {
            "SEALS": (wdir / "SEALS").exists() and any((wdir / "SEALS").iterdir()),
            "NVAUTO": (wdir / "NVAUTO").exists() and any((wdir / "NVAUTO").iterdir()),
            "FACTORIZER": (wdir / "FACTORIZER").exists() and any((wdir / "FACTORIZER").iterdir()),
        }
        return {
            "weights_dir_exists": wdir.exists(),
            "submodels_present": submodels,
            "all_weights_present": all(submodels.values()),
            "weights_source_url": "https://zenodo.org/records/14026715",
        }

    def get_status(self) -> Dict[str, Any]:
        repo = self.settings.deepisles_repo
        repo_cloned = (repo / "src" / "isles22_ensemble.py").exists()
        cuda_info = self._check_cuda()
        weights_info = self._check_weights()
        monai_installed = self._has_package("monai")
        nnunet_installed = self._has_package("nnunet")
        has_simple_elastix = hasattr(__import__("SimpleITK"), "ElastixImageFilter")
        is_windows = platform.system().lower() == "windows"
        remote_configured = bool(self.settings.deepisles_remote_url.strip())

        blockers: List[str] = []
        if not repo_cloned:
            blockers.append("DeepISLES repository is not cloned under model/DeepIsles.")
        if not weights_info["all_weights_present"]:
            blockers.append(
                "Pretrained ensemble weights (stroke_ensemble_weights.7z from Zenodo 14026715) "
                "are not downloaded into model/DeepIsles/weights/."
            )
        if not cuda_info["torch_installed"]:
            blockers.append("PyTorch is not installed in the active local Python environment.")
        elif not cuda_info["cuda_available"]:
            blockers.append(
                "No NVIDIA CUDA GPU detected locally (Intel integrated graphics only); "
                "DeepISLES ensemble relies on CUDA GPU + Linux/Docker for full 3-model execution."
            )
        if not monai_installed:
            blockers.append("MONAI is not installed in the active local environment.")
        if not nnunet_installed:
            blockers.append("SEALS/nnUNet package (model/DeepIsles/src/SEALS) is not installed.")
        if is_windows:
            blockers.append(
                "DeepISLES native launcher uses Linux bash scripts (nnunet_launcher.sh), /tmp, "
                "Python 3.8, and SimpleITK-SimpleElastix (unavailable natively on Windows Python 3.10)."
            )
        if not has_simple_elastix:
            blockers.append("SimpleITK-SimpleElastix is not available in this SimpleITK build.")

        local_ready = (
            repo_cloned
            and weights_info["all_weights_present"]
            and cuda_info["torch_installed"]
            and monai_installed
            and nnunet_installed
            and not is_windows
        )

        return {
            "model_name": "DeepISLES",
            "repository": "https://github.com/ezequieldlrosa/DeepIsles",
            "publication": "de la Rosa et al., Nature Communications (2025)",
            "repo_cloned": repo_cloned,
            "python_version": platform.python_version(),
            "platform": platform.system(),
            "hardware": cuda_info,
            "dependencies": {
                "monai_installed": monai_installed,
                "nnunet_installed": nnunet_installed,
                "simple_elastix_available": has_simple_elastix,
            },
            "weights": weights_info,
            "local_inference_ready": local_ready,
            "remote_inference_configured": remote_configured,
            "remote_colab_notebook_available": (
                self.settings.deepisles_repo.parent / "colab" / "DeepISLES_Colab_Worker.ipynb"
            ).exists(),
            "blockers": blockers,
            "simulated_predictions_enabled": False,
        }

    async def check_remote_worker_health(self) -> Dict[str, Any]:
        url = self.settings.deepisles_remote_url.strip()
        if not url:
            return {"configured": False, "reachable": False}
        headers = {}
        if self.settings.deepisles_remote_api_key:
            headers["X-Cerebra-Key"] = self.settings.deepisles_remote_api_key
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(f"{url.rstrip('/')}/health", headers=headers)
            return {
                "configured": True,
                "reachable": resp.status_code == 200,
                "worker_info": resp.json() if resp.status_code == 200 else None,
            }
        except Exception as exc:
            return {"configured": True, "reachable": False, "error": type(exc).__name__}

    async def run_segmentation(
        self,
        dwi_path: Path,
        adc_path: Optional[Path],
        flair_path: Optional[Path],
        output_dir: Path,
        skull_strip: bool = False,
        fast: bool = False,
        execution_mode: str = "auto",
    ) -> Dict[str, Any]:
        """Execute genuine DeepISLES inference locally (if ready) or via configured Colab GPU worker."""
        status = self.get_status()
        output_dir.mkdir(parents=True, exist_ok=True)
        out_mask_path = output_dir / "lesion_msk.nii.gz"

        use_remote = (
            execution_mode == "remote"
            or (execution_mode == "auto" and not status["local_inference_ready"] and status["remote_inference_configured"])
        )

        if use_remote:
            remote_url = self.settings.deepisles_remote_url.strip()
            if not remote_url:
                raise DeepIslesUnavailableError(
                    "Remote DeepISLES worker URL (DEEPISLES_REMOTE_URL) is not configured.",
                    blockers=status["blockers"],
                    status_snapshot=status,
                )
            if adc_path is None or not adc_path.exists():
                raise ValueError("DeepISLES requires both DWI and ADC MRI volumes.")

            t0 = time.perf_counter()
            files = {
                "dwi": (dwi_path.name, dwi_path.read_bytes(), "application/gzip"),
                "adc": (adc_path.name, adc_path.read_bytes(), "application/gzip"),
            }
            if flair_path and flair_path.exists():
                files["flair"] = (flair_path.name, flair_path.read_bytes(), "application/gzip")

            headers = {}
            if self.settings.deepisles_remote_api_key:
                headers["X-Cerebra-Key"] = self.settings.deepisles_remote_api_key

            async with httpx.AsyncClient(timeout=600.0) as client:
                resp = await client.post(
                    f"{remote_url.rstrip('/')}/predict",
                    files=files,
                    data={"skull_strip": str(skull_strip).lower(), "fast": str(fast).lower()},
                    headers=headers,
                )

            if resp.status_code != 200:
                raise RuntimeError(f"Remote DeepISLES worker returned HTTP {resp.status_code}: {resp.text[:300]}")

            out_mask_path.write_bytes(resp.content)
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            return {
                "execution_mode": "remote_colab",
                "output_mask_path": out_mask_path,
                "inference_time_ms": elapsed_ms,
                "model_metadata": {
                    "ensemble": "SEALS + NVAUTO + FACTORIZER (SWAN)" if (flair_path and not fast) else "SEALS",
                    "skull_strip": skull_strip,
                    "fast": fast,
                },
            }

        # Local execution path
        if not status["local_inference_ready"]:
            raise DeepIslesUnavailableError(
                "Local DeepISLES ensemble inference cannot run in the current environment. "
                "See blockers for missing weights, CUDA GPU, or Linux/Python 3.8 runtime requirements, "
                "or configure the Google Colab GPU remote worker (model/colab/DeepISLES_Colab_Worker.ipynb).",
                blockers=status["blockers"],
                status_snapshot=status,
            )

        if adc_path is None or not adc_path.exists():
            raise ValueError("DeepISLES requires both DWI and ADC MRI volumes.")

        t0 = time.perf_counter()
        repo_str = str(self.settings.deepisles_repo)
        if repo_str not in sys.path:
            sys.path.insert(0, repo_str)

        from src.isles22_ensemble import IslesEnsemble  # type: ignore

        ensemble = IslesEnsemble()
        ensemble.predict_ensemble(
            ensemble_path=repo_str,
            input_dwi_path=str(dwi_path),
            input_adc_path=str(adc_path),
            input_flair_path=str(flair_path) if flair_path else None,
            output_path=str(output_dir),
            skull_strip=skull_strip,
            fast=fast,
            save_team_outputs=False,
            results_mni=False,
            parallelize=bool(status["hardware"]["cuda_available"]),
            weights_dir=str(self.settings.deepisles_weights),
        )
        if not out_mask_path.exists():
            raise RuntimeError("DeepISLES execution completed without producing lesion_msk.nii.gz.")

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return {
            "execution_mode": "local_gpu" if status["hardware"]["cuda_available"] else "local_cpu",
            "output_mask_path": out_mask_path,
            "inference_time_ms": elapsed_ms,
            "model_metadata": {
                "ensemble": "SEALS + NVAUTO + FACTORIZER (SWAN)" if (flair_path and not fast) else "SEALS",
                "skull_strip": skull_strip,
                "fast": fast,
            },
        }
