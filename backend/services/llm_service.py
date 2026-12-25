from __future__ import annotations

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
        "You are Pakka's precision commitment extraction engine for Indian ambient speech "
        "(Devanagari Hindi, Hinglish, English, and regional languages). "
        "Long microphone recordings often mix small talk with real tasks.\n\n"
        "SCAN EVERY SINGLE SENTENCE carefully:\n"
        "1. Extract EVERY distinct task, payment, call, visit, meeting, reminder, deadline, or event "
        "into `items[]` as separate objects — even if surrounded by traffic talk, 'bye bye', 'chalo theek hai', or 'dekha jayega'.\n"
        "   Example (Devanagari/Hinglish): 'यार आज traffic था। कल मैं तुझे 11 बजे सुबह call करता हूँ। bye। मुझे 6 बजे तक Rohan को rent भेजना है। कल uncle घर आने वाले हैं।'\n"
        "   -> Extract 3 separate items: (1) 'Call friend' tomorrow 11:00+05:30, (2) 'Send rent money to Rohan' today 18:00+05:30, (3) 'Uncle visiting home' tomorrow.\n"
        "2. Use `Previous chunk context` ONLY when the current transcript references something split across the previous recording chunk "
        "(e.g., 'शाम के 3 बजे उसको याद रखना' refers to 'कल uncle आने वाले हैं' -> title 'Uncle visiting home reminder', due tomorrow 15:00+05:30).\n"
        "3. Set `quote` to ONLY the tight commitment clause/sentence (exclude surrounding casual talk so downstream Sarvam Prism scores it accurately).\n"
        "4. Emit polite social filler that sounds like a vague promise (e.g., 'haan yaar pakka kabhi milte hain') with conversation_type 'filler'.\n"
        "5. ONLY return {\"conversation_type\": \"chatter\", \"items\": []} if ZERO sentences contain any task, payment, call, visit, deadline, reminder, or promise-like filler.\n\n"
        "Return STRICT JSON ONLY with keys:\n"
        "- conversation_type: 'commitment' | 'filler' | 'chatter'\n"
        "- items: array of objects, each having keys:\n"
        "  - title (string): short actionable English title (3-8 words), e.g. 'Send rent money to Rohan'\n"
        "  - quote (string): ONLY the tight commitment/filler clause from transcript\n"
        "  - direction (string): 'outbound' (speaker promises / must do / household task) or 'inbound' (someone else promised / visiting / owes speaker)\n"
        "  - counterparty (string): person/org name (e.g. 'Rohan', 'Tejan uncle', 'Friend') or 'Self'\n"
        "  - due_iso (string or null): resolved ISO-8601 datetime with +05:30 offset using now_ist, or null if no time clue\n"
        "  - matched_existing_id (string or null): id from open_commitments if rescheduling/updating one\n"
        "  - is_reschedule (boolean): true if postponing/rescheduling an existing task\n"
        "  - collision_with_id (string or null): id from open_commitments if due_iso is within 45 minutes of another active item\n"
        "IST Time Rules (+05:30):\n"
        "- aaj / आज = same date as now_ist; kal / कल = +1 day; parso / परसों = +2 days.\n"
        "- Use exact spoken clock times! '11 बजे सुबह' -> 11:00:00+05:30, '6:00 बजे तक' -> 18:00:00+05:30 (if afternoon/evening or after current hour), '3 बजे' / 'शाम के 3 बजे' -> 15:00:00+05:30, 'सुबह' without number -> 09:00:00+05:30, 'शाम' without number -> 18:00:00+05:30, 'रात' without number -> 21:00:00+05:30."
    )

    prev_block = f'Previous chunk context (last 45s): "{recent_context}"\n' if recent_context else ""
    user_prompt = (
        f"Current IST time: {now_ist_iso}\n"
        f"{prev_block}"
        f"Open commitments: {json.dumps(open_summary, ensure_ascii=False)}\n"
        f'Transcript: "{transcript}"\n\n'
        "Scan every sentence and extract ALL tasks, payments, calls, visits, reminders, reschedules, or promise-like fillers "
        'into JSON {"conversation_type": "commitment"|"filler"|"chatter", "items": [...]}.'
    )

    try:
        resp = client.chat.completions(
            model=settings.sarvam_llm_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.0,
            max_tokens=1500,
            reasoning_effort="medium",
            response_format={"type": "json_object"},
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
        if conv_type not in ("commitment", "filler", "chatter"):
            conv_type = "commitment" if items else "chatter"
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("sarvam_105b", settings.sarvam_llm_model, "extract_commitments", latency, "ok", f"{conv_type}: {len(items)} items")
        return {"items": items, "conversation_type": conv_type}
    except Exception as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("sarvam_105b", settings.sarvam_llm_model, "extract_commitments", latency, "error", str(exc))
        return {
            "conversation_type": "chatter",
            "items": [],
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
            temperature=0.0,
            max_tokens=1200,
            reasoning_effort="medium",
            response_format={"type": "json_object"},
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
            reasoning_effort="low",
            response_format={"type": "json_object"},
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
