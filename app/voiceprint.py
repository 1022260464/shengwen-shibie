from __future__ import annotations

import hashlib
import sys
import types
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from .config import Settings


class VoiceprintBackend(Protocol):
    # 声纹适配器边界：新增商业声纹 API 时，实现 extract_embedding() 即可替换。
    backend_name: str

    def extract_embedding(self, audio_path: Path) -> list[float]:
        ...


@dataclass
class MockVoiceprint:
    backend_name: str = "mock"

    def extract_embedding(self, audio_path: Path) -> list[float]:
        # 开发联调用：用文件内容 hash 伪造稳定向量，不代表真实声纹能力。
        digest = hashlib.sha256(audio_path.read_bytes()).digest()
        values = np.frombuffer(digest * 8, dtype=np.uint8).astype(np.float32)
        values = values[:192] / 255.0
        return _normalize(values).tolist()


class WeSpeakerVoiceprint:
    backend_name = "wespeaker"

    def __init__(self, model_name: str) -> None:
        # 正式 MVP 使用 WESPEAKER_MODEL=english，通常是 VoxCeleb 系多语言泛化模型。
        _patch_torchaudio_backend_compat()
        import wespeaker  # type: ignore

        self._model = wespeaker.load_model(model_name)

    def extract_embedding(self, audio_path: Path) -> list[float]:
        # 兼容 WeSpeaker 不同版本的方法名；返回前统一归一化，便于余弦相似度计算。
        for method_name in (
            "extract_embedding",
            "extract_embedding_from_wav",
            "get_embedding",
        ):
            method = getattr(self._model, method_name, None)
            if method is None:
                continue
            embedding = method(str(audio_path))
            return _normalize(_to_numpy(embedding)).tolist()

        raise RuntimeError("Loaded WeSpeaker model has no known embedding method")


def cosine_similarity(left: list[float], right: list[float]) -> float:
    # 声纹分数：越接近 1 越像。是否通过由 .env 的 VOICEPRINT_THRESHOLD 控制。
    a = _normalize(np.asarray(left, dtype=np.float32))
    b = _normalize(np.asarray(right, dtype=np.float32))
    if a.shape != b.shape:
        raise ValueError("Embedding dimensions do not match")
    return float(np.dot(a, b))


def build_voiceprint(settings: Settings) -> VoiceprintBackend:
    # 正式环境建议 VOICEPRINT_BACKEND=wespeaker；auto 只适合开发，因为失败会降级 mock。
    requested = settings.wespeaker_backend.lower()

    if requested == "mock":
        return MockVoiceprint()

    if requested in {"auto", "wespeaker"}:
        try:
            return WeSpeakerVoiceprint(settings.wespeaker_model)
        except Exception:
            if requested == "wespeaker":
                raise
            return MockVoiceprint()

    raise ValueError(f"Unsupported VOICEPRINT_BACKEND: {settings.wespeaker_backend}")


def _to_numpy(value: object) -> np.ndarray:
    if hasattr(value, "detach"):
        value = value.detach()  # type: ignore[assignment]
    if hasattr(value, "cpu"):
        value = value.cpu()  # type: ignore[assignment]
    if hasattr(value, "numpy"):
        value = value.numpy()  # type: ignore[assignment]
    return np.asarray(value, dtype=np.float32).reshape(-1)


def _normalize(values: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(values))
    if norm == 0:
        return values
    return values / norm


def _patch_torchaudio_backend_compat() -> None:
    # Windows + 新 torchaudio/TorchCodec 组合可能影响 WeSpeaker 读 WAV。
    # 本项目先把音频转成标准 WAV，再用窄范围 loader shim 保证 MVP 可跑。
    try:
        import torchaudio  # type: ignore
    except Exception:
        return

    if not hasattr(torchaudio, "set_audio_backend"):
        torchaudio.set_audio_backend = lambda *args, **kwargs: None  # type: ignore[attr-defined]

    if "torchaudio.sox_effects" not in sys.modules:
        sox_effects = types.ModuleType("torchaudio.sox_effects")

        def _missing_sox_effects(*args: object, **kwargs: object) -> object:
            raise RuntimeError(
                "torchaudio.sox_effects is unavailable in this torchaudio build"
            )

        sox_effects.apply_effects_tensor = _missing_sox_effects  # type: ignore[attr-defined]
        sys.modules["torchaudio.sox_effects"] = sox_effects

    torchaudio.load = _load_wav_without_torchcodec  # type: ignore[assignment]


def _load_wav_without_torchcodec(
    uri: str | Path,
    frame_offset: int = 0,
    num_frames: int = -1,
    normalize: bool = True,
    channels_first: bool = True,
    *args: object,
    **kwargs: object,
) -> tuple[object, int]:
    import torch

    path = Path(uri)
    with wave.open(str(path), "rb") as wav:
        channels = wav.getnchannels()
        sample_rate = wav.getframerate()
        sample_width = wav.getsampwidth()
        total_frames = wav.getnframes()

        wav.setpos(min(frame_offset, total_frames))
        frames_to_read = total_frames - frame_offset if num_frames < 0 else num_frames
        raw = wav.readframes(max(frames_to_read, 0))

    if sample_width == 1:
        values = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0
        scale = 128.0
    elif sample_width == 2:
        values = np.frombuffer(raw, dtype="<i2").astype(np.float32)
        scale = 32768.0
    elif sample_width == 4:
        values = np.frombuffer(raw, dtype="<i4").astype(np.float32)
        scale = 2147483648.0
    else:
        raise RuntimeError(f"unsupported_wav_sample_width:{sample_width}")

    if channels:
        values = values.reshape(-1, channels)
    if normalize:
        values = values / scale

    if channels_first:
        values = values.T

    return torch.from_numpy(values.copy()), sample_rate
