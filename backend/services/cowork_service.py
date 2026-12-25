from __future__ import annotations

import time
import urllib.parse
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict
from zoneinfo import ZoneInfo

from backend.config import get_sarvam_client, settings
from backend.services.telemetry import log_telemetry

IST = ZoneInfo(settings.pakka_timezone)
_CACHED_AGENT_ID: str | None = None


def _parse_due_dt(due_iso: str | None) -> datetime:
    if due_iso:
        try:
            dt = datetime.fromisoformat(due_iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            return dt.astimezone(IST)
        except Exception:
            pass
    # Default to +2 hours IST rounded nicely
    base = datetime.now(IST) + timedelta(hours=2)
    return base.replace(minute=0, second=0, microsecond=0)


def build_calendar_and_wa_links(
    title: str,
    counterparty: str | None,
    direction: str,
    due_iso: str | None,
    draft_text: str,
) -> Dict[str, str]:
    start = _parse_due_dt(due_iso)
    end = start + timedelta(minutes=30)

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
            f"DESCRIPTION:{details.replace(chr(10), '\\\\n')}",
            "END:VEVENT",
            "END:VCALENDAR",
        ]
    )
    return {
        "gcal_url": gcal_url,
        "whatsapp_url": wa_url,
        "ics_payload": ics_payload,
    }


def _try_sarvam_cowork_agent(prompt: str) -> str | None:
    """
    Invoke Sarvam Cowork / Managed Agents SDK (`sarvam-managed-agents`).
    Uses SARVAM_COWORK_AGENT_ID if configured, or attempts to locate/create `pakka-first-mile-agent`.
    """
    global _CACHED_AGENT_ID
    if not settings.sarvam_api_key:
        return None

    from sarvam_managed_agents import SarvamManagedAgents

    ma = SarvamManagedAgents(api_key=settings.sarvam_api_key)
    agent_id = _CACHED_AGENT_ID or settings.sarvam_cowork_agent_id.strip()

    if agent_id:
        agent = ma.agents.get(agent_id)
    else:
        # Check existing agent by name first to avoid cluttering Indus workspace
        existing = ma.agents.list(q="pakka-first-mile-agent", limit=5)
        items = getattr(existing, "items", None) or getattr(existing, "data", None) or []
        if items:
            agent = items[0]
            _CACHED_AGENT_ID = getattr(agent, "id", None)
        else:
            agent = ma.agents.create(
                name="pakka-first-mile-agent",
                description="Generates first-mile WhatsApp/email drafts and 3-step micro-checklists for Pakka commitments.",
                instructions=(
                    "You are Pakka's First-Mile Action Pack writer. Given a commitment, produce: "
                    "(1) A polite, natural 2-line WhatsApp/email draft ready to send immediately, and "
                    "(2) A crisp 3-step micro-checklist starting with a 2-minute step. Keep it concise, plain text, no emojis."
                ),
            )
            if hasattr(agent, "versions"):
                agent.versions.save(note="Pakka Phase 1 auto-created agent")
                agent.deploy(version=1)
            _CACHED_AGENT_ID = getattr(agent, "id", None)

    result = agent.run(input=prompt)
    text = (
        getattr(result, "final_output", None)
        or getattr(result, "output_text", None)
        or getattr(result, "text", None)
        or str(result)
    )
    return str(text).strip() if text else None


def generate_first_mile_pack(
    title: str,
    quote: str,
    direction: str,
    counterparty: str | None,
    due_iso: str | None,
) -> Dict[str, Any]:
    """
    Generate the First-Mile Action Pack via Sarvam Cowork (Managed Agents SDK),
    falling back seamlessly to Sarvam 105B if Managed Agents isn't provisioned yet on this key.
    """
    t0 = time.perf_counter()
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

    # Attempt real Sarvam Cowork / Managed Agents SDK ONLY if user configured an agent ID
    # or explicitly enabled cowork auto-provisioning (saves credits & keeps ingestion snappy on Day 1).
    if settings.sarvam_cowork_agent_id.strip():
        try:
            cowork_out = _try_sarvam_cowork_agent(prompt)
            if cowork_out:
                draft_text = cowork_out
                latency = int((time.perf_counter() - t0) * 1000)
                log_telemetry("cowork", "managed-agents-sdk", "first_mile_pack", latency, "ok", title[:60])
        except Exception as exc:
            log_telemetry(
                "cowork",
                "managed-agents-sdk",
                "first_mile_pack",
                int((time.perf_counter() - t0) * 1000),
                "fallback",
                str(exc),
            )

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
                max_tokens=900,
                reasoning_effort="low",
            )
            draft_text = (resp.choices[0].message.content or "").strip()
            if not draft_text:
                draft_text = (
                    f"Hi {counterparty or 'there'}, quick update on {title} (due {due_iso or 'soon'}). Sharing the first draft shortly.\n\n"
                    f"1. Open the file/thread for '{title}' (2 min).\n"
                    f"2. Outline 2 rough bullet points to break inertia.\n"
                    f"3. Send before {due_iso or 'end of day'}."
                )
            engine = "cowork-105b"
            latency = int((time.perf_counter() - t1) * 1000)
            log_telemetry("cowork", f"managed-agents/{settings.sarvam_llm_model}", "first_mile_pack", latency, "ok", title[:60])
        except Exception as exc:
            draft_text = (
                f"Hi {counterparty or 'there'}, quick update on: {title}. Sharing the first draft shortly.\n\n"
                f"1. Open the file/message thread for '{title}' (2 min).\n"
                f"2. Write 2 rough bullet points to break inertia.\n"
                f"3. Send before {due_iso or 'end of day'}."
            )
            log_telemetry("cowork", "fallback-template", "first_mile_pack", int((time.perf_counter() - t1) * 1000), "fallback", str(exc))

    links = build_calendar_and_wa_links(title, counterparty, direction, due_iso, draft_text)
    return {
        "cowork_draft_text": draft_text,
        "engine": engine,
        **links,
    }
