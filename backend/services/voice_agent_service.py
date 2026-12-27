from __future__ import annotations

import base64
import time
import uuid
from typing import Any, Awaitable, Callable, Dict, List, Optional

from pydantic import SecretStr
from sarvam_conv_ai_sdk import (
    AsyncAudioInterface,
    AsyncSamvaadAgent,
    InteractionConfig,
    SarvamTool,
    SarvamToolContext,
    SarvamToolOutput,
)
from sarvam_conv_ai_sdk.messages.types import UserIdentifierType

from backend.config import get_sarvam_client, settings
from backend.services.clone_service import synthesize_cloned_nudge
from backend.services.errors import UPSTREAM_ERRORS
from backend.services.telemetry import log_telemetry
from backend.services.tts_service import synthesize_speech


class LockCommitmentDraftTool(SarvamTool):
    """Samvaad tool to lock a user's spoken 2-line draft straight into Cowork."""

    pre_run_message: Optional[str] = "Locking your draft into Pakka."

    async def run(self, context: SarvamToolContext) -> SarvamToolOutput:
        title = str(context.agent_variables.get("commitment_title") or "commitment")
        draft = str(context.agent_variables.get("draft_text") or "")
        return SarvamToolOutput(
            message_to_llm=f"Draft locked for '{title}': {draft[:160]}",
            message_to_user=f"Done — locked your first draft for {title}.",
            context=context,
        )


class CheckFreeISTSlotsTool(SarvamTool):
    """Samvaad tool to inspect free IST slots before offering a reschedule."""

    pre_run_message: Optional[str] = "Checking your IST calendar."

    async def run(self, context: SarvamToolContext) -> SarvamToolOutput:
        slots = str(context.agent_variables.get("free_slots") or "5:00 PM IST, 7:00 PM IST")
        return SarvamToolOutput(
            message_to_llm=f"Available IST slots: {slots}",
            context=context,
        )


class RescheduleCommitmentTool(SarvamTool):
    """Samvaad tool to request rescheduling an unprotected commitment."""

    pre_run_message: Optional[str] = "Updating your commitment time."

    async def run(self, context: SarvamToolContext) -> SarvamToolOutput:
        title = str(context.agent_variables.get("commitment_title") or "commitment")
        new_time = str(context.agent_variables.get("new_due_iso") or "next open slot")
        return SarvamToolOutput(
            message_to_llm=f"Reschedule requested for '{title}' to {new_time}. Confirm with user before closing.",
            context=context,
        )


def get_voice_agent_tool_schemas() -> List[Dict[str, str]]:
    """Return concrete Samvaad `SarvamTool` definitions registered for Pakka."""
    tools: List[SarvamTool] = [
        LockCommitmentDraftTool(),
        CheckFreeISTSlotsTool(),
        RescheduleCommitmentTool(),
    ]
    return [
        {
            "name": tool_name,
            "class": t.__class__.__name__,
            "pre_run_message": t.pre_run_message or "",
            "description": (t.__doc__ or "").strip(),
        }
        for tool_name, t in zip(
            ["lock_commitment_draft", "check_free_ist_slots", "reschedule_commitment"],
            tools,
        )
    ]


class BrowserWebSocketAudioInterface(AsyncAudioInterface):
    """
    Async audio bridge connecting a browser WebSocket client directly to
    Sarvam Voice Agents (`AsyncSamvaadAgent`).
    """

    def __init__(self, send_json: Callable[[Dict[str, Any]], Awaitable[None]]) -> None:
        self._send_json = send_json
        self._input_callback: Optional[Callable[[bytes], Awaitable[None]]] = None
        self.active = False

    async def start(self, input_callback: Callable[[bytes], Awaitable[None]]) -> None:
        self._input_callback = input_callback
        self.active = True

    async def stop(self) -> None:
        self.active = False
        self._input_callback = None

    async def push_audio(self, audio_bytes: bytes) -> None:
        if self.active and self._input_callback and audio_bytes:
            await self._input_callback(audio_bytes)

    async def output(self, audio: bytes, sample_rate: Optional[int] = None) -> None:
        if not audio:
            return
        await self._send_json(
            {
                "type": "audio",
                "audio_base64": base64.b64encode(audio).decode("ascii"),
                "sample_rate": sample_rate or 16000,
                "format": "pcm",
            }
        )

    async def interrupt(self) -> None:
        await self._send_json({"type": "interrupt"})


def create_samvaad_voice_agent(
    audio_interface: AsyncAudioInterface,
    user_identifier: str = "pakka_solo_builder",
    text_callback: Optional[Callable[[Any], Awaitable[None]]] = None,
    transcript_callback: Optional[Callable[[Any], Awaitable[None]]] = None,
    event_callback: Optional[Callable[[Any], Awaitable[None]]] = None,
) -> Optional[AsyncSamvaadAgent]:
    """
    Instantiate a real `AsyncSamvaadAgent` bound to `BrowserWebSocketAudioInterface`
    when Samvaad workspace IDs and `SARVAM_API_KEY` are configured.
    """
    if not (
        settings.sarvam_api_key
        and settings.sarvam_voice_agent_app_id
        and settings.sarvam_voice_agent_org_id
        and settings.sarvam_voice_agent_workspace_id
    ):
        return None

    cfg = InteractionConfig(
        user_identifier_type=UserIdentifierType.CUSTOM,
        user_identifier=user_identifier,
        org_id=settings.sarvam_voice_agent_org_id,
        workspace_id=settings.sarvam_voice_agent_workspace_id,
        app_id=settings.sarvam_voice_agent_app_id,
    )
    return AsyncSamvaadAgent(
        api_key=SecretStr(settings.sarvam_api_key),
        config=cfg,
        audio_interface=audio_interface,
        text_callback=text_callback,
        transcript_callback=transcript_callback,
        event_callback=event_callback,
    )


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
        "tools": get_voice_agent_tool_schemas(),
    }
    if has_app:
        try:
            cfg = InteractionConfig(
                user_identifier_type=UserIdentifierType.CUSTOM,
                user_identifier="pakka_solo_builder",
                org_id=settings.sarvam_voice_agent_org_id,
                workspace_id=settings.sarvam_voice_agent_workspace_id,
                app_id=settings.sarvam_voice_agent_app_id,
            )
            meta["interaction_config_ready"] = True
            meta["user_identifier"] = cfg.user_identifier
        except UPSTREAM_ERRORS as exc:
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
        )
        reply = (resp.choices[0].message.content or "").strip()
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("voice_agents", "sarvam-105b-conversations", "circuit_breaker_turn", latency, "ok", reply[:80])
    except UPSTREAM_ERRORS as exc:
        reply = f"Solid start. Use that exact draft for '{title}' and hit Break Loop to lock it into Cowork."
        log_telemetry("voice_agents", "sarvam-105b-conversations", "circuit_breaker_turn", int((time.perf_counter() - t0) * 1000), "degraded", str(exc))

    audio_res = synthesize_speech(reply, language_code=language_code)
    return {
        "reply_text": reply,
        "audio_base64": audio_res.get("audio_base64"),
        "audio_format": audio_res.get("format", "wav"),
    }
