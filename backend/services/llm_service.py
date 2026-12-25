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
) -> Dict[str, Any]:
    """
    Use Sarvam 105B to extract structured Hinglish/regional commitments,
    resolve relative IST times (kal, parso, shaam, aaj raat), detect outbound/inbound,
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
        "You are Pakka's precision commitment extraction engine for Indian ambient speech (Hinglish, English, and regional languages). "
        "Your job is TWO-FOLD:\n"
        "1. IGNORE pure normal conversation / small talk (traffic, weather, food, movies, cricket, opinions, greetings) with NO commitment, deadline, promise, reschedule, or promise-like polite filler.\n"
        "   For pure casual chatter, return {\"conversation_type\": \"chatter\", \"items\": []}.\n"
        "2. If a commitment IS buried in the middle of a longer normal conversation, IGNORE all surrounding small talk and extract ONLY the embedded commitment clause(s).\n"
        "   Example: 'Aaj match mast tha yaar, waise suno kal subah 10 baje tak electricity bill bharna hai, baaki dinner mein kya order karein?' -> extract ONLY 'Pay electricity bill' with quote 'kal subah 10 baje tak electricity bill bharna hai'.\n"
        "3. Still emit polite social filler statements that SOUND like promises (e.g. 'haan yaar pakka kal milte hain', 'dekhte hain weekend pe') with conversation_type 'filler' so downstream Sarvam Prism can score and visually filter them.\n\n"
        "Return STRICT JSON ONLY with keys:\n"
        "- conversation_type: 'commitment' | 'filler' | 'chatter'\n"
        "- items: array of objects, each having keys:\n"
        "  - title (string): short actionable title (4-8 words), e.g. 'Pay electricity bill'\n"
        "  - quote (string): ONLY the exact commitment/filler clause from transcript (exclude surrounding chatter)\n"
        "  - direction (string): 'outbound' (speaker promises / must do) or 'inbound' (someone else promised to speaker)\n"
        "  - counterparty (string): person/org name or 'Self'\n"
        "  - due_iso (string or null): resolved ISO-8601 datetime with +05:30 offset using now_ist, or null if vague\n"
        "  - matched_existing_id (string or null): id from open_commitments if rescheduling/deferring one\n"
        "  - is_reschedule (boolean): true if postponing/rescheduling an existing task\n"
        "  - collision_with_id (string or null): id from open_commitments if due_iso is within 45 minutes of another active item\n"
        "Rules:\n"
        "- Resolve Hinglish relative times in IST (+05:30): aaj=same date as now_ist, kal=+1 day, parso=+2 days, subah=09:00, dopahar=13:00, shaam=18:00, raat=21:00.\n"
        "- Never turn small talk (coffee, traffic, dinner, movies) into items unless it contains a specific scheduled commitment or promise-like filler."
    )

    user_prompt = (
        f"Current IST time: {now_ist_iso}\n"
        f"Open commitments: {json.dumps(open_summary, ensure_ascii=False)}\n"
        f'Transcript: "{transcript}"\n\n'
        "Extract any genuine commitment, reschedule, or promise-like polite filler (ignoring pure small talk) "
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
            max_tokens=1200,
            reasoning_effort="low",
            response_format={"type": "json_object"},
        )
        content = resp.choices[0].message.content or "{}"
        parsed = _parse_json_safely(content)
        items = parsed.get("items")
        if not isinstance(items, list):
            # Some models return a single object or 'commitments'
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
        # Safe minimal fallback so UI stays alive
        return {
            "conversation_type": "chatter",
            "items": [],
        }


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
