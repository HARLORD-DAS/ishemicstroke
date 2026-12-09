"""Core configuration for Cerebra FastAPI backend."""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), str(PROJECT_ROOT / "backend" / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Cerebra API"
    app_version: str = "1.0.0"

    # Server
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Data & Model paths (kept strictly internal to backend)
    cerebra_data_dir: str = str(PROJECT_ROOT / "data" / "ISLES-2022")
    cerebra_upload_dir: str = str(PROJECT_ROOT / "data" / "uploads")
    cerebra_output_dir: str = str(PROJECT_ROOT / "data" / "outputs")
    deepisles_repo_path: str = str(PROJECT_ROOT / "model" / "DeepIsles")
    deepisles_weights_dir: str = str(PROJECT_ROOT / "model" / "DeepIsles" / "weights")
    deepisles_device: str = "cpu"
    deepisles_remote_url: str = ""
    deepisles_remote_api_key: str = ""

    # Supabase
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    supabase_bucket_uploads: str = "cerebra-mri-uploads"
    supabase_bucket_outputs: str = "cerebra-segmentation-outputs"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def data_dir_path(self) -> Path:
        p = Path(self.cerebra_data_dir)
        return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()

    @property
    def upload_dir_path(self) -> Path:
        p = Path(self.cerebra_upload_dir)
        return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()

    @property
    def output_dir_path(self) -> Path:
        p = Path(self.cerebra_output_dir)
        return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()

    @property
    def deepisles_repo(self) -> Path:
        p = Path(self.deepisles_repo_path)
        return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()

    @property
    def deepisles_weights(self) -> Path:
        p = Path(self.deepisles_weights_dir)
        return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()

    @property
    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_anon_key)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.upload_dir_path.mkdir(parents=True, exist_ok=True)
    settings.output_dir_path.mkdir(parents=True, exist_ok=True)
    return settings
