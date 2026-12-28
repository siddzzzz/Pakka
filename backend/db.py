from __future__ import annotations

import re
from contextvars import ContextVar
from datetime import datetime, timedelta
import threading
from zoneinfo import ZoneInfo

from sqlalchemy import Boolean, Column, Float, Integer, String, Text, bindparam, create_engine, event, inspect, text
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.orm import declarative_base, sessionmaker, with_loader_criteria

from backend.config import settings

IST = ZoneInfo(settings.pakka_timezone)

_SESSION_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{8,64}$")
current_session_id: ContextVar[str] = ContextVar("pakka_session_id", default="default")
_CLOCK_LOCK = threading.Lock()
_SESSION_CLOCK_OFFSETS: dict[str, float] = {}


def sanitize_session_id(raw: str | None) -> str:
    val = (raw or "").strip()
    if val and _SESSION_ID_RE.match(val):
        return val
    return "default"


def get_current_session_id() -> str:
    return current_session_id.get() or "default"


def now_ist(session_id: str | None = None) -> datetime:
    sid = sanitize_session_id(session_id or get_current_session_id())
    real = datetime.now(IST)
    with _CLOCK_LOCK:
        offset_sec = _SESSION_CLOCK_OFFSETS.get(sid, 0.0)
    if offset_sec:
        return real + timedelta(seconds=offset_sec)
    return real


def now_ist_iso(session_id: str | None = None) -> str:
    return now_ist(session_id).isoformat(timespec="seconds")


def get_session_clock_status(session_id: str | None = None) -> dict:
    sid = sanitize_session_id(session_id or get_current_session_id())
    real = datetime.now(IST)
    with _CLOCK_LOCK:
        offset_sec = _SESSION_CLOCK_OFFSETS.get(sid, 0.0)
    eff = real + timedelta(seconds=offset_sec)
    return {
        "session_id": sid,
        "simulated": abs(offset_sec) >= 1.0,
        "offset_seconds": int(round(offset_sec)),
        "effective_ist": eff.isoformat(timespec="seconds"),
        "real_ist": real.isoformat(timespec="seconds"),
    }


def set_session_clock_iso(target_iso: str, session_id: str | None = None) -> dict:
    sid = sanitize_session_id(session_id or get_current_session_id())
    dt = datetime.fromisoformat(target_iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST)
    dt = dt.astimezone(IST)
    real = datetime.now(IST)
    offset_sec = (dt - real).total_seconds()
    with _CLOCK_LOCK:
        _SESSION_CLOCK_OFFSETS[sid] = offset_sec
    return get_session_clock_status(sid)


def shift_session_clock_minutes(minutes: int, session_id: str | None = None) -> dict:
    sid = sanitize_session_id(session_id or get_current_session_id())
    with _CLOCK_LOCK:
        _SESSION_CLOCK_OFFSETS[sid] = _SESSION_CLOCK_OFFSETS.get(sid, 0.0) + float(minutes) * 60.0
    return get_session_clock_status(sid)


def reset_session_clock(session_id: str | None = None) -> dict:
    sid = sanitize_session_id(session_id or get_current_session_id())
    with _CLOCK_LOCK:
        _SESSION_CLOCK_OFFSETS.pop(sid, None)
    return get_session_clock_status(sid)


DB_URL = f"sqlite:///{settings.resolved_db_path.as_posix()}"

engine = create_engine(
    DB_URL,
    connect_args={"check_same_thread": False},
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()


class UtteranceLog(Base):
    __tablename__ = "utterance_logs"

    id = Column(String, primary_key=True)
    session_id = Column(String, nullable=False, default="default", index=True)
    timestamp_ist = Column(String, nullable=False)
    source_type = Column(String, nullable=False)  # 'ambient_mic' | 'document_ai' | 'demo_replay' | 'manual_text'
    stt_engine = Column(String, nullable=False)   # 'dictate' | 'saaras' | 'document_ai' | 'text'
    detected_lang = Column(String, default="hi-IN")
    transcript_text = Column(Text, nullable=False)
    audio_purged = Column(Boolean, default=True, nullable=False)
    classification = Column(String, nullable=False)  # 'hard' | 'soft' | 'filler' | 'chatter' | 'question' | 'note' | 'none'
    tone = Column(String, nullable=True)           # 'neutral' | 'stressed' | 'urgent' | 'casual' | ...
    social_scene = Column(String, nullable=True)   # 'talking_to_pakka' | 'phone_call' | 'family_chat' | ...
    speak_decision = Column(String, nullable=True) # 'speak' | 'whisper_ui_only' | 'silent_shadow'
    thought = Column(Text, nullable=True)          # Concise CoT reasoning summary
    prism_scores_json = Column(Text, nullable=False)  # {"hard": 0.91, "soft": 0.07, "filler": 0.02}


class Commitment(Base):
    __tablename__ = "commitments"

    id = Column(String, primary_key=True)
    session_id = Column(String, nullable=False, default="default", index=True)
    utterance_id = Column(String, nullable=True, index=True)
    title = Column(String, nullable=False)
    direction = Column(String, nullable=False)  # 'outbound' | 'inbound'
    counterparty = Column(String, nullable=True)
    due_iso = Column(String, nullable=True)
    end_iso = Column(String, nullable=True)
    duration_minutes = Column(Integer, default=60, nullable=False)
    status = Column(String, nullable=False)  # 'scheduled' | 'soft_maybe' | 'filler_dropped' | 'completed' | 'circuit_broken'
    sincerity_prob = Column(Float, nullable=False, default=0.0)
    deferral_count = Column(Integer, default=0, nullable=False)
    deferral_risk_prob = Column(Float, default=0.0, nullable=False)
    deferral_history_json = Column(Text, default="[]", nullable=True)
    proof_summary = Column(Text, nullable=True)
    proof_verified = Column(Boolean, default=False, nullable=False)
    accountability_friend = Column(String, nullable=True)
    completed_at = Column(String, nullable=True)
    subtasks_json = Column(Text, default="[]", nullable=True)
    recurrence_rule = Column(String, nullable=True)  # 'daily' | 'weekdays' | 'weekly' | 'monthly'
    streak_count = Column(Integer, default=0, nullable=False)
    pact_code = Column(String, nullable=True, index=True)
    external_uid = Column(String, nullable=True, index=True)
    collision_with_id = Column(String, nullable=True)
    cowork_draft_text = Column(Text, nullable=True)
    cowork_draft_localized = Column(Text, nullable=True)
    localized_lang = Column(String, nullable=True)
    gcal_url = Column(Text, nullable=True)
    whatsapp_url = Column(Text, nullable=True)
    ics_payload = Column(Text, nullable=True)
    reminder_sent = Column(Boolean, default=False, nullable=False)
    created_at = Column(String, nullable=False)


class DailySummary(Base):
    __tablename__ = "daily_summaries"

    id = Column(String, primary_key=True)
    session_id = Column(String, nullable=False, default="default", index=True)
    date_ist = Column(String, nullable=False, index=True)
    summary_markdown = Column(Text, nullable=False)
    stats_json = Column(Text, nullable=False)
    audio_base64 = Column(Text, nullable=True)
    language_code = Column(String, default="hi-IN")
    created_at = Column(String, nullable=False)


class TelemetryEvent(Base):
    __tablename__ = "telemetry_events"

    id = Column(String, primary_key=True)
    timestamp_ist = Column(String, nullable=False)
    product = Column(String, nullable=False, index=True)
    model = Column(String, nullable=False)
    operation = Column(String, nullable=False)
    latency_ms = Column(Integer, nullable=False, default=0)
    status = Column(String, nullable=False)  # 'ok' | 'degraded' | 'error'
    detail = Column(Text, nullable=True)


class Note(Base):
    __tablename__ = "notes"

    id = Column(String, primary_key=True)
    session_id = Column(String, nullable=False, default="default", index=True)
    utterance_id = Column(String, nullable=True, index=True)
    title = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    category = Column(String, default="general")  # 'contact' | 'health' | 'preference' | 'reference' | 'idea' | 'general'
    created_at = Column(String, nullable=False)


class IfThenRule(Base):
    __tablename__ = "if_then_rules"

    id = Column(String, primary_key=True)
    session_id = Column(String, nullable=False, default="default", index=True)
    trigger_phrase = Column(String, nullable=False)   # e.g. "Ghar pahunchte hi"
    trigger_type = Column(String, default="context")  # 'context' | 'salary' | 'gap' | 'routine'
    action_text = Column(Text, nullable=False)        # e.g. "Call Mummy"
    counterparty = Column(String, nullable=True)
    active = Column(Boolean, default=True, nullable=False)
    last_triggered_at = Column(String, nullable=True)
    created_at = Column(String, nullable=False)


class Contact(Base):
    __tablename__ = "contacts"

    id = Column(String, primary_key=True)
    session_id = Column(String, nullable=False, default="default", index=True)
    name = Column(String, nullable=False)             # Display name, e.g. "Mamma"
    aliases = Column(Text, default="")                # Comma-separated: "mom,mumma,mummy,maa,मम्मी,माँ"
    phone = Column(String, nullable=True)             # e.g. "+919876543210"
    email = Column(String, nullable=True)
    relation = Column(String, default="family")       # 'family' | 'friend' | 'work' | 'service'
    created_at = Column(String, nullable=False)


class CustomTool(Base):
    """Self-authored tools forged by Pakka Brain inside an AST-validated Python sandbox or URL template."""
    __tablename__ = "custom_tools"

    id = Column(String, primary_key=True)
    session_id = Column(String, nullable=False, default="default", index=True)
    name = Column(String, nullable=False, index=True)
    description = Column(Text, nullable=False)
    tool_kind = Column(String, nullable=False, default="python_sandbox")  # 'python_sandbox' | 'url_template'
    parameters_schema_json = Column(Text, default="{}")
    code = Column(Text, default="")
    url_template = Column(Text, default="")
    trigger_event = Column(String, default="manual", nullable=False)  # 'manual' | 'on_defer' | 'on_complete' | 'on_morning'
    usage_count = Column(Integer, default=0, nullable=False)
    last_error = Column(Text, nullable=True)
    created_at = Column(String, nullable=False)
    updated_at = Column(String, nullable=False)


class CalendarFeed(Base):
    """Read-only external .ics calendar feed (Google/Outlook/College) for overlap detection."""
    __tablename__ = "calendar_feeds"

    id = Column(String, primary_key=True)
    session_id = Column(String, nullable=False, default="default", index=True)
    name = Column(String, nullable=False)
    url = Column(Text, nullable=True)
    last_synced_at = Column(String, nullable=True)
    event_count = Column(Integer, default=0, nullable=False)
    created_at = Column(String, nullable=False)


_SCOPED_MODELS = (UtteranceLog, Commitment, DailySummary, Note, IfThenRule, Contact, CustomTool, CalendarFeed)


@event.listens_for(OrmSession, "before_flush")
def _stamp_session_id(session, _flush_context, _instances) -> None:
    sid = get_current_session_id()
    for obj in session.new:
        if isinstance(obj, _SCOPED_MODELS) and not getattr(obj, "session_id", None):
            obj.session_id = sid


@event.listens_for(OrmSession, "do_orm_execute")
def _scope_queries_by_session(orm_execute_state) -> None:
    if not orm_execute_state.is_select:
        return
    if orm_execute_state.execution_options.get("skip_session_scope", False):
        return
    sid = get_current_session_id()
    sid_param = bindparam("pakka_session_scope_id", value=sid, type_=String)
    stmt = orm_execute_state.statement
    for model in _SCOPED_MODELS:
        stmt = stmt.options(
            with_loader_criteria(
                model,
                lambda cls: cls.session_id == sid_param,
                include_aliases=True,
                track_closure_variables=True,
            )
        )
    orm_execute_state.statement = stmt
    params = dict(orm_execute_state.parameters or {})
    params["pakka_session_scope_id"] = sid
    orm_execute_state.parameters = params


def reset_session_data(db: OrmSession, session_id: str | None = None) -> dict:
    """Delete only the specified browser session's data without affecting other users."""
    sid = sanitize_session_id(session_id or get_current_session_id())
    c_del = db.query(Commitment).filter(Commitment.session_id == sid).delete(synchronize_session=False)
    u_del = db.query(UtteranceLog).filter(UtteranceLog.session_id == sid).delete(synchronize_session=False)
    n_del = db.query(Note).filter(Note.session_id == sid).delete(synchronize_session=False)
    s_del = db.query(DailySummary).filter(DailySummary.session_id == sid).delete(synchronize_session=False)
    r_del = db.query(IfThenRule).filter(IfThenRule.session_id == sid).delete(synchronize_session=False)
    ct_del = db.query(Contact).filter(Contact.session_id == sid).delete(synchronize_session=False)
    tl_del = db.query(CustomTool).filter(CustomTool.session_id == sid).delete(synchronize_session=False)
    cf_del = db.query(CalendarFeed).filter(CalendarFeed.session_id == sid).delete(synchronize_session=False)
    db.commit()
    return {
        "session_id": sid,
        "deleted": {
            "commitments": int(c_del or 0),
            "utterances": int(u_del or 0),
            "notes": int(n_del or 0),
            "summaries": int(s_del or 0),
            "rules": int(r_del or 0),
            "contacts": int(ct_del or 0),
            "custom_tools": int(tl_del or 0),
            "calendar_feeds": int(cf_del or 0),
        },
    }


def _ensure_session_id_columns() -> None:
    """Auto-migrate existing local SQLite DB tables without losing data."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table_name in (
            "utterance_logs",
            "commitments",
            "daily_summaries",
            "notes",
            "if_then_rules",
            "contacts",
            "custom_tools",
            "calendar_feeds",
        ):
            if table_name not in existing_tables:
                continue
            cols = {col["name"] for col in inspector.get_columns(table_name)}
            if "session_id" not in cols:
                conn.execute(
                    text(f"ALTER TABLE {table_name} ADD COLUMN session_id VARCHAR NOT NULL DEFAULT 'default'")
                )
            conn.execute(
                text(f"CREATE INDEX IF NOT EXISTS ix_{table_name}_session_id ON {table_name} (session_id)")
            )
            if table_name == "utterance_logs":
                for col_name, col_def in (
                    ("tone", "VARCHAR"),
                    ("social_scene", "VARCHAR"),
                    ("speak_decision", "VARCHAR"),
                    ("thought", "TEXT"),
                ):
                    if col_name not in cols:
                        conn.execute(text(f"ALTER TABLE utterance_logs ADD COLUMN {col_name} {col_def}"))
            if table_name == "custom_tools":
                if "trigger_event" not in cols:
                    conn.execute(text("ALTER TABLE custom_tools ADD COLUMN trigger_event VARCHAR NOT NULL DEFAULT 'manual'"))
            if table_name == "commitments":
                extra_cols = (
                    ("deferral_history_json", "TEXT DEFAULT '[]'"),
                    ("proof_summary", "TEXT"),
                    ("proof_verified", "BOOLEAN NOT NULL DEFAULT 0"),
                    ("accountability_friend", "VARCHAR"),
                    ("completed_at", "VARCHAR"),
                    ("end_iso", "VARCHAR"),
                    ("duration_minutes", "INTEGER NOT NULL DEFAULT 60"),
                    ("subtasks_json", "TEXT DEFAULT '[]'"),
                    ("recurrence_rule", "VARCHAR"),
                    ("streak_count", "INTEGER NOT NULL DEFAULT 0"),
                    ("pact_code", "VARCHAR"),
                    ("external_uid", "VARCHAR"),
                )
                for col_name, col_def in extra_cols:
                    if col_name not in cols:
                        conn.execute(text(f"ALTER TABLE commitments ADD COLUMN {col_name} {col_def}"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_commitments_pact_code ON commitments (pact_code)"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_commitments_external_uid ON commitments (external_uid)"))


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_session_id_columns()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
