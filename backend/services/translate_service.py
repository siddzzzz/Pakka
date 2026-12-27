from __future__ import annotations

import re
import time
from typing import Any, Dict, List

from backend.config import get_sarvam_client, settings
from backend.services.errors import UPSTREAM_ERRORS
from backend.services.telemetry import log_telemetry

# 10 Indian languages + English
MAYURA_SUPPORTED = {
    "hi-IN", "bn-IN", "ta-IN", "te-IN", "kn-IN",
    "ml-IN", "mr-IN", "gu-IN", "pa-IN", "od-IN", "en-IN",
}

_NUMBER_RE = re.compile(r"\d+(?:,\d+)*(?:\.\d+)?")
_INDIC_DIGIT_TRANS = str.maketrans(
    "०१२३४५६७८९"
    "০১২৩৪৫৬৭৮৯"
    "௦௧௨௩௪௫௬௭௮௯"
    "౦౧౨౩౪౫౬౭౮౯"
    "೦೧೨೩೪೫೬೭೮೯"
    "൦൧൨൩൪൫൬൭൮൯"
    "૦૧૨૩૪૫૬૭૮૯"
    "੦੧੨੩੪੫੬੭੮੯"
    "୦୧୨୩୪୫୬୭୮୯",
    "0123456789" * 9,
)


def _extract_normalized_numbers(text: str) -> List[str]:
    normalized = (text or "").translate(_INDIC_DIGIT_TRANS)
    return [m.replace(",", "") for m in _NUMBER_RE.findall(normalized)]


def verify_translation_integrity(source_text: str, translated_text: str) -> Dict[str, Any]:
    """
    Deterministic check that critical numbers (INR amounts, dates, clock times)
    in the source draft survived Mayura translation without being dropped or altered.
    """
    src_nums = set(_extract_normalized_numbers(source_text))
    dst_nums = set(_extract_normalized_numbers(translated_text))
    missing = sorted(src_nums - dst_nums)
    warnings: List[str] = []
    if missing:
        warnings.append(
            f"Number(s) {', '.join(missing[:5])} from the original draft may be missing or reworded in translation — double-check before sending."
        )
    return {
        "integrity_ok": len(missing) == 0,
        "missing_numbers": missing,
        "warnings": warnings,
    }


def translate_text(
    text: str,
    target_language_code: str,
    source_language_code: str = "auto",
) -> Dict[str, Any]:
    """Translate text via Sarvam Mayura / Sarvam Translate across all 10 Indian languages + en-IN."""
    clean = (text or "").strip()
    if not clean:
        return {
            "translated_text": "",
            "target_language_code": target_language_code,
            "model": settings.sarvam_mayura_model,
            "integrity_ok": True,
            "warnings": [],
        }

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
        check = verify_translation_integrity(clean, translated)
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry(
            "mayura",
            settings.sarvam_mayura_model,
            f"translate->{target}",
            latency,
            "ok" if check["integrity_ok"] else "degraded",
            translated[:80],
        )
        return {
            "translated_text": translated,
            "target_language_code": target,
            "model": settings.sarvam_mayura_model,
            **check,
        }
    except UPSTREAM_ERRORS as exc:
        log_telemetry("mayura", settings.sarvam_mayura_model, f"translate->{target}", int((time.perf_counter() - t0) * 1000), "degraded", str(exc))
        t1 = time.perf_counter()
        try:
            resp = client.text.translate(
                input=clean[:1800],
                source_language_code=source_language_code,
                target_language_code=target,
                model="sarvam-translate:v1",
            )
            translated = getattr(resp, "translated_text", None) or str(resp)
            check = verify_translation_integrity(clean, translated)
            latency = int((time.perf_counter() - t1) * 1000)
            log_telemetry("mayura", "sarvam-translate:v1", f"translate->{target}", latency, "ok", translated[:80])
            return {
                "translated_text": translated,
                "target_language_code": target,
                "model": "sarvam-translate:v1",
                **check,
            }
        except UPSTREAM_ERRORS as exc2:
            log_telemetry("mayura", "sarvam-translate:v1", f"translate->{target}", int((time.perf_counter() - t1) * 1000), "error", str(exc2))
            return {
                "translated_text": clean,
                "target_language_code": target,
                "model": "error-passthrough",
                "integrity_ok": False,
                "missing_numbers": [],
                "warnings": ["Translation unavailable — showing original text."],
            }
