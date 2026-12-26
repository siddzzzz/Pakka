from __future__ import annotations

from datetime import datetime, timedelta
import json
import re
import time
from typing import Any, Dict, List

from backend.config import get_sarvam_client, settings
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
        "11. IST times (+05:30): aaj/आज=same day, kal/कल=+1 day, parso/परसों=+2 days. Use exact spoken clock times "
        "('11 बजे सुबह'->11:00, '6:00 बजे शाम'->18:00, '3 बजे'->15:00).\n\n"
        "12. Important Notes (non-schedule memory): If the speech contains genuinely useful facts worth remembering "
        "(phone numbers, Wi-Fi passwords, doctor advice, preferences, specs, addresses, decisions) that are NOT a calendar task, "
        "add them to `notes[]` with keys `title`, `content`, `category` ('contact'|'health'|'preference'|'reference'|'idea'|'general').\n"
        "13. Active Clarification: If a task/request is missing a critical detail (what, where, when/time, who, which company/role, or amount), "
        "set `clarification_question` to ONE short, friendly question asking ONLY for the missing detail(s) (e.g. 'Kal kis time call karna hai?' or 'Which company and role is this interview for?'). Otherwise null.\n\n"
        "Return STRICT JSON ONLY with keys `conversation_type` ('commitment'|'filler'|'chatter'|'question'|'note'), "
        "`items` (array of objects with keys: "
        "`title`, `quote`, `direction` ('outbound'|'inbound'), `counterparty`, `due_iso` (ISO+05:30 or null), "
        "`matched_existing_id` (id or null), `is_update` (bool), `is_reschedule` (bool), `collision_with_id` (id or null)), "
        "`notes` (array of objects with keys: `title`, `content`, `category`), and "
        "`clarification_question` (short string or null)."
    )

    try:
        _now_dt = datetime.fromisoformat(now_ist_iso)
    except Exception:
        _now_dt = datetime.now()
    today_str = _now_dt.strftime("%Y-%m-%d")
    tmrw_str = (_now_dt + timedelta(days=1)).strftime("%Y-%m-%d")
    parso_str = (_now_dt + timedelta(days=2)).strftime("%Y-%m-%d")

    prev_block = f'Previous chunk context (last 60s): "{recent_context}"\n' if recent_context else ""
    user_prompt = (
        f"Current IST time: {now_ist_iso}\n"
        f"Date lookup: aaj/आज/today = {today_str} | kal/कल/tomorrow = {tmrw_str} | parso/परसों = {parso_str}\n"
        f"{prev_block}"
        f"Open commitments: {json.dumps(open_summary, ensure_ascii=False)}\n"
        f'Transcript: "{transcript}"\n\n'
        'Return STRICT JSON: {"conversation_type": "commitment"|"filler"|"chatter", "items": [...]}.'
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
            "clarification_question": clarification_q,
        }
    except Exception as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("sarvam_105b", settings.sarvam_llm_model, "extract_commitments", latency, "error", str(exc))
        return {
            "conversation_type": "chatter",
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
    except Exception as exc:
        log_telemetry("sarvam_105b", settings.sarvam_llm_model, "force_extract_safety_net", int((time.perf_counter() - t0) * 1000), "error", str(exc))
        return []


def generate_debrief_script(
    stats: Dict[str, int],
    outbound: List[Dict[str, Any]],
    inbound: List[Dict[str, Any]],
    language_code: str = "hi-IN",
) -> Dict[str, str]:
    """Synthesize structured 9 PM IST markdown debrief + crisp spoken script."""
    t0 = time.perf_counter()
    client = get_sarvam_client()

    system_prompt = (
        "You are Pakka's crisp 9 PM IST nightly debrief writer. "
        "Return STRICT JSON ONLY with keys:\n"
        '{"summary_markdown": "...", "spoken_script": "..."}\n'
        "- summary_markdown: short structured markdown with sections: "
        "1. Locked Outbound, 2. Owed to You (Inbound), 3. Polite Fillers Filtered, 4. Collisions / Deferral Watch.\n"
        "- spoken_script: 2-4 natural spoken sentences (max 380 characters), warm and direct, NO markdown or emojis. "
        f"Write spoken_script naturally in { 'Hinglish (simple English+Hindi)' if language_code == 'hi-IN' else 'clear simple English' } "
        "(it will be translated if another Indian language is selected)."
    )

    payload = {
        "stats": stats,
        "outbound": [{"title": c["title"], "due_iso": c.get("due_iso"), "deferral_count": c.get("deferral_count", 0)} for c in outbound[:8]],
        "inbound": [{"title": c["title"], "counterparty": c.get("counterparty"), "due_iso": c.get("due_iso")} for c in inbound[:8]],
    }

    payload_text = (
        f"Stats: locked={stats['locked']}, inbound={stats['inbound']}, fillers_blocked={stats['fillers_blocked']}, collisions={stats['collisions']}\n"
        f"Outbound tasks: {json.dumps(payload['outbound'], ensure_ascii=False)}\n"
        f"Inbound owed to user: {json.dumps(payload['inbound'], ensure_ascii=False)}\n\n"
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
        md = parsed.get("summary_markdown") or _fallback_debrief_md(stats, outbound, inbound)
        script = parsed.get("spoken_script") or (
            f"Aaj {stats['locked']} pakka tasks lock hue, {stats['inbound']} promises dusron se due hain, "
            f"aur {stats['fillers_blocked']} polite fillers filter ho gaye."
        )
        return {"summary_markdown": md, "spoken_script": script[:450]}
    except Exception as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("sarvam_105b", settings.sarvam_llm_model, "generate_debrief", latency, "fallback", str(exc))
        return {
            "summary_markdown": _fallback_debrief_md(stats, outbound, inbound),
            "spoken_script": (
                f"Tonight's Pakka debrief: {stats['locked']} commitments locked, {stats['inbound']} owed to you, "
                f"{stats['fillers_blocked']} polite fillers filtered, and {stats['collisions']} collisions flagged."
            ),
        }


def _fallback_debrief_md(
    stats: Dict[str, int],
    outbound: List[Dict[str, Any]],
    inbound: List[Dict[str, Any]],
) -> str:
    out_lines = [f"- {c['title']} ({c.get('due_iso') or 'TBD'})" for c in outbound[:6]] or ["- None locked yet."]
    in_lines = [f"- {c['title']} — {c.get('counterparty') or 'Unknown'}" for c in inbound[:6]] or ["- None pending."]
    return (
        "## 1. Locked Outbound\n" + "\n".join(out_lines)
        + "\n\n## 2. Owed to You (Inbound)\n" + "\n".join(in_lines)
        + f"\n\n## 3. Polite Fillers Filtered\n- {stats['fillers_blocked']} dropped automatically by Sarvam Prism."
        + f"\n\n## 4. Collisions / Deferral Watch\n- {stats['collisions']} schedule collisions detected."
    )
