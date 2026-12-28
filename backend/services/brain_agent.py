from __future__ import annotations

import json
import re
import time
import urllib.parse
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.config import LANGUAGE_MAP, get_sarvam_client, settings
from backend.db import Commitment, Contact, Note, now_ist, now_ist_iso
from backend.services.action_agent_service import (
    _parse_json_safely,
    _search_web_snippets,
    research_and_prepare_task,
)
from backend.services.assistant_actions import (
    _build_universal_deep_links,
    _extract_movie_title,
    _normalize_tel_for_wa,
    _trim_for_speech,
    find_contact,
    save_note_dedup,
    upsert_contact,
)
from backend.services.assistant_service import answer_schedule_question
from backend.services.conversation_memory import (
    build_day_context,
    clear_pending_slot,
    get_pending_slot,
    record_ambient_scene,
    record_turn,
    set_pending_slot,
)
from backend.services.tool_forge import (
    delete_custom_tool,
    execute_custom_tool,
    format_custom_tools_for_prompt,
    serialize_custom_tool,
    upsert_custom_tool,
)
from backend.services.cowork_service import build_calendar_and_wa_links, generate_first_mile_pack
from backend.services.errors import UPSTREAM_ERRORS
from backend.services.prism_service import evaluate_sincerity
from backend.services.telemetry import log_telemetry
from backend.services.translate_service import translate_text
from backend.services.tts_service import synthesize_speech

_VALID_TONES = {
    "neutral",
    "casual",
    "urgent",
    "stressed",
    "tired",
    "frustrated",
    "excited",
    "procrastinating",
    "playful",
    "reflective",
}

_VALID_SCENES = {
    "talking_to_pakka",
    "followup_reply",
    "phone_call",
    "family_chat",
    "thinking_aloud",
    "media_playback",
    "quiet_solo",
}

_VALID_SPEAK_DECISIONS = {
    "speak",
    "whisper_ui_only",
    "silent_shadow",
}

_VALID_TOOLS = {
    "add_commitment",
    "update_commitment",
    "complete_commitments",
    "delete_commitment",
    "save_note",
    "lookup_schedule",
    "call_contact",
    "draft_message",
    "upsert_contact",
    "universal_lookup",
    "prep_brief",
    "create_tool",
    "run_custom_tool",
    "delete_custom_tool",
}

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")


def _detect_script_style(text: str, lang_code: str) -> str:
    """Distinguish Devanagari Hindi vs Roman Hinglish vs other Indic scripts vs English."""
    if lang_code == "hi-IN":
        return "hindi_devanagari" if _DEVANAGARI_RE.search(text or "") else "hinglish_roman"
    if lang_code in LANGUAGE_MAP and lang_code != "en-IN":
        return f"native_{lang_code}"
    return "english"


def _detect_reply_language_instruction(text: str, lang_code: str) -> str:
    style = _detect_script_style(text, lang_code)
    if style == "hindi_devanagari":
        return (
            "Write `reply` in POLITE, respectful conversational HINDI (Devanagari script). "
            "ALWAYS address the user as 'आप' (NEVER 'तू', 'तुम', 'करो', 'देखो', 'बताओ', 'बोलो', 'यार', 'टेंशन मत लो'). "
            "Use respectful verbs like 'कीजिए', 'कर दीजिए', 'बता दीजिए', 'देख सकते हैं', 'चिंता मत कीजिए' "
            "(e.g. 'जी, मैंने मम्मी को call वाला task पूरा मार्क कर दिया है।')."
        )
    if style == "hinglish_roman":
        return (
            "Write `reply` in POLITE, respectful conversational HINGLISH (Roman script). "
            "ALWAYS address the user as 'aap' (NEVER 'tu', 'tum', 'karo', 'dekho', 'batao', 'yaar', 'mat lo'). "
            "Use respectful verbs like 'kijiye', 'kar dijiye', 'bata dijiye', 'dekh sakte hain', 'tap kijiye'."
        )
    if style.startswith("native_"):
        lang_name = LANGUAGE_MAP.get(lang_code, {}).get("name", lang_code)
        return (
            f"Write `reply` STRICTLY in POLITE, respectful {lang_name} ({lang_code}) native script using honorific forms."
        )
    return "Write `reply` in warm, polite, respectful Indian ENGLISH."


def _format_open_tasks_compact(db: Session, limit: int = 25) -> str:
    rows = (
        db.query(Commitment)
        .filter(Commitment.status.in_(["scheduled", "soft_maybe", "circuit_broken"]))
        .order_by(Commitment.due_iso.asc())
        .limit(limit)
        .all()
    )
    if not rows:
        return "(No open tasks)"
    out = []
    for c in rows:
        dur = int(getattr(c, "duration_minutes", 60) or 60)
        out.append(
            f"- id={c.id} | status={c.status} | title={c.title} | due={c.due_iso or 'anytime'} | dur={dur}m | with={c.counterparty or '-'} | defers={c.deferral_count}"
        )
    return "\n".join(out)


def _format_contacts_compact(db: Session, limit: int = 12) -> str:
    rows = db.query(Contact).order_by(Contact.created_at.desc()).limit(limit).all()
    if not rows:
        return "(No saved contacts)"
    return ", ".join(f"{c.name}({c.phone or 'no-phone'})" for c in rows)


def _sanitize_tool_call(tc: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(tc, dict):
        return None
    tool = str(tc.get("tool") or tc.get("name") or "").strip()
    if tool not in _VALID_TOOLS:
        return None
    args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
    return {"tool": tool, "args": args}


def _repair_and_parse_brain_json(raw: str) -> Dict[str, Any]:
    """Parse Sarvam 105B JSON resiliently (handles extra closing braces like '}}}]', fences, trailing commas)."""
    text = (raw or "").strip()
    if not text:
        return {}
    parsed = _parse_json_safely(text)
    if parsed:
        return parsed
    # Strip thinking tags / prose around JSON object
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE).strip()
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        candidate = m.group(0)
        # Fix common LLM extra brace before array close: `}}}]` -> `}}]`
        for pat, rep in (
            (r"\}\}\}\]", "}}]"),
            (r",\s*([}\]])", r"\1"),
        ):
            fixed = re.sub(pat, rep, candidate)
            if fixed != candidate:
                candidate = fixed
                parsed = _parse_json_safely(candidate)
                if parsed:
                    return parsed
        return _parse_json_safely(candidate)
    return {}


def reason_and_plan(
    db: Session,
    text: str,
    source_type: str,
    detected_lang: str,
) -> Optional[Dict[str, Any]]:
    """
    Single unified Sarvam 105B Chain-of-Thought + Tool-Calling Shadow Brain.
    Reasons deeply over:
      - User's TRUE intent (even with STT typos, indirect wording, or zero catch-phrases)
      - Emotional tone & urgency (stressed, tired, urgent, casual, procrastinating, excited, etc.)
      - Full live day context, open tasks, contacts, notes, and any active pending follow-up question
      - Whether the speaker is talking TO Pakka (`addressed: true`) vs passive room chatter (`false`)
    Returns structured plan with `thought`, `tone`, `addressed`, `should_speak`, `tool_calls[]`, `reply`, `pending_slot`.
    Returns None if LLM client is unavailable or fails (caller falls back gracefully).
    """
    if not settings.sarvam_api_key:
        return None
    try:
        client = get_sarvam_client()
    except RuntimeError:
        return None
    if client is None:
        return None

    now = now_ist()
    day_ctx = build_day_context(db)
    open_tasks = _format_open_tasks_compact(db)
    contacts = _format_contacts_compact(db)
    custom_tools_str = format_custom_tools_for_prompt(db)
    pending = get_pending_slot()
    pending_str = (
        f"ACTIVE_FOLLOWUP_QUESTION: slot={pending.get('slot_type')} | original_query={pending.get('original_query')} | asked={pending.get('prompt_text')}"
        if pending
        else "ACTIVE_FOLLOWUP_QUESTION: none"
    )
    lang_rule = _detect_reply_language_instruction(text, detected_lang)

    system_prompt = (
        "You are Mochi, the warm, polite companion avatar living inside Pakka (an Indian ambient anti-procrastination app). "
        "Your name is Mochi (when asked your name or told 'your name is Mochi', happily confirm you are Mochi, your companion in Pakka; respond naturally to both 'Mochi' and 'Pakka'). "
        "Do NOT look for rigid catch-phrases — understand what the person ACTUALLY means, even with heavy Hindi/Hinglish/regional STT typos "
        "(examples: 'Rangers Doon State' = 'Avengers Doomsday', 'go out' = 'GoSome', 'size का rate' = 'flight fare/price', "
        "'mother to returning' = task mentioning mother/return). "
        "THINK FIRST (brief `thought` chain-of-thought), detect the speaker's emotional `tone`, and choose the exact `tool_calls[]` "
        "to silently help or actively act with full access to their schedule, tasks, notes, contacts, and live web tools.\n\n"
        "AVAILABLE TOOLS (put 0 or more in `tool_calls[]`):\n"
        "- `add_commitment`: {\"title\",\"quote\",\"direction\"('outbound'|'inbound'),\"counterparty\",\"due_iso\"(IST+05:30 or null),\"end_iso\"(or null),\"duration_minutes\"(int, default 60)}\n"
        "  * Time ranges like '11 से 2 बजे तक shopping' or '11 to 2' MUST be ONE event (due=11:00, end=14:00, duration_minutes=180).\n"
        "  * Never merge two DIFFERENT tasks at the same time — add the new one so overlaps show on Calendar!\n"
        "- `update_commitment`: {\"id\",\"title\"?,\"due_iso\"?,\"end_iso\"?,\"duration_minutes\"?,\"status\"?('scheduled'|'soft_maybe'|'circuit_broken')}\n"
        "  * Use for rescheduling, extending duration, shifting a task to tomorrow/same time, or renaming.\n"
        "- `complete_commitments`: {\"ids\":[\"cmt_...\"]}\n"
        "  * Use whenever the user implies they finished/did/sent/called/handled one or more open tasks (fuzzy match IDs from OPEN_TASKS!).\n"
        "- `delete_commitment`: {\"id\":\"cmt_...\"}\n"
        "  * Use ONLY when the user wants to cancel/drop/remove an existing task.\n"
        "- `save_note`: {\"title\",\"content\",\"category\"('contact'|'health'|'preference'|'reference'|'idea'|'general')}\n"
        "  * Quietly remember useful facts, Wi-Fi passwords, decisions, preferences, or addresses even during passive talk!\n"
        "- `lookup_schedule`: {\"scope\":'next'|'today'|'tomorrow'|'morning'|'afternoon'|'evening'|'night'|'free_slots'|'all'}\n"
        "  * When calling `lookup_schedule`, NEVER emit a stalling placeholder like 'मैं देख लेता हूँ' or 'let me check' — leave `reply` as '' (or state the exact tasks directly from OPEN_TASKS) so the real schedule result is spoken!\n"
        "- `call_contact`: {\"name\",\"phone\"?}\n"
        "- `draft_message`: {\"recipient\",\"body\"}\n"
        "- `upsert_contact`: {\"name\",\"phone\",\"relation\"?}\n"
        "- `universal_lookup`: {\"category\":'movie_timings'|'trains'|'flights'|'nearby_places'|'weather'|'directions'|'sports'|'shopping'|'media'|'universal_agent',\"query\":\"clean English search query\"}\n"
        "  * Use for real-world lookups (movies, showtimes, tickets, flights, trains, fares, weather, food, prices, how-to, general Q&A).\n"
        "  * NEVER fabricate exact live ticket prices, flight fares, or movie showtimes inside `reply` — point to the 1-tap links!\n"
        "- `prep_brief`: {\"topic\":\"company role or topic\"}\n"
        "  * Use for interview prep docs, exam guides, bill/passport/visa/tax research briefs.\n"
        "- `create_tool`: {\"name\":\"snake_case\",\"description\":\"...\",\"tool_kind\":\"python_sandbox\"|\"url_template\",\"parameters\":{},\"code\":\"def run(args):\\n    return ...\",\"url_template\"?:\"https://.../{param}\",\"run_args\"?:{}}\n"
        "  * SELF-AUTHORING TOOL FORGE: If the user needs a capability Pakka does not have yet (bill splitter, EMI/GST/tip/discount calculator, study timer math, unit/currency converter, custom web launcher), FORGE a clean reusable tool! Only safe stdlib imports allowed (`math`,`datetime`,`re`,`json`,`statistics`,`decimal`,`fractions`). NO filesystem/network/os/eval/open. Pass `run_args` to execute it immediately!\n"
        "- `run_custom_tool`: {\"name\":\"tool_name\",\"args\":{}}\n"
        "  * Reuse any previously forged tool listed under CUSTOM_TOOLS.\n"
        "- `delete_custom_tool`: {\"name\":\"tool_name\"}\n\n"
        "AMBIENT SOCIAL AWARENESS (decide LIKE A REAL HUMAN when to speak vs stay silent!):\n"
        "- Classify `social_scene`: 'talking_to_pakka'|'followup_reply'|'phone_call'|'family_chat'|'thinking_aloud'|'media_playback'|'quiet_solo'.\n"
        "- Decide `speak_decision`:\n"
        "  * 'speak' -> clearly talking TO Pakka, asking a question, replying to `ACTIVE_FOLLOWUP_QUESTION`, or explicitly requesting an action/calculation.\n"
        "  * 'whisper_ui_only' -> subtle helpful nudge (e.g. clash spotted, useful note saved, or unsure if addressed) — show silently in UI WITHOUT interrupting with voice!\n"
        "  * 'silent_shadow' -> phone call, family/friend chat, TV/media playback, rhetorical comments (e.g. 'तू मुझे trust नहीं करता?', 'नहीं नहीं वैसा कुछ नहीं था', 'वाह क्या मौसम है'), or thinking aloud — ZERO interruption, stay completely silent (`reply:''`, `speak_confidence <= 0.25`) while quietly saving any real promise/note in the background!\n"
        "- HUMAN PRONOUN CUE: When someone says 'तू' / 'तुम' / 'bro' / 'मम्मी', disagrees casually ('नहीं नहीं'), or remarks on weather/food without asking Pakka directly, they are almost certainly talking to another HUMAN — choose `silent_shadow`!\n"
        "- Provide `speak_confidence` (0.0 to 1.0): how sure you are the speaker wants an audible reply right now.\n"
        "- On `manual_text`, ALWAYS set `social_scene:'talking_to_pakka'`, `speak_decision:'speak'`, `speak_confidence:1.0`, `addressed:true`, `should_speak:true`.\n"
        "- If `ACTIVE_FOLLOWUP_QUESTION` is active and this short utterance answers it (e.g. a city like 'Delhi', a phone number, or a time like '7 PM'), set `social_scene:'followup_reply'`, `speak_decision:'speak'`, and complete that request seamlessly!\n"
        "- If a request genuinely lacks a critical detail (like city for movie showtimes or phone number for calling), ask ONE tiny polite follow-up question in `pending_slot`.\n\n"
        f"TONE & LANGUAGE:\n- `tone`: one of {sorted(_VALID_TONES)}. Match your empathy/energy respectfully (calm if stressed, gentle if tired, crisp if urgent, encouraging if procrastinating). ALWAYS remain polite and respectful ('aap'/'आप', never 'tu'/'tum'/'karo'/'yaar').\n"
        f"- {lang_rule}\n"
        "- Keep `reply` super crisp and spoken-ready (1-2 short sentences, ideally under 125 chars when speaking so audio is fast!).\n\n"
        "Return STRICT JSON ONLY:\n"
        '{"thought":"1 short reasoning sentence","tone":"neutral","social_scene":"talking_to_pakka","speak_decision":"speak","speak_confidence":0.9,"addressed":true,"should_speak":true,'
        '"tool_calls":[{"tool":"...","args":{}}],"reply":"polite spoken response in user language",'
        '"pending_slot":null or {"slot_type":"city|phone|time|clarification","original_query":"...","prompt_text":"...","meta":{}}}'
    )

    user_prompt = (
        f"source_type: {source_type}\n"
        f"detected_lang: {detected_lang}\n"
        f"now_ist: {now.isoformat(timespec='seconds')} (tomorrow={(now + timedelta(days=1)).strftime('%Y-%m-%d')})\n"
        f"{pending_str}\n\n"
        f"OPEN_TASKS:\n{open_tasks}\n\n"
        f"SAVED_CONTACTS: {contacts}\n\n"
        f"CUSTOM_TOOLS (forged by Pakka):\n{custom_tools_str}\n\n"
        f"FULL_DAY_CONTEXT:\n{day_ctx}\n\n"
        f"USER_SAID: {text}"
    )

    t0 = time.perf_counter()
    try:
        raw = ""
        parsed: Dict[str, Any] = {}
        for attempt in range(2):
            resp = client.chat.completions(
                model=settings.sarvam_llm_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.1 if attempt == 0 else 0.0,
                max_tokens=950,
            )
            raw = resp.choices[0].message.content or ""
            parsed = _repair_and_parse_brain_json(raw)
            if parsed and ("tool_calls" in parsed or "reply" in parsed):
                break
            if raw.strip():
                break  # Don't double-spend tokens on non-empty malformed reply
        latency = int((time.perf_counter() - t0) * 1000)
        if not parsed or ("tool_calls" not in parsed and "reply" not in parsed):
            log_telemetry("sarvam_105b", settings.sarvam_llm_model, "brain_cot", latency, "degraded", f"bad json: {raw[:90]}")
            return None

        tone = str(parsed.get("tone") or "neutral").lower()
        if tone not in _VALID_TONES:
            tone = "neutral"
        tcs = [tc for tc in (_sanitize_tool_call(x) for x in (parsed.get("tool_calls") or [])) if tc]
        social_scene = str(parsed.get("social_scene") or "").lower()
        if social_scene not in _VALID_SCENES:
            social_scene = "talking_to_pakka" if source_type == "manual_text" else ("talking_to_pakka" if parsed.get("addressed") else "family_chat")
        speak_decision = str(parsed.get("speak_decision") or "").lower()
        if speak_decision not in _VALID_SPEAK_DECISIONS:
            speak_decision = "speak" if parsed.get("should_speak", parsed.get("addressed", False)) else "silent_shadow"
        try:
            speak_conf = max(0.0, min(1.0, float(parsed.get("speak_confidence", 0.85 if speak_decision == "speak" else 0.2))))
        except (ValueError, TypeError):
            speak_conf = 0.85 if speak_decision == "speak" else 0.2

        if source_type == "manual_text":
            addressed = True
            social_scene = "talking_to_pakka"
            speak_decision = "speak"
            speak_conf = 1.0
            should_speak = True
        else:
            # Human-like restraint: only speak aloud on mic when very confident we're being addressed!
            if not tcs and social_scene in ("family_chat", "phone_call", "thinking_aloud", "media_playback"):
                speak_decision = "silent_shadow"
                speak_conf = min(speak_conf, 0.25)
            elif speak_decision == "speak" and speak_conf < 0.75:
                speak_decision = "whisper_ui_only"
            should_speak = speak_decision == "speak"
            addressed = speak_decision in ("speak", "whisper_ui_only")

        reply = str(parsed.get("reply") or "").strip()
        thought = str(parsed.get("thought") or "").strip()[:360]
        pending_slot = parsed.get("pending_slot") if isinstance(parsed.get("pending_slot"), dict) else None

        log_telemetry(
            "sarvam_105b",
            settings.sarvam_llm_model,
            "brain_cot",
            latency,
            "ok",
            f"scene={social_scene} dec={speak_decision}({speak_conf:.2f}) tone={tone} tools={','.join(x['tool'] for x in tcs) or 'none'}",
        )
        return {
            "thought": thought,
            "tone": tone,
            "social_scene": social_scene,
            "speak_decision": speak_decision,
            "speak_confidence": round(speak_conf, 2),
            "addressed": addressed,
            "should_speak": should_speak,
            "tool_calls": tcs,
            "reply": reply,
            "pending_slot": pending_slot,
            "reply_language": detected_lang,
        }
    except UPSTREAM_ERRORS as exc:
        log_telemetry(
            "sarvam_105b",
            settings.sarvam_llm_model,
            "brain_cot",
            int((time.perf_counter() - t0) * 1000),
            "degraded",
            str(exc)[:120],
        )
        return None


def _ensure_reply_language(reply: str, target_lang: str) -> str:
    """Guarantee regional Indic replies are translated via Mayura if LLM answered in English/Hindi."""
    clean = (reply or "").strip()
    if not clean or target_lang in ("en-IN", "hi-IN"):
        return clean
    if target_lang in LANGUAGE_MAP:
        # Check if response already contains native script characters
        tr = translate_text(clean, target_language_code=target_lang)
        return tr.get("translated_text") or clean
    return clean


def _compute_duration_minutes(due_iso: str | None, end_iso: str | None, raw_dur: Any) -> int:
    if due_iso and end_iso:
        try:
            s_dt = datetime.fromisoformat(due_iso)
            e_dt = datetime.fromisoformat(end_iso)
            if e_dt.tzinfo is None:
                e_dt = e_dt.replace(tzinfo=s_dt.tzinfo)
            span = int((e_dt - s_dt).total_seconds() // 60)
            if 15 <= span <= 720:
                return span
        except (ValueError, TypeError):
            pass
    try:
        cand = int(round(float(raw_dur)))
        if 15 <= cand <= 720:
            return cand
    except (ValueError, TypeError):
        pass
    return 60


def execute_brain_plan(
    db: Session,
    plan: Dict[str, Any],
    raw_text: str,
    utterance_id: str,
    detected_lang: str,
) -> Dict[str, Any]:
    """
    Execute every planned tool call safely with full access to Pakka's state
    (create/update/complete/delete commitments, notes, contacts, call/WA links,
    live universal search, prep briefs, schedule lookup) and synthesize a
    same-language, tone-matched Bulbul voice reply ONLY when `should_speak` is true.
    """
    from backend.services.pipeline import _detect_collision, _find_duplicate_commitment, resolve_time_range, serialize_commitment

    now_iso = now_ist_iso()
    created_or_updated: List[Commitment] = []
    saved_notes: List[Dict[str, Any]] = []
    completed_commitments: List[Dict[str, Any]] = []
    deleted_ids: List[str] = []
    actions: List[Dict[str, Any]] = []
    events_emitted: List[Dict[str, Any]] = []
    research_pack: Optional[Dict[str, Any]] = None
    missing_contact: Optional[Dict[str, str]] = None
    best_classification = "chatter" if not plan["tool_calls"] else "none"
    best_scores = {"hard": 0.05, "soft": 0.15, "filler": 0.80}
    tools_executed: List[str] = []
    schedule_answer_override = ""
    today_free_slots: List[Dict[str, Any]] = []
    tomorrow_free_slots: List[Dict[str, Any]] = []

    for tc in plan["tool_calls"]:
        tool = tc["tool"]
        args = tc["args"]

        if tool == "add_commitment":
            title = str(args.get("title") or raw_text[:64]).strip()
            quote = str(args.get("quote") or raw_text).strip()
            direction = args.get("direction") if args.get("direction") in ("outbound", "inbound") else "outbound"
            counterparty = str(args.get("counterparty") or ("Self" if direction == "outbound" else "Contact")).strip()
            due_iso, end_iso, dur_min = resolve_time_range(
                raw_text,
                now_iso,
                args.get("due_iso"),
                llm_end_iso=args.get("end_iso"),
                llm_duration_minutes=args.get("duration_minutes"),
            )
            gate = evaluate_sincerity(quote, f"Task: {title}. Statement: {quote}")
            cls = gate["classification"]
            if best_classification in ("none", "chatter") or gate["scores"]["hard"] >= best_scores["hard"]:
                best_classification = cls
                best_scores = gate["scores"]
            if cls == "filler":
                continue

            dup = _find_duplicate_commitment(db, title, direction, due_iso)
            if dup is not None:
                if due_iso and (not dup.due_iso or "T00:00:00" in dup.due_iso):
                    dup.due_iso = due_iso
                    dup.end_iso = end_iso
                    dup.duration_minutes = dur_min
                    db.commit()
                    db.refresh(dup)
                created_or_updated.append(dup)
                tools_executed.append("add_commitment(dedup)")
                continue

            col_id = _detect_collision(db, due_iso, duration_minutes=dur_min)
            cw = {"cowork_draft_text": None, "gcal_url": None, "whatsapp_url": None, "ics_payload": None}
            if cls == "hard":
                cw = generate_first_mile_pack(title, quote, direction, counterparty, due_iso, duration_minutes=dur_min)
            loc_draft = None
            loc_lang = None
            if cw.get("cowork_draft_text") and detected_lang not in ("en-IN", "hi-IN"):
                loc_draft = translate_text(cw["cowork_draft_text"], target_language_code=detected_lang).get("translated_text")
                loc_lang = detected_lang

            c = Commitment(
                id=f"cmt_{uuid.uuid4().hex[:10]}",
                utterance_id=utterance_id,
                title=title,
                direction=direction,
                counterparty=counterparty,
                due_iso=due_iso,
                end_iso=end_iso,
                duration_minutes=dur_min,
                status=gate["status"],
                sincerity_prob=gate["sincerity_prob"],
                deferral_count=0,
                deferral_risk_prob=0.0,
                collision_with_id=col_id,
                cowork_draft_text=cw.get("cowork_draft_text"),
                cowork_draft_localized=loc_draft,
                localized_lang=loc_lang,
                gcal_url=cw.get("gcal_url"),
                whatsapp_url=cw.get("whatsapp_url"),
                ics_payload=cw.get("ics_payload"),
                reminder_sent=False,
                created_at=now_iso,
            )
            db.add(c)
            db.commit()
            db.refresh(c)
            created_or_updated.append(c)
            tools_executed.append("add_commitment")
            if col_id:
                other = db.query(Commitment).filter(Commitment.id == col_id).first()
                if other and not other.collision_with_id:
                    other.collision_with_id = c.id
                    db.commit()
                events_emitted.append({"type": "COLLISION_DETECTED", "commitment": serialize_commitment(c), "collision_with_id": col_id})

        elif tool == "update_commitment":
            cid = str(args.get("id") or "").strip()
            existing = db.query(Commitment).filter(Commitment.id == cid).first() if cid else None
            if existing:
                requested_due = str(args["due_iso"]) if args.get("due_iso") else None
                from backend.services.execution_engine import apply_reschedule_guard

                guard = apply_reschedule_guard(existing, requested_due, reason=raw_text)
                if not guard["allowed"]:
                    db.commit()
                    db.refresh(existing)
                    created_or_updated.append(existing)
                    events_emitted.append(
                        {
                            "type": "CIRCUIT_BREAKER_TRIGGERED",
                            "commitment": serialize_commitment(existing),
                            "spoken_alert": guard["message"],
                        }
                    )
                    schedule_answer_override = guard["message"]
                    best_classification = "hard"
                    best_scores = {"hard": 0.95, "soft": 0.03, "filler": 0.02}
                    tools_executed.append("update_commitment_blocked")
                    continue

                old_partners = db.query(Commitment).filter(Commitment.collision_with_id == existing.id).all()
                for p in old_partners:
                    p.collision_with_id = None
                if args.get("title"):
                    existing.title = str(args["title"]).strip()[:120]
                if args.get("status") in ("scheduled", "soft_maybe", "circuit_broken"):
                    existing.status = str(args["status"])
                new_due = requested_due or existing.due_iso
                new_dur = _compute_duration_minutes(new_due, args.get("end_iso"), args.get("duration_minutes") or existing.duration_minutes)
                if requested_due:
                    existing.due_iso = requested_due
                    existing.reminder_sent = False
                existing.duration_minutes = new_dur
                if existing.due_iso and "T00:00:00" not in existing.due_iso:
                    try:
                        existing.end_iso = (datetime.fromisoformat(existing.due_iso) + timedelta(minutes=new_dur)).isoformat(timespec="seconds")
                    except (ValueError, TypeError):
                        pass
                links = build_calendar_and_wa_links(
                    existing.title,
                    existing.counterparty,
                    existing.direction,
                    existing.due_iso,
                    existing.cowork_draft_text or existing.title,
                    duration_minutes=new_dur,
                )
                existing.gcal_url = links["gcal_url"]
                existing.whatsapp_url = links["whatsapp_url"]
                existing.ics_payload = links["ics_payload"]
                existing.collision_with_id = _detect_collision(db, existing.due_iso, exclude_id=existing.id, duration_minutes=new_dur)
                db.commit()
                db.refresh(existing)
                created_or_updated.append(existing)
                events_emitted.append({"type": "RESCHEDULED", "commitment": serialize_commitment(existing)})
                best_classification = "hard"
                best_scores = {"hard": 0.92, "soft": 0.06, "filler": 0.02}
                tools_executed.append("update_commitment")

        elif tool == "complete_commitments":
            raw_ids = [str(x).strip() for x in (args.get("ids") or []) if str(x).strip()]
            if raw_ids:
                rows = db.query(Commitment).filter(Commitment.id.in_(raw_ids)).all()
                ts = now_ist_iso()
                for c in rows:
                    c.status = "completed"
                    c.completed_at = ts
                    c.collision_with_id = None
                    cc = {"id": c.id, "title": c.title, "due_iso": c.due_iso}
                    completed_commitments.append(cc)
                    events_emitted.append({"type": "COMMITMENT_COMPLETED", "commitment": cc})
                if rows:
                    db.commit()
                    best_classification = "hard"
                    best_scores = {"hard": 0.95, "soft": 0.03, "filler": 0.02}
                    tools_executed.append(f"complete_commitments({len(rows)})")

        elif tool == "delete_commitment":
            cid = str(args.get("id") or "").strip()
            existing = db.query(Commitment).filter(Commitment.id == cid).first() if cid else None
            if existing:
                partners = db.query(Commitment).filter(Commitment.collision_with_id == existing.id).all()
                for p in partners:
                    p.collision_with_id = None
                db.delete(existing)
                db.commit()
                deleted_ids.append(cid)
                best_classification = "hard"
                best_scores = {"hard": 0.90, "soft": 0.05, "filler": 0.05}
                tools_executed.append("delete_commitment")

        elif tool == "save_note":
            content = str(args.get("content") or args.get("title") or "").strip()
            if content:
                note = save_note_dedup(
                    db=db,
                    title=str(args.get("title") or content[:56]).strip(),
                    content=content,
                    category=str(args.get("category") or "general"),
                    utterance_id=utterance_id,
                )
                saved_notes.append({"id": note.id, "title": note.title, "content": note.content, "category": note.category, "created_at": note.created_at})
                if best_classification in ("none", "chatter"):
                    best_classification = "note"
                    best_scores = {"hard": 0.0, "soft": 0.0, "filler": 0.0}
                tools_executed.append("save_note")

        elif tool == "upsert_contact":
            name = str(args.get("name") or "").strip()
            phone = str(args.get("phone") or "").strip()
            if name and phone:
                upsert_contact(db, name=name, phone=phone, relation=str(args.get("relation") or "family"))
                tools_executed.append("upsert_contact")

        elif tool == "call_contact":
            name = str(args.get("name") or "").strip()
            phone_arg = str(args.get("phone") or "").strip()
            contact = find_contact(db, name)
            disp = contact.name if contact else (name.title() or "Contact")
            phone = (contact.phone if contact and contact.phone else None) or (phone_arg or None)
            if phone:
                wa_digits = _normalize_tel_for_wa(phone)
                actions.append({"type": "call", "label": f"Call {disp}", "url": f"tel:{phone}", "meta": phone})
                if wa_digits:
                    actions.append({"type": "whatsapp", "label": f"WhatsApp {disp}", "url": f"https://wa.me/{wa_digits}", "meta": phone})
            else:
                missing_contact = {"name": disp, "relation": "family" if disp.lower() in ("mamma", "papa") else "friend"}
            best_classification = "question"
            best_scores = {"hard": 1.0, "soft": 0.0, "filler": 0.0}
            tools_executed.append("call_contact")

        elif tool == "draft_message":
            rec = str(args.get("recipient") or "").strip()
            body = str(args.get("body") or "").strip()
            contact = find_contact(db, rec)
            disp = contact.name if contact else (rec.title() or "Contact")
            phone = contact.phone if contact else None
            wa_digits = _normalize_tel_for_wa(phone)
            wa_url = f"https://wa.me/{wa_digits}?text={urllib.parse.quote(body)}" if wa_digits else f"https://wa.me/?text={urllib.parse.quote(body)}"
            actions.append({"type": "whatsapp", "label": f"Send to {disp} (WA)", "url": wa_url, "meta": body[:60]})
            if phone:
                actions.append({"type": "call", "label": f"Call {disp}", "url": f"tel:{phone}", "meta": phone})
            best_classification = "question"
            best_scores = {"hard": 1.0, "soft": 0.0, "filler": 0.0}
            tools_executed.append("draft_message")

        elif tool == "lookup_schedule":
            scope = str(args.get("scope") or "").strip().lower()
            qa = answer_schedule_question(
                db,
                raw_text,
                language_code=detected_lang,
                speak=False,
                scope=scope or None,
            )
            schedule_answer_override = str(qa.get("answer") or "")
            today_free_slots = qa.get("today_free_slots") or []
            tomorrow_free_slots = qa.get("tomorrow_free_slots") or []
            best_classification = "question"
            best_scores = {"hard": 0.0, "soft": 0.0, "filler": 0.0}
            tools_executed.append("lookup_schedule")

        elif tool == "universal_lookup":
            cat = str(args.get("category") or "universal_agent")
            q = str(args.get("query") or raw_text).strip()
            deep = _build_universal_deep_links(q, cat)
            skip_rss = cat in ("flights", "trains", "directions", "weather")
            search_q = f"{_extract_movie_title(q) or q} movie showtimes India" if cat == "movie_timings" else q
            hits = [] if skip_rss else _search_web_snippets(search_q, max_results=3, allow_ddg=False, rss_timeout=1.8)
            seen = set()
            for dl in deep[:3]:
                actions.append(dl)
                seen.add(dl["url"])
            for h in hits[:2]:
                if h["url"] not in seen:
                    actions.append({"type": "link", "label": h["label"][:44], "url": h["url"], "meta": h["snippet"][:80]})
                    seen.add(h["url"])
            research_pack = {
                "category": cat,
                "summary": plan["reply"] or q,
                "checklist": [h["snippet"][:140] for h in hits[:3]] or ["Tap the direct links above for real-time timings & fares."],
                "docs_needed": [],
                "links": [{"label": a["label"], "url": a["url"]} for a in actions],
                "amount_inr": None,
                "upi_link": None,
                "mailto_link": "",
                "safety_note": "Pakka never fabricates live showtimes, fares, or prices — tap official links for live updates.",
                "web_sources_count": len(hits),
            }
            best_classification = "question"
            best_scores = {"hard": 0.9, "soft": 0.05, "filler": 0.05}
            tools_executed.append(f"universal_lookup:{cat}")

        elif tool == "prep_brief":
            topic = str(args.get("topic") or raw_text[:90]).strip()
            research_pack = research_and_prepare_task(title=topic, counterparty=None, due_iso=None, draft_text=raw_text)
            best_classification = "question"
            best_scores = {"hard": 0.95, "soft": 0.03, "filler": 0.02}
            tools_executed.append("prep_brief")

        elif tool == "create_tool":
            row, err = upsert_custom_tool(
                db=db,
                name=str(args.get("name") or ""),
                description=str(args.get("description") or ""),
                tool_kind=str(args.get("tool_kind") or "python_sandbox"),
                parameters=args.get("parameters") if isinstance(args.get("parameters"), dict) else {},
                code=str(args.get("code") or ""),
                url_template=str(args.get("url_template") or ""),
            )
            if row:
                tools_executed.append(f"create_tool:{row.name}")
                run_args = args.get("run_args")
                if isinstance(run_args, dict):
                    res = execute_custom_tool(db, row.id, run_args)
                    if res.get("ok"):
                        if res.get("action"):
                            actions.append(res["action"])
                        val = res.get("result")
                        schedule_answer_override = (
                            f"Ji, maine '{row.name}' tool bana kar chala diya hai: {json.dumps(val, ensure_ascii=False)[:180]}"
                            if detected_lang == "hi-IN"
                            else f"I created and ran '{row.name}': {json.dumps(val, ensure_ascii=False)[:180]}"
                        )
                        tools_executed.append(f"run_custom_tool:{row.name}")
                best_classification = "question"
                best_scores = {"hard": 0.95, "soft": 0.03, "filler": 0.02}
            else:
                tools_executed.append(f"create_tool_blocked:{(err or '')[:40]}")
                schedule_answer_override = f"Tool rejected by sandbox: {err}"

        elif tool == "run_custom_tool":
            tname = str(args.get("name") or "").strip()
            targs = args.get("args") if isinstance(args.get("args"), dict) else {}
            res = execute_custom_tool(db, tname, targs)
            if res.get("ok"):
                if res.get("action"):
                    actions.append(res["action"])
                val = res.get("result")
                schedule_answer_override = (
                    f"Ji, '{tname}' ka result: {json.dumps(val, ensure_ascii=False)[:200]}"
                    if detected_lang == "hi-IN"
                    else f"Result from '{tname}': {json.dumps(val, ensure_ascii=False)[:200]}"
                )
                tools_executed.append(f"run_custom_tool:{tname}")
            else:
                schedule_answer_override = f"Could not run '{tname}': {res.get('error')}"
            best_classification = "question"
            best_scores = {"hard": 0.95, "soft": 0.03, "filler": 0.02}

        elif tool == "delete_custom_tool":
            tname = str(args.get("name") or "").strip()
            if delete_custom_tool(db, tname):
                tools_executed.append(f"delete_custom_tool:{tname}")
                best_classification = "question"
                best_scores = {"hard": 0.9, "soft": 0.05, "filler": 0.05}

    # Follow-up slot handling (clear if completed, or arm new slot if Pakka asked a question!)
    pending_out = plan.get("pending_slot")
    if pending_out and isinstance(pending_out, dict) and pending_out.get("slot_type"):
        set_pending_slot(
            slot_type=str(pending_out.get("slot_type")),
            original_query=str(pending_out.get("original_query") or raw_text),
            original_intent="brain_followup",
            prompt_text=str(pending_out.get("prompt_text") or plan.get("reply") or ""),
            meta=pending_out.get("meta") if isinstance(pending_out.get("meta"), dict) else {},
        )
    elif tools_executed:
        clear_pending_slot()

    # ALWAYS prefer authoritative tool outputs (lookup_schedule, custom tools, blocked tool errors)
    # over any stalling placeholder like "मैं देख लेता हूँ" / "Let me check"!
    prefer_tool_output = bool(schedule_answer_override) and any(
        t in ("lookup_schedule", "update_commitment_blocked")
        or t.startswith(("run_custom_tool:", "create_tool_blocked:"))
        for t in tools_executed
    )
    final_reply = (
        schedule_answer_override
        if prefer_tool_output
        else (plan.get("reply") or schedule_answer_override or "")
    ).strip()
    if final_reply:
        final_reply = _ensure_reply_language(final_reply, detected_lang)

    social_scene = str(plan.get("social_scene") or ("talking_to_pakka" if plan.get("addressed") else "family_chat"))
    speak_decision = str(plan.get("speak_decision") or ("speak" if plan.get("should_speak") else "silent_shadow"))
    speak_conf = float(plan.get("speak_confidence", 0.9 if plan.get("should_speak") else 0.1))

    record_ambient_scene(social_scene, speak_decision, str(plan.get("tone") or "neutral"))
    record_turn("user", raw_text, intent=",".join(tools_executed) or plan["tone"])
    if final_reply and speak_decision == "speak":
        record_turn("assistant", final_reply, intent=",".join(tools_executed))

    assistant_reply = None
    show_in_ui = speak_decision in ("speak", "whisper_ui_only")
    if show_in_ui and (final_reply or actions or research_pack or missing_contact):
        tts_b64 = None
        tts_fmt = "mp3"
        # Speak aloud ONLY when human-like social gate chose 'speak' (never interrupt on 'whisper_ui_only'!)
        if speak_decision == "speak" and final_reply:
            tts_limit = 210 if "lookup_schedule" in tools_executed else 140
            tts = synthesize_speech(_trim_for_speech(final_reply, max_chars=tts_limit), language_code=detected_lang)
            tts_b64 = tts.get("audio_base64")
            tts_fmt = tts.get("format", "mp3")
        assistant_reply = {
            "question": raw_text,
            "answer": final_reply,
            "intent": tools_executed[0] if tools_executed else "brain_chat",
            "thought": plan.get("thought") or "",
            "tone": plan.get("tone") or "neutral",
            "social_scene": social_scene,
            "speak_decision": speak_decision,
            "speak_confidence": round(speak_conf, 2),
            "reply_language": detected_lang,
            "tools_executed": tools_executed,
            "should_speak": speak_decision == "speak",
            "actions": actions,
            "missing_contact": missing_contact,
            "completed_commitments": completed_commitments,
            "deleted_ids": deleted_ids,
            "today_free_slots": today_free_slots,
            "tomorrow_free_slots": tomorrow_free_slots,
            "audio_base64": tts_b64,
            "audio_format": tts_fmt,
            "research_pack": research_pack,
        }

    return {
        "classification": best_classification if best_classification != "none" else "chatter",
        "scores": best_scores,
        "commitments": created_or_updated,
        "notes": saved_notes,
        "events_emitted": events_emitted,
        "assistant_reply": assistant_reply,
        "tools_executed": tools_executed,
        "thought": plan.get("thought") or "",
        "tone": plan.get("tone") or "neutral",
        "social_scene": social_scene,
        "speak_decision": speak_decision,
    }
