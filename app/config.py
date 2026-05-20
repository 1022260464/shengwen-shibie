from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[1]
# 所有运行环境配置优先放根目录 .env；新增配置项时在 Settings 里补字段。
load_dotenv(ROOT_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    # 这里集中定义可调业务参数。代码里尽量不要散落 os.getenv()。
    app_name: str = "Vietnam Voiceprint MVP"
    data_dir: Path = Path(os.getenv("DATA_DIR", "data"))
    sqlite_path: Path = Path(os.getenv("SQLITE_PATH", "data/mvp.sqlite3"))
    challenge_length: int = int(os.getenv("CHALLENGE_LENGTH", "4"))
    challenge_ttl_seconds: int = int(os.getenv("CHALLENGE_TTL_SECONDS", "300"))
    asr_backend: str = os.getenv("ASR_BACKEND", "auto")
    whisper_model: str = os.getenv("WHISPER_MODEL", "medium")
    wespeaker_backend: str = os.getenv("VOICEPRINT_BACKEND", "auto")
    wespeaker_model: str = os.getenv("WESPEAKER_MODEL", "english")
    voiceprint_threshold: float = float(os.getenv("VOICEPRINT_THRESHOLD", "0.72"))
    max_audio_bytes: int = int(os.getenv("MAX_AUDIO_BYTES", str(15 * 1024 * 1024)))
    tts_backend: str = os.getenv("TTS_BACKEND", "edge")
    tts_voice: str = os.getenv("TTS_VOICE", "vi-VN-HoaiMyNeural")


settings = Settings()
