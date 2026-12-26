from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import Boolean, Column, Float, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.config import settings

IST = ZoneInfo(settings.pakka_timezone)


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
    utterance_id = Column(String, nullable=True, index=True)
    title = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    category = Column(String, default="general")  # 'contact' | 'health' | 'preference' | 'reference' | 'idea' | 'general'
    created_at = Column(String, nullable=False)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
