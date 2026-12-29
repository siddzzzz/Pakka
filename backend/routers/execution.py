from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.db import CalendarFeed, Commitment, current_session_id, get_db, now_ist_iso, sanitize_session_id
from backend.services.cowork_service import build_calendar_and_wa_links
from backend.services.execution_engine import (
    _VALID_RECURRENCE,
    check_slot_procrastination_risk,
    compute_chronotype_heatmap,
    create_or_get_pact,
    decompose_commitment,
    diagnose_procrastination_blocker,
    export_session_bundle,
    import_session_bundle,
    parse_subtasks,
    toggle_subtask,
)
from backend.services.ics_sync import sync_ics_feed
from backend.services.pipeline import _detect_collision, process_utterance, serialize_commitment

router = APIRouter(prefix="/api", tags=["execution-loop"])

SAMPLE_ICS_TEXT = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//College Timetable//EN
BEGIN:VEVENT
UID:sample-standup-01@pakka.demo
SUMMARY:Team Standup (External GCal)
DTSTART:{tmrw}T10:15:00
DTEND:{tmrw}T10:45:00
DESCRIPTION:Synced from external Google Calendar feed.
END:VEVENT
BEGIN:VEVENT
UID:sample-lab-02@pakka.demo
SUMMARY:Systems Lab Session (External)
DTSTART:{tmrw}T15:00:00
DTEND:{tmrw}T16:30:00
DESCRIPTION:Synced from college timetable feed.
END:VEVENT
END:VCALENDAR
"""


def _clear_old_collision_partners(db: Session, commitment_id: str) -> None:
    partners = db.query(Commitment).filter(Commitment.collision_with_id == commitment_id).all()
    for p in partners:
        p.collision_with_id = None


def _compute_end_iso(due_iso: str | None, duration_minutes: int) -> str | None:
    if not due_iso or "T00:00:00" in due_iso:
        return None
    try:
        dt = datetime.fromisoformat(due_iso)
        return (dt + timedelta(minutes=duration_minutes)).isoformat(timespec="seconds")
    except (ValueError, TypeError):
        return None


@router.post("/commitments")
async def create_commitment(payload: Dict[str, Any], db: Session = Depends(get_db)):
    from backend.main import ws_manager

    title = str(payload.get("title") or "").strip()[:160]
    if not title:
        raise HTTPException(status_code=400, detail="title is required")
    direction = "inbound" if payload.get("direction") == "inbound" else "outbound"
    counterparty = str(payload.get("counterparty") or ("Self" if direction == "outbound" else "Contact")).strip()[:80]
    due_iso = str(payload.get("due_iso") or "").strip() or None
    dur_min = max(15, min(720, int(payload.get("duration_minutes") or 60)))
    end_iso = _compute_end_iso(due_iso, dur_min)
    rec = str(payload.get("recurrence_rule") or "").strip().lower() or None
    if rec not in _VALID_RECURRENCE:
        rec = None
    status = str(payload.get("status") or "scheduled")
    if status not in ("scheduled", "soft_maybe"):
        status = "scheduled"

    warning = check_slot_procrastination_risk(db, due_iso)
    col_id = _detect_collision(db, due_iso, duration_minutes=dur_min)
    links = build_calendar_and_wa_links(title, counterparty, direction, due_iso, title, duration_minutes=dur_min)

    c = Commitment(
        id=f"cmt_{uuid.uuid4().hex[:10]}",
        utterance_id=None,
        title=title,
        direction=direction,
        counterparty=counterparty,
        due_iso=due_iso,
        end_iso=end_iso,
        duration_minutes=dur_min,
        status=status,
        sincerity_prob=0.95 if status == "scheduled" else 0.55,
        deferral_count=0,
        deferral_risk_prob=0.0,
        subtasks_json="[]",
        recurrence_rule=rec,
        streak_count=0,
        collision_with_id=col_id,
        cowork_draft_text=title,
        gcal_url=links["gcal_url"],
        whatsapp_url=links["whatsapp_url"],
        ics_payload=links["ics_payload"],
        reminder_sent=False,
        created_at=now_ist_iso(),
    )
    db.add(c)
    db.flush()
    if col_id:
        partner = db.query(Commitment).filter(Commitment.id == col_id).first()
        if partner and not partner.collision_with_id:
            partner.collision_with_id = c.id
    db.commit()
    db.refresh(c)
    await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": {"source": "quick_add"}})
    return {"commitment": serialize_commitment(c), "procrastination_warning": warning}


@router.patch("/commitments/{commitment_id}")
async def update_commitment(commitment_id: str, payload: Dict[str, Any], db: Session = Depends(get_db)):
    from backend.main import ws_manager

    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")

    _clear_old_collision_partners(db, c.id)

    if "title" in payload and str(payload["title"]).strip():
        c.title = str(payload["title"]).strip()[:160]
    if "direction" in payload and payload["direction"] in ("outbound", "inbound"):
        c.direction = payload["direction"]
    if "counterparty" in payload:
        c.counterparty = str(payload["counterparty"] or "Self").strip()[:80]
    if "due_iso" in payload:
        requested_due = str(payload["due_iso"] or "").strip() or None
        from backend.services.execution_engine import apply_reschedule_guard

        guard = apply_reschedule_guard(c, requested_due, reason="Moved from calendar")
        if not guard["allowed"]:
            db.commit()
            db.refresh(c)
            serialized = serialize_commitment(c)
            await ws_manager.broadcast(
                {
                    "type": "CIRCUIT_BREAKER_TRIGGERED",
                    "commitment": serialized,
                    "spoken_alert": guard["message"],
                }
            )
            return {
                "commitment": serialized,
                "procrastination_warning": None,
                "circuit_breaker_triggered": True,
                "protected_blocked": guard["protected_blocked"],
                "message": guard["message"],
            }
        c.due_iso = requested_due
        c.reminder_sent = False
    if "duration_minutes" in payload and payload["duration_minutes"] is not None:
        c.duration_minutes = max(15, min(720, int(payload["duration_minutes"])))
    if "recurrence_rule" in payload:
        rec = str(payload["recurrence_rule"] or "").strip().lower() or None
        c.recurrence_rule = rec if rec in _VALID_RECURRENCE else None
    if "status" in payload and payload["status"] in ("scheduled", "soft_maybe", "completed", "circuit_broken"):
        c.status = payload["status"]
        if c.status == "completed" and not c.completed_at:
            c.completed_at = now_ist_iso()

    dur_min = max(15, min(720, int(getattr(c, "duration_minutes", 60) or 60)))
    c.end_iso = _compute_end_iso(c.due_iso, dur_min)
    links = build_calendar_and_wa_links(
        c.title, c.counterparty, c.direction, c.due_iso, c.cowork_draft_text or c.title, duration_minutes=dur_min
    )
    c.gcal_url = links["gcal_url"]
    c.whatsapp_url = links["whatsapp_url"]
    c.ics_payload = links["ics_payload"]

    col_id = _detect_collision(db, c.due_iso, exclude_id=c.id, duration_minutes=dur_min) if c.status != "completed" else None
    c.collision_with_id = col_id
    if col_id:
        partner = db.query(Commitment).filter(Commitment.id == col_id).first()
        if partner and not partner.collision_with_id:
            partner.collision_with_id = c.id

    db.commit()
    db.refresh(c)
    warning = check_slot_procrastination_risk(db, c.due_iso) if "due_iso" in payload else None
    await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": {"source": "edit_commitment"}})
    return {"commitment": serialize_commitment(c), "procrastination_warning": warning}


@router.delete("/commitments/{commitment_id}")
async def delete_commitment(commitment_id: str, db: Session = Depends(get_db)):
    from backend.main import ws_manager

    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    snapshot = serialize_commitment(c)
    _clear_old_collision_partners(db, c.id)
    db.delete(c)
    db.commit()
    await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": {"source": "delete_commitment"}})
    return {"deleted": True, "id": commitment_id, "snapshot": snapshot}


@router.post("/commitments/{commitment_id}/decompose")
def decompose_task_endpoint(commitment_id: str, payload: Dict[str, Any] | None = None, db: Session = Depends(get_db)):
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    lang = str((payload or {}).get("language_code") or "en-IN")
    return decompose_commitment(db, c, language_code=lang)


@router.patch("/commitments/{commitment_id}/subtasks/{step_id}")
def toggle_subtask_endpoint(commitment_id: str, step_id: str, db: Session = Depends(get_db)):
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    try:
        return toggle_subtask(db, c, step_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/commitments/{commitment_id}/diagnose")
def diagnose_blocker_endpoint(commitment_id: str, payload: Dict[str, Any], db: Session = Depends(get_db)):
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    blocker = str(payload.get("blocker") or "too_big")
    lang = str(payload.get("language_code") or "hi-IN")
    return diagnose_procrastination_blocker(db, c, blocker=blocker, language_code=lang)


@router.post("/commitments/{commitment_id}/pact")
def create_pact_endpoint(commitment_id: str, request: Request, payload: Dict[str, Any] | None = None, db: Session = Depends(get_db)):
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    origin = str((payload or {}).get("base_url") or request.headers.get("origin") or "").strip()
    return create_or_get_pact(db, c, base_url=origin)


@router.get("/pacts/{pact_code}")
def get_public_pact(pact_code: str, db: Session = Depends(get_db)):
    """Public read-only Pakka Pact card — never leaks private notes, utterances, or other tasks."""
    code = (pact_code or "").strip().upper()
    if len(code) < 4 or len(code) > 20:
        raise HTTPException(status_code=404, detail="Pact not found")
    c = (
        db.query(Commitment)
        .execution_options(skip_session_scope=True)
        .filter(Commitment.pact_code == code)
        .first()
    )
    if not c:
        raise HTTPException(status_code=404, detail="Pact not found")
    steps = parse_subtasks(getattr(c, "subtasks_json", "[]"))
    done_steps = sum(1 for s in steps if s.get("done"))
    return {
        "pact_code": c.pact_code,
        "title": c.title,
        "counterparty": c.counterparty or "Self",
        "due_iso": c.due_iso,
        "duration_minutes": int(getattr(c, "duration_minutes", 60) or 60),
        "status": c.status,
        "proof_verified": bool(getattr(c, "proof_verified", False)),
        "streak_count": int(getattr(c, "streak_count", 0) or 0),
        "subtasks_total": len(steps),
        "subtasks_done": done_steps,
        "completed_at": getattr(c, "completed_at", None),
    }


@router.get("/insights/chronotype")
def get_chronotype(db: Session = Depends(get_db)):
    return compute_chronotype_heatmap(db)


@router.get("/calendar/feeds")
def list_calendar_feeds(db: Session = Depends(get_db)):
    rows = db.query(CalendarFeed).order_by(CalendarFeed.created_at.desc()).all()
    return {
        "feeds": [
            {
                "id": f.id,
                "name": f.name,
                "url": f.url or "",
                "last_synced_at": f.last_synced_at,
                "event_count": int(f.event_count or 0),
                "created_at": f.created_at,
            }
            for f in rows
        ]
    }


@router.post("/calendar/feeds")
def add_calendar_feed(payload: Dict[str, Any], db: Session = Depends(get_db)):
    name = str(payload.get("name") or "").strip()[:80]
    url = str(payload.get("url") or "").strip() or None
    raw_ics = str(payload.get("ics_text") or "").strip() or None
    use_sample = bool(payload.get("use_sample", False))

    if not name:
        name = "College Timetable" if use_sample else "External Calendar"
    if use_sample:
        from backend.db import now_ist

        tmrw = (now_ist() + timedelta(days=1)).strftime("%Y%m%d")
        raw_ics = SAMPLE_ICS_TEXT.format(tmrw=tmrw)
        url = None

    if not url and not raw_ics:
        raise HTTPException(status_code=400, detail="Provide an .ics URL, pasted .ics text, or use_sample=true")

    feed = CalendarFeed(
        id=f"feed_{uuid.uuid4().hex[:10]}",
        name=name,
        url=url,
        last_synced_at=None,
        event_count=0,
        created_at=now_ist_iso(),
    )
    db.add(feed)
    db.commit()
    db.refresh(feed)

    try:
        sync_res = sync_ics_feed(db, feed, raw_ics_text=raw_ics)
    except (httpx.HTTPError, ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=f"Could not sync calendar feed: {exc}") from exc

    return {
        "feed": {
            "id": feed.id,
            "name": feed.name,
            "url": feed.url or "",
            "last_synced_at": feed.last_synced_at,
            "event_count": int(feed.event_count or 0),
            "created_at": feed.created_at,
        },
        **sync_res,
    }


@router.post("/calendar/feeds/{feed_id}/sync")
def resync_calendar_feed(feed_id: str, payload: Dict[str, Any] | None = None, db: Session = Depends(get_db)):
    feed = db.query(CalendarFeed).filter(CalendarFeed.id == feed_id).first()
    if not feed:
        raise HTTPException(status_code=404, detail="Calendar feed not found")
    raw_ics = str((payload or {}).get("ics_text") or "").strip() or None
    try:
        return sync_ics_feed(db, feed, raw_ics_text=raw_ics)
    except (httpx.HTTPError, ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=f"Could not sync feed: {exc}") from exc


@router.delete("/calendar/feeds/{feed_id}")
def delete_calendar_feed(feed_id: str, db: Session = Depends(get_db)):
    feed = db.query(CalendarFeed).filter(CalendarFeed.id == feed_id).first()
    if not feed:
        raise HTTPException(status_code=404, detail="Calendar feed not found")
    # Remove synced external commitments belonging to this feed
    prefix = f"{feed.id}:"
    synced_rows = db.query(Commitment).filter(Commitment.external_uid.like(f"{prefix}%")).all()
    for sr in synced_rows:
        _clear_old_collision_partners(db, sr.id)
        db.delete(sr)
    db.delete(feed)
    db.commit()
    return {"deleted": True, "id": feed_id, "removed_events": len(synced_rows)}


@router.get("/session/export")
def export_session(db: Session = Depends(get_db)):
    return export_session_bundle(db)


@router.post("/session/import")
async def import_session(payload: Dict[str, Any], db: Session = Depends(get_db)):
    from backend.main import ws_manager

    bundle = payload.get("bundle") if isinstance(payload.get("bundle"), dict) else payload
    replace = bool(payload.get("replace", True))
    res = import_session_bundle(db, bundle, replace=replace)
    await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": {"source": "session_import"}})
    return res


@router.post("/webhook/quick-capture")
async def webhook_quick_capture(payload: Dict[str, Any], db: Session = Depends(get_db)):
    """Lightweight webhook bridge for Telegram/WhatsApp/Shortcuts forwarding quick text captures."""
    from backend.main import ws_manager

    text = str(payload.get("text") or payload.get("message") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="text is required")
    lang = str(payload.get("language_code") or "hi-IN")
    sid = sanitize_session_id(str(payload.get("session_id") or "") or None)
    tok = current_session_id.set(sid)
    try:
        res = process_utterance(
            db=db,
            transcript=text,
            source_type="manual_text",
            stt_engine="webhook",
            detected_lang=lang,
            audio_purged=True,
        )
    finally:
        current_session_id.reset(tok)
    await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": {"source": "webhook"}}, session_id=sid)
    return {"ok": True, "session_id": sid, **res}


@router.get("/voice/preference")
def get_voice_preference():
    from backend.config import BULBUL_VOICES
    from backend.services.tts_service import get_session_voice

    return {"speaker": get_session_voice(), "voices": BULBUL_VOICES}


@router.post("/voice/preference")
def set_voice_preference(payload: Dict[str, Any]):
    from backend.config import BULBUL_VOICES
    from backend.services.tts_service import set_session_voice

    speaker = set_session_voice(str(payload.get("speaker") or "shubh"))
    return {"speaker": speaker, "voices": BULBUL_VOICES}


_VOICE_PREVIEW_CACHE: Dict[str, Dict[str, Any]] = {}


@router.post("/voice/preview")
def preview_voice(payload: Dict[str, Any], request: Request):
    from backend.config import VALID_BULBUL_VOICE_IDS, settings
    from backend.services.limits import check_and_record_paid_call
    from backend.services.tts_service import get_session_voice, synthesize_speech

    raw_sp = str(payload.get("speaker") or get_session_voice() or settings.sarvam_bulbul_speaker).strip().lower()
    speaker = raw_sp if raw_sp in VALID_BULBUL_VOICE_IDS else settings.sarvam_bulbul_speaker
    lang = str(payload.get("language_code") or "hi-IN")
    cache_key = f"{speaker}:{lang}"
    if cache_key in _VOICE_PREVIEW_CACHE:
        return {**_VOICE_PREVIEW_CACHE[cache_key], "cached": True}

    check_and_record_paid_call(request, units=1)
    sample = (
        "नमस्ते! मैं मोची हूँ — आज जो वादा किया है, उसे मिलकर पूरा करते हैं।"
        if lang == "hi-IN"
        else "Hi, I'm Mochi! Let's finish what matters today without snoozing."
    )
    res = synthesize_speech(sample, language_code=lang, speaker=speaker)
    out = {
        "speaker": speaker,
        "language_code": lang,
        "audio_base64": res.get("audio_base64"),
        "audio_format": res.get("format", "mp3"),
        "engine": res.get("engine"),
        "sample_text": sample,
        "cached": False,
    }
    if out["audio_base64"]:
        _VOICE_PREVIEW_CACHE[cache_key] = out
    return out
