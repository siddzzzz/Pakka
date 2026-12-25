from __future__ import annotations

import io
import time
from typing import Any, Dict

from backend.config import get_sarvam_client, settings
from backend.services.telemetry import log_telemetry

_ACTIVE_VOICE_ID: str | None = None


def get_active_voice_id() -> str | None:
    return _ACTIVE_VOICE_ID or settings.sarvam_cloned_voice_id.strip() or None


def register_cloned_voice(
    audio_bytes: bytes,
    filename: str = "sample.wav",
    name: str = "Pakka Future-You",
    language: str = "hi-IN",
) -> Dict[str, Any]:
    """
    Create an instant voice clone in Sarvam Content Studio / Voice Cloning API.
    Holds the 10-15s calibration clip strictly in RAM and purges it in finally:.
    """
    global _ACTIVE_VOICE_ID
    buf = io.BytesIO(audio_bytes)
    buf.name = filename or "sample.wav"
    t0 = time.perf_counter()
    try:
        client = get_sarvam_client()
        resp = client.voice_cloning.create_voice(
            file=(buf.name, buf),
            name=name,
            language=language,
            style="conversational",
            remove_background_noise=True,
        )
        voice_id = (
            getattr(resp, "voice_id", None)
            or getattr(getattr(resp, "data", None), "id", None)
            or getattr(resp, "id", None)
        )
        if voice_id:
            _ACTIVE_VOICE_ID = str(voice_id)
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("content_studio", "instant-voice-clone", "create_voice", latency, "ok", str(voice_id))
        return {"voice_id": str(voice_id), "name": name, "status": "created"}
    except Exception as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("content_studio", "instant-voice-clone", "create_voice", latency, "error", str(exc))
        raise
    finally:
        try:
            length = buf.getbuffer().nbytes
            if length > 0:
                buf.seek(0)
                buf.write(b"\x00" * length)
            buf.seek(0)
            buf.truncate(0)
            buf.close()
        except Exception:
            pass
        del buf


def synthesize_cloned_nudge(text: str, language_code: str = "hi-IN") -> Dict[str, Any]:
    """Generate a Future-You self-cloned audio nudge via Content Studio Voice Cloning API."""
    voice_id = get_active_voice_id()
    if not voice_id:
        return {"audio_base64": None, "format": "wav", "engine": "content_studio_unconfigured"}

    t0 = time.perf_counter()
    try:
        client = get_sarvam_client()
        resp = client.voice_cloning.convert(
            text=text[:600],
            voice_id=voice_id,
            language_code=language_code,
            output_audio_codec="wav",
        )
        audio_b64 = None
        audios = getattr(resp, "audios", None)
        if isinstance(audios, list) and audios:
            audio_b64 = audios[0]
        elif isinstance(getattr(resp, "audio", None), str):
            audio_b64 = resp.audio
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("content_studio", "instant-voice-clone", "clone_nudge", latency, "ok" if audio_b64 else "error", voice_id)
        return {
            "audio_base64": audio_b64,
            "format": "wav",
            "engine": "content_studio_clone",
            "voice_id": voice_id,
        }
    except Exception as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("content_studio", "instant-voice-clone", "clone_nudge", latency, "fallback", str(exc))
        return {"audio_base64": None, "format": "wav", "engine": "content_studio_error", "error": str(exc)}
