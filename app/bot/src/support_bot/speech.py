"""Local speech helpers for /api/voice: Whisper for speech-to-text, Piper (HTTP) for text-to-speech."""

import asyncio
import io

import httpx

from . import config

_model = None


def _whisper():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel

        _model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
    return _model


def _transcribe_sync(audio: bytes) -> str:
    segments, _ = _whisper().transcribe(io.BytesIO(audio), language="en", vad_filter=True)
    return " ".join(s.text.strip() for s in segments).strip()


async def transcribe(audio: bytes) -> str:
    """Transcribe WAV/MP3/OGG/WebM bytes (anything ffmpeg/PyAV can decode)."""
    return await asyncio.to_thread(_transcribe_sync, audio)


async def synthesize(text: str) -> bytes:
    """Return WAV bytes for text."""
    async with httpx.AsyncClient(timeout=60) as http:
        r = await http.post(f"{config.PIPER_URL}/synthesize", json={"text": text})
        r.raise_for_status()
        return r.content
