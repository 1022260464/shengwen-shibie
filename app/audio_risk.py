from __future__ import annotations

from pathlib import Path


def basic_audio_risk_checks(audio_path: Path, max_audio_bytes: int) -> list[str]:
    # 反欺诈扩展入口。当前只做基础文件检查，后续可加入时长、VAD、重放、Deepfake 检测。
    reasons: list[str] = []
    size = audio_path.stat().st_size

    if size == 0:
        reasons.append("empty_audio")
    if size > max_audio_bytes:
        reasons.append("audio_too_large")

    return reasons
