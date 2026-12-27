from __future__ import annotations

import re
import time
from typing import Any, Dict

from backend.config import LANGUAGE_MAP, get_sarvam_client, settings
from backend.services.errors import UPSTREAM_ERRORS
from backend.services.telemetry import log_telemetry

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_MD_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s*", re.MULTILINE)
_MD_EMPHASIS_RE = re.compile(r"[*_`~]+")
_WHITESPACE_RE = re.compile(r"\s+")


def sanitize_text_for_tts(text: str) -> str:
    """
    Strip Markdown, HTML tags, and raw URLs before calling Bulbul TTS so the voice
    never reads 'hashtag hashtag', 'less than b greater than', or 'https colon slash slash' aloud.
    """
    clean = (text or "").strip()
    if not clean:
        return ""
    clean = _URL_RE.sub("the link", clean)
    clean = _HTML_TAG_RE.sub(" ", clean)
    clean = _MD_HEADING_RE.sub("", clean)
    clean = _MD_EMPHASIS_RE.sub("", clean)
    clean = clean.replace("₹", "rupees ")
    clean = _WHITESPACE_RE.sub(" ", clean).strip()
    return clean[:1400]


def synthesize_speech(
    text: str,
    language_code: str = "hi-IN",
    speaker: str | None = None,
) -> Dict[str, Any]:
    """Generate compact MP3 speech via Sarvam Bulbul TTS (~85% smaller than WAV) across 10 Indian languages + en-IN."""
    clean = sanitize_text_for_tts(text)
    if not clean:
        return {"audio_base64": None, "format": "mp3", "engine": "bulbul"}

    lang = language_code if language_code in LANGUAGE_MAP else "hi-IN"
    chosen_speaker = speaker or LANGUAGE_MAP[lang].get("speaker") or settings.sarvam_bulbul_speaker

    t0 = time.perf_counter()
    client = get_sarvam_client()
    try:
        resp = client.text_to_speech.convert(
            text=clean,
            language_code=lang,
            speaker=chosen_speaker,
            model=settings.sarvam_bulbul_model,
            output_audio_codec="mp3",
            pace=1.02,
            enable_preprocessing=True,
        )
        audios = getattr(resp, "audios", None) or []
        audio_b64 = audios[0] if audios else None
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("bulbul", settings.sarvam_bulbul_model, f"tts->{lang}", latency, "ok" if audio_b64 else "error", f"{len(clean)} chars")
        return {
            "audio_base64": audio_b64,
            "format": "mp3",
            "engine": settings.sarvam_bulbul_model,
            "speaker": chosen_speaker,
            "language_code": lang,
        }
    except UPSTREAM_ERRORS as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("bulbul", settings.sarvam_bulbul_model, f"tts->{lang}", latency, "error", str(exc))
        return {
            "audio_base64": None,
            "format": "mp3",
            "engine": "bulbul-error",
            "error": str(exc),
        }
