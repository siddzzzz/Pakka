from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timedelta
import re
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from backend.db import Commitment, Note, UtteranceLog, now_ist_iso
from backend.services.action_agent_service import research_and_prepare_task
from backend.services.assistant_actions import (
    detect_direct_command,
    execute_personal_action,
    is_schedule_question,
    save_note_dedup,
    upsert_contact,
)
from backend.services.assistant_service import answer_schedule_question
from backend.services.brain_agent import execute_brain_plan, reason_and_plan
from backend.services.conversation_memory import (
    build_day_context,
    clear_pending_slot,
    get_pending_slot,
    interpret_pending_slot_reply,
    record_turn,
    set_pending_slot,
)
from backend.services.cowork_service import build_calendar_and_wa_links, generate_first_mile_pack
from backend.services.errors import PARSE_ERRORS
from backend.services.llm_service import extract_commitments, force_extract_commitments
from backend.services.prism_service import evaluate_deferral_risk, evaluate_sincerity
from backend.services.translate_service import translate_text
from backend.services.tts_service import synthesize_speech

_INDIC_SCRIPT_RANGES = (
    (0x0B80, 0x0BFF, "ta-IN"),  # Tamil
    (0x0C00, 0x0C7F, "te-IN"),  # Telugu
    (0x0C80, 0x0CFF, "kn-IN"),  # Kannada
    (0x0D00, 0x0D7F, "ml-IN"),  # Malayalam
    (0x0980, 0x09FF, "bn-IN"),  # Bengali
    (0x0A80, 0x0AFF, "gu-IN"),  # Gujarati
    (0x0A00, 0x0A7F, "pa-IN"),  # Gurmukhi / Punjabi
    (0x0B00, 0x0B7F, "od-IN"),  # Odia
    (0x0900, 0x097F, "hi-IN"),  # Devanagari (Hindi default; keeps mr-IN if caller selected mr-IN)
)

_STOP_WORDS = {
    "the", "and", "for", "with", "from", "that", "this", "have", "will", "task", "plan",
    "today", "tomorrow", "tonight", "later", "soon", "now", "morning", "afternoon", "evening", "night",
    "kal", "aaj", "parso", "hai", "hain", "karna", "kar", "baje",
    "subah", "dopahar", "shaam", "raat", "send", "pay", "get", "make", "done",
}


def detect_indic_language(text: str, default_lang: str = "hi-IN") -> str:
    """Detect Indian language from Unicode script so typed or STT text auto-routes to Mayura & Bulbul."""
    counts: Dict[str, int] = {}
    for ch in text or "":
        cp = ord(ch)
        for lo, hi, code in _INDIC_SCRIPT_RANGES:
            if lo <= cp <= hi:
                counts[code] = counts.get(code, 0) + 1
                break
    if not counts:
        return default_lang or "en-IN"
    top_code = max(counts, key=counts.get)
    # Preserve Marathi if caller explicitly chose mr-IN and text uses Devanagari
    if top_code == "hi-IN" and default_lang == "mr-IN":
        return "mr-IN"
    return top_code


def _titles_share_subject(title_a: str, title_b: str) -> bool:
    """
    Guard against LLM accidentally merging two DIFFERENT colliding tasks (e.g. Dentist vs Bill
    both at 10 AM) under `matched_existing_id`. Only allow merge/reschedule when meaningful words overlap.
    """
    def _tokens(s: str) -> set[str]:
        words = re.findall(r"[a-zA-Z0-9\u0900-\u0D7F]+", (s or "").lower())
        return {w for w in words if len(w) > 2 and w not in _STOP_WORDS}

    ta, tb = _tokens(title_a), _tokens(title_b)
    if not ta or not tb:
        return True
    return bool(ta & tb)

PROTECTED_KEYWORDS = (
    "tuition", "tution", "coaching", "class", "lecture", "exam", "test", "quiz",
    "viva", "interview", "doctor", "hospital", "clinic", "medicine", "flight",
    "train", "submission", "submit", "deadline", "capstone", "bill", "tax",
    "ट्यूशन", "क्लास", "परीक्षा", "एग्जाम", "इंटरव्यू", "डॉक्टर",
)


def is_protected_commitment(title: str) -> bool:
    low = (title or "").lower()
    return any(k in low for k in PROTECTED_KEYWORDS)


_TIME_SLOT_RULES = (
    (("subah", "morning", "सुबह", "savere", "सवेरे"), "09:00:00"),
    (("dopahar", "afternoon", "दोपहर"), "14:00:00"),
    (("shaam", "evening", "शाम", "saanjh"), "18:00:00"),
    (("raat", "night", "रात", "tonight", "dinner", "डिनर", "sone se pehle"), "21:00:00"),
)

_WAKE_RE = re.compile(
    r"(?:^|\b)(?:hey|hi|ok|okay|arre|arey|suno|listen)\s+(?:pakka|mochi)\b|^\s*(?:pakka|mochi)\s*[,:?]|हे\s*(?:पक्का|मोची)|सुनो\s*(?:पक्का|मोची)|^\s*(?:पक्का|मोची)\s*[,:?]",
    re.IGNORECASE,
)

# Direct first-person assistant requests (spoken in Hinglish/Hindi/English even without saying "Hey Pakka")
_DIRECT_HELP_RE = re.compile(
    r"(?:help\s+kar\s*(?:do|de|dena)|help\s+कर\s*(?:दो|दे|देना)|madad\s+kar|मदद\s+कर|"
    r"taiyar(?:i)?\s+kar|तैयार(?:ी)?\s+कर|bata\s*(?:do|de)|बता\s*(?:दो|दे)|"
    r"samjha\s*(?:do|de)|समझा\s*(?:दो|दे)|"
    r"(?:what\s+is|what'?s)\s+(?:upcoming|next)|upcoming\s+(?:event|task|schedule|plan)|"
    r"(?:mera|meri|aaj|kal)\s+(?:next|agla|agli)\s+(?:kya|kaam|event|schedule|task)|"
    r"(?:next|agla|agli)\s+(?:kya\s+scheduled|kya\s+hai|kaam\s+kya|event\s+kya)|"
    r"(?:subah|dopahar|shaam|raat|morning|afternoon|evening|tonight|night|सुबह|दोपहर|शाम|रात)"
    r"\s+(?:ko|mein|me|को|में)?\s*(?:kya|koi|क्या|कोई)\s*(?:kaam|hai|scheduled|plan|karna|काम|है|प्लान)|"
    r"what(?:'s|\s+do\s+i\s+have)\s+(?:this\s+|tomorrow\s+)?(?:morning|afternoon|evening|tonight|night)|"
    r"(?:prepare|prep)\s+(?:a|an|my|the|karne|करने)|help\s+me\s+(?:prepare|with)|"
    r"interview\s+(?:mein|में)\s+help|prep\s+doc|research\s+(?:on|about|for))",
    re.IGNORECASE,
)


def is_addressed_to_pakka(text: str, source_type: str = "ambient_mic", llm_flagged: bool = False) -> bool:
    """
    Distinguish direct requests to Pakka from mumbling, phone calls, or talking with family/friends.
    Casual Hinglish 'haan yaar pakka milte hain' does NOT match the wake regex.
    Explicit first-person help/prep requests ('mujhe ... help kar do') DO trigger directly.
    """
    if source_type == "manual_text":
        return True
    if is_schedule_question(text or ""):
        return True
    if detect_direct_command(text or "") is not None:
        return True
    if _WAKE_RE.search(text or ""):
        return True
    if _DIRECT_HELP_RE.search(text or ""):
        return True
    return bool(llm_flagged)


def resolve_indian_time_slot(text: str, now_iso: str, existing_due_iso: str | None = None) -> str | None:
    """
    Deterministic IST time-slot resolver for natural Indian phrases:
      - subah/morning -> 09:00
      - dopahar/afternoon -> 14:00
      - shaam/evening -> 18:00
      - raat/night/tonight/dinner -> 21:00
    Respects any explicit clock time (e.g. 'dinner at 7' -> 19:00) and any existing non-midnight due_iso.
    """
    if existing_due_iso and "T00:00:00" not in existing_due_iso:
        return existing_due_iso

    low = (text or "").lower()
    try:
        base_dt = datetime.fromisoformat(existing_due_iso) if existing_due_iso else datetime.fromisoformat(now_iso)
    except (ValueError, TypeError):
        return existing_due_iso

    # Pick target date if no existing date was resolved
    if not existing_due_iso:
        if any(k in low for k in ("parso", "परसों", "day after tomorrow")):
            base_dt = base_dt + timedelta(days=2)
        elif any(k in low for k in ("kal", "कल", "tomorrow")):
            base_dt = base_dt + timedelta(days=1)

    date_part = base_dt.strftime("%Y-%m-%d")

    # Prefer explicit clock time when spoken (e.g. 'dinner at 7' -> 19:00, '7 baje' -> 19:00)
    m = _EXPLICIT_CLOCK_RE.search(low)
    if m:
        hr = int(m.group(1))
        mn = int(m.group(2) or 0)
        ampm = m.group(3).lower()
        is_pm_ctx = any(k in low for k in ("raat", "night", "shaam", "evening", "dinner", "डिनर", "रात", "शाम", "dopahar"))
        if ampm == "pm" and hr < 12:
            hr += 12
        elif ampm in ("baje", "बजे") and hr < 12 and is_pm_ctx:
            hr += 12
        elif ampm == "am" and hr == 12:
            hr = 0
        if 0 <= hr <= 23 and 0 <= mn <= 59:
            return f"{date_part}T{hr:02d}:{mn:02d}:00+05:30"

    # Otherwise apply Indian time-of-day slot
    for keywords, clock in _TIME_SLOT_RULES:
        if any(k in low for k in keywords):
            return f"{date_part}T{clock}+05:30"

    return existing_due_iso


_EXPLICIT_CLOCK_RE = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|baje|बजे)\b", re.IGNORECASE)

_RANGE_RE = re.compile(
    r"(?:from\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*(?:to|till|until|\-|–|—|se|से)\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm|baje|बजे)?(?:\s*(?:tak|तक))?",
    re.IGNORECASE,
)

_DURATION_HOURS_RE = re.compile(
    r"\b(?:for\s+)?(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|ghante|ghanta|घंटे|घंटा)\b",
    re.IGNORECASE,
)
_DURATION_MINS_RE = re.compile(
    r"\b(?:for\s+)?(\d{2,3})\s*(?:minutes?|mins?|मिनट)\b",
    re.IGNORECASE,
)


def _to_24h(hr: int, ampm: str | None, is_pm_ctx: bool) -> int:
    ap = (ampm or "").lower()
    if ap == "pm" and hr < 12:
        return hr + 12
    if ap == "am" and hr == 12:
        return 0
    if not ap or ap in ("baje", "बजे"):
        if is_pm_ctx and 1 <= hr < 12:
            return hr + 12
    return hr


def resolve_time_range(
    text: str,
    now_iso: str,
    due_iso: str | None,
    llm_end_iso: str | None = None,
    llm_duration_minutes: Any = None,
) -> tuple[str | None, str | None, int]:
    """
    Resolve (start_iso, end_iso, duration_minutes) for spans like:
      - '11 से 2 बजे तक shopping' -> (11:00, 14:00, 180)
      - 'shopping from 11 to 2'   -> (11:00, 14:00, 180)
      - 'meeting for 2 hours'     -> (start, start+120m, 120)
    Defaults cleanly to 60 min when no span is mentioned.
    """
    start_iso = due_iso
    end_iso: str | None = None
    dur_min = 60

    try:
        base_dt = datetime.fromisoformat(start_iso) if start_iso else datetime.fromisoformat(now_iso)
    except (ValueError, TypeError):
        return start_iso, None, 60

    low = (text or "").lower()
    is_pm_ctx = any(k in low for k in ("raat", "night", "shaam", "evening", "dinner", "डिनर", "रात", "शाम", "dopahar", "afternoon"))

    # 1. Deterministic explicit range match (highest accuracy for Indian '11 से 2 बजे तक' / 'from 11 to 2')
    m = _RANGE_RE.search(text or "")
    if m:
        sh, sm, sap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
        eh, em, eap = int(m.group(4)), int(m.group(5) or 0), m.group(6)
        if 0 <= sh <= 23 and 0 <= eh <= 23 and 0 <= sm <= 59 and 0 <= em <= 59:
            sh24 = _to_24h(sh, sap, is_pm_ctx and not sap)
            eh24 = _to_24h(eh, eap, is_pm_ctx and not eap)
            # Smart rollover: '11 to 2' -> 11:00 to 14:00 (3h), '9 to 1' -> 09:00 to 13:00 (4h)
            if (eh24 * 60 + em) <= (sh24 * 60 + sm) and eh24 < 12 and (not eap or eap.lower() in ("baje", "बजे")):
                eh24 += 12
            if (eh24 * 60 + em) > (sh24 * 60 + sm):
                date_part = base_dt.strftime("%Y-%m-%d")
                if not start_iso:
                    if any(k in low for k in ("parso", "परसों", "day after tomorrow")):
                        date_part = (base_dt + timedelta(days=2)).strftime("%Y-%m-%d")
                    elif any(k in low for k in ("kal", "कल", "tomorrow")):
                        date_part = (base_dt + timedelta(days=1)).strftime("%Y-%m-%d")
                s_dt = datetime.fromisoformat(f"{date_part}T{sh24:02d}:{sm:02d}:00+05:30")
                e_dt = datetime.fromisoformat(f"{date_part}T{eh24:02d}:{em:02d}:00+05:30")
                span = int((e_dt - s_dt).total_seconds() // 60)
                if 15 <= span <= 720:
                    return s_dt.isoformat(timespec="seconds"), e_dt.isoformat(timespec="seconds"), span

    # 2. Trust LLM end_iso / duration_minutes if sensible
    if start_iso and llm_end_iso:
        try:
            s_dt = datetime.fromisoformat(start_iso)
            e_dt = datetime.fromisoformat(str(llm_end_iso))
            if e_dt.tzinfo is None:
                e_dt = e_dt.replace(tzinfo=s_dt.tzinfo)
            span = int((e_dt - s_dt).total_seconds() // 60)
            if 15 <= span <= 720:
                return start_iso, e_dt.isoformat(timespec="seconds"), span
        except (ValueError, TypeError):
            pass

    if llm_duration_minutes is not None:
        try:
            cand = int(round(float(llm_duration_minutes)))
            if 15 <= cand <= 720:
                dur_min = cand
        except (ValueError, TypeError):
            pass

    # 3. Deterministic explicit duration ('for 3 hours', '2 ghante', '90 minutes')
    if dur_min == 60:
        mh = _DURATION_HOURS_RE.search(text or "")
        mm = _DURATION_MINS_RE.search(text or "")
        if mh:
            cand = int(round(float(mh.group(1)) * 60))
            if 15 <= cand <= 720:
                dur_min = cand
        elif mm:
            cand = int(mm.group(1))
            if 15 <= cand <= 720:
                dur_min = cand

    if start_iso:
        try:
            s_dt = datetime.fromisoformat(start_iso)
            if "T00:00:00" not in start_iso:
                end_iso = (s_dt + timedelta(minutes=dur_min)).isoformat(timespec="seconds")
        except (ValueError, TypeError):
            end_iso = None

    return start_iso, end_iso, dur_min


def _collapse_same_title_range_items(items: List[Dict[str, Any]], raw_text: str) -> List[Dict[str, Any]]:
    """
    If the LLM split a single range sentence ('11 से 2 बजे तक shopping') into TWO items
    with the same title on the same day (11:00 and 14:00), collapse them into ONE 3h block!
    """
    if len(items) < 2:
        return items
    merged: List[Dict[str, Any]] = []
    used: set[int] = set()
    for i, a in enumerate(items):
        if i in used:
            continue
        ta = (a.get("title") or "").strip().lower()
        da = a.get("due_iso")
        if da:
            try:
                adt = datetime.fromisoformat(da)
            except (ValueError, TypeError):
                adt = None
        else:
            adt = None

        span_start = adt
        span_end = None
        for j in range(i + 1, len(items)):
            if j in used:
                continue
            b = items[j]
            tb = (b.get("title") or "").strip().lower()
            db_iso = b.get("due_iso")
            if not ta or not tb or (ta != tb and not _titles_share_subject(ta, tb)):
                continue
            if not adt or not db_iso:
                continue
            try:
                bdt = datetime.fromisoformat(db_iso)
            except (ValueError, TypeError):
                continue
            if adt.strftime("%Y-%m-%d") != bdt.strftime("%Y-%m-%d"):
                continue
            gap_min = int(abs((bdt - adt).total_seconds()) // 60)
            if 30 <= gap_min <= 720 and (_RANGE_RE.search(raw_text) or ta == tb):
                lo, hi = (adt, bdt) if adt <= bdt else (bdt, adt)
                span_start = lo if (span_start is None or lo < span_start) else span_start
                span_end = hi if (span_end is None or hi > span_end) else span_end
                used.add(j)

        if span_start is not None and span_end is not None and span_end > span_start:
            comb = dict(a)
            comb["due_iso"] = span_start.isoformat(timespec="seconds")
            comb["end_iso"] = span_end.isoformat(timespec="seconds")
            comb["duration_minutes"] = int((span_end - span_start).total_seconds() // 60)
            comb["quote"] = raw_text
            merged.append(comb)
        else:
            merged.append(a)
    return merged


def is_prep_request(text: str) -> bool:
    low = (text or "").lower()
    verbs = (
        "prep", "prepare", "research", "guide", "document", "brief", "doc", "notes",
        "help", "madad", "मदद", "taiyari", "तैयारी", "तैयार", "बना दो", "बना दे",
        "कर दो", "कर दे", "kar do", "kar de", "questions", "ask", "search", "look up", "find out", "tell me about",
    )
    topics = ("interview", "इंटरव्यू", "bill", "passport", "visa", "tax", "itr", "exam", "rent")
    return any(v in low for v in verbs) and any(t in low for t in topics)


def _fmt_time_short(due_iso: str | None) -> str:
    if not due_iso:
        return "us time"
    try:
        dt = datetime.fromisoformat(due_iso)
        return dt.strftime("%I:%M %p").lstrip("0")
    except (ValueError, TypeError):
        return "us time"


def serialize_utterance(u: UtteranceLog) -> Dict[str, Any]:
    try:
        scores = json.loads(u.prism_scores_json)
    except (json.JSONDecodeError, TypeError, ValueError):
        scores = {"hard": 0.0, "soft": 0.0, "filler": 1.0}
    return {
        "id": u.id,
        "timestamp_ist": u.timestamp_ist,
        "source_type": u.source_type,
        "stt_engine": u.stt_engine,
        "detected_lang": u.detected_lang,
        "transcript_text": u.transcript_text,
        "audio_purged": bool(u.audio_purged),
        "classification": u.classification,
        "tone": getattr(u, "tone", None),
        "social_scene": getattr(u, "social_scene", None),
        "speak_decision": getattr(u, "speak_decision", None),
        "thought": getattr(u, "thought", None),
        "prism_scores": scores,
    }


def serialize_commitment(c: Commitment) -> Dict[str, Any]:
    raw_hist = getattr(c, "deferral_history_json", None) or "[]"
    try:
        deferral_history = json.loads(raw_hist) if isinstance(raw_hist, str) else list(raw_hist)
    except (json.JSONDecodeError, TypeError, ValueError):
        deferral_history = []
    try:
        subtasks = json.loads(getattr(c, "subtasks_json", None) or "[]")
        if not isinstance(subtasks, list):
            subtasks = []
    except (json.JSONDecodeError, TypeError, ValueError):
        subtasks = []
    return {
        "id": c.id,
        "utterance_id": c.utterance_id,
        "title": c.title,
        "direction": c.direction,
        "counterparty": c.counterparty,
        "due_iso": c.due_iso,
        "end_iso": getattr(c, "end_iso", None),
        "duration_minutes": int(getattr(c, "duration_minutes", 60) or 60),
        "status": c.status,
        "sincerity_prob": round(float(c.sincerity_prob or 0.0), 4),
        "deferral_count": int(c.deferral_count or 0),
        "deferral_risk_prob": round(float(c.deferral_risk_prob or 0.0), 4),
        "deferral_history": deferral_history,
        "proof_summary": getattr(c, "proof_summary", None),
        "proof_verified": bool(getattr(c, "proof_verified", False)),
        "accountability_friend": getattr(c, "accountability_friend", None),
        "completed_at": getattr(c, "completed_at", None),
        "subtasks": subtasks,
        "recurrence_rule": getattr(c, "recurrence_rule", None),
        "streak_count": int(getattr(c, "streak_count", 0) or 0),
        "pact_code": getattr(c, "pact_code", None),
        "external_uid": getattr(c, "external_uid", None),
        "collision_with_id": c.collision_with_id,
        "cowork_draft_text": c.cowork_draft_text,
        "cowork_draft_localized": c.cowork_draft_localized,
        "localized_lang": c.localized_lang,
        "gcal_url": c.gcal_url,
        "whatsapp_url": c.whatsapp_url,
        "ics_payload": c.ics_payload,
        "reminder_sent": bool(c.reminder_sent),
        "created_at": c.created_at,
    }


def _find_duplicate_commitment(
    db: Session,
    title: str,
    direction: str,
    due_iso: str | None,
) -> Commitment | None:
    """
    Prevent creating 2–3 duplicate cards when the user repeats the same promise
    in consecutive speech chunks or types it multiple times.
    """
    norm_new = re.sub(r"[^a-z0-9\u0900-\u0D7F]+", " ", (title or "").lower()).strip()
    if not norm_new:
        return None
    active = (
        db.query(Commitment)
        .filter(
            Commitment.direction == direction,
            Commitment.status.in_(["scheduled", "soft_maybe", "circuit_broken"]),
        )
        .all()
    )
    target_dt = None
    if due_iso:
        try:
            target_dt = datetime.fromisoformat(due_iso)
        except PARSE_ERRORS:
            target_dt = None

    for other in active:
        norm_old = re.sub(r"[^a-z0-9\u0900-\u0D7F]+", " ", (other.title or "").lower()).strip()
        same_text = norm_new == norm_old or (
            len(norm_new) >= 8 and len(norm_old) >= 8 and (norm_new in norm_old or norm_old in norm_new)
        )
        if not same_text and not _titles_share_subject(other.title, title):
            continue
        if not same_text:
            # Require stronger overlap when titles aren't exact/substring matches
            tok_a = {w for w in norm_new.split() if len(w) > 2 and w not in _STOP_WORDS}
            tok_b = {w for w in norm_old.split() if len(w) > 2 and w not in _STOP_WORDS}
            if not tok_a or not tok_b:
                continue
            overlap = len(tok_a & tok_b) / min(len(tok_a), len(tok_b))
            if overlap < 0.75:
                continue

        # Check time closeness: same date/unscheduled or within 60 minutes
        if target_dt is None and not other.due_iso:
            return other
        if target_dt is not None and other.due_iso:
            try:
                odt = datetime.fromisoformat(other.due_iso)
                if abs((target_dt - odt).total_seconds()) <= 60 * 60:
                    return other
                if "T00:00:00" in other.due_iso and target_dt.strftime("%Y-%m-%d") == odt.strftime("%Y-%m-%d"):
                    return other
            except PARSE_ERRORS:
                continue
        elif same_text:
            return other
    return None


def _detect_collision(
    db: Session,
    due_iso: str | None,
    exclude_id: str | None = None,
    duration_minutes: int = 60,
) -> str | None:
    if not due_iso or "T00:00:00" in due_iso:
        return None
    try:
        s_a = datetime.fromisoformat(due_iso)
    except PARSE_ERRORS:
        return None
    dur_a = max(15, min(720, int(duration_minutes or 60)))
    e_a = s_a + timedelta(minutes=dur_a)
    active = db.query(Commitment).filter(Commitment.status.in_(["scheduled", "circuit_broken", "soft_maybe"])).all()
    for other in active:
        if exclude_id and other.id == exclude_id:
            continue
        if not other.due_iso or "T00:00:00" in other.due_iso:
            continue
        try:
            s_b = datetime.fromisoformat(other.due_iso)
            dur_b = max(15, min(720, int(getattr(other, "duration_minutes", 60) or 60)))
            e_b = s_b + timedelta(minutes=dur_b)
            # True interval overlap (so a 12:30 PM task collides with 11:00 AM–2:00 PM Shopping!)
            if s_a < e_b and s_b < e_a:
                return other.id
        except PARSE_ERRORS:
            continue
    return None


def process_utterance(
    db: Session,
    transcript: str,
    source_type: str = "manual_text",
    stt_engine: str = "text",
    detected_lang: str = "hi-IN",
    audio_purged: bool = True,
    use_recent_context: bool = True,
) -> Dict[str, Any]:
    """
    Core Pakka pipeline:
    Transcript -> Sarvam 105B (extract + IST resolve + collision)
               -> Sarvam Prism Gate 1 (sincerity)
               -> Deferral match -> Sarvam Prism Gate 2 (loop risk)
               -> Cowork First-Mile Action Pack (for hard commitments)
               -> SQLite persistence + WS events
    """
    clean = (transcript or "").strip()
    if not clean or clean.startswith("request_id="):
        return {
            "ignored": True,
            "reason": "empty_speech",
            "utterance": None,
            "commitments": [],
            "notes": [],
            "audio_purged": True,
            "bytes_saved": 0,
            "events_emitted": [],
            "assistant_reply": None,
        }
    detected_lang = detect_indic_language(clean, default_lang=detected_lang)
    now_iso = now_ist_iso()
    events_emitted: List[Dict[str, Any]] = []

    # PRIMARY: Unified Sarvam 105B Chain-of-Thought + Tool-Calling Shadow Brain
    # Understands true meaning (zero catch-phrases), emotional tone, active vs passive talk,
    # full day context, and replies in the exact language & script the user spoke!
    # Cleanly falls through to the deterministic/offline path when SARVAM_API_KEY is unset or unavailable.
    if source_type in ("ambient_mic", "manual_text") and os.getenv("PAKKA_DISABLE_BRAIN") != "1":
        brain_plan = reason_and_plan(db, clean, source_type=source_type, detected_lang=detected_lang)
        if brain_plan is not None:
            utterance_id = f"utt_{uuid.uuid4().hex[:10]}"
            outcome = execute_brain_plan(
                db=db,
                plan=brain_plan,
                raw_text=clean,
                utterance_id=utterance_id,
                detected_lang=detected_lang,
            )
            utt = UtteranceLog(
                id=utterance_id,
                timestamp_ist=now_iso,
                source_type=source_type,
                stt_engine=stt_engine,
                detected_lang=detected_lang,
                transcript_text=clean,
                audio_purged=audio_purged,
                classification=outcome["classification"],
                tone=outcome.get("tone"),
                social_scene=outcome.get("social_scene"),
                speak_decision=outcome.get("speak_decision"),
                thought=outcome.get("thought"),
                prism_scores_json=json.dumps(outcome["scores"]),
            )
            db.add(utt)
            db.commit()
            db.refresh(utt)
            return {
                "utterance": serialize_utterance(utt),
                "commitments": [serialize_commitment(c) for c in outcome["commitments"]],
                "notes": outcome["notes"],
                "audio_purged": True,
                "bytes_saved": 0,
                "events_emitted": outcome["events_emitted"],
                "assistant_reply": outcome["assistant_reply"],
            }

    # FALLBACK (offline / no API key / LLM timeout): deterministic slot + command router
    #    If Pakka just asked for a missing detail (city, phone number, clarification),
    #    treat the user's very next reply (even 1 word like "Bangalore" or "9876543210") as the answer.
    pending_slot = get_pending_slot()
    if pending_slot is not None:
        followup = interpret_pending_slot_reply(clean, pending_slot)
        if followup is not None:
            clear_pending_slot()
            utterance_id = f"utt_{uuid.uuid4().hex[:10]}"
            f_action = followup["action"]
            if f_action == "cancel":
                reply_msg = "Ji, theek hai — maine chhod diya hai." if detected_lang == "hi-IN" else "Sure, I've skipped that."
                record_turn("user", clean, intent="followup_cancel")
                record_turn("assistant", reply_msg, intent="followup_cancel")
                tts = synthesize_speech(reply_msg, language_code=detected_lang)
                action_reply = {
                    "question": clean,
                    "answer": reply_msg,
                    "intent": "followup_cancel",
                    "actions": [],
                    "today_free_slots": [],
                    "tomorrow_free_slots": [],
                    "audio_base64": tts.get("audio_base64"),
                    "audio_format": tts.get("format", "mp3"),
                }
            elif f_action == "provide_phone":
                meta = pending_slot.get("meta") or {}
                cname = str(meta.get("contact_name") or "Contact")
                upsert_contact(db, name=cname, phone=followup["phone"], relation=str(meta.get("relation") or "family"))
                action_reply = execute_personal_action(
                    db=db,
                    cmd={"intent": "call", "target": cname},
                    raw_text=f"Call {cname} {followup['phone']}",
                    language_code=detected_lang,
                    utterance_id=utterance_id,
                )
            elif f_action == "provide_city":
                meta = pending_slot.get("meta") or {}
                cat = str(meta.get("category") or "movie_timings")
                city = followup["city"]
                base_q = str(pending_slot.get("original_query") or "").strip()
                merged_q = f"{base_q} in {city}".strip()
                action_reply = execute_personal_action(
                    db=db,
                    cmd={"intent": "universal", "category": cat, "query": merged_q},
                    raw_text=merged_q,
                    language_code=detected_lang,
                    utterance_id=utterance_id,
                )
            else:
                # Re-run combined clarification query as full universal/schedule context
                combined = f"{pending_slot.get('original_query', '')} — {followup.get('answer', clean)}".strip()
                action_reply = execute_personal_action(
                    db=db,
                    cmd={"intent": "universal", "category": "universal_agent", "query": combined},
                    raw_text=combined,
                    language_code=detected_lang,
                    utterance_id=utterance_id,
                )

            utt = UtteranceLog(
                id=utterance_id,
                timestamp_ist=now_iso,
                source_type=source_type,
                stt_engine=stt_engine,
                detected_lang=detected_lang,
                transcript_text=clean,
                audio_purged=audio_purged,
                classification="question",
                prism_scores_json=json.dumps({"hard": 1.0, "soft": 0.0, "filler": 0.0}),
            )
            db.add(utt)
            db.commit()
            db.refresh(utt)
            return {
                "utterance": serialize_utterance(utt),
                "commitments": [],
                "notes": [],
                "audio_purged": True,
                "bytes_saved": 0,
                "events_emitted": [],
                "assistant_reply": action_reply,
            }

    # 1. Fast-path executable Personal Assistant commands (Call Mamma, WhatsApp X, Save Note, Search, Universal)
    direct_cmd = detect_direct_command(clean)
    if direct_cmd is not None:
        clear_pending_slot()
        utterance_id = f"utt_{uuid.uuid4().hex[:10]}"
        action_reply = execute_personal_action(
            db=db,
            cmd=direct_cmd,
            raw_text=clean,
            language_code=detected_lang,
            utterance_id=utterance_id,
        )
        cls_label = "note" if direct_cmd["intent"] == "save_note" else "question"
        utt = UtteranceLog(
            id=utterance_id,
            timestamp_ist=now_iso,
            source_type=source_type,
            stt_engine=stt_engine,
            detected_lang=detected_lang,
            transcript_text=clean,
            audio_purged=audio_purged,
            classification=cls_label,
            prism_scores_json=json.dumps({"hard": 1.0, "soft": 0.0, "filler": 0.0}),
        )
        db.add(utt)
        db.commit()
        db.refresh(utt)
        done_events = [
            {"type": "COMMITMENT_COMPLETED", "commitment": cc}
            for cc in (action_reply.get("completed_commitments") or [])
        ]
        return {
            "utterance": serialize_utterance(utt),
            "commitments": [],
            "notes": [action_reply["saved_note"]] if action_reply.get("saved_note") else [],
            "audio_purged": True,
            "bytes_saved": 0,
            "events_emitted": done_events,
            "assistant_reply": action_reply,
        }

    # 2. Fast-path Schedule / Upcoming / Time-of-Day Q&A (prevents Hindi/Hinglish questions from being misclassified as filler!)
    if is_schedule_question(clean):
        utterance_id = f"utt_{uuid.uuid4().hex[:10]}"
        qa_reply = answer_schedule_question(db, clean, language_code=detected_lang, speak=True)
        record_turn("user", clean, intent="schedule_qa")
        record_turn("assistant", str(qa_reply.get("answer") or ""), intent="schedule_qa")
        utt = UtteranceLog(
            id=utterance_id,
            timestamp_ist=now_iso,
            source_type=source_type,
            stt_engine=stt_engine,
            detected_lang=detected_lang,
            transcript_text=clean,
            audio_purged=audio_purged,
            classification="question",
            prism_scores_json=json.dumps({"hard": 0.0, "soft": 0.0, "filler": 0.0}),
        )
        db.add(utt)
        db.commit()
        db.refresh(utt)
        return {
            "utterance": serialize_utterance(utt),
            "commitments": [],
            "notes": [],
            "audio_purged": True,
            "bytes_saved": 0,
            "events_emitted": [],
            "assistant_reply": qa_reply,
        }

    open_rows = (
        db.query(Commitment)
        .filter(Commitment.status.in_(["scheduled", "soft_maybe", "circuit_broken"]))
        .order_by(Commitment.created_at.desc())
        .limit(20)
        .all()
    )
    open_dicts = [serialize_commitment(c) for c in open_rows]

    # Full day context snapshot (tasks, overlaps, completed, notes, contacts + multi-turn dialogue!)
    recent_context = build_day_context(db) if use_recent_context else ""

    extraction = extract_commitments(clean, now_iso, open_dicts, recent_context=recent_context)
    if isinstance(extraction, dict):
        extracted = extraction.get("items") or []
        extracted_notes = extraction.get("notes") or []
        clarification_q = extraction.get("clarification_question")
        conv_type = str(extraction.get("conversation_type") or "chatter")
        llm_addressed = bool(extraction.get("addressed_to_pakka", False))
    else:
        extracted = extraction or []
        extracted_notes = []
        clarification_q = None
        conv_type = "commitment" if extracted else "chatter"
        llm_addressed = False

    addressed = is_addressed_to_pakka(clean, source_type=source_type, llm_flagged=llm_addressed)

    saved_notes: List[Dict[str, Any]] = []
    best_classification = "none"
    best_scores = {"hard": 0.05, "soft": 0.15, "filler": 0.80}
    created_or_updated: List[Commitment] = []

    utterance_id = f"utt_{uuid.uuid4().hex[:10]}"
    assistant_reply = None

    for n in extracted_notes:
        ntitle = str((n or {}).get("title") or "").strip()
        ncontent = str((n or {}).get("content") or "").strip()
        if not ntitle and not ncontent:
            continue
        note_row = save_note_dedup(
            db=db,
            title=ntitle or ncontent[:60],
            content=ncontent or ntitle,
            category=str((n or {}).get("category") or "general"),
            utterance_id=utterance_id,
        )
        saved_notes.append(
            {
                "id": note_row.id,
                "title": note_row.title,
                "content": note_row.content,
                "category": note_row.category,
                "created_at": note_row.created_at,
            }
        )

    # Active Agent Prep trigger: run live web research ONLY when directly typed or actively addressed to Pakka
    if is_prep_request(clean) and (addressed or source_type == "manual_text"):
        pack = research_and_prepare_task(title=clean[:90], counterparty=None, due_iso=None, draft_text=clean)
        web_n = int(pack.get("web_sources_count") or 0)
        answer_msg = (
            f"Maine {web_n} live web results ke saath aapka prep brief ready kar diya hai — neeche dekh ya download kar sakte hain."
            if (detected_lang == "hi-IN" and web_n > 0)
            else (
                "Maine iske liye aapka prep brief ready kar diya hai — neeche dekh ya download kar sakte hain."
                if detected_lang == "hi-IN"
                else (
                    f"I searched the web ({web_n} live sources) and prepared your brief below — view or download it!"
                    if web_n > 0
                    else "I've prepared your brief and action checklist — view or download it right below!"
                )
            )
        )
        tts = synthesize_speech(answer_msg, language_code=detected_lang)
        assistant_reply = {
            "question": clean,
            "answer": answer_msg,
            "today_free_slots": [],
            "tomorrow_free_slots": [],
            "audio_base64": tts.get("audio_base64"),
            "audio_format": tts.get("format", "wav"),
            "research_pack": pack,
        }
        utt = UtteranceLog(
            id=utterance_id,
            timestamp_ist=now_iso,
            source_type=source_type,
            stt_engine=stt_engine,
            detected_lang=detected_lang,
            transcript_text=clean,
            audio_purged=audio_purged,
            classification="question",
            prism_scores_json=json.dumps({"hard": 0.9, "soft": 0.05, "filler": 0.05}),
        )
        db.add(utt)
        db.commit()
        db.refresh(utt)
        return {
            "utterance": serialize_utterance(utt),
            "commitments": [],
            "audio_purged": True,
            "bytes_saved": 0,
            "events_emitted": [],
            "assistant_reply": assistant_reply,
        }

    # Personal Assistant mode: ONLY answer aloud if user actively addressed Pakka or typed directly
    is_upcoming_q = bool(
        re.search(
            r"(?:what\s+is|what'?s)\s+(?:upcoming|next)|upcoming\s+(?:event|task|schedule|plan)|"
            r"(?:mera|meri|aaj|kal)\s+(?:next|agla|agli)|(?:next|agla|agli)\s+(?:kya|kaam|event|schedule)|"
            r"(?:subah|dopahar|shaam|raat|morning|afternoon|evening|tonight|night|सुबह|दोपहर|शाम|रात)"
            r"\s+(?:ko|mein|me|को|में)?\s*(?:kya|koi)\s*(?:kaam|hai|scheduled|plan|karna|काम|है|प्लान)|"
            r"what(?:'s|\s+do\s+i\s+have)\s+(?:this\s+|tomorrow\s+)?(?:morning|afternoon|evening|tonight|night)",
            clean,
            re.IGNORECASE,
        )
    )
    if (conv_type == "question" or is_upcoming_q) and not extracted and addressed:
        assistant_reply = answer_schedule_question(db, clean, language_code=detected_lang, speak=True)
        utt = UtteranceLog(
            id=utterance_id,
            timestamp_ist=now_iso,
            source_type=source_type,
            stt_engine=stt_engine,
            detected_lang=detected_lang,
            transcript_text=clean,
            audio_purged=audio_purged,
            classification="question",
            prism_scores_json=json.dumps({"hard": 0.0, "soft": 0.0, "filler": 0.0}),
        )
        db.add(utt)
        db.commit()
        db.refresh(utt)
        return {
            "utterance": serialize_utterance(utt),
            "commitments": [],
            "audio_purged": True,
            "bytes_saved": 0,
            "events_emitted": [],
            "assistant_reply": assistant_reply,
        }

    # Prism sanity check + safety net when 105B returned 0 items
    if not extracted:
        if saved_notes:
            best_classification = "note"
            best_scores = {"hard": 0.0, "soft": 0.0, "filler": 0.0}
        else:
            gate = evaluate_sincerity(clean, clean)
            best_scores = gate["scores"]
            if best_scores["hard"] >= 0.45:
                recovered = force_extract_commitments(clean, now_iso, open_dicts, recent_context=recent_context)
                if recovered:
                    extracted = recovered
                    conv_type = "commitment"
            if not extracted:
                if conv_type == "chatter" and best_scores["hard"] < 0.40:
                    best_classification = "chatter"
                else:
                    best_classification = gate["classification"]

    if extracted:
        extracted = _collapse_same_title_range_items(extracted, clean)
        for item in extracted:
            quote = (item.get("quote") or clean).strip()
            title = (item.get("title") or quote[:64]).strip()
            direction = item.get("direction") if item.get("direction") in ("outbound", "inbound") else "outbound"
            counterparty = item.get("counterparty") or ("Self" if direction == "outbound" else "Contact")
            # Strictly scope time resolution to the item's own tight quote first so timings
            # from other tasks in a long multi-person chat never cross-contaminate!
            due_iso = resolve_indian_time_slot(quote, now_iso, item.get("due_iso"))
            if not due_iso and len(extracted) == 1:
                due_iso = resolve_indian_time_slot(clean, now_iso, None)
            range_text = clean if len(extracted) == 1 else quote
            due_iso, end_iso, duration_minutes = resolve_time_range(
                range_text,
                now_iso,
                due_iso,
                llm_end_iso=item.get("end_iso"),
                llm_duration_minutes=item.get("duration_minutes"),
            )
            matched_id = item.get("matched_existing_id")
            is_reschedule = bool(item.get("is_reschedule"))
            is_update = bool(item.get("is_update"))

            # Handle cross-chunk completion/update merging ONLY when it's genuinely the same task
            if matched_id and is_update and not is_reschedule:
                existing = db.query(Commitment).filter(Commitment.id == matched_id).first()
                if existing and _titles_share_subject(existing.title, title):
                    if title:
                        existing.title = title
                    if counterparty:
                        existing.counterparty = counterparty
                    if direction in ("outbound", "inbound"):
                        existing.direction = direction
                    if due_iso:
                        existing.due_iso = due_iso
                    prism_context = f"Task: {existing.title}. Statement: {quote}"
                    gate = evaluate_sincerity(quote, prism_context)
                    existing.sincerity_prob = gate["sincerity_prob"]
                    if gate["classification"] == "hard" and existing.status == "soft_maybe":
                        existing.status = "scheduled"
                    if existing.status == "scheduled":
                        pack = generate_first_mile_pack(
                            existing.title, quote, existing.direction, existing.counterparty, existing.due_iso
                        )
                        existing.cowork_draft_text = pack.get("cowork_draft_text")
                        existing.gcal_url = pack.get("gcal_url")
                        existing.whatsapp_url = pack.get("whatsapp_url")
                        existing.ics_payload = pack.get("ics_payload")
                    col_id = _detect_collision(db, existing.due_iso, exclude_id=existing.id)
                    existing.collision_with_id = col_id
                    db.commit()
                    db.refresh(existing)
                    created_or_updated.append(existing)
                    if col_id:
                        events_emitted.append(
                            {
                                "type": "COLLISION_DETECTED",
                                "commitment": serialize_commitment(existing),
                                "collision_with_id": col_id,
                            }
                        )
                    if best_classification == "none" or gate["scores"]["hard"] >= best_scores["hard"]:
                        best_classification = gate["classification"]
                        best_scores = gate["scores"]
                    continue

            # Handle conversational reschedule ONLY when it genuinely refers to the same task
            if matched_id and is_reschedule:
                existing = db.query(Commitment).filter(Commitment.id == matched_id).first()
                if existing and _titles_share_subject(existing.title, title):
                    # Clear old collision partners pointing to this item before moving
                    old_partners = db.query(Commitment).filter(Commitment.collision_with_id == existing.id).all()
                    for p in old_partners:
                        p.collision_with_id = None

                    risk = evaluate_deferral_risk(existing.title, int(existing.deferral_count or 0) + 1, quote)
                    existing.deferral_risk_prob = risk["procrastination_loop"]

                    is_legit_move = bool(due_iso) and (risk["legitimate_reschedule"] >= 0.45 or risk["procrastination_loop"] < 0.65)
                    if due_iso:
                        existing.due_iso = due_iso
                        links = build_calendar_and_wa_links(
                            existing.title,
                            existing.counterparty,
                            existing.direction,
                            existing.due_iso,
                            existing.cowork_draft_text or existing.title,
                        )
                        existing.gcal_url = links["gcal_url"]
                        existing.whatsapp_url = links["whatsapp_url"]
                        existing.ics_payload = links["ics_payload"]

                    new_col = _detect_collision(db, existing.due_iso, exclude_id=existing.id)
                    existing.collision_with_id = new_col
                    if new_col:
                        col_partner = db.query(Commitment).filter(Commitment.id == new_col).first()
                        if col_partner and not col_partner.collision_with_id:
                            col_partner.collision_with_id = existing.id

                    if is_legit_move:
                        events_emitted.append(
                            {
                                "type": "RESCHEDULED",
                                "commitment": serialize_commitment(existing),
                            }
                        )
                    else:
                        existing.deferral_count = int(existing.deferral_count or 0) + 1
                        if risk["trigger_circuit_breaker"]:
                            existing.status = "circuit_broken"
                            events_emitted.append(
                                {
                                    "type": "CIRCUIT_BREAKER_TRIGGERED",
                                    "commitment": serialize_commitment(existing),
                                }
                            )
                    db.commit()
                    db.refresh(existing)
                    created_or_updated.append(existing)
                    best_classification = "hard"
                    best_scores = {"hard": 0.90, "soft": 0.08, "filler": 0.02}
                    continue

            # Prism Gate 1: score ONLY the tight extracted quote so rambling chatter doesn't dilute probability
            prism_context = f"Task: {title}. Statement: {quote}"
            gate = evaluate_sincerity(quote, prism_context)
            cls = gate["classification"]
            scores = gate["scores"]
            if best_classification == "none" or scores["hard"] >= best_scores["hard"]:
                best_classification = cls
                best_scores = scores

            # Polite fillers are NOT added to Promise Ledger — only shown struck-through in Live Prism Stream
            if cls == "filler":
                continue

            # Deduplicate repeated identical promises (never schedule the same thing 3 times!)
            dup = _find_duplicate_commitment(db, title, direction, due_iso)
            if dup is not None:
                if due_iso and (not dup.due_iso or "T00:00:00" in dup.due_iso) and "T00:00:00" not in due_iso:
                    dup.due_iso = due_iso
                    links = build_calendar_and_wa_links(
                        dup.title, dup.counterparty, dup.direction, dup.due_iso, dup.cowork_draft_text or dup.title
                    )
                    dup.gcal_url = links["gcal_url"]
                    dup.whatsapp_url = links["whatsapp_url"]
                    dup.ics_payload = links["ics_payload"]
                    db.commit()
                    db.refresh(dup)
                created_or_updated.append(dup)
                continue

            # Deterministic interval overlap check (uses duration_minutes!)
            collision_id = _detect_collision(db, due_iso, duration_minutes=duration_minutes)

            cowork_data = {
                "cowork_draft_text": None,
                "gcal_url": None,
                "whatsapp_url": None,
                "ics_payload": None,
            }
            if cls == "hard":
                cowork_data = generate_first_mile_pack(
                    title, quote, direction, counterparty, due_iso, duration_minutes=duration_minutes
                )

            localized_draft = None
            localized_lang = None
            if cowork_data.get("cowork_draft_text") and detected_lang not in ("en-IN", "hi-IN"):
                tr = translate_text(cowork_data["cowork_draft_text"], target_language_code=detected_lang)
                localized_draft = tr.get("translated_text")
                localized_lang = detected_lang

            c = Commitment(
                id=f"cmt_{uuid.uuid4().hex[:10]}",
                utterance_id=utterance_id,
                title=title,
                direction=direction,
                counterparty=counterparty,
                due_iso=due_iso,
                end_iso=end_iso,
                duration_minutes=duration_minutes,
                status=gate["status"],
                sincerity_prob=gate["sincerity_prob"],
                deferral_count=0,
                deferral_risk_prob=0.0,
                collision_with_id=collision_id,
                cowork_draft_text=cowork_data.get("cowork_draft_text"),
                cowork_draft_localized=localized_draft,
                localized_lang=localized_lang,
                gcal_url=cowork_data.get("gcal_url"),
                whatsapp_url=cowork_data.get("whatsapp_url"),
                ics_payload=cowork_data.get("ics_payload"),
                reminder_sent=False,
                created_at=now_iso,
            )
            db.add(c)
            db.commit()
            db.refresh(c)
            created_or_updated.append(c)

            if collision_id:
                other = db.query(Commitment).filter(Commitment.id == collision_id).first()
                if other and not other.collision_with_id:
                    other.collision_with_id = c.id
                    db.commit()
                other_title = other.title if other else "another task"
                t_label = _fmt_time_short(c.due_iso)
                alert_msg = (
                    f"Dono Calendar par save ho gaye hain — {t_label} par '{c.title}' aur '{other_title}' overlap kar rahe hain. Chahein toh baad mein shift kar sakte hain."
                    if detected_lang == "hi-IN"
                    else f"Both are scheduled at {t_label} — '{c.title}' overlaps with '{other_title}'. You can shift either anytime on your Calendar."
                )
                if detected_lang not in ("hi-IN", "en-IN"):
                    alert_msg = translate_text(alert_msg, target_language_code=detected_lang).get("translated_text") or alert_msg
                audio_b64 = None
                audio_fmt = "mp3"
                # Only speak aloud when actively addressed or typed directly — never interrupt family/phone calls
                if addressed and source_type in ("ambient_mic", "manual_text"):
                    tts = synthesize_speech(alert_msg, language_code=detected_lang)
                    audio_b64 = tts.get("audio_base64")
                    audio_fmt = tts.get("format", "mp3")
                events_emitted.append(
                    {
                        "type": "COLLISION_DETECTED",
                        "commitment": serialize_commitment(c),
                        "collision_with_id": collision_id,
                        "spoken_alert": alert_msg,
                        "audio_base64": audio_b64,
                        "audio_format": audio_fmt,
                    }
                )

    utt = UtteranceLog(
        id=utterance_id,
        timestamp_ist=now_iso,
        source_type=source_type,
        stt_engine=stt_engine,
        detected_lang=detected_lang,
        transcript_text=clean,
        audio_purged=audio_purged,
        classification=best_classification,
        prism_scores_json=json.dumps(best_scores),
    )
    db.add(utt)
    db.commit()
    db.refresh(utt)

    # Link saved notes to final utterance_id
    if saved_notes:
        for sn in saved_notes:
            row = db.query(Note).filter(Note.id == sn["id"]).first()
            if row:
                row.utterance_id = utterance_id
        db.commit()

    # Speak clarification follow-ups aloud when actively talking to Pakka (both mic & typed text!),
    # and remember the pending clarification slot so the next short reply completes it smoothly!
    # Passive room chatter never enters here because `addressed` is False.
    if clarification_q and addressed and source_type in ("manual_text", "ambient_mic"):
        set_pending_slot(
            slot_type="clarification",
            original_query=clean,
            original_intent="clarification",
            prompt_text=clarification_q,
        )
        record_turn("user", clean, intent="clarification")
        record_turn("assistant", clarification_q, intent="clarification")
        tts = synthesize_speech(clarification_q, language_code=detected_lang)
        assistant_reply = {
            "question": clean,
            "answer": clarification_q,
            "today_free_slots": [],
            "tomorrow_free_slots": [],
            "audio_base64": tts.get("audio_base64"),
            "audio_format": tts.get("format", "mp3"),
        }
    else:
        if created_or_updated:
            clear_pending_slot()
        record_turn("user", clean, intent=best_classification)

    return {
        "utterance": serialize_utterance(utt),
        "commitments": [serialize_commitment(c) for c in created_or_updated],
        "notes": saved_notes,
        "audio_purged": True,
        "bytes_saved": 0,
        "events_emitted": events_emitted,
        "assistant_reply": assistant_reply,
    }
