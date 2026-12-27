from __future__ import annotations

import io
import time
from typing import Dict, Any

from backend.config import get_sarvam_client, settings
from backend.services.errors import BUFFER_ERRORS, UPSTREAM_ERRORS
from backend.services.telemetry import log_telemetry


def _normalize_dictate_lang(language_code: str) -> str:
    return language_code if language_code in {
        "hi-IN", "bn-IN", "ta-IN", "te-IN", "kn-IN", "ml-IN",
        "mr-IN", "gu-IN", "pa-IN", "od-IN", "en-IN",
    } else "hi-IN"


def _extract_transcript(resp: Any) -> str:
    """
    Strictly extract the spoken transcript string from a Sarvam STT response.
    Never fall back to `str(resp)` — otherwise empty silence turns into
    "request_id='...' transcript=''" and pollutes the LLM context window!
    """
    if resp is None:
        return ""
    if isinstance(resp, str):
        return "" if resp.startswith("request_id=") else resp.strip()
    for attr in ("text", "transcript", "output"):
        val = getattr(resp, attr, None)
        if isinstance(val, str):
            return val.strip()
    if isinstance(resp, dict):
        for k in ("text", "transcript", "output"):
            val = resp.get(k)
            if isinstance(val, str):
                return val.strip()
    return ""


def transcribe_ephemeral(
    audio_bytes: bytes,
    filename: str = "segment.wav",
    mode: str = "dictate",
    language_code: str = "hi-IN",
) -> Dict[str, Any]:
    """
    Transcribe audio STRICTLY IN RAM (io.BytesIO).
    Never writes audio to disk and zeroes/closes the buffer in finally:.
    """
    buf = io.BytesIO(audio_bytes)
    buf.name = filename or "segment.wav"
    audio_purged = False
    t0 = time.perf_counter()

    try:
        client = get_sarvam_client()
        lang = _normalize_dictate_lang(language_code)

        # In 'auto' mode, let Saaras v4 detect the spoken Indian/English language automatically.
        is_auto = mode == "auto"
        use_saaras = mode in ("saaras", "auto")

        if use_saaras:
            try:
                buf.seek(0)
                saaras_lang = "unknown" if is_auto else lang
                resp = client.speech_to_text.transcribe(
                    file=(buf.name, buf, "audio/wav"),
                    model=settings.sarvam_saaras_model,
                    mode="codemix" if (is_auto or lang == "hi-IN") else "translate",
                    language_code=saaras_lang,
                )
                text = _extract_transcript(resp)
                detected = getattr(resp, "language_code", None) or (lang if not is_auto else "hi-IN")
                if detected == "unknown":
                    detected = lang
                latency = int((time.perf_counter() - t0) * 1000)
                log_telemetry("saaras", settings.sarvam_saaras_model, f"transcribe:{detected}", latency, "ok", text[:80])
                return {
                    "transcript": text,
                    "stt_engine": "saaras",
                    "detected_lang": detected,
                    "audio_purged": True,
                    "bytes_saved": 0,
                    "latency_ms": latency,
                }
            except UPSTREAM_ERRORS as exc:
                latency = int((time.perf_counter() - t0) * 1000)
                log_telemetry("saaras", settings.sarvam_saaras_model, "transcribe", latency, "error", str(exc))
                raise
        else:
            try:
                buf.seek(0)
                resp = client.dictate.transcribe(
                    file=(buf.name, buf, "audio/wav"),
                    language_code=lang,
                    model=settings.sarvam_dictate_model,
                    mode="codemix",
                    vocabulary=[{"word": "Pakka"}, {"word": "Sarvam"}],
                    context={"text": "Ambient daily speech containing Hinglish commitments, deadlines, or polite filler."},
                )
                text = _extract_transcript(resp)
                latency = int((time.perf_counter() - t0) * 1000)
                log_telemetry("dictate", settings.sarvam_dictate_model, "transcribe", latency, "ok", text[:80])
                return {
                    "transcript": text,
                    "stt_engine": "dictate",
                    "detected_lang": lang,
                    "audio_purged": True,
                    "bytes_saved": 0,
                    "latency_ms": latency,
                }
            except UPSTREAM_ERRORS as exc:
                # Route to Saaras v4 if Dictate rejects format/codec
                log_telemetry("dictate", settings.sarvam_dictate_model, "transcribe", int((time.perf_counter() - t0) * 1000), "degraded", str(exc))
                buf.seek(0)
                t1 = time.perf_counter()
                resp = client.speech_to_text.transcribe(
                    file=(buf.name, buf, "audio/wav"),
                    model=settings.sarvam_saaras_model,
                    mode="codemix",
                    language_code=lang,
                )
                text = _extract_transcript(resp)
                latency = int((time.perf_counter() - t1) * 1000)
                log_telemetry("saaras", settings.sarvam_saaras_model, "retry_transcribe", latency, "ok", text[:80])
                return {
                    "transcript": text,
                    "stt_engine": "saaras",
                    "detected_lang": lang,
                    "audio_purged": True,
                    "bytes_saved": 0,
                    "latency_ms": latency,
                }
    finally:
        # Strict RAM zeroing & purge guarantee: 0 bytes written or retained
        try:
            length = buf.getbuffer().nbytes
            if length > 0:
                buf.seek(0)
                buf.write(b"\x00" * length)
            buf.seek(0)
            buf.truncate(0)
        except BUFFER_ERRORS:
            pass
        try:
            buf.close()
        except BUFFER_ERRORS:
            pass
        del buf
        audio_purged = True
