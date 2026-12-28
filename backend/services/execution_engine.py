from __future__ import annotations

import json
import re
import time
import urllib.parse
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from backend.config import get_sarvam_client, settings
from backend.db import (
    CalendarFeed,
    Commitment,
    Contact,
    CustomTool,
    IfThenRule,
    Note,
    get_current_session_id,
    now_ist,
    now_ist_iso,
    reset_session_data,
)
from backend.services.assistant_service import _fmt_min, find_free_slots
from backend.services.cowork_service import build_calendar_and_wa_links
from backend.services.errors import PARSE_ERRORS, UPSTREAM_ERRORS
from backend.services.telemetry import log_telemetry
from backend.services.translate_service import translate_text

IST = ZoneInfo(settings.pakka_timezone)

_VALID_RECURRENCE = {"daily", "weekdays", "weekly", "monthly"}
_BLOCK_DEFS = (
    ("morning", "Morning", "5 AM – 12 PM", range(5, 12)),
    ("afternoon", "Afternoon", "12 – 5 PM", range(12, 17)),
    ("evening", "Evening", "5 – 8 PM", range(17, 20)),
    ("night", "Night", "8 PM – 5 AM", tuple(list(range(20, 24)) + list(range(0, 5)))),
)
_BUCKET_START_HOUR = {"morning": 9, "afternoon": 14, "evening": 18, "night": 21}


def parse_subtasks(raw_json: str | None) -> List[Dict[str, Any]]:
    try:
        items = json.loads(raw_json or "[]")
        if not isinstance(items, list):
            return []
        out: List[Dict[str, Any]] = []
        for idx, it in enumerate(items):
            if not isinstance(it, dict):
                continue
            text = str(it.get("text") or "").strip()
            if not text:
                continue
            out.append(
                {
                    "id": str(it.get("id") or f"st_{idx + 1}"),
                    "text": text[:160],
                    "minutes": max(1, min(60, int(it.get("minutes") or 5))),
                    "done": bool(it.get("done", False)),
                }
            )
        return out
    except (json.JSONDecodeError, TypeError, ValueError):
        return []


def _subtask_progress(steps: List[Dict[str, Any]]) -> tuple[int, bool]:
    if not steps:
        return 0, False
    done_n = sum(1 for s in steps if s.get("done"))
    return round(100 * done_n / len(steps)), done_n == len(steps)


def _offline_micro_steps(title: str) -> List[Dict[str, Any]]:
    low = (title or "").lower()
    if any(k in low for k in ("bill", "rent", "pay", "tax", "fee", "bijli", "upi")):
        raw = [
            ("Open your UPI or banking app & locate the biller", 2),
            ("Verify account number and exact amount due", 2),
            ("Review & approve payment manually inside the app", 2),
            ("Save the receipt screenshot as proof", 1),
        ]
    elif any(k in low for k in ("interview", "prep", "viva", "exam", "test")):
        raw = [
            ("Open the job description / syllabus and highlight 3 topics", 3),
            ("Write down 2 crisp project stories (problem → impact)", 5),
            ("Practice answering 'Walk me through your work' aloud once", 5),
            ("Prepare 2 sharp questions to ask at the end", 3),
        ]
    elif any(k in low for k in ("deck", "pitch", "slide", "report", "doc", "resume", "pdf")):
        raw = [
            ("Open the file and duplicate/rename with today's date", 2),
            ("Write 3 ugly bullet points for the main section", 5),
            ("Fill in the one number, chart, or example that matters", 8),
            ("Export PDF and queue the message draft", 3),
        ]
    elif any(k in low for k in ("study", "dsa", "code", "pr", "bug", "project", "assignment")):
        raw = [
            ("Close distracting tabs and open the exact file/problem", 2),
            ("Outline or write the first rough 3 lines (no perfection)", 5),
            ("Run once and fix the single smallest blocker", 10),
            ("Commit/save your checkpoint before taking a break", 2),
        ]
    elif any(k in low for k in ("call", "phone", "whatsapp", "reply", "email", "message")):
        raw = [
            ("Jot the 1 question or update you want to share", 2),
            ("Tap Call / WhatsApp from the card right now", 2),
            ("Send a quick summary line if they don't pick up", 1),
        ]
    else:
        raw = [
            (f"Open what you need for '{title[:42]}' (zero commitment)", 2),
            ("Complete the tiniest 5-minute first piece", 5),
            ("Check the next step or mark done if momentum carries you", 8),
        ]
    return [
        {"id": f"st_{i + 1}_{uuid.uuid4().hex[:4]}", "text": txt, "minutes": mins, "done": False}
        for i, (txt, mins) in enumerate(raw)
    ]


def decompose_commitment(db: Session, commitment: Commitment, language_code: str = "en-IN") -> Dict[str, Any]:
    """Break any overwhelming commitment into 3–5 tiny actionable micro-steps (2–15 min each)."""
    steps: List[Dict[str, Any]] = []
    client = None
    if settings.sarvam_api_key:
        try:
            client = get_sarvam_client()
        except RuntimeError:
            client = None

    if client is not None:
        t0 = time.perf_counter()
        lang_hint = "Hinglish (Roman script, polite)" if language_code == "hi-IN" else "clear concise English"
        try:
            resp = client.chat.completions(
                model=settings.sarvam_llm_model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "Break the task into 3 to 5 ridiculously easy micro-steps to beat procrastination. "
                            "Step 1 MUST take <= 2 minutes and remove starting friction. "
                            f"Write each step in {lang_hint}. "
                            'Return STRICT JSON ONLY: {"steps": [{"text": "...", "minutes": 2}]}'
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"Task: {commitment.title}\nCounterparty: {commitment.counterparty or 'Self'}",
                    },
                ],
                temperature=0.2,
                max_tokens=320,
            )
            raw = (resp.choices[0].message.content or "").strip()
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE | re.DOTALL)
            parsed = json.loads(raw)
            for idx, item in enumerate((parsed.get("steps") or [])[:5]):
                txt = str((item or {}).get("text") or "").strip()
                if txt:
                    steps.append(
                        {
                            "id": f"st_{idx + 1}_{uuid.uuid4().hex[:4]}",
                            "text": txt[:160],
                            "minutes": max(1, min(30, int((item or {}).get("minutes") or 5))),
                            "done": False,
                        }
                    )
            log_telemetry("sarvam_105b", settings.sarvam_llm_model, "decompose_task", int((time.perf_counter() - t0) * 1000), "ok", f"{len(steps)} steps")
        except (*UPSTREAM_ERRORS, json.JSONDecodeError, ValueError, TypeError) as exc:
            log_telemetry("sarvam_105b", settings.sarvam_llm_model, "decompose_task", int((time.perf_counter() - t0) * 1000), "degraded", str(exc)[:100])

    if not steps:
        steps = _offline_micro_steps(commitment.title)

    commitment.subtasks_json = json.dumps(steps, ensure_ascii=False)
    db.commit()
    db.refresh(commitment)
    pct, all_done = _subtask_progress(steps)
    return {"commitment_id": commitment.id, "subtasks": steps, "progress_pct": pct, "all_done": all_done}


def toggle_subtask(db: Session, commitment: Commitment, step_id: str) -> Dict[str, Any]:
    steps = parse_subtasks(getattr(commitment, "subtasks_json", "[]"))
    found = False
    for s in steps:
        if s["id"] == step_id:
            s["done"] = not bool(s["done"])
            found = True
            break
    if not found:
        raise ValueError(f"Subtask '{step_id}' not found")
    commitment.subtasks_json = json.dumps(steps, ensure_ascii=False)
    db.commit()
    db.refresh(commitment)
    pct, all_done = _subtask_progress(steps)
    return {"commitment_id": commitment.id, "subtasks": steps, "progress_pct": pct, "all_done": all_done}


def diagnose_procrastination_blocker(
    db: Session,
    commitment: Commitment,
    blocker: str,
    language_code: str = "hi-IN",
) -> Dict[str, Any]:
    """Tailored anti-procrastination rescue based on WHY the user is stuck right now."""
    kind = (blocker or "too_big").strip().lower()
    if kind not in ("too_big", "low_energy", "perfectionism", "waiting_on_other"):
        kind = "too_big"

    if kind == "too_big":
        dec = decompose_commitment(db, commitment, language_code=language_code)
        first = dec["subtasks"][0]["text"] if dec["subtasks"] else f"Open '{commitment.title}' for 2 minutes"
        msg = (
            f"Bilkul samajh aata hai — ise chhote tukdon mein baant diya hai. Sirf pehla step kijiye: {first}"
            if language_code == "hi-IN"
            else f"Totally fair — I broke it into tiny pieces. Just do step 1 right now: {first}"
        )
        return {
            "blocker": kind,
            "headline": "Shrunk to a 2-minute start",
            "message": msg,
            "subtasks": dec["subtasks"],
            "first_step": first,
            "prompt": None,
            "draft_text": None,
            "whatsapp_url": None,
            "suggested_slot": None,
        }

    if kind == "low_energy":
        now = now_ist()
        today_str = now.strftime("%Y-%m-%d")
        slots = find_free_slots(db, today_str, min_slot_min=30)
        now_min = now.hour * 60 + now.minute
        next_slot = next((s for s in slots if s["end_min"] > now_min + 25), slots[0] if slots else None)
        recharge_label = next_slot["label"] if next_slot else "20 minutes from now"
        msg = (
            f"Thakaan mein zabardasti karna kaam nahi karta. 20 min guilt-free recharge lijiye, phir agle free slot ({recharge_label}) mein bas 5 min se shuru kijiye."
            if language_code == "hi-IN"
            else f"Forcing deep work on empty fuel backfires. Take a guilt-free 20-min recharge, then start with 5 easy minutes in {recharge_label}."
        )
        return {
            "blocker": kind,
            "headline": "Guilt-free recharge + soft restart",
            "message": msg,
            "subtasks": [],
            "first_step": "Drink water, step away from the screen for 20 min, then return for 1 easy step.",
            "prompt": None,
            "draft_text": None,
            "whatsapp_url": None,
            "suggested_slot": next_slot,
        }

    if kind == "perfectionism":
        prompt = f"Write the WORST, messiest 3-line version of '{commitment.title}' in 90 seconds. No editing allowed!"
        msg = (
            "Perfect baad mein banayenge — abhi bas 3 rough, messy lines likh dijiye. Ugly draft hamesha blank page se jeetta hai!"
            if language_code == "hi-IN"
            else "Skip perfection for now — write 3 messy rough lines in the next 90 seconds. An ugly draft always beats a blank page!"
        )
        return {
            "blocker": kind,
            "headline": "Ugly First Draft Mode (90s)",
            "message": msg,
            "subtasks": [],
            "first_step": prompt,
            "prompt": prompt,
            "draft_text": None,
            "whatsapp_url": None,
            "suggested_slot": None,
        }

    # waiting_on_other
    cp = commitment.counterparty if commitment.counterparty and commitment.counterparty.lower() != "self" else "there"
    base_draft = f"Hi {cp}, gentle check-in on '{commitment.title}' — whenever you have a minute, could you share an update or a quick ETA? Thanks!"
    if language_code not in ("en-IN",):
        tr = translate_text(base_draft, target_language_code=language_code)
        draft = tr.get("translated_text") or base_draft
    else:
        draft = base_draft
    wa_url = f"https://wa.me/?text={urllib.parse.quote(draft)}"
    msg = (
        f"Aapke control mein sirf gentle follow-up hai — {cp} ke liye polite message ready hai, neeche tap kijiye."
        if language_code == "hi-IN"
        else f"The only part in your control is a polite nudge — I drafted a quick follow-up for {cp} below."
    )
    return {
        "blocker": kind,
        "headline": f"Polite nudge for {cp}",
        "message": msg,
        "subtasks": [],
        "first_step": "Send the 1-tap WhatsApp follow-up and close the loop mentally.",
        "prompt": None,
        "draft_text": draft,
        "whatsapp_url": wa_url,
        "suggested_slot": None,
    }


def _next_recurrence_due(current_iso: str | None, rule: str) -> str:
    try:
        dt = datetime.fromisoformat(current_iso) if current_iso else now_ist()
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        dt = dt.astimezone(IST)
    except PARSE_ERRORS:
        dt = now_ist()

    if rule == "daily":
        nxt = dt + timedelta(days=1)
    elif rule == "weekdays":
        nxt = dt + timedelta(days=1)
        while nxt.weekday() >= 5:  # skip Sat/Sun
            nxt += timedelta(days=1)
    elif rule == "weekly":
        nxt = dt + timedelta(days=7)
    elif rule == "monthly":
        nxt = dt + timedelta(days=30)
    else:
        nxt = dt + timedelta(days=1)
    return nxt.isoformat(timespec="seconds")


def spawn_next_recurrence(db: Session, commitment: Commitment) -> Optional[Commitment]:
    """When a recurring habit/task is completed, auto-create the next instance with streak_count + 1."""
    rule = (getattr(commitment, "recurrence_rule", None) or "").strip().lower()
    if rule not in _VALID_RECURRENCE:
        return None
    next_due = _next_recurrence_due(commitment.due_iso, rule)
    dur_min = max(15, min(720, int(getattr(commitment, "duration_minutes", 60) or 60)))
    try:
        next_end = (datetime.fromisoformat(next_due) + timedelta(minutes=dur_min)).isoformat(timespec="seconds")
    except PARSE_ERRORS:
        next_end = None

    # Carry micro-steps forward unchecked for the new day
    steps = parse_subtasks(getattr(commitment, "subtasks_json", "[]"))
    reset_steps = [{**s, "done": False} for s in steps]
    links = build_calendar_and_wa_links(
        commitment.title,
        commitment.counterparty,
        commitment.direction,
        next_due,
        commitment.cowork_draft_text or commitment.title,
        duration_minutes=dur_min,
    )
    nxt = Commitment(
        id=f"cmt_{uuid.uuid4().hex[:10]}",
        session_id=commitment.session_id,
        utterance_id=None,
        title=commitment.title,
        direction=commitment.direction,
        counterparty=commitment.counterparty,
        due_iso=next_due,
        end_iso=next_end,
        duration_minutes=dur_min,
        status="scheduled",
        sincerity_prob=commitment.sincerity_prob,
        deferral_count=0,
        deferral_risk_prob=0.0,
        subtasks_json=json.dumps(reset_steps, ensure_ascii=False),
        recurrence_rule=rule,
        streak_count=int(getattr(commitment, "streak_count", 0) or 0) + 1,
        cowork_draft_text=commitment.cowork_draft_text,
        gcal_url=links["gcal_url"],
        whatsapp_url=links["whatsapp_url"],
        ics_payload=links["ics_payload"],
        reminder_sent=False,
        created_at=now_ist_iso(),
    )
    db.add(nxt)
    db.commit()
    db.refresh(nxt)
    return nxt


def _hour_to_bucket(hour: int) -> str:
    for key, _label, _rng, hrs in _BLOCK_DEFS:
        if hour in hrs:
            return key
    return "morning"


def compute_chronotype_heatmap(db: Session) -> Dict[str, Any]:
    """Learn which hours of the day the user ACTUALLY completes vs defers tasks."""
    rows = db.query(Commitment).filter(Commitment.direction == "outbound").all()
    stats: Dict[str, Dict[str, int]] = {k: {"total": 0, "completed": 0, "deferred": 0} for k, _l, _r, _h in _BLOCK_DEFS}

    for c in rows:
        if not c.due_iso or "T00:00:00" in c.due_iso:
            continue
        try:
            dt = datetime.fromisoformat(c.due_iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            bkey = _hour_to_bucket(dt.astimezone(IST).hour)
        except PARSE_ERRORS:
            continue
        st = stats[bkey]
        st["total"] += 1
        if c.status == "completed":
            st["completed"] += 1
        if int(c.deferral_count or 0) > 0:
            st["deferred"] += 1

    buckets: List[Dict[str, Any]] = []
    for key, label, rng, _hrs in _BLOCK_DEFS:
        st = stats[key]
        denom = max(1, st["completed"] + st["deferred"])
        rate = round(100 * st["completed"] / denom) if (st["completed"] + st["deferred"]) > 0 else None
        if rate is not None and rate >= 70 and st["completed"] >= 1:
            risk = "peak"
        elif st["deferred"] >= 2 and (rate is None or rate <= 40):
            risk = "danger"
        else:
            risk = "steady"
        buckets.append(
            {
                "key": key,
                "label": label,
                "range": rng,
                "total": st["total"],
                "completed": st["completed"],
                "deferred": st["deferred"],
                "completion_rate": rate,
                "risk_level": risk,
            }
        )

    peak_candidates = [b for b in buckets if b["risk_level"] == "peak"]
    peak = max(peak_candidates, key=lambda b: (b["completion_rate"] or 0, b["completed"])) if peak_candidates else None
    danger_candidates = [b for b in buckets if b["risk_level"] == "danger"]
    danger = max(danger_candidates, key=lambda b: (b["deferred"], -(b["completion_rate"] or 0))) if danger_candidates else None

    if peak and danger:
        insight = (
            f"You finish {peak['completion_rate']}% of tasks in {peak['label']} ({peak['range']}), "
            f"but defer most in {danger['label']} ({danger['range']} — {danger['deferred']} deferred). "
            f"Schedule tough work in the {peak['label'].lower()}!"
        )
    elif peak:
        insight = f"Your peak window is {peak['label']} ({peak['range']}) with a {peak['completion_rate']}% completion rate."
    elif danger:
        insight = f"Watch out for {danger['label']} ({danger['range']}) — {danger['deferred']} tasks slipped here."
    else:
        insight = "Complete or reschedule a few tasks to unlock your personal peak-energy window."

    return {
        "buckets": buckets,
        "peak_bucket": peak["key"] if peak else None,
        "danger_bucket": danger["key"] if danger else None,
        "insight": insight,
    }


def check_slot_procrastination_risk(db: Session, due_iso: str | None) -> Optional[Dict[str, Any]]:
    """Proactively warn if scheduling into the user's personal high-deferral danger zone."""
    if not due_iso or "T00:00:00" in due_iso:
        return None
    try:
        dt = datetime.fromisoformat(due_iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        dt = dt.astimezone(IST)
    except PARSE_ERRORS:
        return None

    heatmap = compute_chronotype_heatmap(db)
    bkey = _hour_to_bucket(dt.hour)
    if heatmap["danger_bucket"] != bkey:
        return None

    target_bucket = heatmap["peak_bucket"] or "morning"
    if target_bucket == bkey:
        target_bucket = "morning"
    suggest_date = dt.strftime("%Y-%m-%d")
    if _BUCKET_START_HOUR[target_bucket] < dt.hour:
        suggest_date = (dt + timedelta(days=1)).strftime("%Y-%m-%d")
    suggested_iso = f"{suggest_date}T{_BUCKET_START_HOUR[target_bucket]:02d}:30:00+05:30"
    b_info = next((b for b in heatmap["buckets"] if b["key"] == bkey), None)
    def_n = b_info["deferred"] if b_info else 2
    return {
        "warn": True,
        "bucket": bkey,
        "message": (
            f"Heads up: you've deferred {def_n} tasks in the {bkey} slot before. "
            f"Want to move this to your stronger {target_bucket} window ({suggest_date[5:]} {_fmt_min(_BUCKET_START_HOUR[target_bucket] * 60 + 30)})?"
        ),
        "suggested_due_iso": suggested_iso,
        "suggested_bucket": target_bucket,
    }


def create_or_get_pact(db: Session, commitment: Commitment, base_url: str = "") -> Dict[str, Any]:
    """Generate a shareable read-only Pakka Pact card code for social accountability."""
    code = getattr(commitment, "pact_code", None)
    if not code:
        code = uuid.uuid4().hex[:8].upper()
        commitment.pact_code = code
        db.commit()
        db.refresh(commitment)

    share_url = f"{base_url.rstrip('/')}/?pact={code}" if base_url else f"?pact={code}"
    due_label = "Anytime"
    if commitment.due_iso:
        try:
            dt = datetime.fromisoformat(commitment.due_iso)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=IST)
            dt = dt.astimezone(IST)
            due_label = dt.strftime("%a, %d %b · %I:%M %p IST")
        except PARSE_ERRORS:
            due_label = commitment.due_iso

    msg = f"Pakka Pact locked: '{commitment.title}' due {due_label}. Track it live: {share_url}"
    return {
        "pact_code": code,
        "share_url": share_url,
        "title": commitment.title,
        "due_iso": commitment.due_iso,
        "due_label": due_label,
        "counterparty": commitment.counterparty or "Self",
        "status": commitment.status,
        "proof_verified": bool(getattr(commitment, "proof_verified", False)),
        "streak_count": int(getattr(commitment, "streak_count", 0) or 0),
        "whatsapp_url": f"https://wa.me/?text={urllib.parse.quote(msg)}",
    }


def export_session_bundle(db: Session) -> Dict[str, Any]:
    """Export all user-owned data in this browser session as portable JSON."""
    sid = get_current_session_id()
    return {
        "version": 2,
        "exported_at": now_ist_iso(),
        "session_id": sid,
        "commitments": [
            {
                "id": c.id,
                "title": c.title,
                "direction": c.direction,
                "counterparty": c.counterparty,
                "due_iso": c.due_iso,
                "end_iso": getattr(c, "end_iso", None),
                "duration_minutes": int(getattr(c, "duration_minutes", 60) or 60),
                "status": c.status,
                "sincerity_prob": float(c.sincerity_prob or 0.0),
                "deferral_count": int(c.deferral_count or 0),
                "deferral_risk_prob": float(c.deferral_risk_prob or 0.0),
                "deferral_history_json": getattr(c, "deferral_history_json", "[]") or "[]",
                "proof_summary": getattr(c, "proof_summary", None),
                "proof_verified": bool(getattr(c, "proof_verified", False)),
                "accountability_friend": getattr(c, "accountability_friend", None),
                "completed_at": getattr(c, "completed_at", None),
                "subtasks_json": getattr(c, "subtasks_json", "[]") or "[]",
                "recurrence_rule": getattr(c, "recurrence_rule", None),
                "streak_count": int(getattr(c, "streak_count", 0) or 0),
                "pact_code": getattr(c, "pact_code", None),
                "external_uid": getattr(c, "external_uid", None),
                "cowork_draft_text": c.cowork_draft_text,
                "cowork_draft_localized": c.cowork_draft_localized,
                "localized_lang": c.localized_lang,
                "gcal_url": c.gcal_url,
                "whatsapp_url": c.whatsapp_url,
                "ics_payload": c.ics_payload,
                "created_at": c.created_at,
            }
            for c in db.query(Commitment).all()
        ],
        "notes": [
            {"id": n.id, "title": n.title, "content": n.content, "category": n.category, "created_at": n.created_at}
            for n in db.query(Note).all()
        ],
        "contacts": [
            {"id": ct.id, "name": ct.name, "aliases": ct.aliases, "phone": ct.phone, "email": ct.email, "relation": ct.relation, "created_at": ct.created_at}
            for ct in db.query(Contact).all()
        ],
        "if_then_rules": [
            {"id": r.id, "trigger_phrase": r.trigger_phrase, "trigger_type": r.trigger_type, "action_text": r.action_text, "counterparty": r.counterparty, "active": bool(r.active), "last_triggered_at": r.last_triggered_at, "created_at": r.created_at}
            for r in db.query(IfThenRule).all()
        ],
        "custom_tools": [
            {"id": t.id, "name": t.name, "description": t.description, "tool_kind": t.tool_kind, "parameters_schema_json": t.parameters_schema_json, "code": t.code, "url_template": t.url_template, "trigger_event": getattr(t, "trigger_event", "manual") or "manual", "usage_count": int(t.usage_count or 0), "created_at": t.created_at, "updated_at": t.updated_at}
            for t in db.query(CustomTool).all()
        ],
        "calendar_feeds": [
            {"id": f.id, "name": f.name, "url": f.url, "last_synced_at": f.last_synced_at, "event_count": int(f.event_count or 0), "created_at": f.created_at}
            for f in db.query(CalendarFeed).all()
        ],
    }


def import_session_bundle(db: Session, bundle: Dict[str, Any], replace: bool = True) -> Dict[str, Any]:
    """Restore a portable session backup safely into the caller's isolated browser session."""
    sid = get_current_session_id()
    if replace:
        reset_session_data(db, sid)

    counts = {"commitments": 0, "notes": 0, "contacts": 0, "if_then_rules": 0, "custom_tools": 0, "calendar_feeds": 0}
    ts = now_ist_iso()

    for c in bundle.get("commitments") or []:
        if not isinstance(c, dict) or not c.get("title"):
            continue
        db.add(
            Commitment(
                id=f"cmt_{uuid.uuid4().hex[:10]}",
                session_id=sid,
                title=str(c["title"])[:200],
                direction="inbound" if c.get("direction") == "inbound" else "outbound",
                counterparty=c.get("counterparty"),
                due_iso=c.get("due_iso"),
                end_iso=c.get("end_iso"),
                duration_minutes=max(15, min(720, int(c.get("duration_minutes") or 60))),
                status=str(c.get("status") or "scheduled"),
                sincerity_prob=float(c.get("sincerity_prob") or 0.9),
                deferral_count=int(c.get("deferral_count") or 0),
                deferral_risk_prob=float(c.get("deferral_risk_prob") or 0.0),
                deferral_history_json=str(c.get("deferral_history_json") or "[]"),
                proof_summary=c.get("proof_summary"),
                proof_verified=bool(c.get("proof_verified", False)),
                accountability_friend=c.get("accountability_friend"),
                completed_at=c.get("completed_at"),
                subtasks_json=str(c.get("subtasks_json") or "[]"),
                recurrence_rule=c.get("recurrence_rule"),
                streak_count=int(c.get("streak_count") or 0),
                pact_code=c.get("pact_code"),
                external_uid=c.get("external_uid"),
                cowork_draft_text=c.get("cowork_draft_text"),
                cowork_draft_localized=c.get("cowork_draft_localized"),
                localized_lang=c.get("localized_lang"),
                gcal_url=c.get("gcal_url"),
                whatsapp_url=c.get("whatsapp_url"),
                ics_payload=c.get("ics_payload"),
                reminder_sent=False,
                created_at=str(c.get("created_at") or ts),
            )
        )
        counts["commitments"] += 1

    for n in bundle.get("notes") or []:
        if not isinstance(n, dict) or not (n.get("content") or n.get("title")):
            continue
        db.add(
            Note(
                id=f"note_{uuid.uuid4().hex[:10]}",
                session_id=sid,
                title=str(n.get("title") or n.get("content"))[:120],
                content=str(n.get("content") or n.get("title")),
                category=str(n.get("category") or "general"),
                created_at=str(n.get("created_at") or ts),
            )
        )
        counts["notes"] += 1

    for ct in bundle.get("contacts") or []:
        if not isinstance(ct, dict) or not ct.get("name"):
            continue
        db.add(
            Contact(
                id=f"cnt_{uuid.uuid4().hex[:10]}",
                session_id=sid,
                name=str(ct["name"])[:80],
                aliases=str(ct.get("aliases") or ""),
                phone=ct.get("phone"),
                email=ct.get("email"),
                relation=str(ct.get("relation") or "family"),
                created_at=str(ct.get("created_at") or ts),
            )
        )
        counts["contacts"] += 1

    for r in bundle.get("if_then_rules") or []:
        if not isinstance(r, dict) or not r.get("trigger_phrase") or not r.get("action_text"):
            continue
        db.add(
            IfThenRule(
                id=f"trg_{uuid.uuid4().hex[:10]}",
                session_id=sid,
                trigger_phrase=str(r["trigger_phrase"])[:120],
                trigger_type=str(r.get("trigger_type") or "context"),
                action_text=str(r["action_text"])[:240],
                counterparty=r.get("counterparty"),
                active=bool(r.get("active", True)),
                last_triggered_at=r.get("last_triggered_at"),
                created_at=str(r.get("created_at") or ts),
            )
        )
        counts["if_then_rules"] += 1

    for t in bundle.get("custom_tools") or []:
        if not isinstance(t, dict) or not t.get("name"):
            continue
        db.add(
            CustomTool(
                id=f"ct_{uuid.uuid4().hex[:10]}",
                session_id=sid,
                name=str(t["name"])[:40],
                description=str(t.get("description") or ""),
                tool_kind="url_template" if t.get("tool_kind") == "url_template" else "python_sandbox",
                parameters_schema_json=str(t.get("parameters_schema_json") or "{}"),
                code=str(t.get("code") or ""),
                url_template=str(t.get("url_template") or ""),
                trigger_event=str(t.get("trigger_event") or "manual"),
                usage_count=int(t.get("usage_count") or 0),
                created_at=str(t.get("created_at") or ts),
                updated_at=str(t.get("updated_at") or ts),
            )
        )
        counts["custom_tools"] += 1

    for f in bundle.get("calendar_feeds") or []:
        if not isinstance(f, dict) or not f.get("name"):
            continue
        db.add(
            CalendarFeed(
                id=f"feed_{uuid.uuid4().hex[:10]}",
                session_id=sid,
                name=str(f["name"])[:100],
                url=f.get("url"),
                last_synced_at=f.get("last_synced_at"),
                event_count=int(f.get("event_count") or 0),
                created_at=str(f.get("created_at") or ts),
            )
        )
        counts["calendar_feeds"] += 1

    db.commit()
    return {"imported": counts, "session_id": sid}


def is_moving_later(old_due_iso: Optional[str], new_due_iso: Optional[str]) -> bool:
    """Return True only when both timestamps are valid and new_due_iso is strictly later."""
    if not old_due_iso or not new_due_iso or old_due_iso == new_due_iso:
        return False
    try:
        old_dt = datetime.fromisoformat(old_due_iso)
        new_dt = datetime.fromisoformat(new_due_iso)
        if old_dt.tzinfo is None:
            old_dt = old_dt.replace(tzinfo=IST)
        if new_dt.tzinfo is None:
            new_dt = new_dt.replace(tzinfo=IST)
        return new_dt > old_dt
    except (ValueError, TypeError):
        return False


def apply_reschedule_guard(
    c: Commitment,
    new_due_iso: Optional[str] = None,
    reason: str = "",
    force_defer: bool = False,
) -> Dict[str, Any]:
    """Single source of truth for deferral/reschedule limits across voice, calendar, and defer.

    Returns: {allowed, checked, circuit_breaker_triggered, protected_blocked, deferral_risk_prob, message}
    """
    from backend.services.game_changers import is_protected_commitment, record_deferral_reason
    from backend.services.prism_service import evaluate_deferral_risk

    should_check = force_defer or is_moving_later(c.due_iso, new_due_iso)
    if not should_check:
        return {
            "allowed": True,
            "checked": False,
            "circuit_breaker_triggered": False,
            "protected_blocked": False,
            "deferral_risk_prob": float(c.deferral_risk_prob or 0.0),
            "message": None,
        }

    if reason:
        record_deferral_reason(c, reason)

    if is_protected_commitment(c.title):
        c.deferral_count = max(2, int(c.deferral_count or 0) + 1)
        c.deferral_risk_prob = 0.99
        c.status = "circuit_broken"
        msg = f"'{c.title}' bahut zaroori hai — kripya isse delay mat kijiye. Chaliye abhi 60 seconds mein shuru karte hain."
        return {
            "allowed": False,
            "checked": True,
            "circuit_breaker_triggered": True,
            "protected_blocked": True,
            "deferral_risk_prob": 0.99,
            "message": msg,
        }

    c.deferral_count = int(c.deferral_count or 0) + 1
    risk = evaluate_deferral_risk(c.title, c.deferral_count, reason or "Rescheduled again")
    c.deferral_risk_prob = risk["procrastination_loop"]
    triggered = bool(risk["trigger_circuit_breaker"])
    if triggered:
        c.status = "circuit_broken"
        msg = f"Aap '{c.title}' ko {c.deferral_count} baar aage badha chuke hain — ab isse aur delay mat kijiye. Chaliye 60 seconds mein shuru karte hain."
        return {
            "allowed": False,
            "checked": True,
            "circuit_breaker_triggered": True,
            "protected_blocked": False,
            "deferral_risk_prob": risk["procrastination_loop"],
            "message": msg,
        }

    return {
        "allowed": True,
        "checked": True,
        "circuit_breaker_triggered": False,
        "protected_blocked": False,
        "deferral_risk_prob": risk["procrastination_loop"],
        "message": None,
    }
