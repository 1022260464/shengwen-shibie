from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")


@dataclass(frozen=True)
class VoiceOnlySettings:
    # 独立后端配置。默认复用根目录 .env 的声纹配置，但数据落到 voice_only 专属文件。
    app_name: str = "Voiceprint Only Backend"
    data_dir: Path = Path(
        os.getenv("VOICE_ONLY_DATA_DIR", str(Path(os.getenv("DATA_DIR", "data")) / "voice_only"))
    )
    storage_backend: str = os.getenv("VOICE_ONLY_STORAGE_BACKEND", "postgres")
    sqlite_path: Path = Path(
        os.getenv("VOICE_ONLY_SQLITE_PATH", "data/voice_only.sqlite3")
    )
    postgres_dsn: str = os.getenv(
        "VOICE_ONLY_POSTGRES_DSN",
        "postgresql://postgres:postgres@192.168.2.102:5435/voiceprint_db",
    )
    postgres_schema: str = os.getenv("VOICE_ONLY_POSTGRES_SCHEMA", "voiceprint")
    postgres_pool_min_size: int = int(os.getenv("VOICE_ONLY_POSTGRES_POOL_MIN_SIZE", "1"))
    postgres_pool_max_size: int = int(os.getenv("VOICE_ONLY_POSTGRES_POOL_MAX_SIZE", "10"))
    max_audio_bytes: int = int(os.getenv("MAX_AUDIO_BYTES", str(15 * 1024 * 1024)))
    # 纯声纹后端默认采用 CAM++ ONNX。使用 VOICE_ONLY_* 前缀，避免影响原 app.main。
    voiceprint_backend: str = os.getenv("VOICE_ONLY_VOICEPRINT_BACKEND", "campplus_onnx")
    voiceprint_threshold: float = float(os.getenv("VOICE_ONLY_VOICEPRINT_THRESHOLD", "0.70"))
    voiceprint_duplicate_threshold: float = float(
        os.getenv("VOICE_ONLY_DUPLICATE_THRESHOLD", "0.82")
    )
    voiceprint_reject_duplicate: bool = os.getenv("VOICE_ONLY_REJECT_DUPLICATE", "true").lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    voiceprint_duplicate_top_k: int = int(os.getenv("VOICE_ONLY_DUPLICATE_TOP_K", "5"))
    campplus_model_path: Path = Path(
        os.getenv(
            "CAMPPLUS_ONNX_MODEL_PATH",
            "models/campplus/campplus_cn_en_common_200k.onnx",
        )
    )
    campplus_provider: str = os.getenv("CAMPPLUS_ONNX_PROVIDER", "CPUExecutionProvider")
    voiceprint_embedding_dim: int = int(os.getenv("VOICE_ONLY_EMBEDDING_DIM", "192"))


settings = VoiceOnlySettings()
