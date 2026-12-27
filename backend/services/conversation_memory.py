from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.db import Commitment, Contact, Note, get_current_session_id, now_ist, sanitize_session_id

_LOCK = threading.Lock()
_DIALOGUE: dict[str, List[Dict[str, Any]]] = {}
_PENDING_SLOTS: dict[str, Dict[str, Any]] = {}
_AMBIENT_SCENES: dict[str, List[Dict[str, Any]]] = {}
_LAST_SPOKEN_AT: dict[str, float] = {}

_SLOT_TTL_SECONDS = 180.0
_MAX_TURNS = 8

_CITY_SKIP_WORDS = {
    "yes", "no", "nahi", "haan", "ha", "ok", "okay", "thanks", "thank", "bye",
    "stop", "cancel", "nevermind", "forget", "skip", "haan ji", "acha", "accha",
    "hmm", "hm", "uh", "um", "hello", "hi", "hey", "pakka",
    "नहीं", "हाँ", "हा", "अच्छा", "ठीक", "बाय", "रुक", "रहने", "छोड़ो",
}

_PHONE_DIGITS_RE = re.compile(r"(?:\+?91[\s\-]?)?([6-9]\d{9})\b|\b(\d{10,12})\b")

_CANCEL_FOLLOWUP_RE = re.compile(
    r"^(?:no|nahi|nope|cancel|stop|nevermind|forget\s+it|skip|leave\s+it|chhodo|rehne\s+do|नहीं|रहने\s+दो|छोड़ो)[.!?।]*$",
    re.IGNORECASE,
)


def _sid(session_id: str | None = None) -> str:
    return sanitize_session_id(session_id or get_current_session_id())


def record_turn(
    role: str,
    text: str,
    intent: str | None = None,
    session_id: str | None = None,
) -> None:
    clean = (text or "").strip()
    if not clean:
        return
    sid = _sid(session_id)
    now_ts = time.time()
    with _LOCK:
        hist = _DIALOGUE.setdefault(sid, [])
        hist.append({
            "role": role,
            "text": clean[:320],
            "intent": intent or "",
            "ts": now_ts,
        })
        if len(hist) > _MAX_TURNS:
            _DIALOGUE[sid] = hist[-_MAX_TURNS:]
        if role == "assistant":
            _LAST_SPOKEN_AT[sid] = now_ts


def record_ambient_scene(scene: str, decision: str, tone: str, session_id: str | None = None) -> None:
    sid = _sid(session_id)
    with _LOCK:
        arr = _AMBIENT_SCENES.setdefault(sid, [])
        arr.append({"scene": scene, "decision": decision, "tone": tone, "ts": time.time()})
        if len(arr) > 6:
            _AMBIENT_SCENES[sid] = arr[-6:]


def get_room_awareness_summary(session_id: str | None = None) -> str:
    sid = _sid(session_id)
    now_ts = time.time()
    with _LOCK:
        last_spoken = _LAST_SPOKEN_AT.get(sid)
        scenes = list(_AMBIENT_SCENES.get(sid, []))
    recent = [s for s in scenes if (now_ts - s["ts"]) <= 300]
    parts: List[str] = []
    if last_spoken is not None:
        gap = int(now_ts - last_spoken)
        if gap <= 300:
            parts.append(f"Pakka last spoke {gap}s ago")
        else:
            parts.append("Pakka has been silent for >5 min")
    else:
        parts.append("Pakka has not spoken yet this session")
    if recent:
        trail = " -> ".join(f"{r['scene']}({r['decision']})" for r in recent[-4:])
        parts.append(f"Recent room flow: {trail}")
    return " | ".join(parts)


def get_recent_dialogue(max_turns: int = 6, max_age_sec: float = 600.0, session_id: str | None = None) -> List[Dict[str, Any]]:
    sid = _sid(session_id)
    cutoff = time.time() - max_age_sec
    with _LOCK:
        rows = [dict(r) for r in _DIALOGUE.get(sid, []) if r.get("ts", 0) >= cutoff]
    return rows[-max_turns:]


def format_recent_dialogue(max_turns: int = 6, session_id: str | None = None) -> str:
    turns = get_recent_dialogue(max_turns=max_turns, session_id=session_id)
    if not turns:
        return ""
    lines = []
    for t in turns:
        who = "Pakka" if t["role"] == "assistant" else "User"
        lines.append(f"{who}: {t['text']}")
    return "\n".join(lines)


def set_pending_slot(
    slot_type: str,
    original_query: str,
    original_intent: str,
    prompt_text: str,
    meta: Optional[Dict[str, Any]] = None,
    session_id: str | None = None,
) -> None:
    sid = _sid(session_id)
    with _LOCK:
        _PENDING_SLOTS[sid] = {
            "slot_type": slot_type,
            "original_query": (original_query or "").strip(),
            "original_intent": original_intent,
            "prompt_text": (prompt_text or "").strip(),
            "meta": dict(meta or {}),
            "expires_at": time.time() + _SLOT_TTL_SECONDS,
        }


def get_pending_slot(session_id: str | None = None) -> Optional[Dict[str, Any]]:
    sid = _sid(session_id)
    with _LOCK:
        slot = _PENDING_SLOTS.get(sid)
        if not slot:
            return None
        if time.time() > float(slot.get("expires_at", 0)):
            _PENDING_SLOTS.pop(sid, None)
            return None
        return dict(slot)


def clear_pending_slot(session_id: str | None = None) -> None:
    sid = _sid(session_id)
    with _LOCK:
        _PENDING_SLOTS.pop(sid, None)


def clear_session_memory(session_id: str | None = None) -> None:
    sid = _sid(session_id)
    with _LOCK:
        _DIALOGUE.pop(sid, None)
        _PENDING_SLOTS.pop(sid, None)
        _AMBIENT_SCENES.pop(sid, None)
        _LAST_SPOKEN_AT.pop(sid, None)


def _extract_city_candidate(text: str) -> Optional[str]:
    clean = re.sub(
        r"^(?:i\s+am\s+in|i'?m\s+in|im\s+in|in|from|at|near|city\s+is|mein|me|मैं|मेरा\s+शहर)\s+",
        "",
        (text or "").strip(),
        flags=re.IGNORECASE,
    )
    clean = re.sub(r"\s+(?:mein|me|में|city|side|area)?[.!?।]*$", "", clean, flags=re.IGNORECASE).strip()
    if not clean:
        return None
    words = clean.split()
    if len(words) > 3:
        return None
    low = clean.lower()
    if low in _CITY_SKIP_WORDS or len(clean) < 3:
        return None
    # Skip sentences that look like verbs/questions/promises rather than a place name
    if re.search(r"\b(?:kya|hai|karunga|karungi|baje|call|whatsapp|movie|show|note|search|find|weather|train|tomorrow|kal|aaj|shaam|raat|subah|please|help)\b", low):
        return None
    if re.search(r"\d", clean):
        return None
    return clean.title()


def extract_phone_reply(text: str) -> Optional[str]:
    m = _PHONE_DIGITS_RE.search(text or "")
    if not m:
        return None
    digits = m.group(1) or m.group(2)
    if len(digits) == 10:
        return f"+91{digits}"
    return f"+{digits}" if not digits.startswith("+") else digits


def _safe_date_key(iso: str | None) -> str:
    return (iso or "")[:10]


def _fmt_hhmm(iso: str | None) -> str:
    if not iso:
        return "Anytime"
    try:
        dt = datetime.fromisoformat(iso)
        return dt.strftime("%I:%M %p").lstrip("0")
    except (ValueError, TypeError):
        return "Anytime"


def build_day_context(db: Session, session_id: str | None = None) -> str:
    """
    Build a concise full-day context snapshot (respecting virtual Test Clock IST):
      - Current date/time & time-of-day
      - Today's scheduled/overdue/overlapping tasks
      - Tomorrow's tasks & soft maybes
      - Completed tasks today
      - Recent saved notes & known contact names
      - Recent multi-turn dialogue (both user & Pakka!)
    """
    sid = _sid(session_id)
    now = now_ist(sid)
    today_key = now.strftime("%Y-%m-%d")
    tmrw_key = (now + timedelta(days=1)).strftime("%Y-%m-%d")

    commitments = (
        db.query(Commitment)
        .filter(Commitment.status.in_(["scheduled", "soft_maybe", "circuit_broken", "completed"]))
        .order_by(Commitment.due_iso.asc())
        .limit(35)
        .all()
    )

    today_open: List[str] = []
    tmrw_open: List[str] = []
    soft_items: List[str] = []
    done_today: List[str] = []

    for c in commitments:
        dk = _safe_date_key(c.due_iso)
        t_lbl = _fmt_hhmm(c.due_iso)
        if c.status == "completed":
            if _safe_date_key(c.completed_at or c.created_at) == today_key:
                done_today.append(c.title[:50])
            continue
        if c.status == "soft_maybe":
            soft_items.append(f"{c.title[:48]} ({dk or 'unscheduled'})")
            continue
        flags = []
        if c.collision_with_id:
            flags.append("OVERLAP")
        if c.due_iso:
            try:
                due_dt = datetime.fromisoformat(c.due_iso)
                if due_dt.tzinfo is None:
                    due_dt = due_dt.replace(tzinfo=now.tzinfo)
                if due_dt < now:
                    flags.append("OVERDUE")
            except (ValueError, TypeError):
                pass
        tag = f" [{'/'.join(flags)}]" if flags else ""
        line = f"{t_lbl} — {c.title[:55]}{tag}"
        if dk == today_key or not dk:
            today_open.append(line)
        elif dk == tmrw_key:
            tmrw_open.append(line)

    notes = db.query(Note).order_by(Note.created_at.desc()).limit(4).all()
    contacts = db.query(Contact).order_by(Contact.created_at.desc()).limit(8).all()
    dialogue = format_recent_dialogue(max_turns=6, session_id=sid)

    parts = [f"Now (IST): {now.strftime('%a %d %b %Y, %I:%M %p')}"]
    parts.append(f"Ambient awareness: {get_room_awareness_summary(sid)}")
    parts.append(f"Today's open tasks ({len(today_open)}): " + ("; ".join(today_open[:8]) if today_open else "None"))
    if tmrw_open:
        parts.append(f"Tomorrow ({len(tmrw_open)}): " + "; ".join(tmrw_open[:5]))
    if soft_items:
        parts.append(f"Soft maybes ({len(soft_items)}): " + "; ".join(soft_items[:4]))
    if done_today:
        parts.append(f"Completed today ({len(done_today)}): " + "; ".join(done_today[:4]))
    if notes:
        parts.append("Recent notes: " + "; ".join((n.content or n.title)[:50] for n in notes))
    if contacts:
        parts.append("Saved contacts: " + ", ".join(c.name for c in contacts))
    if dialogue:
        parts.append("Recent conversation:\n" + dialogue)

    return "\n".join(parts)[:1800]


def interpret_pending_slot_reply(text: str, slot: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    If Pakka asked for a missing detail in the previous turn (city, phone, clarification),
    decide cleanly whether the user's next utterance supplies that answer.
    Returns None if the utterance is unrelated or is passive chatter.
    """
    clean = (text or "").strip()
    if not clean:
        return None
    if _CANCEL_FOLLOWUP_RE.match(clean):
        return {"action": "cancel"}

    slot_type = slot.get("slot_type")
    if slot_type == "phone":
        phone = extract_phone_reply(clean)
        if phone:
            return {"action": "provide_phone", "phone": phone}
        return None

    if slot_type == "city":
        city = _extract_city_candidate(clean)
        if city:
            return {"action": "provide_city", "city": city}
        return None

    if slot_type in ("time", "clarification"):
        words = clean.split()
        # Only consume concise direct answers (e.g. "7 PM", "6 baje", "Indiranagar", "kal subah"),
        # NEVER swallow a brand-new full commitment or command!
        if len(words) > 5:
            return None
        if re.search(
            r"\b(?:call|whatsapp|msg|message|note|search|google|movie|show|weather|train|flight|pay|submit|send|buy|book|remind|schedule|karunga|karungi|करूंगा|करूंगी|करूँगा|करूँगी)\b|வேண்டும்|కావాలి|ಮಾಡಬೇಕು",
            clean,
            re.IGNORECASE,
        ):
            return None
        return {"action": "provide_clarification", "answer": clean}

    return None
