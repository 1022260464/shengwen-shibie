from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .audio_tools import ensure_ffmpeg_on_path
from .config import Settings


class ASRBackend(Protocol):
    # ASR 适配器边界：新增其他 ASR 服务时，只要实现 transcribe() 即可接入。
    backend_name: str

    def transcribe(self, audio_path: Path) -> str:
        ...


@dataclass
class MockASR:
    backend_name: str = "mock"

    def transcribe(self, audio_path: Path) -> str:
        # 开发联调用：不读取真实音频，直接返回环境变量里的假识别文本。
        return os.getenv("ASR_MOCK_TRANSCRIPT", "")


class WhisperASR:
    backend_name = "whisper"

    def __init__(self, model_name: str) -> None:
        # Whisper 依赖 ffmpeg 解码音频；模型大小由 .env 的 WHISPER_MODEL 控制。
        ensure_ffmpeg_on_path()
        import whisper  # type: ignore

        self._model = whisper.load_model(model_name)

    def transcribe(self, audio_path: Path) -> str:
        result = self._model.transcribe(
            str(audio_path),
            # 越南市场固定指定 vi，减少 Whisper 自动识别语言出错。
            language="vi",
            # transcribe 是保留原语言文本；不要改成 translate，否则可能翻译成英文。
            task="transcribe",
            # Windows/CPU 环境禁用 fp16 更稳。
            fp16=False,
        )
        return str(result.get("text", "")).strip()


def build_asr(settings: Settings) -> ASRBackend:
    # 正式环境建议 ASR_BACKEND=whisper；auto 只适合开发，因为失败会降级 mock。
    requested = settings.asr_backend.lower()

    if requested == "mock":
        return MockASR()

    if requested in {"auto", "whisper"}:
        try:
            return WhisperASR(settings.whisper_model)
        except Exception:
            if requested == "whisper":
                raise
            return MockASR()

    raise ValueError(f"Unsupported ASR_BACKEND: {settings.asr_backend}")
