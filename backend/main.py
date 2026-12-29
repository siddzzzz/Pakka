from __future__ import annotations

import asyncio
import gc
import json
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Dict, List

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import Response
from sqlalchemy.orm import Session

from backend.config import SUPPORTED_LANGUAGES, settings
from backend.db import (
    Commitment,
    Contact,
    CustomTool,
    DailySummary,
    IfThenRule,
    Note,
    SessionLocal,
    UtteranceLog,
    current_session_id,
    get_current_session_id,
    get_db,
    get_session_clock_status,
    init_db,
    now_ist,
    now_ist_iso,
    reset_session_clock,
    reset_session_data,
    sanitize_session_id,
    set_session_clock_iso,
    shift_session_clock_minutes,
)
from backend.schemas import (
    CircuitBreakerRespondRequest,
    DebriefRequest,
    DeferRequest,
    DemoReplayRequest,
    IngestTextRequest,
    TranslateRequest,
    VerifyRequest,
)
from backend.routers import contacts as contacts_router
from backend.routers import execution as execution_router
from backend.routers import game_changers as game_changers_router
from backend.routers import tools as tools_router
from backend.services.execution_engine import spawn_next_recurrence
from backend.services.tool_forge import run_triggered_tools
from backend.services.action_agent_service import research_and_prepare_task
from backend.services.assistant_actions import serialize_contact, upsert_contact
from backend.services.assistant_service import answer_schedule_question, resolve_commitment_conflict
from backend.services.clone_service import (
    get_active_voice_id,
    list_cloned_voices,
    register_cloned_voice,
    start_content_studio_dub,
    synthesize_cloned_nudge,
)
from backend.services.email_service import get_email_status, scan_and_schedule_emails
from backend.services.cowork_service import build_calendar_and_wa_links, generate_first_mile_pack, run_cowork_managed_agent
from backend.services.demo_service import DEMO_SCENARIOS, load_instant_demo
from backend.services.doc_service import parse_document_bytes
from backend.services.errors import DB_ERRORS, PARSE_ERRORS, UPSTREAM_ERRORS
from backend.services.game_changers import (
    apply_morning_triage,
    body_double_checkin,
    build_accountability_ping,
    compute_excuses_mirror,
    compute_morning_triage,
    compute_trust_memory,
    find_current_gap_suggestion,
    generate_voice_note_followup,
    record_deferral_reason,
    verify_proof_for_commitment,
)
from backend.services.limits import check_and_record_paid_call, get_usage_snapshot
from backend.services.llm_service import generate_debrief_script
from backend.services.mcp_service import handle_mcp_request
from backend.services.pipeline import is_protected_commitment, process_utterance, serialize_commitment, serialize_utterance
from backend.services.prism_service import evaluate_deferral_risk
from backend.services.stt_service import transcribe_ephemeral
from backend.services.telemetry import get_telemetry_summary
from backend.services.token_factory_service import (
    get_latest_benchmark,
    run_prism_vs_token_factory_race,
    verify_with_token_factory,
)
from backend.services.translate_service import translate_text
from backend.services.tts_service import synthesize_speech
from backend.services.voice_agent_service import (
    BrowserWebSocketAudioInterface,
    create_samvaad_voice_agent,
    get_voice_agent_tool_schemas,
    respond_circuit_breaker,
    start_circuit_breaker_session,
)


class ConnectionManager:
    def __init__(self) -> None:
        self.active: Dict[str, List[WebSocket]] = {}

    async def connect(self, ws: WebSocket, session_id: str = "default") -> str:
        sid = sanitize_session_id(session_id)
        await ws.accept()
        self.active.setdefault(sid, []).append(ws)
        return sid

    def disconnect(self, ws: WebSocket, session_id: str = "default") -> None:
        sid = sanitize_session_id(session_id)
        conns = self.active.get(sid)
        if not conns:
            return
        if ws in conns:
            conns.remove(ws)
        if not conns:
            self.active.pop(sid, None)

    def has_connections(self) -> bool:
        return bool(self.active)

    def active_session_ids(self) -> List[str]:
        return list(self.active.keys())

    async def broadcast(self, event: Dict[str, Any], session_id: str | None = None) -> None:
        sid = sanitize_session_id(session_id or get_current_session_id())
        conns = list(self.active.get(sid) or [])
        if not conns:
            return
        stale: List[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_json(event)
            except (WebSocketDisconnect, RuntimeError, OSError):
                stale.append(ws)
        for ws in stale:
            self.disconnect(ws, sid)


ws_manager = ConnectionManager()


MAX_AUDIO_BYTES = 5 * 1024 * 1024   # 5 MB upload cap (keeps 512 MB Render RAM safe)
MAX_DOC_BYTES = 10 * 1024 * 1024    # 10 MB document cap


def _strip_audio_for_ws(event: Dict[str, Any]) -> Dict[str, Any]:
    """Avoid sending large base64 audio twice (HTTP response already carries it)."""
    if "audio_base64" not in event:
        return event
    return {k: v for k, v in event.items() if k != "audio_base64"}


def _compact_ledger_item(item: Dict[str, Any]) -> Dict[str, Any]:
    """Keep /api/ledger lean; full .ics is downloaded on demand via /api/commitments/{id}/ics."""
    if item.get("ics_payload"):
        return {**item, "ics_payload": "1"}
    return item


async def reminder_ticker() -> None:
    """Lightweight 30-second background scheduler scoped to active browser WebSocket sessions."""
    while True:
        await asyncio.sleep(30)
        active_sids = ws_manager.active_session_ids()
        if not active_sids:
            continue
        db = SessionLocal()
        try:
            rows = (
                db.query(Commitment)
                .execution_options(skip_session_scope=True)
                .filter(
                    Commitment.session_id.in_(active_sids),
                    Commitment.status.in_(["scheduled", "circuit_broken"]),
                    Commitment.reminder_sent == False,  # noqa: E712
                )
                .all()
            )
            for c in rows:
                if not c.due_iso:
                    continue
                try:
                    current = now_ist(c.session_id)
                    due_dt = datetime.fromisoformat(c.due_iso)
                    if due_dt.tzinfo is None:
                        due_dt = due_dt.replace(tzinfo=current.tzinfo)
                    delta_min = (due_dt - current).total_seconds() / 60.0
                    if -60 <= delta_min <= 15:
                        c.reminder_sent = True
                        db.commit()
                        await ws_manager.broadcast(
                            {
                                "type": "REMINDER_FIRED",
                                "commitment": serialize_commitment(c),
                                "minutes_until_due": round(delta_min),
                            },
                            session_id=c.session_id,
                        )
                except (ValueError, TypeError, RuntimeError, OSError):
                    continue
        except DB_ERRORS:
            pass
        finally:
            db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    task = asyncio.create_task(reminder_ticker())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(
    title="Pakka API",
    description="Privacy-first ambient Hinglish commitment agent powered by Sarvam AI.",
    version="0.1.0",
    lifespan=lifespan,
)

_cors_origins = settings.cors_origins_list if settings.pakka_app_env == "production" else settings.cors_origins_list + ["http://localhost:5199", "http://127.0.0.1:5199"]
app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys(_cors_origins)) or ["http://localhost:5199"],
    allow_credentials="*" not in _cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def session_scope_middleware(request: Request, call_next):
    raw_sid = request.headers.get("x-pakka-session") or request.query_params.get("session_id")
    sid = sanitize_session_id(raw_sid)
    token = current_session_id.set(sid)
    try:
        response = await call_next(request)
        response.headers["X-Pakka-Session"] = sid
        return response
    finally:
        current_session_id.reset(token)


@app.get("/api/session/info")
def session_info(db: Session = Depends(get_db)):
    sid = get_current_session_id()
    return {
        "session_id": sid,
        "commitments": db.query(Commitment).count(),
        "utterances": db.query(UtteranceLog).count(),
        "notes": db.query(Note).count(),
        "active_ws_sessions": len(ws_manager.active_session_ids()),
    }


@app.post("/api/session/reset")
async def session_reset(db: Session = Depends(get_db)):
    sid = get_current_session_id()
    result = reset_session_data(db, sid)
    await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": {"source": "session_reset"}}, session_id=sid)
    return result


@app.get("/api/dev/clock")
def get_dev_clock():
    return get_session_clock_status()


@app.post("/api/dev/clock")
async def set_dev_clock(payload: Dict[str, Any], db: Session = Depends(get_db)):
    sid = get_current_session_id()
    target_iso = payload.get("target_iso")
    offset_minutes = payload.get("offset_minutes")
    if target_iso:
        try:
            status = set_session_clock_iso(str(target_iso), sid)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid target_iso: {exc}") from exc
    elif offset_minutes is not None:
        status = shift_session_clock_minutes(int(offset_minutes), sid)
    else:
        status = get_session_clock_status(sid)

    # Immediately evaluate upcoming/due reminders for this session so testing is instant
    current = now_ist(sid)
    fired: List[Dict[str, Any]] = []
    rows = (
        db.query(Commitment)
        .filter(
            Commitment.status.in_(["scheduled", "circuit_broken"]),
            Commitment.reminder_sent == False,  # noqa: E712
        )
        .all()
    )
    for c in rows:
        if not c.due_iso:
            continue
        try:
            due_dt = datetime.fromisoformat(c.due_iso)
            if due_dt.tzinfo is None:
                due_dt = due_dt.replace(tzinfo=current.tzinfo)
            delta_min = (due_dt - current).total_seconds() / 60.0
            if -60 <= delta_min <= 15:
                c.reminder_sent = True
                db.commit()
                ser = serialize_commitment(c)
                fired.append({"commitment": ser, "minutes_until_due": round(delta_min)})
                await ws_manager.broadcast(
                    {"type": "REMINDER_FIRED", "commitment": ser, "minutes_until_due": round(delta_min)},
                    session_id=sid,
                )
        except (ValueError, TypeError):
            continue

    await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": {"source": "dev_clock"}}, session_id=sid)
    return {**status, "reminders_fired": fired}


@app.post("/api/dev/clock/reset")
async def reset_dev_clock(db: Session = Depends(get_db)):
    sid = get_current_session_id()
    status = reset_session_clock(sid)
    # Allow re-testing reminders cleanly after snapping back to real time
    db.query(Commitment).filter(Commitment.session_id == sid).update(
        {Commitment.reminder_sent: False}, synchronize_session=False
    )
    db.commit()
    await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": {"source": "dev_clock_reset"}}, session_id=sid)
    return status


@app.api_route("/", methods=["GET", "HEAD"])
def root_ping(request: Request):
    if request.method == "HEAD":
        return Response(status_code=200)
    return {"status": "ok", "app": "pakka", "health": "/api/health", "docs": "/docs"}


@app.api_route("/health", methods=["GET", "HEAD"])
@app.api_route("/ping", methods=["GET", "HEAD"])
def lightweight_ping(request: Request):
    if request.method == "HEAD":
        return Response(status_code=200)
    return {"status": "ok", "app": "pakka"}


@app.api_route("/api/health", methods=["GET", "HEAD"])
def health(request: Request, db: Session = Depends(get_db)):
    if request.method == "HEAD":
        return Response(status_code=200)
    tel = get_telemetry_summary(db)
    return {
        "status": "ok",
        "app": "pakka",
        "env": settings.pakka_app_env,
        "key_configured": bool(settings.sarvam_api_key),
        "active_products": tel["active_products"],
        "total_products": tel["total_products"],
        "timezone": settings.pakka_timezone,
    }


@app.get("/api/languages")
def list_languages():
    return {"languages": SUPPORTED_LANGUAGES, "default": settings.pakka_default_language}


@app.get("/api/telemetry")
def telemetry(db: Session = Depends(get_db)):
    return get_telemetry_summary(db)


@app.get("/api/usage")
def usage_stats(request: Request):
    return get_usage_snapshot(request)


@app.post("/api/ingest-text")
async def ingest_text(payload: IngestTextRequest, request: Request, db: Session = Depends(get_db)):
    check_and_record_paid_call(request, units=1)
    res = process_utterance(
        db=db,
        transcript=payload.text,
        source_type=payload.source_type,
        stt_engine=payload.stt_engine,
        detected_lang=payload.language_code,
        audio_purged=True,
    )
    for ev in res["events_emitted"]:
        await ws_manager.broadcast(_strip_audio_for_ws(ev))
    return res


@app.post("/api/ingest-audio")
async def ingest_audio(
    request: Request,
    file: UploadFile = File(...),
    mode: str = Form("dictate"),
    language_code: str = Form("hi-IN"),
    db: Session = Depends(get_db),
):
    check_and_record_paid_call(request, units=1)
    raw = await file.read(MAX_AUDIO_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="Empty audio payload")
    if len(raw) > MAX_AUDIO_BYTES:
        del raw
        raise HTTPException(status_code=413, detail="Audio segment exceeds 5 MB limit")
    stt_res = transcribe_ephemeral(
        audio_bytes=raw,
        filename=file.filename or "segment.wav",
        mode=mode,
        language_code=language_code,
    )
    # Explicitly drop raw bytes reference immediately after STT
    del raw
    gc.collect()
    transcript = (stt_res["transcript"] or "").strip()
    if not transcript or transcript.startswith("request_id="):
        return {
            "ignored": True,
            "reason": "no_speech",
            "utterance": None,
            "commitments": [],
            "notes": [],
            "audio_purged": True,
            "bytes_saved": 0,
            "events_emitted": [],
            "assistant_reply": None,
        }

    res = process_utterance(
        db=db,
        transcript=transcript,
        source_type="ambient_mic",
        stt_engine=stt_res["stt_engine"],
        detected_lang=stt_res["detected_lang"],
        audio_purged=True,
    )
    for ev in res["events_emitted"]:
        await ws_manager.broadcast(_strip_audio_for_ws(ev))
    return res


@app.post("/api/ingest-document")
async def ingest_document(
    request: Request,
    file: UploadFile = File(...),
    language_code: str = Form("en-IN"),
    db: Session = Depends(get_db),
):
    check_and_record_paid_call(request, units=1)
    raw = await file.read(MAX_DOC_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="Empty document payload")
    if len(raw) > MAX_DOC_BYTES:
        del raw
        raise HTTPException(status_code=413, detail="Document exceeds 10 MB limit")
    try:
        parsed = parse_document_bytes(
            file_bytes=raw,
            filename=file.filename or "notice.pdf",
            language_code=language_code,
        )
    except UPSTREAM_ERRORS as exc:
        raise HTTPException(status_code=502, detail=f"Document AI failed: {exc}") from exc
    finally:
        del raw
        gc.collect()

    if not parsed["text"]:
        raise HTTPException(status_code=422, detail="No text extracted from document")

    res = process_utterance(
        db=db,
        transcript=parsed["text"][:3000],
        source_type="document_ai",
        stt_engine="document_ai",
        detected_lang=language_code,
        audio_purged=True,
    )
    for ev in res["events_emitted"]:
        await ws_manager.broadcast(_strip_audio_for_ws(ev))
    return res


app.include_router(contacts_router.router)
app.include_router(execution_router.router)
app.include_router(tools_router.router)
app.include_router(game_changers_router.router)


@app.get("/api/ledger")
def get_ledger(db: Session = Depends(get_db)):
    all_c = db.query(Commitment).order_by(Commitment.created_at.desc()).all()
    all_u = db.query(UtteranceLog).order_by(UtteranceLog.timestamp_ist.desc()).limit(50).all()

    outbound = [_compact_ledger_item(serialize_commitment(c)) for c in all_c if c.direction == "outbound" and c.status in ("scheduled", "circuit_broken")]
    inbound = [_compact_ledger_item(serialize_commitment(c)) for c in all_c if c.direction == "inbound" and c.status in ("scheduled", "circuit_broken")]
    soft_maybe = [_compact_ledger_item(serialize_commitment(c)) for c in all_c if c.status == "soft_maybe"]
    completed = [_compact_ledger_item(serialize_commitment(c)) for c in all_c if c.status == "completed"][:20]

    fillers_blocked = sum(1 for u in all_u if u.classification == "filler")
    chatter_ignored = sum(1 for u in all_u if u.classification == "chatter")
    collision_count = sum(1 for c in outbound + inbound if c["collision_with_id"])

    return {
        "outbound": outbound,
        "inbound": inbound,
        "soft_maybe": soft_maybe,
        "completed": completed,
        "recent_utterances": [serialize_utterance(u) for u in all_u],
        "audio_purged_count": len(all_u),
        "fillers_blocked_count": fillers_blocked,
        "chatter_ignored_count": chatter_ignored,
        "collision_count": collision_count,
    }


@app.post("/api/commitments/{commitment_id}/confirm")
def confirm_commitment(commitment_id: str, db: Session = Depends(get_db)):
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    c.status = "scheduled"
    if not c.cowork_draft_text:
        pack = generate_first_mile_pack(c.title, c.title, c.direction, c.counterparty, c.due_iso)
        c.cowork_draft_text = pack["cowork_draft_text"]
        c.gcal_url = pack["gcal_url"]
        c.whatsapp_url = pack["whatsapp_url"]
        c.ics_payload = pack["ics_payload"]
    db.commit()
    db.refresh(c)
    return serialize_commitment(c)


@app.post("/api/commitments/{commitment_id}/complete")
def complete_commitment(commitment_id: str, db: Session = Depends(get_db)):
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    c.status = "completed"
    c.completed_at = now_ist_iso()
    db.commit()
    db.refresh(c)
    nxt = spawn_next_recurrence(db, c)
    triggered = run_triggered_tools(db, "on_complete", {"title": c.title, "commitment_id": c.id})
    out = serialize_commitment(c)
    if nxt is not None:
        out["next_recurrence"] = serialize_commitment(nxt)
    if triggered:
        out["triggered_tools"] = triggered
    return out


@app.post("/api/commitments/{commitment_id}/defer")
async def defer_commitment(commitment_id: str, payload: DeferRequest, db: Session = Depends(get_db)):
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")

    from backend.services.execution_engine import apply_reschedule_guard

    guard = apply_reschedule_guard(c, payload.new_due_iso, payload.reason, force_defer=True)
    if guard["allowed"] and payload.new_due_iso:
        c.due_iso = payload.new_due_iso
    db.commit()
    db.refresh(c)
    triggered = guard["circuit_breaker_triggered"]
    triggered_tools = []
    if not guard["protected_blocked"]:
        triggered_tools = run_triggered_tools(
            db, "on_defer", {"title": c.title, "reason": payload.reason, "deferral_count": int(c.deferral_count or 0)}
        )
    serialized = serialize_commitment(c)
    if triggered:
        ws_payload = {"type": "CIRCUIT_BREAKER_TRIGGERED", "commitment": serialized}
        if guard["message"]:
            ws_payload["spoken_alert"] = guard["message"]
        await ws_manager.broadcast(ws_payload)
    return {
        "commitment": serialized,
        "circuit_breaker_triggered": triggered,
        "protected_blocked": guard["protected_blocked"],
        "message": guard["message"],
        "deferral_risk_prob": guard["deferral_risk_prob"],
        "triggered_tools": triggered_tools,
    }


@app.post("/api/commitments/{commitment_id}/translate")
def translate_commitment_draft(commitment_id: str, payload: TranslateRequest, request: Request, db: Session = Depends(get_db)):
    check_and_record_paid_call(request, units=1)
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    source_text = c.cowork_draft_text or c.title
    res = translate_text(source_text, target_language_code=payload.target_language_code)
    c.cowork_draft_localized = res["translated_text"]
    c.localized_lang = res["target_language_code"]
    db.commit()
    db.refresh(c)
    return {
        "commitment": serialize_commitment(c),
        "translated_text": res["translated_text"],
        "target_language_code": res["target_language_code"],
        "model": res["model"],
        "integrity_ok": res.get("integrity_ok", True),
        "missing_numbers": res.get("missing_numbers", []),
        "warnings": res.get("warnings", []),
    }


@app.post("/api/utterances/{utterance_id}/rescue")
async def rescue_utterance(utterance_id: str, db: Session = Depends(get_db)):
    """
    Allow users to recover any utterance Pakka filtered as 'filler' or 'chatter'
    with one tap — never permanently lose a real promise.
    """
    u = db.query(UtteranceLog).filter(UtteranceLog.id == utterance_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="Utterance not found")
    title = (u.transcript_text or "Saved promise").strip()[:80]
    links = build_calendar_and_wa_links(title, "Self", "outbound", None, title)
    c = Commitment(
        id=f"cmt_{uuid.uuid4().hex[:10]}",
        utterance_id=u.id,
        title=title,
        direction="outbound",
        counterparty="Self",
        due_iso=None,
        status="soft_maybe",
        sincerity_prob=0.60,
        deferral_count=0,
        deferral_risk_prob=0.0,
        collision_with_id=None,
        cowork_draft_text=title,
        gcal_url=links["gcal_url"],
        whatsapp_url=links["whatsapp_url"],
        ics_payload=links["ics_payload"],
        reminder_sent=False,
        created_at=now_ist_iso(),
    )
    u.classification = "soft"
    db.add(c)
    db.commit()
    db.refresh(c)
    await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": {"source": "rescue_utterance"}})
    return {"rescued": True, "commitment": serialize_commitment(c)}


@app.get("/api/commitments/{commitment_id}/ics")
def download_ics(commitment_id: str, db: Session = Depends(get_db)):
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c or not c.ics_payload:
        raise HTTPException(status_code=404, detail="ICS payload not found")
    return Response(
        content=c.ics_payload,
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="pakka-{c.id}.ics"'},
    )


@app.post("/api/circuit-breaker/{commitment_id}/start")
def circuit_breaker_start(commitment_id: str, language_code: str = "hi-IN", db: Session = Depends(get_db)):
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    session = start_circuit_breaker_session(
        title=c.title,
        deferral_count=max(2, int(c.deferral_count or 0)),
        deferral_risk_prob=float(c.deferral_risk_prob or 0.8),
        language_code=language_code,
    )
    return {"commitment": serialize_commitment(c), **session}


@app.post("/api/circuit-breaker/{commitment_id}/respond")
def circuit_breaker_respond(
    commitment_id: str,
    payload: CircuitBreakerRespondRequest,
    db: Session = Depends(get_db),
):
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    res = respond_circuit_breaker(c.title, payload.user_message, language_code=payload.language_code)
    if payload.mark_unlocked:
        c.status = "scheduled"
        c.deferral_count = 0
        c.cowork_draft_text = f"{payload.user_message.strip()}\n\n(Unlocked via 60s Voice Agent Circuit Breaker)"
        db.commit()
        db.refresh(c)
    return {**res, "commitment": serialize_commitment(c), "unlocked": payload.mark_unlocked}


@app.post("/api/assistant/ask")
def assistant_ask(payload: Dict[str, Any], request: Request, db: Session = Depends(get_db)):
    check_and_record_paid_call(request, units=1)
    question = str(payload.get("question") or "").strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question is required")
    lang = str(payload.get("language_code") or "hi-IN")
    speak = bool(payload.get("speak", True))
    return answer_schedule_question(db, question, language_code=lang, speak=speak)


@app.post("/api/commitments/{commitment_id}/resolve-conflict")
async def resolve_conflict(commitment_id: str, payload: Dict[str, Any] | None = None, db: Session = Depends(get_db)):
    target_lang = str((payload or {}).get("target_language_code") or "hi-IN")
    try:
        res = resolve_commitment_conflict(db, commitment_id, target_language_code=target_lang)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    serialized = serialize_commitment(res["commitment"])
    await ws_manager.broadcast({"type": "RESCHEDULED", "commitment": serialized})
    return {
        "old_due_iso": res["old_due_iso"],
        "new_due_iso": res["new_due_iso"],
        "new_time_label": res["new_time_label"],
        "reschedule_note": res["reschedule_note"],
        "localized_note": res["localized_note"],
        "free_slots_considered": res["free_slots_considered"],
        "commitment": serialized,
    }


@app.post("/api/commitments/{commitment_id}/research")
def research_commitment(commitment_id: str, request: Request, db: Session = Depends(get_db)):
    check_and_record_paid_call(request, units=1)
    c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Commitment not found")
    return research_and_prepare_task(
        title=c.title,
        counterparty=c.counterparty,
        due_iso=c.due_iso,
        draft_text=c.cowork_draft_text,
    )


@app.get("/api/email/status")
def email_status():
    return get_email_status()


@app.post("/api/email/scan")
async def email_scan(request: Request, payload: Dict[str, Any] | None = None, db: Session = Depends(get_db)):
    check_and_record_paid_call(request, units=2)
    use_sample = bool((payload or {}).get("use_sample", False))
    lang = str((payload or {}).get("language_code") or "en-IN")
    try:
        res = scan_and_schedule_emails(db, use_sample=use_sample, language_code=lang)
    except (UPSTREAM_ERRORS, OSError) as exc:
        raise HTTPException(status_code=502, detail=f"Email scan failed: {exc}") from exc
    await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": {"source": "email_scan"}})
    return res


@app.get("/api/voice-clone/status")
def voice_clone_status():
    vid = get_active_voice_id()
    return {"configured": bool(vid), "voice_id": vid}


@app.post("/api/voice-clone/register")
async def voice_clone_register(
    request: Request,
    file: UploadFile = File(...),
    name: str = Form("Pakka Future-You"),
    language_code: str = Form("hi-IN"),
):
    check_and_record_paid_call(request, units=2)
    raw = await file.read(MAX_AUDIO_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="Empty audio sample")
    if len(raw) > MAX_AUDIO_BYTES:
        del raw
        raise HTTPException(status_code=413, detail="Voice sample exceeds 5 MB limit")
    try:
        return register_cloned_voice(raw, filename=file.filename or "sample.wav", name=name, language=language_code)
    except UPSTREAM_ERRORS as exc:
        raise HTTPException(status_code=502, detail=f"Voice cloning failed: {exc}") from exc
    finally:
        del raw


@app.post("/api/debrief/generate")
def generate_debrief(payload: DebriefRequest, request: Request, db: Session = Depends(get_db)):
    check_and_record_paid_call(request, units=1)
    all_c = db.query(Commitment).all()
    all_u = db.query(UtteranceLog).all()

    outbound = [serialize_commitment(c) for c in all_c if c.direction == "outbound" and c.status in ("scheduled", "circuit_broken")]
    inbound = [serialize_commitment(c) for c in all_c if c.direction == "inbound" and c.status in ("scheduled", "circuit_broken")]
    soft_maybe = [c for c in all_c if c.status == "soft_maybe"]
    completed = [c for c in all_c if c.status == "completed"]

    from datetime import timedelta as _td

    tmrw_key = (now_ist() + _td(days=1)).strftime("%Y-%m-%d")
    tomorrow_needs_time = [
        serialize_commitment(c)
        for c in all_c
        if c.status in ("scheduled", "soft_maybe", "circuit_broken")
        and (not c.due_iso or (c.due_iso.startswith(tmrw_key) and "T00:00:00" in c.due_iso))
    ]

    stats = {
        "locked": len(outbound),
        "inbound": len(inbound),
        "soft_maybe": len(soft_maybe),
        "fillers_blocked": sum(1 for u in all_u if u.classification == "filler"),
        "collisions": sum(1 for c in outbound + inbound if c["collision_with_id"]),
        "completed": len(completed),
        "tomorrow_needs_time": len(tomorrow_needs_time),
    }

    synth = generate_debrief_script(
        stats,
        outbound,
        inbound,
        language_code=payload.language_code,
        tomorrow_needs_time=tomorrow_needs_time,
    )
    spoken_script = synth["spoken_script"]
    if payload.language_code not in ("hi-IN", "en-IN"):
        tr = translate_text(spoken_script, target_language_code=payload.language_code)
        spoken_script = tr["translated_text"]

    audio_res = (
        synthesize_cloned_nudge(spoken_script, language_code=payload.language_code)
        if payload.use_cloned_voice
        else {"audio_base64": None}
    )
    if not audio_res.get("audio_base64"):
        audio_res = synthesize_speech(spoken_script, language_code=payload.language_code)

    summary_md = synth["summary_markdown"]
    mirror = compute_excuses_mirror(db)
    if mirror["total_excuses"] > 0:
        summary_md = f"{summary_md}\n\n### Excuses Mirror\n- {mirror['mirror_line']}"

    summary = DailySummary(
        id=f"deb_{uuid.uuid4().hex[:10]}",
        date_ist=now_ist_iso()[:10],
        summary_markdown=summary_md,
        stats_json=json.dumps(stats),
        audio_base64=None,  # Keep SQLite lean; audio streams directly in the response
        language_code=payload.language_code,
        created_at=now_ist_iso(),
    )
    db.add(summary)
    db.commit()

    return {
        "id": summary.id,
        "date_ist": summary.date_ist,
        "summary_markdown": summary_md,
        "spoken_script": spoken_script,
        "stats": stats,
        "excuses_mirror": mirror,
        "audio_base64": audio_res.get("audio_base64"),
        "audio_format": audio_res.get("format", "mp3"),
        "tts_engine": audio_res.get("engine", "bulbul"),
        "language_code": payload.language_code,
        "tomorrow_needs_time": tomorrow_needs_time,
    }


@app.post("/api/demo/instant")
async def demo_instant(payload: DemoReplayRequest | None = None, db: Session = Depends(get_db)):
    """Zero-credit instant demo (~20 ms, 0 Sarvam API calls) isolated to this browser session."""
    res = load_instant_demo(db, reset_first=bool(payload.reset_first) if payload else True)
    await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": {"source": "instant_demo"}})
    return res


@app.post("/api/demo/replay")
async def demo_replay(payload: DemoReplayRequest, request: Request, db: Session = Depends(get_db)):
    check_and_record_paid_call(request, units=len(DEMO_SCENARIOS))
    if payload.reset_first:
        reset_session_data(db, get_current_session_id())

    results = []
    for scenario in DEMO_SCENARIOS:
        res = process_utterance(
            db=db,
            transcript=scenario["text"],
            source_type="demo_replay",
            stt_engine=scenario["stt_engine"],
            detected_lang=scenario["language_code"],
            audio_purged=True,
        )
        results.append(res)
        await ws_manager.broadcast({"type": "INGEST_UPDATE", "data": res})
        for ev in res["events_emitted"]:
            await ws_manager.broadcast(ev)

    return {"steps_completed": len(results), "results": results}


@app.post("/api/benchmark/verify")
def benchmark_verify(payload: VerifyRequest, request: Request, db: Session = Depends(get_db)):
    check_and_record_paid_call(request, units=1)
    transcript = payload.transcript or ""
    title = ""
    if payload.commitment_id:
        c = db.query(Commitment).filter(Commitment.id == payload.commitment_id).first()
        if not c:
            raise HTTPException(status_code=404, detail="Commitment not found")
        title = c.title
        if not transcript and c.utterance_id:
            u = db.query(UtteranceLog).filter(UtteranceLog.id == c.utterance_id).first()
            if u:
                transcript = u.transcript_text
        if not transcript:
            transcript = c.title
    if not transcript:
        raise HTTPException(status_code=400, detail="Provide commitment_id or transcript")
    return verify_with_token_factory(transcript=transcript, commitment_title=title)


@app.post("/api/cowork/run")
def cowork_run(payload: Dict[str, Any], request: Request):
    check_and_record_paid_call(request, units=1)
    prompt = str(payload.get("prompt") or "").strip()
    if not prompt:
        raise HTTPException(status_code=400, detail="prompt is required")
    title = str(payload.get("title") or prompt[:60]).strip()
    return run_cowork_managed_agent(prompt=prompt, title=title)


@app.post("/api/mcp")
def mcp_endpoint(payload: Dict[str, Any], db: Session = Depends(get_db)):
    return handle_mcp_request(db, payload)


@app.get("/api/content-studio/voices")
def content_studio_voices(limit: int = 10):
    return list_cloned_voices(limit=limit)


@app.post("/api/content-studio/dub")
async def content_studio_dub(
    request: Request,
    file: UploadFile = File(...),
    source_language_code: str = Form("hi-IN"),
    target_language_codes: str = Form("ta-IN"),
    job_name: str = Form("pakka-debrief-dub"),
):
    check_and_record_paid_call(request, units=3)
    raw = await file.read(MAX_AUDIO_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="Empty audio file")
    if len(raw) > MAX_AUDIO_BYTES:
        del raw
        raise HTTPException(status_code=413, detail="Audio file exceeds 5 MB limit")
    targets = [t.strip() for t in target_language_codes.split(",") if t.strip()] or ["ta-IN"]
    try:
        return start_content_studio_dub(
            audio_bytes=raw,
            source_language_code=source_language_code,
            target_language_codes=targets,
            job_name=job_name,
            content_type=file.content_type or "audio/wav",
        )
    except UPSTREAM_ERRORS as exc:
        raise HTTPException(status_code=502, detail=f"Content Studio dubbing failed: {exc}") from exc
    finally:
        del raw


@app.post("/api/benchmark/race")
def benchmark_race(payload: Dict[str, Any], request: Request):
    check_and_record_paid_call(request, units=2)
    text = str(payload.get("text") or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="text is required")
    return run_prism_vs_token_factory_race(text)


@app.get("/api/benchmark/latest")
def benchmark_latest():
    return get_latest_benchmark()


@app.websocket("/ws/voice-agent/{commitment_id}")
async def websocket_voice_agent(ws: WebSocket, commitment_id: str):
    """
    Bidirectional Voice Agent WebSocket bridge for the 60-second Circuit Breaker.
    Connects to Sarvam `AsyncSamvaadAgent` when workspace IDs are configured,
    otherwise responds with `sarvam-105b-conversations` + Bulbul TTS turns.
    """
    await ws.accept()
    sid = sanitize_session_id(ws.query_params.get("session_id"))
    token = current_session_id.set(sid)
    db = SessionLocal()
    try:
        c = db.query(Commitment).filter(Commitment.id == commitment_id).first()
        if not c:
            await ws.send_json({"type": "error", "detail": "Commitment not found"})
            await ws.close(code=1008)
            return

        audio_if = BrowserWebSocketAudioInterface(send_json=ws.send_json)
        samvaad_agent = create_samvaad_voice_agent(
            audio_interface=audio_if,
            user_identifier=f"pakka_{commitment_id}",
            text_callback=lambda msg: ws.send_json({"type": "text", "data": str(msg)}),
            transcript_callback=lambda msg: ws.send_json({"type": "transcript", "data": str(msg)}),
            event_callback=lambda msg: ws.send_json({"type": "event", "data": str(msg)}),
        )
        mode = "samvaad_live" if samvaad_agent is not None else "browser_conversation_mode"
        await ws.send_json(
            {
                "type": "ready",
                "mode": mode,
                "commitment_id": commitment_id,
                "title": c.title,
                "tools": get_voice_agent_tool_schemas(),
            }
        )

        if samvaad_agent is not None:
            try:
                await samvaad_agent.start()
            except UPSTREAM_ERRORS as exc:
                mode = "browser_conversation_mode"
                samvaad_agent = None
                await ws.send_json({"type": "notice", "detail": f"Samvaad unavailable, switched to browser mode: {exc}"})

        while True:
            raw_msg = await ws.receive_text()
            data = json.loads(raw_msg)
            msg_type = data.get("type")
            if msg_type == "audio" and samvaad_agent is not None and data.get("audio_base64"):
                import base64

                await audio_if.push_audio(base64.b64decode(data["audio_base64"]))
            elif msg_type == "text":
                user_text = str(data.get("text") or "").strip()
                lang = str(data.get("language_code") or "hi-IN")
                if user_text:
                    reply = respond_circuit_breaker(c.title, user_text, language_code=lang)
                    await ws.send_json({"type": "turn", **reply})
            elif msg_type == "close":
                break
    except WebSocketDisconnect:
        pass
    except (json.JSONDecodeError, PARSE_ERRORS, RuntimeError, OSError):
        pass
    finally:
        db.close()
        current_session_id.reset(token)


@app.websocket("/ws/events")
async def websocket_events(ws: WebSocket):
    sid = await ws_manager.connect(ws, ws.query_params.get("session_id") or "default")
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws, sid)
    except (RuntimeError, OSError):
        ws_manager.disconnect(ws, sid)
