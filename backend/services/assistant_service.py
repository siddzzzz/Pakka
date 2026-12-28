from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from backend.config import get_sarvam_client, settings
from backend.db import Commitment, now_ist
from backend.services.cowork_service import build_calendar_and_wa_links
from backend.services.errors import PARSE_ERRORS, UPSTREAM_ERRORS
from backend.services.telemetry import log_telemetry
from backend.services.translate_service import translate_text
from backend.services.tts_service import synthesize_speech

IST = ZoneInfo(settings.pakka_timezone)
DAY_START_MIN = 8 * 60   # 8:00 AM IST
DAY_END_MIN = 22 * 60    # 10:00 PM IST
DEFAULT_BLOCK_MIN = 60


def _fmt_min(minutes: int) -> str:
    h = (minutes // 60) % 24
    m = minutes % 60
    suffix = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return f"{h12}:{m:02d} {suffix}"


def _load_day_commitments(db: Session, date_str: str) -> List[Dict[str, Any]]:
    rows = (
        db.query(Commitment)
        .filter(Commitment.status.in_(["scheduled", "circuit_broken", "soft_maybe"]))
        .all()
    )
    items: List[Dict[str, Any]] = []
    for c in rows:
        if not c.due_iso:
            continue
        try:
            dt = datetime.fromisoformat(c.due_iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            dt = dt.astimezone(IST)
            if dt.strftime("%Y-%m-%d") == date_str:
                start_min = dt.hour * 60 + dt.minute
                dur_min = max(15, min(720, int(getattr(c, "duration_minutes", None) or DEFAULT_BLOCK_MIN)))
                items.append(
                    {
                        "id": c.id,
                        "title": c.title,
                        "direction": c.direction,
                        "counterparty": c.counterparty,
                        "status": c.status,
                        "due_iso": dt.isoformat(timespec="seconds"),
                        "start_min": start_min,
                        "end_min": min(DAY_END_MIN, start_min + dur_min),
                        "duration_minutes": dur_min,
                        "is_all_day": start_min == 0,
                    }
                )
        except PARSE_ERRORS:
            continue
    items.sort(key=lambda x: x["start_min"])
    return items


def find_free_slots(db: Session, date_str: str, min_slot_min: int = 60) -> List[Dict[str, Any]]:
    """Compute real open IST time windows (8 AM – 10 PM) from SQLite commitments."""
    busy_items = [x for x in _load_day_commitments(db, date_str) if not x["is_all_day"]]
    intervals = sorted((max(DAY_START_MIN, x["start_min"]), min(DAY_END_MIN, x["end_min"])) for x in busy_items)

    merged: List[tuple[int, int]] = []
    for s, e in intervals:
        if e <= s:
            continue
        if not merged or s > merged[-1][1]:
            merged.append((s, e))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))

    free: List[Dict[str, Any]] = []
    cursor = DAY_START_MIN
    for s, e in merged:
        if s - cursor >= min_slot_min:
            free.append(
                {
                    "date": date_str,
                    "start_min": cursor,
                    "end_min": s,
                    "start_iso": f"{date_str}T{cursor // 60:02d}:{cursor % 60:02d}:00+05:30",
                    "label": f"{_fmt_min(cursor)} – {_fmt_min(s)}",
                }
            )
        cursor = max(cursor, e)

    if DAY_END_MIN - cursor >= min_slot_min:
        free.append(
            {
                "date": date_str,
                "start_min": cursor,
                "end_min": DAY_END_MIN,
                "start_iso": f"{date_str}T{cursor // 60:02d}:{cursor % 60:02d}:00+05:30",
                "label": f"{_fmt_min(cursor)} – {_fmt_min(DAY_END_MIN)}",
            }
        )
    return free


def _build_deterministic_schedule_answer(
    today_busy: List[Dict[str, Any]],
    tmrw_busy: List[Dict[str, Any]],
    next_upcoming: Dict[str, Any] | None,
    question: str,
    scope: str | None,
    language_code: str,
) -> str:
    """Guarantee a crisp, honest, polite answer directly from SQLite (even when empty or offline)."""
    q_low = (question or "").lower()
    use_devanagari = language_code == "hi-IN" and any("\u0900" <= ch <= "\u097F" for ch in (question or ""))
    wants_tmrw = scope == "tomorrow" or any(k in q_low for k in ("tomorrow", "tmrw", "kal", "कल"))
    wants_today = scope == "today" or any(k in q_low for k in ("today", "aaj", "आज"))

    def _fmt_entry(x: Dict[str, Any]) -> str:
        t = "All day" if x["is_all_day"] else _fmt_min(x["start_min"])
        return f"{x['title']} ({t})"

    if wants_tmrw and not wants_today:
        if not tmrw_busy:
            if use_devanagari:
                return "जी, कल के लिए आपका कोई task scheduled नहीं है — पूरा दिन बिल्कुल free है।"
            if language_code == "hi-IN":
                return "Ji, kal ke liye aapka koi task scheduled nahi hai — poora din bilkul free hai."
            return "You have nothing scheduled for tomorrow — your whole day is completely free."
        listed = ", ".join(_fmt_entry(x) for x in tmrw_busy[:4])
        extra = f" और {len(tmrw_busy) - 4} और" if (use_devanagari and len(tmrw_busy) > 4) else (f" + {len(tmrw_busy) - 4} more" if len(tmrw_busy) > 4 else "")
        if use_devanagari:
            return f"जी, कल आपका schedule: {listed}{extra}।"
        if language_code == "hi-IN":
            return f"Ji, kal aapka schedule: {listed}{extra}."
        return f"Here is your schedule for tomorrow: {listed}{extra}."

    if wants_today and not wants_tmrw:
        if not today_busy:
            if use_devanagari:
                return "जी, आज के लिए आपका कोई task scheduled नहीं है — आज का दिन बिल्कुल free है।"
            if language_code == "hi-IN":
                return "Ji, aaj ke liye aapka koi task scheduled nahi hai — aaj ka din bilkul free hai."
            return "You have nothing scheduled for today — your day is completely free."
        listed = ", ".join(_fmt_entry(x) for x in today_busy[:4])
        extra = f" और {len(today_busy) - 4} और" if (use_devanagari and len(today_busy) > 4) else (f" + {len(today_busy) - 4} more" if len(today_busy) > 4 else "")
        if use_devanagari:
            return f"जी, आज आपका schedule: {listed}{extra}।"
        if language_code == "hi-IN":
            return f"Ji, aaj aapka schedule: {listed}{extra}."
        return f"Here is your schedule for today: {listed}{extra}."

    if next_upcoming:
        if use_devanagari:
            day_hi = "आज" if next_upcoming["day"] == "Today" else "कल"
            return f"जी, अगला काम {day_hi} {next_upcoming['time']} पर '{next_upcoming['title']}' है।"
        if language_code == "hi-IN":
            return f"Ji, agla kaam {next_upcoming['day']} {next_upcoming['time']} par '{next_upcoming['title']}' hai."
        return f"Up next: '{next_upcoming['title']}' {next_upcoming['day'].lower()} at {next_upcoming['time']}."

    if use_devanagari:
        return "जी, आज और कल कोई task scheduled नहीं है — दोनों दिन बिल्कुल free हैं।"
    if language_code == "hi-IN":
        return "Ji, aaj aur kal koi task scheduled nahi hai — dono din bilkul free hain."
    return "You have nothing scheduled for today or tomorrow — both days are completely free."


def answer_schedule_question(
    db: Session,
    question: str,
    language_code: str = "hi-IN",
    speak: bool = False,
    scope: str | None = None,
) -> Dict[str, Any]:
    """Answer free-time / schedule questions directly from real SQLite commitments."""
    now = now_ist()
    now_min = now.hour * 60 + now.minute
    today_str = now.strftime("%Y-%m-%d")
    tmrw_str = (now + timedelta(days=1)).strftime("%Y-%m-%d")

    today_busy = _load_day_commitments(db, today_str)
    tmrw_busy = _load_day_commitments(db, tmrw_str)
    today_free = find_free_slots(db, today_str)
    tmrw_free = find_free_slots(db, tmrw_str)

    # Identify the single next upcoming commitment after current IST time
    next_upcoming = None
    for x in today_busy:
        if not x["is_all_day"] and x["start_min"] >= now_min - 15:
            next_upcoming = {"day": "Today", "title": x["title"], "time": _fmt_min(x["start_min"]), "counterparty": x["counterparty"]}
            break
    if not next_upcoming:
        for x in tmrw_busy:
            if not x["is_all_day"]:
                next_upcoming = {"day": "Tomorrow", "title": x["title"], "time": _fmt_min(x["start_min"]), "counterparty": x["counterparty"]}
                break

    def _bucket_items(items: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, str]]]:
        buckets: Dict[str, List[Dict[str, str]]] = {"morning": [], "afternoon": [], "evening": [], "night": []}
        for x in items:
            if x["is_all_day"]:
                continue
            h = x["start_min"] // 60
            entry = {"title": x["title"], "time": _fmt_min(x["start_min"])}
            if h < 12:
                buckets["morning"].append(entry)
            elif h < 17:
                buckets["afternoon"].append(entry)
            elif h < 20:
                buckets["evening"].append(entry)
            else:
                buckets["night"].append(entry)
        return buckets

    context = {
        "now_ist": now.isoformat(timespec="seconds"),
        "next_upcoming": next_upcoming,
        "today": {
            "date": today_str,
            "busy": [{"title": x["title"], "time": _fmt_min(x["start_min"]) if not x["is_all_day"] else "All day"} for x in today_busy],
            "by_time_of_day": _bucket_items(today_busy),
            "free_slots": [s["label"] for s in today_free],
        },
        "tomorrow": {
            "date": tmrw_str,
            "busy": [{"title": x["title"], "time": _fmt_min(x["start_min"]) if not x["is_all_day"] else "All day"} for x in tmrw_busy],
            "by_time_of_day": _bucket_items(tmrw_busy),
            "free_slots": [s["label"] for s in tmrw_free],
        },
    }

    t0 = time.perf_counter()
    has_devanagari = any("\u0900" <= ch <= "\u097F" for ch in (question or ""))
    style = (
        "Answer in polite, respectful Devanagari HINDI using 'आप' (NEVER 'तू'/'तुम'/'करो'/'यार')."
        if (language_code == "hi-IN" and has_devanagari)
        else (
            "Answer in polite, respectful Roman HINGLISH using 'aap' (NEVER 'tu'/'tum'/'karo'/'yaar')."
            if language_code == "hi-IN"
            else "Answer in warm, polite, respectful Indian English."
        )
    )
    fallback_answer = _build_deterministic_schedule_answer(
        today_busy, tmrw_busy, next_upcoming, question, scope, language_code
    )
    client = None
    if settings.sarvam_api_key:
        try:
            client = get_sarvam_client()
        except RuntimeError:
            client = None

    if client is None:
        answer = fallback_answer
    else:
        try:
            resp = client.chat.completions(
                model=settings.sarvam_llm_model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are Mochi, the polite companion avatar inside Pakka. If asked your name, say you are Mochi (inside Pakka). Use ONLY the provided real schedule data. "
                            "CRITICAL: Directly list the actual items & times (do NOT say 'let me check' or 'मैं देख लेता हूँ'). "
                            "NEVER mention raw JSON field names like 'next_upcoming', 'busy', or 'soft_maybe' in your reply. "
                            "When requested scope is 'tomorrow' (or user asks about tomorrow/कल), talk ONLY about tomorrow's items (skip today's). "
                            "If the requested day's `busy` list is empty, clearly say nothing is scheduled and the day is completely free. "
                            "Only lead with the next upcoming item when the user asks what is upcoming / next / agla kaam. "
                            "Label tentative/soft_maybe items naturally as tentative/maybe (never the word 'soft_maybe'). "
                            f"Keep the answer natural and concise (1-2 short sentences, plain text, no markdown, no emojis). {style}"
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Requested scope: {scope or 'auto'}\nSchedule data: {json.dumps(context, ensure_ascii=False)}\nUser question: {question}",
                    },
                ],
                temperature=0.2,
                max_tokens=220,
            )
            answer = (resp.choices[0].message.content or "").strip() or fallback_answer
            latency = int((time.perf_counter() - t0) * 1000)
            log_telemetry("sarvam_105b", settings.sarvam_llm_model, "assistant_schedule_qa", latency, "ok", question[:60])
        except UPSTREAM_ERRORS as exc:
            answer = fallback_answer
            log_telemetry("sarvam_105b", settings.sarvam_llm_model, "assistant_schedule_qa", int((time.perf_counter() - t0) * 1000), "degraded", str(exc))

    audio_b64 = None
    audio_fmt = "wav"
    if speak and answer:
        tts_text = answer
        if language_code not in ("hi-IN", "en-IN"):
            tts_text = translate_text(answer, target_language_code=language_code)["translated_text"]
        tts = synthesize_speech(tts_text, language_code=language_code)
        audio_b64 = tts.get("audio_base64")
        audio_fmt = tts.get("format", "wav")

    return {
        "question": question,
        "answer": answer,
        "today_free_slots": today_free[:4],
        "tomorrow_free_slots": tmrw_free[:4],
        "audio_base64": audio_b64,
        "audio_format": audio_fmt,
    }


def resolve_commitment_conflict(
    db: Session,
    commitment_id: str,
    target_language_code: str = "hi-IN",
) -> Dict[str, Any]:
    """
    One-Tap Smart Conflict Resolver:
    Finds the best open IST slot on that day, moves the commitment, clears collisions on both
    cards, regenerates GCal/.ics/WhatsApp links, and drafts a polite reschedule message.
    """
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise ValueError("Commitment not found")

    old_due_iso = c.due_iso
    if old_due_iso:
        old_dt = datetime.fromisoformat(old_due_iso)
        if old_dt.tzinfo is None:
            old_dt = old_dt.replace(tzinfo=IST)
        old_dt = old_dt.astimezone(IST)
    else:
        old_dt = now_ist() + timedelta(hours=2)

    date_str = old_dt.strftime("%Y-%m-%d")
    old_start_min = old_dt.hour * 60 + old_dt.minute
    free_slots = find_free_slots(db, date_str, min_slot_min=60)

    # Pick the closest open 1-hour slot after old_start_min (or first free slot that day)
    chosen_iso = None
    chosen_label = ""
    for slot in free_slots:
        if slot["start_min"] >= old_start_min + 60:
            chosen_iso = slot["start_iso"]
            chosen_label = _fmt_min(slot["start_min"])
            break
    if not chosen_iso and free_slots:
        chosen_iso = free_slots[0]["start_iso"]
        chosen_label = _fmt_min(free_slots[0]["start_min"])
    if not chosen_iso:
        # Next day 10 AM IST when today is completely booked
        next_date = (old_dt + timedelta(days=1)).strftime("%Y-%m-%d")
        chosen_iso = f"{next_date}T10:00:00+05:30"
        chosen_label = f"{next_date} 10:00 AM"

    # Draft a polite reschedule message with Sarvam 105B
    t0 = time.perf_counter()
    partner = db.query(Commitment).filter(Commitment.id == c.collision_with_id).first() if c.collision_with_id else None
    partner_title = partner.title if partner else "another commitment"
    cp = c.counterparty or "there"
    reschedule_note = f"Hey {cp}, I have a clash with {partner_title} at {_fmt_min(old_start_min)}. Can we move '{c.title}' to {chosen_label} IST?"

    try:
        client = get_sarvam_client()
        resp = client.chat.completions(
            model=settings.sarvam_llm_model,
            messages=[
                {
                    "role": "system",
                    "content": "Write ONE polite, concise WhatsApp reschedule message (1-2 sentences, plain text, no emojis) ready to send.",
                },
                {
                    "role": "user",
                    "content": f"Moving '{c.title}' with {cp} from {_fmt_min(old_start_min)} to {chosen_label} IST due to overlap with '{partner_title}'.",
                },
            ],
            temperature=0.3,
            max_tokens=140,
        )
        candidate = (resp.choices[0].message.content or "").strip()
        if candidate:
            reschedule_note = candidate
        log_telemetry("sarvam_105b", settings.sarvam_llm_model, "resolve_conflict_draft", int((time.perf_counter() - t0) * 1000), "ok", f"{c.title} -> {chosen_label}")
    except UPSTREAM_ERRORS as exc:
        log_telemetry("sarvam_105b", settings.sarvam_llm_model, "resolve_conflict_draft", int((time.perf_counter() - t0) * 1000), "degraded", str(exc))

    localized_note = None
    if target_language_code and target_language_code != "en-IN":
        tr = translate_text(reschedule_note, target_language_code=target_language_code)
        localized_note = tr.get("translated_text")

    # Clear collision on partner(s) pointing to this commitment
    old_partners = db.query(Commitment).filter(Commitment.collision_with_id == c.id).all()
    for p in old_partners:
        p.collision_with_id = None
    if partner and partner.collision_with_id == c.id:
        partner.collision_with_id = None

    c.due_iso = chosen_iso
    c.collision_with_id = None
    c.cowork_draft_text = reschedule_note
    if localized_note:
        c.cowork_draft_localized = localized_note
        c.localized_lang = target_language_code

    links = build_calendar_and_wa_links(c.title, c.counterparty, c.direction, c.due_iso, reschedule_note)
    c.gcal_url = links["gcal_url"]
    c.whatsapp_url = links["whatsapp_url"]
    c.ics_payload = links["ics_payload"]
    db.commit()
    db.refresh(c)

    # Check if any other commitment still overlaps the old partner
    if partner:
        still_other = (
            db.query(Commitment)
            .filter(Commitment.id != partner.id, Commitment.collision_with_id == partner.id)
            .first()
        )
        if still_other:
            partner.collision_with_id = still_other.id
            db.commit()

    return {
        "old_due_iso": old_due_iso,
        "new_due_iso": chosen_iso,
        "new_time_label": chosen_label,
        "reschedule_note": reschedule_note,
        "localized_note": localized_note,
        "free_slots_considered": free_slots[:5],
        "commitment": c,
    }
