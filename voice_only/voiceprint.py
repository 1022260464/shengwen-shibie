from __future__ import annotations

import hashlib
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from .config import VoiceOnlySettings


class VoiceprintBackend(Protocol):
    backend_name: str

    def extract_embedding(self, audio_path: Path) -> list[float]:
        ...


@dataclass
class MockVoiceprint:
    backend_name: str = "mock"

    def extract_embedding(self, audio_path: Path) -> list[float]:
        # 只用于接口联调，不代表真实声纹效果。
        digest = hashlib.sha256(audio_path.read_bytes()).digest()
        values = np.frombuffer(digest * 8, dtype=np.uint8).astype(np.float32)
        values = values[:192] / 255.0
        return _normalize(values).tolist()


class CampPlusONNXVoiceprint:
    backend_name = "campplus_onnx"

    def __init__(self, model_path: Path, provider: str, embedding_dim: int) -> None:
        if not model_path.exists():
            raise RuntimeError(f"campplus_model_not_found:{model_path}")

        try:
            import kaldi_native_fbank as knf  # type: ignore
            import onnxruntime as ort  # type: ignore
        except Exception as exc:
            raise RuntimeError(
                "campplus_dependencies_missing: install requirements-voice-only.txt"
            ) from exc

        self._knf = knf
        self._embedding_dim = embedding_dim
        self._session = ort.InferenceSession(str(model_path), providers=[provider])
        self._input_name = self._session.get_inputs()[0].name

    def extract_embedding(self, audio_path: Path) -> list[float]:
        # CAM++ ONNX 输入不是原始 wav，而是 16kHz 单声道音频提取出的 80 维 fbank。
        samples = _read_mono_wav_16k(audio_path)
        frames = self._extract_fbank(samples)
        output = self._session.run(None, {self._input_name: frames[np.newaxis]})[0]
        embedding = _normalize(np.asarray(output[0], dtype=np.float32).reshape(-1))

        if embedding.size != self._embedding_dim:
            raise RuntimeError(
                f"unexpected_embedding_dim:{embedding.size},expected:{self._embedding_dim}"
            )

        return embedding.tolist()

    def _extract_fbank(self, samples: np.ndarray) -> np.ndarray:
        opts = self._knf.FbankOptions()
        opts.frame_opts.samp_freq = 16000
        opts.frame_opts.dither = 0.0
        opts.mel_opts.num_bins = 80

        extractor = self._knf.OnlineFbank(opts)
        extractor.accept_waveform(16000, samples * 32768.0)
        extractor.input_finished()

        frame_count_value = extractor.num_frames_ready
        frame_count = frame_count_value() if callable(frame_count_value) else frame_count_value
        if frame_count <= 0:
            raise RuntimeError("empty_fbank")

        frames = np.stack(
            [extractor.get_frame(index) for index in range(frame_count)]
        ).astype(np.float32)
        # CAM++ 模型卡示例中会做 utterance-level CMVN，这里保持一致。
        return frames - frames.mean(axis=0, keepdims=True)


def build_voiceprint(settings: VoiceOnlySettings) -> VoiceprintBackend:
    requested = settings.voiceprint_backend.lower()

    if requested == "mock":
        return MockVoiceprint()

    if requested in {"campplus", "campplus_onnx"}:
        return CampPlusONNXVoiceprint(
            model_path=settings.campplus_model_path,
            provider=settings.campplus_provider,
            embedding_dim=settings.voiceprint_embedding_dim,
        )

    raise ValueError(
        f"Unsupported VOICE_ONLY_VOICEPRINT_BACKEND: {settings.voiceprint_backend}"
    )


def cosine_similarity(left: list[float], right: list[float]) -> float:
    a = _normalize(np.asarray(left, dtype=np.float32))
    b = _normalize(np.asarray(right, dtype=np.float32))
    if a.shape != b.shape:
        raise ValueError("Embedding dimensions do not match")
    return float(np.dot(a, b))


def _read_mono_wav_16k(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wav:
        channels = wav.getnchannels()
        sample_rate = wav.getframerate()
        sample_width = wav.getsampwidth()
        raw = wav.readframes(wav.getnframes())

    if sample_rate != 16000:
        raise RuntimeError(f"unexpected_sample_rate:{sample_rate}")
    if channels != 1:
        raise RuntimeError(f"unexpected_channels:{channels}")

    if sample_width == 1:
        values = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0
        values = values / 128.0
    elif sample_width == 2:
        values = np.frombuffer(raw, dtype="<i2").astype(np.float32)
        values = values / 32768.0
    elif sample_width == 4:
        values = np.frombuffer(raw, dtype="<i4").astype(np.float32)
        values = values / 2147483648.0
    else:
        raise RuntimeError(f"unsupported_wav_sample_width:{sample_width}")

    return values


def _normalize(values: np.ndarray) -> np.ndarray:
    norm = float(np.linalg.norm(values))
    if norm == 0:
        return values
    return values / norm
