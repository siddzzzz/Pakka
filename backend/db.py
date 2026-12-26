from __future__ import annotations

import re
from contextvars import ContextVar
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import Boolean, Column, Float, Integer, String, Text, bindparam, create_engine, event, inspect, text
from sqlalchemy.orm import Session as OrmSession
from sqlalchemy.orm import declarative_base, sessionmaker, with_loader_criteria

from backend.config import settings

IST = ZoneInfo(settings.pakka_timezone)

_SESSION_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{8,64}$")
current_session_id: ContextVar[str] = ContextVar("pakka_session_id", default="default")


def sanitize_session_id(raw: str | None) -> str:
    val = (raw or "").strip()
    if val and _SESSION_ID_RE.match(val):
        return val
    return "default"


def get_current_session_id() -> str:
    return current_session_id.get() or "default"


def now_ist() -> datetime:
    return datetime.now(IST)


def now_ist_iso() -> str:
    return now_ist().isoformat(timespec="seconds")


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
    classification = Column(String, nullable=False)  # 'hard' | 'soft' | 'filler' | 'none'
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
    status = Column(String, nullable=False)  # 'scheduled' | 'soft_maybe' | 'filler_dropped' | 'completed' | 'circuit_broken'
    sincerity_prob = Column(Float, nullable=False, default=0.0)
    deferral_count = Column(Integer, default=0, nullable=False)
    deferral_risk_prob = Column(Float, default=0.0, nullable=False)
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
    status = Column(String, nullable=False)  # 'ok' | 'fallback' | 'error'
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


_SCOPED_MODELS = (UtteranceLog, Commitment, DailySummary, Note)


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
    db.commit()
    return {
        "session_id": sid,
        "deleted": {
            "commitments": int(c_del or 0),
            "utterances": int(u_del or 0),
            "notes": int(n_del or 0),
            "summaries": int(s_del or 0),
        },
    }


def _ensure_session_id_columns() -> None:
    """Auto-migrate existing local SQLite DB tables to include `session_id` without losing data."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table_name in ("utterance_logs", "commitments", "daily_summaries", "notes"):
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


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    _ensure_session_id_columns()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
