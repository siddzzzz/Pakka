from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class IngestTextRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=8000)
    language_code: str = "hi-IN"
    source_type: str = "manual_text"
    stt_engine: str = "text"


class TranslateRequest(BaseModel):
    target_language_code: str = "hi-IN"


class DeferRequest(BaseModel):
    reason: str = "Will do it later."
    new_due_iso: Optional[str] = None


class DebriefRequest(BaseModel):
    language_code: str = "hi-IN"
    use_cloned_voice: bool = False


class CircuitBreakerRespondRequest(BaseModel):
    user_message: str = Field(..., min_length=1, max_length=4000)
    language_code: str = "hi-IN"
    mark_unlocked: bool = False


class VerifyRequest(BaseModel):
    commitment_id: Optional[str] = None
    transcript: Optional[str] = None


class DemoReplayRequest(BaseModel):
    live: bool = True
    reset_first: bool = False


class PrismScores(BaseModel):
    hard: float
    soft: float
    filler: float


class CommitmentOut(BaseModel):
    id: str
    utterance_id: Optional[str] = None
    title: str
    direction: str
    counterparty: Optional[str] = None
    due_iso: Optional[str] = None
    status: str
    sincerity_prob: float
    deferral_count: int
    deferral_risk_prob: float
    collision_with_id: Optional[str] = None
    cowork_draft_text: Optional[str] = None
    cowork_draft_localized: Optional[str] = None
    localized_lang: Optional[str] = None
    gcal_url: Optional[str] = None
    whatsapp_url: Optional[str] = None
    ics_payload: Optional[str] = None
    reminder_sent: bool
    created_at: str


class UtteranceOut(BaseModel):
    id: str
    timestamp_ist: str
    source_type: str
    stt_engine: str
    detected_lang: str
    transcript_text: str
    audio_purged: bool
    classification: str
    prism_scores: PrismScores


class IngestResponse(BaseModel):
    utterance: UtteranceOut
    commitments: List[CommitmentOut]
    audio_purged: bool = True
    bytes_saved: int = 0
    events_emitted: List[Dict[str, Any]] = Field(default_factory=list)
