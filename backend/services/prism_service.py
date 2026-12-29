from __future__ import annotations

import time
from typing import Any, Dict

from backend.config import PRISM_THRESHOLDS, get_sarvam_client, settings
from backend.services.errors import UPSTREAM_ERRORS
from backend.services.telemetry import log_telemetry


def _extract_choice_probs(answer: Any, keys: list[str]) -> Dict[str, float]:
    """Safely extract normalized probabilities from sarvamai Decisions API response."""
    raw_probs: Dict[str, float] = {}
    for attr in ("probabilities", "probs", "scores", "distribution"):
        val = getattr(answer, attr, None)
        if isinstance(val, dict) and val:
            raw_probs = {str(k): float(v) for k, v in val.items()}
            break
    if not raw_probs and isinstance(answer, dict):
        for attr in ("probabilities", "probs", "scores", "distribution"):
            val = answer.get(attr)
            if isinstance(val, dict) and val:
                raw_probs = {str(k): float(v) for k, v in val.items()}
                break

    # Handle SDK returning dict-like model_dump
    if not raw_probs and hasattr(answer, "model_dump"):
        dumped = answer.model_dump()
        for attr in ("probabilities", "probs", "scores", "distribution"):
            val = dumped.get(attr)
            if isinstance(val, dict) and val:
                raw_probs = {str(k): float(v) for k, v in val.items()}
                break
        if not raw_probs:
            chosen = dumped.get("choice")
            if chosen in keys:
                return {k: (0.85 if k == chosen else 0.15 / max(1, len(keys) - 1)) for k in keys}

    if not raw_probs:
        chosen = getattr(answer, "choice", None)
        if chosen in keys:
            return {k: (0.85 if k == chosen else 0.15 / max(1, len(keys) - 1)) for k in keys}
        return {k: round(1.0 / len(keys), 3) for k in keys}

    out = {k: max(0.0, float(raw_probs.get(k, 0.0))) for k in keys}
    total = sum(out.values())
    if total > 0:
        out = {k: round(v / total, 4) for k, v in out.items()}
    return out


def evaluate_sincerity(quote: str, context: str = "") -> Dict[str, Any]:
    """
    Sarvam Prism Gate 1 (Sincerity):
    Returns calibrated probabilities for [hard_commitment, soft_maybe, polite_filler].
    """
    t0 = time.perf_counter()
    try:
        client = get_sarvam_client()
        state = {"quote": quote, "surrounding_context": context or quote}
        resp = client.decisions.create(
            model=settings.sarvam_prism_model,
            state=state,
            questions={
                "sincerity": {
                    "type": "choice",
                    "instructions": (
                        "In Indian workplace and everyday speech (including Hinglish), classify whether this quote is a "
                        "real enforceable commitment with a concrete action/deadline, a tentative maybe, or just polite social filler."
                    ),
                    "criteria": {
                        "hard_commitment": "Specific actionable deliverable, promise, notice, or deadline that must be tracked on a calendar (e.g. '6 baje tak pitch deck bhej dunga', 'submit fee by Friday', 'Rohan promised PPT at 5 PM').",
                        "soft_maybe": "Tentative or conditional intent with vague timing (e.g. 'dekhte hain weekend pe', 'shayad kal try karunga', 'might look into it').",
                        "polite_filler": "Cultural pleasantry, brush-off, or vague social phrase with no real commitment (e.g. 'haan yaar pakka milte hain', 'let's catch up soon', 'done boss dekh lenge', 'chill scene hai').",
                    },
                }
            },
        )
        ans = resp.answers["sincerity"]
        probs = _extract_choice_probs(ans, ["hard_commitment", "soft_maybe", "polite_filler"])
        hard = probs["hard_commitment"]
        soft = probs["soft_maybe"]
        filler = probs["polite_filler"]

        if hard >= PRISM_THRESHOLDS["hard"]:
            classification = "hard"
            status = "scheduled"
        elif hard >= PRISM_THRESHOLDS["soft"] or (hard + soft >= 0.55 and filler < 0.45):
            classification = "soft"
            status = "soft_maybe"
        else:
            classification = "filler"
            status = "filler_dropped"

        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry(
            "sarvam_prism",
            settings.sarvam_prism_model,
            "sincerity_gate",
            latency,
            "ok",
            f"{classification} (hard={hard:.2f}, soft={soft:.2f}, filler={filler:.2f})",
        )
        return {
            "classification": classification,
            "status": status,
            "scores": {"hard": hard, "soft": soft, "filler": filler},
            "sincerity_prob": hard,
        }
    except UPSTREAM_ERRORS as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("sarvam_prism", settings.sarvam_prism_model, "sincerity_gate", latency, "error", str(exc))
        # Return neutral soft classification on transient API error
        return {
            "classification": "soft",
            "status": "soft_maybe",
            "scores": {"hard": 0.45, "soft": 0.35, "filler": 0.20},
            "sincerity_prob": 0.45,
        }


def evaluate_deferral_risk(title: str, deferral_count: int, quote: str) -> Dict[str, Any]:
    """
    Sarvam Prism Gate 2 (Deferral Risk):
    Distinguishes procrastination loops from legitimate reschedules.
    """
    t0 = time.perf_counter()
    state = {
        "task_title": title,
        "deferral_count": deferral_count,
        "latest_excuse_or_quote": quote,
    }

    try:
        client = get_sarvam_client()
        resp = client.decisions.create(
            model=settings.sarvam_prism_model,
            state=state,
            questions={
                "deferral_type": {
                    "type": "choice",
                    "instructions": (
                        "Given how many times this task has already been postponed and the user's latest reason, "
                        "decide whether this is an avoidance/procrastination loop or a legitimate external reschedule."
                    ),
                    "criteria": {
                        "procrastination_loop": "Repeated postponement, vague fatigue/mood excuse ('kal dekhta hoon', 'will do later', 'not feeling it', 'mood nahi hai'), or 2+ deferrals with no concrete blocker.",
                        "legitimate_reschedule": "Concrete external blocker such as flight delay, hospital visit, client moved meeting, or server outage.",
                    },
                }
            },
        )
        ans = resp.answers["deferral_type"]
        probs = _extract_choice_probs(ans, ["procrastination_loop", "legitimate_reschedule"])
        loop_prob = probs["procrastination_loop"]
        trigger = deferral_count >= 2 and loop_prob >= PRISM_THRESHOLDS["deferral_loop"]
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry(
            "sarvam_prism",
            settings.sarvam_prism_model,
            "deferral_risk_gate",
            latency,
            "ok",
            f"loop={loop_prob:.2f} defers={deferral_count} trigger={trigger}",
        )
        return {
            "procrastination_loop": loop_prob,
            "legitimate_reschedule": probs["legitimate_reschedule"],
            "trigger_circuit_breaker": trigger,
        }
    except (*UPSTREAM_ERRORS, RuntimeError) as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("sarvam_prism", settings.sarvam_prism_model, "deferral_risk_gate", latency, "degraded", str(exc))
        loop_prob = 0.78 if deferral_count >= 2 else 0.35
        return {
            "procrastination_loop": loop_prob,
            "legitimate_reschedule": round(1.0 - loop_prob, 2),
            "trigger_circuit_breaker": deferral_count >= 2,
        }
