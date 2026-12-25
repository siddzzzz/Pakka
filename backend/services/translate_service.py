from __future__ import annotations

import time
from typing import Dict

from backend.config import get_sarvam_client, settings
from backend.services.telemetry import log_telemetry

# 10 Indian languages + English
MAYURA_SUPPORTED = {
    "hi-IN", "bn-IN", "ta-IN", "te-IN", "kn-IN",
    "ml-IN", "mr-IN", "gu-IN", "pa-IN", "od-IN", "en-IN",
}


def translate_text(
    text: str,
    target_language_code: str,
    source_language_code: str = "auto",
) -> Dict[str, str]:
    """Translate text via Sarvam Mayura / Sarvam Translate across all 10 Indian languages + en-IN."""
    clean = (text or "").strip()
    if not clean:
        return {"translated_text": "", "target_language_code": target_language_code, "model": settings.sarvam_mayura_model}

    target = target_language_code if target_language_code in MAYURA_SUPPORTED else "hi-IN"
    t0 = time.perf_counter()
    client = get_sarvam_client()

    try:
        resp = client.text.translate(
            input=clean[:1800],
            source_language_code=source_language_code,
            target_language_code=target,
            model=settings.sarvam_mayura_model,
            mode="modern-colloquial",
        )
        translated = getattr(resp, "translated_text", None) or str(resp)
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("mayura", settings.sarvam_mayura_model, f"translate->{target}", latency, "ok", translated[:80])
        return {
            "translated_text": translated,
            "target_language_code": target,
            "model": settings.sarvam_mayura_model,
        }
    except Exception as exc:
        # Fallback to sarvam-translate:v1 if mayura rejects an input length/mode
        log_telemetry("mayura", settings.sarvam_mayura_model, f"translate->{target}", int((time.perf_counter() - t0) * 1000), "fallback", str(exc))
        t1 = time.perf_counter()
        try:
            resp = client.text.translate(
                input=clean[:1800],
                source_language_code=source_language_code,
                target_language_code=target,
                model="sarvam-translate:v1",
            )
            translated = getattr(resp, "translated_text", None) or str(resp)
            latency = int((time.perf_counter() - t1) * 1000)
            log_telemetry("mayura", "sarvam-translate:v1", f"translate->{target}", latency, "ok", translated[:80])
            return {
                "translated_text": translated,
                "target_language_code": target,
                "model": "sarvam-translate:v1",
            }
        except Exception as exc2:
            log_telemetry("mayura", "sarvam-translate:v1", f"translate->{target}", int((time.perf_counter() - t1) * 1000), "error", str(exc2))
            return {
                "translated_text": clean,
                "target_language_code": target,
                "model": "error-passthrough",
            }
