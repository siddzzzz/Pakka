from __future__ import annotations

import json
import time
import urllib.parse
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict
from zoneinfo import ZoneInfo

from sarvam_managed_agents import AgentSpec, Limits, SarvamManagedAgents, function_tool

from backend.config import get_sarvam_client, settings
from backend.services.errors import PARSE_ERRORS, UPSTREAM_ERRORS
from backend.services.telemetry import log_telemetry

IST = ZoneInfo(settings.pakka_timezone)


def _parse_due_dt(due_iso: str | None) -> datetime:
    if due_iso:
        try:
            dt = datetime.fromisoformat(due_iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            return dt.astimezone(IST)
        except PARSE_ERRORS:
            pass
    base = datetime.now(IST) + timedelta(hours=2)
    return base.replace(minute=0, second=0, microsecond=0)


def build_calendar_and_wa_links(
    title: str,
    counterparty: str | None,
    direction: str,
    due_iso: str | None,
    draft_text: str,
    duration_minutes: int = 60,
) -> Dict[str, str]:
    start = _parse_due_dt(due_iso)
    dur = max(15, min(720, int(duration_minutes or 60)))
    end = start + timedelta(minutes=dur)

    utc_fmt = "%Y%m%dT%H%M%SZ"
    s_utc = start.astimezone(ZoneInfo("UTC")).strftime(utc_fmt)
    e_utc = end.astimezone(ZoneInfo("UTC")).strftime(utc_fmt)

    prefix = "[PAKKA]" if direction == "outbound" else f"[FOLLOW-UP: {counterparty or 'Inbound'}]"
    summary = f"{prefix} {title}"
    details = (draft_text or title)[:1200]

    gcal_params = urllib.parse.urlencode(
        {
            "action": "TEMPLATE",
            "text": summary,
            "dates": f"{s_utc}/{e_utc}",
            "details": details,
        }
    )
    gcal_url = f"https://calendar.google.com/calendar/render?{gcal_params}"

    wa_msg = draft_text.strip().splitlines()[0][:500] if draft_text.strip() else title
    wa_url = f"https://wa.me/?text={urllib.parse.quote(wa_msg)}"

    ics_description = details.replace("\r\n", "\n").replace("\n", "\\n")
    uid = f"{uuid.uuid4().hex}@pakka.app"
    ics_payload = "\r\n".join(
        [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//Pakka//Ambient Commitment Agent//EN",
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{datetime.now(ZoneInfo('UTC')).strftime(utc_fmt)}",
            f"DTSTART:{s_utc}",
            f"DTEND:{e_utc}",
            f"SUMMARY:{summary}",
            f"DESCRIPTION:{ics_description}",
            "END:VEVENT",
            "END:VCALENDAR",
        ]
    )
    return {
        "gcal_url": gcal_url,
        "whatsapp_url": wa_url,
        "ics_payload": ics_payload,
    }


@function_tool(
    name="format_first_mile_calendar_pack",
    description="Builds Google Calendar, WhatsApp (wa.me), and .ics links for a Pakka commitment.",
)
def format_first_mile_calendar_pack(
    title: str,
    counterparty: str = "Self",
    direction: str = "outbound",
    due_iso: str = "",
    draft_text: str = "",
) -> str:
    links = build_calendar_and_wa_links(
        title=title,
        counterparty=counterparty or None,
        direction=direction if direction in ("outbound", "inbound") else "outbound",
        due_iso=due_iso or None,
        draft_text=draft_text or title,
    )
    return json.dumps(
        {
            "gcal_url": links["gcal_url"],
            "whatsapp_url": links["whatsapp_url"],
            "ics_ready": True,
        }
    )


@function_tool(
    name="create_safe_upi_intent",
    description="Creates a safe pre-filled upi://pay deep link for user approval. Never auto-pays.",
)
def create_safe_upi_intent(payee_name: str, amount_inr: float, note: str = "Payment via Pakka") -> str:
    if amount_inr <= 0:
        return json.dumps({"error": "Amount must be positive."})
    params = urllib.parse.urlencode(
        {
            "pn": (payee_name or "Pakka Payment")[:50],
            "am": f"{float(amount_inr):.2f}",
            "cu": "INR",
            "tn": (note or "Payment via Pakka")[:80],
        }
    )
    return json.dumps(
        {
            "upi_link": f"upi://pay?{params}",
            "auto_pay": False,
            "note": "User must manually tap and approve inside their UPI app.",
        }
    )


def build_pakka_cowork_spec(name: str = "pakka-first-mile-agent") -> AgentSpec:
    """
    Build the official Sarvam Cowork / Managed Agents specification with Pakka's
    First-Mile calendar pack and safe UPI intent function tools.
    """
    return AgentSpec(
        name=name,
        description=(
            "Pakka's First-Mile Action Pack agent. Converts spoken Hinglish/regional commitments "
            "into ready-to-send WhatsApp/email drafts, 3-step micro-checklists, calendar links, "
            "and approval-gated UPI intents."
        ),
        instructions=(
            "You are Pakka's First-Mile Action Pack writer for Indian everyday commitments. "
            "Given a commitment, use your tools when helpful (for example format_first_mile_calendar_pack "
            "or create_safe_upi_intent if an INR amount is mentioned). Never claim to auto-pay or auto-send. "
            "Output plain text only (no emojis, no markdown headings): "
            "Line 1 is a polite, ready-to-send WhatsApp/email message, followed by a blank line and "
            "a 3-step micro-checklist where Step 1 takes under 2 minutes."
        ),
        model=None,
        tools=[format_first_mile_calendar_pack, create_safe_upi_intent],
        limits=Limits(max_turns=3),
    )


def _extract_agent_output(result: Any) -> str:
    text = (
        getattr(result, "final_output", None)
        or getattr(result, "output_text", None)
        or getattr(result, "text", None)
        or ""
    )
    if not text and isinstance(result, dict):
        text = str(result.get("final_output") or result.get("output_text") or result.get("text") or "")
    return str(text).strip()


def run_cowork_managed_agent(prompt: str, title: str = "commitment") -> Dict[str, Any]:
    """
    Execute Pakka's real Sarvam Cowork Managed Agent (`sarvam_managed_agents`) using
    `ma.agents.run(spec, prompt, deploy=True, max_turns=3)`.
    Falls back cleanly to `sarvam-105b-conversations` only if Managed Agents API rejects
    deployment/credentials on this workspace.
    """
    t0 = time.perf_counter()
    spec = build_pakka_cowork_spec()
    tool_names = [getattr(t, "name", None) or getattr(t, "__name__", str(t)) for t in (spec.tools or [])]

    if settings.sarvam_api_key:
        try:
            ma = SarvamManagedAgents(api_key=settings.sarvam_api_key)
            if settings.sarvam_cowork_agent_id.strip():
                agent = ma.agents.get(settings.sarvam_cowork_agent_id.strip())
                result = agent.run(input=prompt)
            else:
                result = ma.agents.run(spec, prompt, deploy=True)
            output = _extract_agent_output(result)
            if output:
                latency = int((time.perf_counter() - t0) * 1000)
                log_telemetry("cowork", "managed-agents-sdk", "cowork_run", latency, "ok", title[:60])
                return {
                    "output": output,
                    "engine": "sarvam_managed_agents",
                    "agent_name": spec.name,
                    "tools": tool_names,
                    "latency_ms": latency,
                    "status": "ok",
                }
        except UPSTREAM_ERRORS as exc:
            latency = int((time.perf_counter() - t0) * 1000)
            log_telemetry("cowork", "managed-agents-sdk", "cowork_run", latency, "degraded", str(exc)[:140])
            upstream_err = str(exc)
    else:
        upstream_err = "SARVAM_API_KEY not configured"

    # Direct Sarvam 105B backup path so the user still receives a crisp action pack
    t1 = time.perf_counter()
    try:
        client = get_sarvam_client()
        resp = client.chat.completions(
            model=settings.sarvam_llm_model,
            messages=[
                {"role": "system", "content": spec.instructions},
                {"role": "user", "content": prompt},
            ],
            temperature=0.35,
            max_tokens=450,
        )
        output = (resp.choices[0].message.content or "").strip()
        latency = int((time.perf_counter() - t1) * 1000)
        log_telemetry("cowork", f"managed-agents/{settings.sarvam_llm_model}", "cowork_run", latency, "ok", title[:60])
        return {
            "output": output,
            "engine": f"cowork-105b/{settings.sarvam_llm_model}",
            "agent_name": spec.name,
            "tools": tool_names,
            "latency_ms": latency,
            "status": "degraded",
            "note": upstream_err[:180],
        }
    except UPSTREAM_ERRORS as exc:
        latency = int((time.perf_counter() - t1) * 1000)
        log_telemetry("cowork", "template-backup", "cowork_run", latency, "error", str(exc)[:140])
        return {
            "output": (
                f"Hi there, quick update on {title}. Sharing the first draft shortly.\n\n"
                f"1. Open the file/thread for '{title}' (under 2 min).\n"
                "2. Write 2 rough bullet points to break inertia.\n"
                "3. Review and send manually."
            ),
            "engine": "template-backup",
            "agent_name": spec.name,
            "tools": tool_names,
            "latency_ms": latency,
            "status": "error",
            "note": str(exc)[:180],
        }


def generate_first_mile_pack(
    title: str,
    quote: str,
    direction: str,
    counterparty: str | None,
    due_iso: str | None,
    use_managed_agent: bool = False,
    duration_minutes: int = 60,
) -> Dict[str, Any]:
    """
    Generate the First-Mile Action Pack via Sarvam Cowork (Managed Agents SDK).
    Set `use_managed_agent=True` (or configure SARVAM_COWORK_AGENT_ID) to invoke
    the full `ma.agents.run(AgentSpec, ...)` runtime directly.
    """
    action_type = "outbound deliverable" if direction == "outbound" else "polite inbound follow-up nudge"
    prompt = (
        f"Commitment: {title}\n"
        f"Direction: {direction} ({action_type})\n"
        f"Counterparty: {counterparty or 'Self'}\n"
        f"Due (IST): {due_iso or 'Soon'}\n"
        f"Original quote: {quote}\n\n"
        "Write:\n"
        "1) First line: a ready-to-send polite message (for WhatsApp/email).\n"
        "2) Blank line, then a 3-step micro-checklist (Step 1 must take under 2 minutes)."
    )

    draft_text = ""
    engine = "cowork"

    if use_managed_agent or settings.sarvam_cowork_agent_id.strip():
        res = run_cowork_managed_agent(prompt=prompt, title=title)
        draft_text = res["output"]
        engine = res["engine"]

    if not draft_text:
        t1 = time.perf_counter()
        try:
            client = get_sarvam_client()
            resp = client.chat.completions(
                model=settings.sarvam_llm_model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are Pakka's First-Mile Action Pack generator. Write concise, immediately usable drafts "
                            "in plain text (no markdown headers, no emojis). Line 1 is the ready-to-send WhatsApp/email draft, "
                            "followed by a blank line and a 3-step micro-checklist starting with a 2-minute step."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.35,
                max_tokens=500,
            )
            draft_text = (resp.choices[0].message.content or "").strip()
            if not draft_text:
                draft_text = (
                    f"Hi {counterparty or 'there'}, quick update on {title} (due {due_iso or 'soon'}). Sharing the first draft shortly.\n\n"
                    f"1. Open the file/thread for '{title}' (2 min).\n"
                    "2. Outline 2 rough bullet points to break inertia.\n"
                    f"3. Send before {due_iso or 'end of day'}."
                )
            engine = "cowork-105b"
            latency = int((time.perf_counter() - t1) * 1000)
            log_telemetry("cowork", f"managed-agents/{settings.sarvam_llm_model}", "first_mile_pack", latency, "ok", title[:60])
        except UPSTREAM_ERRORS as exc:
            draft_text = (
                f"Hi {counterparty or 'there'}, quick update on: {title}. Sharing the first draft shortly.\n\n"
                f"1. Open the file/message thread for '{title}' (2 min).\n"
                "2. Write 2 rough bullet points to break inertia.\n"
                f"3. Send before {due_iso or 'end of day'}."
            )
            log_telemetry("cowork", "template-backup", "first_mile_pack", int((time.perf_counter() - t1) * 1000), "error", str(exc))

    links = build_calendar_and_wa_links(
        title, counterparty, direction, due_iso, draft_text, duration_minutes=duration_minutes
    )
    return {
        "cowork_draft_text": draft_text,
        "engine": engine,
        **links,
    }
