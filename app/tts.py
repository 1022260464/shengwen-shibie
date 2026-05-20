from __future__ import annotations

from pathlib import Path
from typing import Protocol

from .config import Settings


class TTSBackend(Protocol):
    backend_name: str

    async def synthesize(self, text: str, output_path: Path) -> None:
        ...


class EdgeTTSBackend:
    backend_name = "edge-tts"

    def __init__(self, voice: str) -> None:
        self.voice = voice

    async def synthesize(self, text: str, output_path: Path) -> None:
        try:
            import edge_tts  # type: ignore
        except Exception as exc:
            raise RuntimeError(
                "edge-tts is not installed. Install requirements-prod.txt first."
            ) from exc

        output_path.parent.mkdir(parents=True, exist_ok=True)
        communicate = edge_tts.Communicate(text=text, voice=self.voice)
        await communicate.save(str(output_path))


def build_tts(settings: Settings) -> TTSBackend:
    requested = settings.tts_backend.lower()

    if requested == "edge":
        return EdgeTTSBackend(settings.tts_voice)

    raise ValueError(f"Unsupported TTS_BACKEND: {settings.tts_backend}")
