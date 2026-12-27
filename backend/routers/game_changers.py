from __future__ import annotations

import gc
import urllib.parse as _up
import uuid
from typing import Any, Dict

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from backend.db import Commitment, IfThenRule, get_db, now_ist_iso
from backend.services.errors import UPSTREAM_ERRORS
from backend.services.game_changers import (
    apply_morning_triage,
    body_double_checkin,
    build_accountability_ping,
    compute_excuses_mirror,
    compute_morning_triage,
    compute_trust_memory,
    find_current_gap_suggestion,
    generate_voice_note_followup,
    verify_proof_for_commitment,
)
from backend.services.limits import check_and_record_paid_call

MAX_DOC_BYTES = 10 * 1024 * 1024
router = APIRouter(prefix="/api", tags=["habits-game-changers"])


@router.get("/trust-memory")
def trust_memory(db: Session = Depends(get_db)):
    return compute_trust_memory(db)


@router.get("/excuses-mirror")
def excuses_mirror(db: Session = Depends(get_db)):
    return compute_excuses_mirror(db)


@router.post("/commitments/{commitment_id}/verify-proof")
async def verify_proof(
    commitment_id: str,
    request: Request,
    file: UploadFile = File(...),
    language_code: str = Form("en-IN"),
    db: Session = Depends(get_db),
):
    from backend.main import ws_manager

    check_and_record_paid_call(request, units=1)
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    raw = await file.read(MAX_DOC_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="Empty proof file")
    if len(raw) > MAX_DOC_BYTES:
        del raw
        raise HTTPException(status_code=413, detail="Proof file exceeds 10 MB limit")
    try:
        res = verify_proof_for_commitment(db, c, raw, filename=file.filename or "proof.png", language_code=language_code)
    except UPSTREAM_ERRORS as exc:
        raise HTTPException(status_code=502, detail=f"Proof verification failed: {exc}") from exc
    finally:
        del raw
        gc.collect()
    await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": {"source": "verify_proof"}})
    return res


@router.post("/commitments/{commitment_id}/voice-note")
def voice_note_followup(
    commitment_id: str,
    request: Request,
    payload: Dict[str, Any] | None = None,
    db: Session = Depends(get_db),
):
    check_and_record_paid_call(request, units=1)
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    lang = str((payload or {}).get("target_language_code") or "hi-IN")
    return generate_voice_note_followup(c, target_language_code=lang)


@router.post("/commitments/{commitment_id}/accountability-ping")
def accountability_ping(
    commitment_id: str,
    payload: Dict[str, Any],
    db: Session = Depends(get_db),
):
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    friend_name = str(payload.get("friend_name") or "").strip()
    if not friend_name:
        raise HTTPException(status_code=400, detail="friend_name is required")
    lang = str(payload.get("language_code") or "en-IN")
    return build_accountability_ping(db, c, friend_name=friend_name, language_code=lang)


@router.get("/triage/morning")
def morning_triage(cap: int = 3, db: Session = Depends(get_db)):
    return compute_morning_triage(db, max_cap=max(1, min(7, cap)))


@router.post("/triage/apply")
async def morning_triage_apply(payload: Dict[str, Any], db: Session = Depends(get_db)):
    from backend.main import ws_manager

    keep_ids = payload.get("keep_ids") or []
    overflow_mode = str(payload.get("overflow_mode") or "tomorrow")
    if overflow_mode not in ("tomorrow", "parking_lot"):
        overflow_mode = "tomorrow"
    res = apply_morning_triage(db, keep_ids=[str(x) for x in keep_ids], overflow_mode=overflow_mode)
    await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": {"source": "morning_triage"}})
    return res


@router.get("/triggers")
def list_triggers(db: Session = Depends(get_db)):
    rows = db.query(IfThenRule).order_by(IfThenRule.created_at.desc()).all()
    return {
        "rules": [
            {
                "id": r.id,
                "trigger_phrase": r.trigger_phrase,
                "trigger_type": r.trigger_type,
                "action_text": r.action_text,
                "counterparty": r.counterparty,
                "active": bool(r.active),
                "last_triggered_at": r.last_triggered_at,
                "created_at": r.created_at,
            }
            for r in rows
        ]
    }


@router.post("/triggers")
def create_trigger(payload: Dict[str, Any], db: Session = Depends(get_db)):
    phrase = str(payload.get("trigger_phrase") or "").strip()
    action = str(payload.get("action_text") or "").strip()
    if not phrase or not action:
        raise HTTPException(status_code=400, detail="trigger_phrase and action_text are required")
    ttype = str(payload.get("trigger_type") or "context")
    if ttype not in ("context", "salary", "gap", "routine"):
        ttype = "context"
    rule = IfThenRule(
        id=f"trg_{uuid.uuid4().hex[:10]}",
        trigger_phrase=phrase[:120],
        trigger_type=ttype,
        action_text=action[:240],
        counterparty=str(payload.get("counterparty") or "").strip() or None,
        active=True,
        last_triggered_at=None,
        created_at=now_ist_iso(),
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return {
        "id": rule.id,
        "trigger_phrase": rule.trigger_phrase,
        "trigger_type": rule.trigger_type,
        "action_text": rule.action_text,
        "counterparty": rule.counterparty,
        "active": bool(rule.active),
        "last_triggered_at": rule.last_triggered_at,
        "created_at": rule.created_at,
    }


@router.delete("/triggers/{rule_id}")
def delete_trigger(rule_id: str, db: Session = Depends(get_db)):
    row = db.query(IfThenRule).filter(IfThenRule.id == rule_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Trigger rule not found")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": rule_id}


@router.post("/triggers/{rule_id}/fire")
def fire_trigger(rule_id: str, db: Session = Depends(get_db)):
    row = db.query(IfThenRule).filter(IfThenRule.id == rule_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Trigger rule not found")
    row.last_triggered_at = now_ist_iso()
    db.commit()
    wa_url = f"https://wa.me/?text={_up.quote(row.action_text)}"
    return {
        "fired": True,
        "rule_id": row.id,
        "trigger_phrase": row.trigger_phrase,
        "action_text": row.action_text,
        "whatsapp_url": wa_url,
        "last_triggered_at": row.last_triggered_at,
    }


@router.get("/gaps/now")
def gaps_now(db: Session = Depends(get_db)):
    return find_current_gap_suggestion(db)


@router.post("/body-double/{commitment_id}/checkin")
def body_double_endpoint(
    commitment_id: str,
    request: Request,
    payload: Dict[str, Any] | None = None,
    db: Session = Depends(get_db),
):
    check_and_record_paid_call(request, units=1)
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    elapsed = int((payload or {}).get("elapsed_seconds") or 120)
    note = str((payload or {}).get("progress_note") or "")
    lang = str((payload or {}).get("language_code") or "hi-IN")
    return body_double_checkin(c.title, elapsed_seconds=elapsed, progress_note=note, language_code=lang)
