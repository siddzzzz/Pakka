from __future__ import annotations

from datetime import datetime, timedelta
import json
import re
import time
from typing import Any, Dict, List

from backend.config import get_sarvam_client, settings
from backend.services.errors import PARSE_ERRORS, UPSTREAM_ERRORS
from backend.services.telemetry import log_telemetry


def _parse_json_safely(raw: str) -> Dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
    return {}


def _format_numbered_sentences(text: str) -> str:
    """
    Split long rambling multi-person transcripts into numbered lines so timings
    buried in the middle of chatter are never skipped or bled across unrelated plans.
    """
    clean = (text or "").strip()
    if len(clean) < 160:
        return clean
    parts = [p.strip() for p in re.split(r"(?<=[.!?।])\s+|\s*;\s*|\n+", clean) if p.strip()]
    if len(parts) <= 1:
    # For unpunctuated STT blobs: break softly on Hinglish pivot words
        parts = [p.strip() for p in re.split(r"\b(?=(?:actually|wait|waise|aur\s+haan|also|baad\s+mein|chalo|okay\s+then|accha\s+suno)\b)", clean, flags=re.IGNORECASE) if p.strip()]
    if len(parts) <= 1:
        return clean
    return "\n".join(f"[{i}] {p}" for i, p in enumerate(parts, start=1))


def extract_commitments(
    transcript: str,
    now_ist_iso: str,
    open_commitments: List[Dict[str, Any]],
    recent_context: str = "",
) -> Dict[str, Any]:
    """
    Use Sarvam 105B to scan every sentence of a Hinglish, Devanagari, English, or regional transcript,
    extract ALL distinct commitments/events/reminders (even inside long rambling speeches),
    stitch split speech chunks using `recent_context`, resolve exact IST times,
    match existing tasks for deferrals, and flag schedule collisions.
    """
    t0 = time.perf_counter()
    client = get_sarvam_client()

    open_summary = [
        {
            "id": c["id"],
            "title": c["title"],
            "direction": c["direction"],
            "counterparty": c.get("counterparty"),
            "due_iso": c.get("due_iso"),
            "deferral_count": c.get("deferral_count", 0),
        }
        for c in open_commitments[:20]
    ]

    system_prompt = (
        "Extract EVERY distinct actionable task, payment, call, visit, meeting, or reminder from Indian ambient speech "
        "(Devanagari Hindi, Hinglish, English, regional languages). Ignore casual chatter.\n\n"
        "RULES:\n"
        "1. Multi-item extraction: If a speech contains 2, 3, or 4 separate commitments/events, emit ALL of them as separate objects in `items[]`.\n"
        "1b. Multi-person & family plans: Concrete casual plans agreed with family/friends/sister/roommates "
        "(e.g. 'let's have dinner at 7', 'chalo 7 baje dinner karte hain', 'we'll go shopping at 5 PM', 'movie at 8 tonight') "
        "ARE real commitments — extract them with `direction: 'outbound'` and exact IST time.\n"
        "2. Dangling fragment guard: If the VERY END of `Transcript` is an incomplete half-sentence with a time but NO action/object "
        "(e.g. 'आज तो मुझे 6:00 बजे तक शाम के।'), SKIP it — do NOT invent vague titles like 'Send something by 6 PM'. The next chunk will complete it.\n"
        "3. Cross-chunk stitching & `is_update`: If `Previous chunk context` ends with a time phrase (like 'आज तो मुझे 6:00 बजे तक शाम के।') "
        "and `Transcript` starts with the action/recipient (like 'रोहन को अपना rent भी भेजना है।'), "
        "combine the time from `Previous chunk context` with the action in `Transcript` so `due_iso` is `2026-12-25T18:00:00+05:30`. "
        "If an incomplete matching item is already in `Open commitments`, set `matched_existing_id` to its ID and `is_update: true`.\n"
        "4. Tight `quote`: Set `quote` to ONLY the commitment sentence/clause (no surrounding small talk) so Prism scores it accurately.\n"
        "5. Polite filler: If a phrase only sounds like a vague promise (e.g. 'haan yaar pakka kabhi milte hain'), emit it with `conversation_type: 'filler'`.\n"
        "6. Direction accuracy: `outbound` = ANY task, project, payment, call, exam, or chore the speaker (or household) must do "
        "(e.g. 'Finish college project', 'Send rent', 'Call Abhinav', 'Cook dinner'). "
        "`inbound` = ONLY when someone else promised to send/deliver/visit (e.g. 'Priya will send receipt', 'Tailor coming at 1 PM').\n"
        "7. No duplicate sub-reminders: If one sentence mentions an event plus 'be ready for it' (e.g. 'tailor coming at 1 PM, ready rehna'), "
        "emit ONE consolidated item ('Tailor visit at 1 PM') instead of two identical-time items.\n"
        "8. Schedule question (Assistant mode): If the user is ASKING about their schedule or free time "
        "(e.g. 'Kal mera kaunsa time free hai?', 'When am I free tomorrow?', 'What do I have today?'), "
        "return `{\"conversation_type\": \"question\", \"items\": []}`.\n"
        "9. Conversational reschedule: If the user says they want to move/change an existing task's time "
        "(e.g. 'yaar kal toh 6 baje yeh hoga, chalo 7 kar lunga', 'move tailor to 3 PM', 'Abhinav ko 4 baje call kar lunga'), "
        "find the best matching task in `Open commitments`, set `matched_existing_id` to its ID, set `is_reschedule: true`, "
        "and resolve the NEW IST `due_iso`.\n"
        "10. Pure chatter: Return `{\"conversation_type\": \"chatter\", \"items\": []}` ONLY if zero sentences have any task, payment, call, visit, reminder, question, or promise-like filler.\n"
        "11. IST times & Indian time-of-day slots (+05:30): aaj/आज=same day, kal/कल=+1 day, parso/परसों=+2 days. "
        "Use exact spoken clock times first ('dinner at 7'->19:00, '11 बजे सुबह'->11:00, '6:00 बजे शाम'->18:00, '3 बजे'->15:00). "
        "When NO clock number is given, map Indian time-of-day words to natural slots: "
        "subah/morning/सुबह -> 09:00, dopahar/afternoon/दोपहर -> 14:00, shaam/evening/शाम -> 18:00, raat/night/रात/dinner/डिनर -> 21:00. "
        "If neither a clock time nor time-of-day word is mentioned, set `due_iso` to that date at `00:00:00+05:30` (or null).\n\n"
        "12. Important Notes (non-schedule memory): If the speech contains genuinely useful facts worth remembering "
        "(phone numbers, Wi-Fi passwords, doctor advice, preferences, specs, addresses, decisions) that are NOT a calendar task, "
        "add them to `notes[]` with keys `title`, `content`, `category` ('contact'|'health'|'preference'|'reference'|'idea'|'general').\n"
        "13. Silent by default (`clarification_question`): Do NOT interrupt casual conversations, phone calls, or self-talk with 'kab/kaha' questions. "
        "Set `clarification_question` to null unless the speaker explicitly addressed Pakka and asked for help.\n"
        "14. Addressee (`addressed_to_pakka`): Set `addressed_to_pakka` true ONLY if the speaker is directly talking to Pakka "
        "(e.g. 'Hey Pakka...', 'Pakka, what is free tomorrow?', 'Pakka prepare my interview doc') — NOT casual chatter with a sister, friend, or phone call.\n"
        "15. Long multi-person conversations (time anchoring & latest-time-wins): "
        "Scan EVERY numbered line `[1]`, `[2]`, ... so no time buried in the middle of chatter is missed. "
        "Bind each clock time or time-of-day STRICTLY to the task in its own clause — never bleed a time from one plan onto another. "
        "If a later line revises an earlier plan's time (e.g. [2] 'dinner at 7' ... [8] 'actually let's make it 8:30'), "
        "emit ONE item using the LATEST agreed time (20:30), or set `matched_existing_id` + `is_reschedule: true` if that plan is already in Open commitments. "
        "Include ONLY the relevant clause(s) with the final time inside `quote`.\n"
        "16. Clashes must ALWAYS both be scheduled: Two DIFFERENT tasks at the same clock time "
        "(e.g. 'Dentist at 10 AM' and 'Pay electricity bill at 10 AM') are a COLLISION — NEVER merge them using `matched_existing_id`! "
        "Emit the new task with `matched_existing_id: null` so BOTH appear on the Calendar side-by-side. "
        "Only set `matched_existing_id` when clearly referring to the exact same task.\n"
        "17. Time RANGES & DURATION (CRITICAL): When speech specifies a span/range for ONE activity "
        "(e.g. 'shopping from 11 to 2', '11 से 2 बजे तक shopping', '11 se 2 baje tak rahungi', 'meeting for 2 hours'), "
        "emit **ONE** item (NEVER two separate items at 11 and 2!) with `due_iso` at the START (11:00), "
        "`end_iso` at the END (14:00), and `duration_minutes` (180). Smart AM/PM: '11 to 2' -> 11:00 to 14:00 (180 min).\n\n"
        "Return STRICT JSON ONLY with keys `conversation_type` ('commitment'|'filler'|'chatter'|'question'|'note'), "
        "`addressed_to_pakka` (bool), "
        "`items` (array of objects with keys: "
        "`title`, `quote`, `direction` ('outbound'|'inbound'), `counterparty`, `due_iso` (ISO+05:30 or null), "
        "`end_iso` (ISO+05:30 or null), `duration_minutes` (int, default 60), "
        "`matched_existing_id` (id or null), `is_update` (bool), `is_reschedule` (bool), `collision_with_id` (id or null)), "
        "`notes` (array of objects with keys: `title`, `content`, `category`), and "
        "`clarification_question` (short string or null)."
    )

    try:
        _now_dt = datetime.fromisoformat(now_ist_iso)
    except PARSE_ERRORS:
        _now_dt = datetime.now()
    today_str = _now_dt.strftime("%Y-%m-%d")
    tmrw_str = (_now_dt + timedelta(days=1)).strftime("%Y-%m-%d")
    parso_str = (_now_dt + timedelta(days=2)).strftime("%Y-%m-%d")

    formatted_transcript = _format_numbered_sentences(transcript)
    prev_block = f'Recent conversation window (last 3 min, chronological):\n{recent_context}\n\n' if recent_context else ""
    user_prompt = (
        f"Current IST time: {now_ist_iso}\n"
        f"Date lookup: aaj/आज/today = {today_str} | kal/कल/tomorrow = {tmrw_str} | parso/परसों = {parso_str}\n"
        f"{prev_block}"
        f"Open commitments: {json.dumps(open_summary, ensure_ascii=False)}\n"
        f"Transcript:\n{formatted_transcript}\n\n"
        'Return STRICT JSON: {"conversation_type": "commitment"|"filler"|"chatter"|"question"|"note", "addressed_to_pakka": bool, "items": [...], "notes": [...], "clarification_question": null}.'
    )

    try:
        resp = client.chat.completions(
            model=settings.sarvam_llm_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
            max_tokens=1500,
        )
        content = resp.choices[0].message.content or "{}"
        parsed = _parse_json_safely(content)
        items = parsed.get("items")
        if not isinstance(items, list):
            if isinstance(parsed.get("commitments"), list):
                items = parsed["commitments"]
            elif parsed.get("title"):
                items = [parsed]
            else:
                items = []
        conv_type = str(parsed.get("conversation_type") or ("commitment" if items else "chatter")).lower()
        notes = parsed.get("notes") if isinstance(parsed.get("notes"), list) else []
        clarification_q = parsed.get("clarification_question")
        if not isinstance(clarification_q, str) or not clarification_q.strip():
            clarification_q = None
        else:
            clarification_q = clarification_q.strip()
        if conv_type not in ("commitment", "filler", "chatter", "question", "note"):
            conv_type = "commitment" if items else ("note" if notes else "chatter")
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("sarvam_105b", settings.sarvam_llm_model, "extract_commitments", latency, "ok", f"{conv_type}: {len(items)} items, {len(notes)} notes")
        return {
            "items": items,
            "notes": notes,
            "conversation_type": conv_type,
            "addressed_to_pakka": bool(parsed.get("addressed_to_pakka", False)),
            "clarification_question": clarification_q,
        }
    except UPSTREAM_ERRORS as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("sarvam_105b", settings.sarvam_llm_model, "extract_commitments", latency, "error", str(exc))
        return {
            "conversation_type": "chatter",
            "addressed_to_pakka": False,
            "items": [],
            "notes": [],
            "clarification_question": None,
        }


def force_extract_commitments(
    transcript: str,
    now_ist_iso: str,
    open_commitments: List[Dict[str, Any]],
    recent_context: str = "",
) -> List[Dict[str, Any]]:
    """
    Safety-net second pass invoked ONLY when initial extraction returned 0 items
    while Sarvam Prism independently scored hard >= 0.45.
    """
    t0 = time.perf_counter()
    client = get_sarvam_client()
    prev_block = f'Previous chunk context: "{recent_context}"\n' if recent_context else ""
    prompt = (
        f"Current IST time: {now_ist_iso}\n"
        f"{prev_block}"
        f'Transcript: "{transcript}"\n\n'
        "Sarvam Prism detected real task/commitment intent in this speech. "
        "Extract the concrete action(s), payment(s), call(s), visit(s), or reminder(s) with exact IST due_iso (+05:30). "
        'Return STRICT JSON ONLY: {"items": [{"title": "...", "quote": "...", "direction": "outbound"|"inbound", "counterparty": "...", "due_iso": "...|null", "matched_existing_id": null, "is_reschedule": false, "collision_with_id": null}]}'
    )
    try:
        resp = client.chat.completions(
            model=settings.sarvam_llm_model,
            messages=[
                {
                    "role": "system",
                    "content": "You recover actionable tasks/commitments from Indian Devanagari/Hinglish speech. Return STRICT JSON with key 'items'.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            max_tokens=1200,
        )
        parsed = _parse_json_safely(resp.choices[0].message.content or "{}")
        items = parsed.get("items") if isinstance(parsed.get("items"), list) else []
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("sarvam_105b", settings.sarvam_llm_model, "force_extract_safety_net", latency, "ok", f"{len(items)} items")
        return items
    except UPSTREAM_ERRORS as exc:
        log_telemetry("sarvam_105b", settings.sarvam_llm_model, "force_extract_safety_net", int((time.perf_counter() - t0) * 1000), "error", str(exc))
        return []


def generate_debrief_script(
    stats: Dict[str, int],
    outbound: List[Dict[str, Any]],
    inbound: List[Dict[str, Any]],
    language_code: str = "hi-IN",
    tomorrow_needs_time: List[Dict[str, Any]] | None = None,
) -> Dict[str, str]:
    """Synthesize structured 9 PM IST markdown debrief + crisp spoken script."""
    t0 = time.perf_counter()
    client = get_sarvam_client()
    needs_time = tomorrow_needs_time or []

    system_prompt = (
        "You are Pakka's crisp 9 PM IST nightly debrief writer. "
        "Return STRICT JSON ONLY with keys:\n"
        '{"summary_markdown": "...", "spoken_script": "..."}\n'
        "- summary_markdown: short structured markdown with sections: "
        "1. Locked Outbound, 2. Owed to You (Inbound), 3. Polite Fillers Filtered, 4. Collisions / Deferral Watch, "
        "5. Tomorrow — Needs a Time Slot (list items missing a clock time so the user can slot them cleanly tomorrow).\n"
        "- spoken_script: 2-4 natural spoken sentences (max 380 characters), warm and direct, NO markdown or emojis. "
        "If there are items in Tomorrow — Needs a Time Slot, briefly mention how many need a time tomorrow. "
        f"Write spoken_script naturally in { 'Hinglish (simple English+Hindi)' if language_code == 'hi-IN' else 'clear simple English' } "
        "(it will be translated if another Indian language is selected)."
    )

    payload = {
        "stats": stats,
        "outbound": [{"title": c["title"], "due_iso": c.get("due_iso"), "deferral_count": c.get("deferral_count", 0)} for c in outbound[:8]],
        "inbound": [{"title": c["title"], "counterparty": c.get("counterparty"), "due_iso": c.get("due_iso")} for c in inbound[:8]],
        "tomorrow_needs_time": [{"title": c["title"], "due_iso": c.get("due_iso")} for c in needs_time[:8]],
    }

    payload_text = (
        f"Stats: locked={stats['locked']}, inbound={stats['inbound']}, fillers_blocked={stats['fillers_blocked']}, "
        f"collisions={stats['collisions']}, tomorrow_needs_time={len(needs_time)}\n"
        f"Outbound tasks: {json.dumps(payload['outbound'], ensure_ascii=False)}\n"
        f"Inbound owed to user: {json.dumps(payload['inbound'], ensure_ascii=False)}\n"
        f"Tomorrow items needing a specific time: {json.dumps(payload['tomorrow_needs_time'], ensure_ascii=False)}\n\n"
        'Return JSON with keys "summary_markdown" and "spoken_script".'
    )

    try:
        resp = client.chat.completions(
            model=settings.sarvam_llm_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": payload_text},
            ],
            temperature=0.3,
            max_tokens=900,
        )
        parsed = _parse_json_safely(resp.choices[0].message.content or "{}")
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("sarvam_105b", settings.sarvam_llm_model, "generate_debrief", latency, "ok", language_code)
        md = parsed.get("summary_markdown") or _format_debrief_md(stats, outbound, inbound, needs_time)
        script = parsed.get("spoken_script") or (
            f"Aaj {stats['locked']} pakka tasks lock hue, {stats['inbound']} promises dusron se due hain, "
            f"aur {stats['fillers_blocked']} polite fillers filter ho gaye."
            + (f" Kal ke {len(needs_time)} tasks ko time slot chahiye." if needs_time else "")
        )
        return {"summary_markdown": md, "spoken_script": script[:450]}
    except UPSTREAM_ERRORS as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("sarvam_105b", settings.sarvam_llm_model, "generate_debrief", latency, "degraded", str(exc))
        return {
            "summary_markdown": _format_debrief_md(stats, outbound, inbound, needs_time),
            "spoken_script": (
                f"Tonight's Pakka debrief: {stats['locked']} commitments locked, {stats['inbound']} owed to you, "
                f"{stats['fillers_blocked']} polite fillers filtered, and {stats['collisions']} collisions flagged."
                + (f" {len(needs_time)} items for tomorrow still need a time slot." if needs_time else "")
            ),
        }


def _format_debrief_md(
    stats: Dict[str, int],
    outbound: List[Dict[str, Any]],
    inbound: List[Dict[str, Any]],
    tomorrow_needs_time: List[Dict[str, Any]] | None = None,
) -> str:
    out_lines = [f"- {c['title']} ({c.get('due_iso') or 'TBD'})" for c in outbound[:6]] or ["- None locked yet."]
    in_lines = [f"- {c['title']} — {c.get('counterparty') or 'Unknown'}" for c in inbound[:6]] or ["- None pending."]
    tmrw_lines = [f"- {c['title']}" for c in (tomorrow_needs_time or [])[:6]] or ["- All tomorrow items have time slots."]
    return (
        "## 1. Locked Outbound\n" + "\n".join(out_lines)
        + "\n\n## 2. Owed to You (Inbound)\n" + "\n".join(in_lines)
        + f"\n\n## 3. Polite Fillers Filtered\n- {stats['fillers_blocked']} dropped automatically by Sarvam Prism."
        + f"\n\n## 4. Collisions / Deferral Watch\n- {stats['collisions']} schedule collisions detected."
        + "\n\n## 5. Tomorrow — Needs a Time Slot\n" + "\n".join(tmrw_lines)
    )
