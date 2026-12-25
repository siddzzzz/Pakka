from __future__ import annotations

import time
import uuid
from typing import Any, Dict

from backend.config import get_sarvam_client, settings
from backend.services.clone_service import synthesize_cloned_nudge
from backend.services.telemetry import log_telemetry
from backend.services.tts_service import synthesize_speech


def build_samvaad_config() -> Dict[str, Any]:
    """
    Build real Sarvam Voice Agents (Samvaad) InteractionConfig metadata
    using `sarvam-conv-ai-sdk` when configured via env vars.
    """
    has_app = bool(
        settings.sarvam_voice_agent_app_id
        and settings.sarvam_voice_agent_org_id
        and settings.sarvam_voice_agent_workspace_id
    )
    meta: Dict[str, Any] = {
        "sdk": "sarvam-conv-ai-sdk",
        "samvaad_configured": has_app,
        "app_id": settings.sarvam_voice_agent_app_id or None,
    }
    if has_app:
        try:
            from sarvam_conv_ai_sdk import InteractionConfig
            from sarvam_conv_ai_sdk.messages.types import UserIdentifierType

            cfg = InteractionConfig(
                user_identifier_type=UserIdentifierType.CUSTOM,
                user_identifier="pakka_solo_builder",
                org_id=settings.sarvam_voice_agent_org_id,
                workspace_id=settings.sarvam_voice_agent_workspace_id,
                app_id=settings.sarvam_voice_agent_app_id,
            )
            meta["interaction_config_ready"] = True
            meta["user_identifier"] = cfg.user_identifier
        except Exception as exc:
            meta["interaction_config_error"] = str(exc)
    return meta


def start_circuit_breaker_session(
    title: str,
    deferral_count: int,
    deferral_risk_prob: float,
    language_code: str = "hi-IN",
) -> Dict[str, Any]:
    """
    Launch the 60-second Voice Agent Circuit Breaker sprint.
    Uses Content Studio cloned voice if registered, otherwise Bulbul TTS.
    """
    t0 = time.perf_counter()
    session_id = f"cb_{uuid.uuid4().hex[:10]}"
    samvaad_meta = build_samvaad_config()

    opening_line = (
        f"Bhai, '{title}' ko {deferral_count} baar reschedule kar chuke ho. "
        "Aaj reschedule option band hai. Sirf 60 seconds do — mujhe 2 rough lines bolo ya likho, main Cowork draft ready kar dunga."
        if language_code == "hi-IN"
        else f"You have deferred '{title}' {deferral_count} times. Rescheduling is locked right now. "
        "Give me 60 seconds and 2 rough lines, and I will hand a clean draft straight to Cowork."
    )

    # Generate spoken callout (try Content Studio cloned voice first, then Bulbul)
    audio_res = synthesize_cloned_nudge(opening_line, language_code=language_code)
    if not audio_res.get("audio_base64"):
        audio_res = synthesize_speech(opening_line, language_code=language_code)

    latency = int((time.perf_counter() - t0) * 1000)
    log_telemetry(
        "voice_agents",
        "sarvam-conv-ai-sdk/105b-conversations",
        "circuit_breaker_start",
        latency,
        "ok",
        f"session={session_id} defers={deferral_count} risk={deferral_risk_prob:.2f}",
    )

    return {
        "session_id": session_id,
        "agent_mode": "samvaad_live" if samvaad_meta["samvaad_configured"] else "samvaad_browser_session",
        "opening_line": opening_line,
        "audio_base64": audio_res.get("audio_base64"),
        "audio_format": audio_res.get("format", "wav"),
        "tts_engine": audio_res.get("engine", "bulbul"),
        "voice_agent_meta": samvaad_meta,
    }


def respond_circuit_breaker(
    title: str,
    user_message: str,
    language_code: str = "hi-IN",
) -> Dict[str, Any]:
    """Single low-latency coaching turn via `sarvam-105b-conversations` + Bulbul voice response."""
    t0 = time.perf_counter()
    client = get_sarvam_client()
    try:
        resp = client.chat.completions(
            model="sarvam-105b-conversations",
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"You are Pakka's firm, friendly 60-second Circuit Breaker voice coach. The user has deferred '{title}' twice. "
                        "Keep your reply to 2 short spoken sentences max. Acknowledge their rough input, sharpen it into 1 sendable line, "
                        "and tell them to hit Break Loop."
                    ),
                },
                {"role": "user", "content": user_message},
            ],
            temperature=0.4,
            max_tokens=220,
            reasoning_effort="low",
        )
        reply = (resp.choices[0].message.content or "").strip()
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("voice_agents", "sarvam-105b-conversations", "circuit_breaker_turn", latency, "ok", reply[:80])
    except Exception as exc:
        reply = f"Solid start. Use that exact draft for '{title}' and hit Break Loop to lock it into Cowork."
        log_telemetry("voice_agents", "sarvam-105b-conversations", "circuit_breaker_turn", int((time.perf_counter() - t0) * 1000), "fallback", str(exc))

    audio_res = synthesize_speech(reply, language_code=language_code)
    return {
        "reply_text": reply,
        "audio_base64": audio_res.get("audio_base64"),
        "audio_format": audio_res.get("format", "wav"),
    }
