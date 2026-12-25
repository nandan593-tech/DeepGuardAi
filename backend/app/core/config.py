import os
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Settings:
    host: str = os.getenv("DEEPGUARD_HOST", "127.0.0.1")
    port: int = int(os.getenv("DEEPGUARD_PORT", "8080"))
    cors_origins: tuple[str, ...] = tuple(
        origin.strip()
        for origin in os.getenv(
            "DEEPGUARD_CORS_ORIGINS",
            "http://127.0.0.1:5173,http://localhost:5173",
        ).split(",")
        if origin.strip()
    )
    model_path: Path = Path(os.getenv(
        "DEEPGUARD_MODEL_PATH",
        str(PROJECT_ROOT / "models" / "weights" / "deepfake-audio-wav2vec2"),
    ))
    syncnet_weights_path: Path = Path(os.getenv(
        "DEEPGUARD_SYNCNET_WEIGHTS_PATH",
        str(PROJECT_ROOT / "models" / "weights" / "syncnet"),
    ))
    syncnet_python: Path = Path(os.getenv(
        "DEEPGUARD_SYNCNET_PYTHON",
        str(PROJECT_ROOT / ".venv-syncnet" / "bin" / "python"),
    ))
    syncnet_max_duration_seconds: int = int(
        os.getenv("DEEPGUARD_SYNCNET_MAX_DURATION_SECONDS", "10")
    )
    database_path: Path = Path(os.getenv(
        "DEEPGUARD_DATABASE_PATH",
        str(PROJECT_ROOT / "data" / "deepguard.sqlite3"),
    ))
    max_upload_mb: int = int(os.getenv("DEEPGUARD_MAX_UPLOAD_MB", "25"))
    max_duration_seconds: int = int(os.getenv("DEEPGUARD_MAX_DURATION_SECONDS", "120"))
    local_only: bool = os.getenv("DEEPGUARD_LOCAL_ONLY", "true").lower() == "true"
    sample_rate: int = int(os.getenv("DEEPGUARD_SAMPLE_RATE", "16000"))


settings = Settings()
