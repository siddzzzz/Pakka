from __future__ import annotations

import io
import time
from typing import Any, Dict, List

from backend.config import get_sarvam_client, settings
from backend.services.errors import BUFFER_ERRORS, UPSTREAM_ERRORS
from backend.services.telemetry import log_telemetry

_ACTIVE_VOICE_ID: str | None = None


def get_active_voice_id() -> str | None:
    return _ACTIVE_VOICE_ID or settings.sarvam_cloned_voice_id.strip() or None


def _zero_and_close(buf: io.BytesIO) -> None:
    try:
        length = buf.getbuffer().nbytes
        if length > 0:
            buf.seek(0)
            buf.write(b"\x00" * length)
        buf.seek(0)
        buf.truncate(0)
        buf.close()
    except BUFFER_ERRORS:
        pass


def list_cloned_voices(limit: int = 10) -> Dict[str, Any]:
    """List available voices from Sarvam Content Studio Voice Cloning library."""
    t0 = time.perf_counter()
    try:
        client = get_sarvam_client()
        resp = client.voice_cloning.list_voices(limit=max(1, min(50, limit)))
        raw_items = getattr(resp, "voices", None) or getattr(resp, "data", None) or getattr(resp, "items", None) or []
        voices: List[Dict[str, Any]] = []
        if isinstance(raw_items, list):
            for v in raw_items:
                if isinstance(v, dict):
                    voices.append(
                        {
                            "voice_id": str(v.get("voice_id") or v.get("id") or ""),
                            "name": str(v.get("name") or "Voice"),
                            "language": str(v.get("language") or v.get("language_code") or ""),
                        }
                    )
                else:
                    voices.append(
                        {
                            "voice_id": str(getattr(v, "voice_id", None) or getattr(v, "id", None) or ""),
                            "name": str(getattr(v, "name", None) or "Voice"),
                            "language": str(getattr(v, "language", None) or getattr(v, "language_code", None) or ""),
                        }
                    )
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("content_studio", "voice-library", "list_voices", latency, "ok", f"{len(voices)} voices")
        return {
            "active_voice_id": get_active_voice_id(),
            "count": len(voices),
            "voices": voices,
            "status": "ok",
        }
    except UPSTREAM_ERRORS as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("content_studio", "voice-library", "list_voices", latency, "error", str(exc)[:140])
        return {
            "active_voice_id": get_active_voice_id(),
            "count": 0,
            "voices": [],
            "status": "error",
            "error": str(exc)[:180],
        }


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
    except UPSTREAM_ERRORS as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("content_studio", "instant-voice-clone", "create_voice", latency, "error", str(exc))
        raise
    finally:
        _zero_and_close(buf)
        del buf


def start_content_studio_dub(
    audio_bytes: bytes,
    source_language_code: str = "hi-IN",
    target_language_codes: List[str] | None = None,
    job_name: str = "pakka-debrief-dub",
    content_type: str = "audio/wav",
) -> Dict[str, Any]:
    """
    Submit an audio debrief to Sarvam Content Studio Dubbing (`client.dubbing`):
    `create` -> `upload` (from RAM `io.BytesIO`) -> `start` -> `get_live_status`.
    Audio bytes are explicitly zeroed and closed in `finally:`.
    """
    targets = target_language_codes or ["ta-IN"]
    buf = io.BytesIO(audio_bytes)
    t0 = time.perf_counter()
    try:
        client = get_sarvam_client()
        create_resp = client.dubbing.create(
            source_language_code=source_language_code,
            target_language_codes=targets,
            export_options=["audio"],
            voice_cloning=bool(get_active_voice_id()),
            voice_id=get_active_voice_id() or None,
            job_name=job_name,
        )
        data = getattr(create_resp, "data", None)
        if isinstance(data, dict):
            job_id = str(data.get("job_id") or data.get("id") or "")
            upload_url = str(data.get("upload_url") or "")
        else:
            job_id = str(getattr(data, "job_id", None) or getattr(data, "id", None) or "")
            upload_url = str(getattr(data, "upload_url", None) or "")

        if not job_id or not upload_url:
            raise RuntimeError(f"Content Studio dubbing create returned incomplete metadata: {create_resp}")

        buf.seek(0)
        client.dubbing.upload(upload_url, buf, content_type=content_type)
        client.dubbing.start(job_id)
        status_resp = client.dubbing.get_live_status(job_id)
        status_data = getattr(status_resp, "data", None)

        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("content_studio", "dubbing-pipeline", "dub_start", latency, "ok", f"job={job_id} targets={','.join(targets)}")
        return {
            "job_id": job_id,
            "job_name": job_name,
            "source_language_code": source_language_code,
            "target_language_codes": targets,
            "live_status": status_data if isinstance(status_data, dict) else str(status_data),
            "audio_purged": True,
            "latency_ms": latency,
            "status": "started",
        }
    except UPSTREAM_ERRORS as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("content_studio", "dubbing-pipeline", "dub_start", latency, "error", str(exc)[:140])
        raise
    finally:
        _zero_and_close(buf)
        del buf


def synthesize_cloned_nudge(text: str, language_code: str = "hi-IN") -> Dict[str, Any]:
    """Generate a Future-You self-cloned audio nudge via Content Studio Voice Cloning API."""
    voice_id = get_active_voice_id()
    if not voice_id:
        return {"audio_base64": None, "format": "mp3", "engine": "content_studio_unconfigured"}

    t0 = time.perf_counter()
    try:
        client = get_sarvam_client()
        resp = client.voice_cloning.convert(
            text=text[:600],
            voice_id=voice_id,
            language_code=language_code,
            output_audio_codec="mp3",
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
            "format": "mp3",
            "engine": "content_studio_clone",
            "voice_id": voice_id,
        }
    except UPSTREAM_ERRORS as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("content_studio", "instant-voice-clone", "clone_nudge", latency, "degraded", str(exc))
        return {"audio_base64": None, "format": "mp3", "engine": "content_studio_error", "error": str(exc)}
