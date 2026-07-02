from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path


def ensure_ffmpeg_on_path() -> None:
    # imageio-ffmpeg 会带一个可执行文件；这里把它加入 PATH，避免要求机器全局安装 ffmpeg。
    try:
        import imageio_ffmpeg  # type: ignore
    except Exception:
        return

    ffmpeg = Path(imageio_ffmpeg.get_ffmpeg_exe())
    if not ffmpeg.exists():
        return

    expected_name = "ffmpeg.exe" if platform.system().lower() == "windows" else "ffmpeg"
    if ffmpeg.name.lower() != expected_name:
        runtime_dir = Path(__file__).resolve().parents[1] / ".runtime"
        runtime_dir.mkdir(parents=True, exist_ok=True)
        shim = runtime_dir / expected_name
        if not shim.exists():
            shutil.copy2(ffmpeg, shim)
            if expected_name == "ffmpeg":
                shim.chmod(0o755)
        ffmpeg = shim

    path = os.environ.get("PATH", "")
    ffmpeg_dir = str(ffmpeg.parent)
    if ffmpeg_dir not in path.split(os.pathsep):
        os.environ["PATH"] = ffmpeg_dir + os.pathsep + path


def convert_to_wav_16k_mono(source: Path) -> Path:
    # Whisper 和 WeSpeaker 共用这份标准音频：16kHz、单声道、WAV。
    # 如果要改采样率或声道，注意两个模型的输入要求要一起评估。
    ensure_ffmpeg_on_path()
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise RuntimeError("ffmpeg_not_available")

    target = source.with_suffix(".model.wav")
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(source),
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "wav",
            str(target),
        ],
        check=True,
    )
    return target
