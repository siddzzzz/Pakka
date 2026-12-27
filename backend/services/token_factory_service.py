from __future__ import annotations

import json
import re
import time
from typing import Any, Dict, List

from openai import OpenAI

from backend.config import settings
from backend.db import now_ist_iso
from backend.services.errors import UPSTREAM_ERRORS
from backend.services.prism_service import evaluate_sincerity
from backend.services.telemetry import log_telemetry

_LAST_BENCHMARK: Dict[str, Any] | None = None


def _parse_json(raw: str) -> Dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    return {}


def verify_with_token_factory(
    transcript: str,
    commitment_title: str = "",
) -> Dict[str, Any]:
    """
    Cross-verify a Hinglish commitment classification across open-weight models
    hosted on Sarvam Token Factory (OpenAI-compatible /v2 endpoint).
    """
    global _LAST_BENCHMARK
    oa = OpenAI(
        base_url=settings.sarvam_token_factory_base_url,
        api_key=settings.sarvam_api_key,
    )

    models_to_run = settings.token_factory_models_list[:3]
    results: List[Dict[str, Any]] = []

    for model_id in models_to_run:
        t0 = time.perf_counter()
        try:
            resp = oa.chat.completions.create(
                model=model_id,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Classify this Indian Hinglish utterance into strictly one of: hard, soft, filler. "
                            'Return STRICT JSON: {"classification": "hard"|"soft"|"filler", "confidence": 0.0-1.0, "rationale": "one crisp sentence"}'
                        ),
                    },
                    {"role": "user", "content": f"Utterance: {transcript}"},
                ],
                temperature=0.0,
                max_tokens=160,
            )
            raw = resp.choices[0].message.content or "{}"
            parsed = _parse_json(raw)
            cls = str(parsed.get("classification", "soft")).lower()
            if cls not in ("hard", "soft", "filler"):
                cls = "soft"
            conf = float(parsed.get("confidence", 0.7))
            rationale = str(parsed.get("rationale", raw[:140]))
            latency = int((time.perf_counter() - t0) * 1000)
            log_telemetry("token_factory", model_id, "multi_model_verify", latency, "ok", f"{cls} ({conf:.2f})")
            results.append(
                {
                    "model": model_id,
                    "provider": "Sarvam Token Factory",
                    "classification": cls,
                    "confidence": max(0.0, min(1.0, conf)),
                    "rationale": rationale,
                    "latency_ms": latency,
                    "status": "ok",
                }
            )
        except UPSTREAM_ERRORS as exc:
            latency = int((time.perf_counter() - t0) * 1000)
            log_telemetry("token_factory", model_id, "multi_model_verify", latency, "error", str(exc))
            results.append(
                {
                    "model": model_id,
                    "provider": "Sarvam Token Factory",
                    "classification": "error",
                    "confidence": 0.0,
                    "rationale": str(exc)[:180],
                    "latency_ms": latency,
                    "status": "error",
                }
            )

    valid_classes = [r["classification"] for r in results if r["status"] == "ok"]
    if valid_classes:
        top = max(set(valid_classes), key=valid_classes.count)
        count = valid_classes.count(top)
        agreement = f"{count}/{len(valid_classes)} models agree: {top.upper()}"
    else:
        agreement = "No Token Factory models reachable"

    payload = {
        "timestamp_ist": now_ist_iso(),
        "commitment_title": commitment_title,
        "transcript": transcript,
        "models": results,
        "agreement": agreement,
    }
    _LAST_BENCHMARK = payload
    return payload


def run_prism_vs_token_factory_race(utterance: str) -> Dict[str, Any]:
    """
    Side-by-side latency & verdict race:
    Sarvam Prism (dedicated Decisions API) vs Token Factory open-weight LLMs
    (`qwen38-27b`, `gemma4`, `deepseekv4.1-flash-1214`).
    """
    global _LAST_BENCHMARK
    text = (utterance or "").strip()

    t0 = time.perf_counter()
    prism_res = evaluate_sincerity(quote=text, context=text)
    prism_ms = max(1, int((time.perf_counter() - t0) * 1000))
    prism_scores = prism_res.get("scores", {"hard": 0.0, "soft": 0.0, "filler": 1.0})
    prism_cls = prism_res.get("classification", "soft")
    prism_conf = float(prism_scores.get(prism_cls, prism_res.get("sincerity_prob", 0.0)))

    tf_payload = verify_with_token_factory(transcript=text, commitment_title="Prism vs Token Factory Race")
    tf_models = tf_payload.get("models", [])
    ok_tf_latencies = [m["latency_ms"] for m in tf_models if m.get("status") == "ok" and m.get("latency_ms", 0) > 0]
    avg_tf_ms = int(sum(ok_tf_latencies) / len(ok_tf_latencies)) if ok_tf_latencies else 0
    speedup = round(avg_tf_ms / prism_ms, 2) if (avg_tf_ms > 0 and prism_ms > 0) else 1.0

    prism_entry = {
        "model": settings.sarvam_prism_model,
        "provider": "Sarvam Prism (Decisions API)",
        "classification": prism_cls,
        "confidence": round(prism_conf, 3),
        "scores": prism_scores,
        "latency_ms": prism_ms,
        "status": "ok",
    }

    race_result = {
        "timestamp_ist": now_ist_iso(),
        "utterance": text,
        "prism": prism_entry,
        "token_factory_models": tf_models,
        "avg_token_factory_ms": avg_tf_ms,
        "speedup_multiplier": speedup,
        "agreement": tf_payload.get("agreement", ""),
        "winner": (
            f"Sarvam Prism is {speedup}x faster" if speedup > 1.05 else "Token Factory avg matched Prism"
        ),
        "models": [prism_entry, *tf_models],
    }
    _LAST_BENCHMARK = race_result
    return race_result


def get_latest_benchmark() -> Dict[str, Any]:
    return _LAST_BENCHMARK or {"status": "no_benchmark_run_yet", "models": []}
