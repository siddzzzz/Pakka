from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from backend.db import Commitment, Note, UtteranceLog, now_ist_iso
from backend.services.action_agent_service import research_and_prepare_task
from backend.services.assistant_service import answer_schedule_question
from backend.services.cowork_service import build_calendar_and_wa_links, generate_first_mile_pack
from backend.services.llm_service import extract_commitments, force_extract_commitments
from backend.services.prism_service import evaluate_deferral_risk, evaluate_sincerity
from backend.services.tts_service import synthesize_speech

PROTECTED_KEYWORDS = (
    "tuition", "tution", "coaching", "class", "lecture", "exam", "test", "quiz",
    "viva", "interview", "doctor", "hospital", "clinic", "medicine", "flight",
    "train", "submission", "submit", "deadline", "capstone", "bill", "tax",
    "ट्यूशन", "क्लास", "परीक्षा", "एग्जाम", "इंटरव्यू", "डॉक्टर",
)


def is_protected_commitment(title: str) -> bool:
    low = (title or "").lower()
    return any(k in low for k in PROTECTED_KEYWORDS)


def is_prep_request(text: str) -> bool:
    low = (text or "").lower()
    verbs = ("prep", "prepare", "research", "guide", "document", "brief", "doc", "notes", "help me with", "taiyari", "तैयारी", "बना दो", "बना दे")
    topics = ("interview", "इंटरव्यू", "bill", "passport", "visa", "tax", "itr", "exam", "rent")
    return any(v in low for v in verbs) and any(t in low for t in topics)


def _fmt_time_short(due_iso: str | None) -> str:
    if not due_iso:
        return "us time"
    try:
        dt = datetime.fromisoformat(due_iso)
        return dt.strftime("%I:%M %p").lstrip("0")
    except Exception:
        return "us time"


def serialize_utterance(u: UtteranceLog) -> Dict[str, Any]:
    try:
        scores = json.loads(u.prism_scores_json)
    except Exception:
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
        "prism_scores": scores,
    }


def serialize_commitment(c: Commitment) -> Dict[str, Any]:
    return {
        "id": c.id,
        "utterance_id": c.utterance_id,
        "title": c.title,
        "direction": c.direction,
        "counterparty": c.counterparty,
        "due_iso": c.due_iso,
        "status": c.status,
        "sincerity_prob": round(float(c.sincerity_prob or 0.0), 4),
        "deferral_count": int(c.deferral_count or 0),
        "deferral_risk_prob": round(float(c.deferral_risk_prob or 0.0), 4),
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


def _detect_collision(db: Session, due_iso: str | None, exclude_id: str | None = None) -> str | None:
    if not due_iso:
        return None
    try:
        target = datetime.fromisoformat(due_iso)
    except Exception:
        return None
    active = db.query(Commitment).filter(Commitment.status.in_(["scheduled", "circuit_broken", "soft_maybe"])).all()
    for other in active:
        if exclude_id and other.id == exclude_id:
            continue
        if not other.due_iso:
            continue
        try:
            odt = datetime.fromisoformat(other.due_iso)
            if abs((target - odt).total_seconds()) <= 45 * 60:
                return other.id
        except Exception:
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
    now_iso = now_ist_iso()
    events_emitted: List[Dict[str, Any]] = []

    open_rows = (
        db.query(Commitment)
        .filter(Commitment.status.in_(["scheduled", "soft_maybe", "circuit_broken"]))
        .order_by(Commitment.created_at.desc())
        .limit(20)
        .all()
    )
    open_dicts = [serialize_commitment(c) for c in open_rows]

    # Pull previous utterance from the last 60s to stitch split 25s speech chunks cleanly (skip for isolated emails/docs)
    recent_context = ""
    if use_recent_context:
        last_utt = db.query(UtteranceLog).order_by(UtteranceLog.timestamp_ist.desc()).first()
        if last_utt:
            try:
                age_sec = (datetime.fromisoformat(now_iso) - datetime.fromisoformat(last_utt.timestamp_ist)).total_seconds()
                if 0 <= age_sec <= 60:
                    recent_context = (last_utt.transcript_text or "")[-300:]
            except Exception:
                pass

    extraction = extract_commitments(clean, now_iso, open_dicts, recent_context=recent_context)
    if isinstance(extraction, dict):
        extracted = extraction.get("items") or []
        extracted_notes = extraction.get("notes") or []
        clarification_q = extraction.get("clarification_question")
        conv_type = str(extraction.get("conversation_type") or "chatter")
    else:
        extracted = extraction or []
        extracted_notes = []
        clarification_q = None
        conv_type = "commitment" if extracted else "chatter"

    saved_notes: List[Dict[str, Any]] = []
    for n in extracted_notes:
        ntitle = str((n or {}).get("title") or "").strip()
        ncontent = str((n or {}).get("content") or "").strip()
        if not ntitle and not ncontent:
            continue
        note_row = Note(
            id=f"note_{uuid.uuid4().hex[:10]}",
            utterance_id=utterance_id if 'utterance_id' in locals() else None,
            title=ntitle or ncontent[:60],
            content=ncontent or ntitle,
            category=str((n or {}).get("category") or "general"),
            created_at=now_iso,
        )
        db.add(note_row)
        db.commit()
        db.refresh(note_row)
        saved_notes.append(
            {
                "id": note_row.id,
                "title": note_row.title,
                "content": note_row.content,
                "category": note_row.category,
                "created_at": note_row.created_at,
            }
        )

    best_classification = "none"
    best_scores = {"hard": 0.05, "soft": 0.15, "filler": 0.80}
    created_or_updated: List[Commitment] = []

    utterance_id = f"utt_{uuid.uuid4().hex[:10]}"
    assistant_reply = None

    # Active Agent Prep trigger: if the user directly asks to prep/research (e.g. "make an interview prep doc for Razorpay")
    # run Research & Prep immediately and return it inside assistant_reply (spoken via Bulbul!).
    if is_prep_request(clean):
        pack = research_and_prepare_task(title=clean[:90], counterparty=None, due_iso=None, draft_text=clean)
        answer_msg = (
            f"Maine iske liye prep brief ready kar diya hai — neeche dekh ya download kar sakte ho!"
            if detected_lang == "hi-IN"
            else "I've prepared your brief and action checklist — view or download it right below!"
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

    # Personal Assistant mode: answer schedule / free-time questions directly and speak via Bulbul
    if conv_type == "question" and not extracted:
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
        for item in extracted:
            quote = (item.get("quote") or clean).strip()
            title = (item.get("title") or quote[:64]).strip()
            direction = item.get("direction") if item.get("direction") in ("outbound", "inbound") else "outbound"
            counterparty = item.get("counterparty") or ("Self" if direction == "outbound" else "Contact")
            due_iso = item.get("due_iso")
            matched_id = item.get("matched_existing_id")
            is_reschedule = bool(item.get("is_reschedule"))
            is_update = bool(item.get("is_update"))

            # Handle cross-chunk completion/update merging into an existing incomplete commitment
            if matched_id and is_update and not is_reschedule:
                existing = db.query(Commitment).filter(Commitment.id == matched_id).first()
                if existing:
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

            # Handle conversational reschedule on an existing commitment
            if matched_id and is_reschedule:
                existing = db.query(Commitment).filter(Commitment.id == matched_id).first()
                if existing:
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

            collision_id = item.get("collision_with_id") or _detect_collision(db, due_iso)
            if collision_id:
                valid_col = db.query(Commitment).filter(Commitment.id == collision_id).first()
                if not valid_col:
                    collision_id = None

            cowork_data = {
                "cowork_draft_text": None,
                "gcal_url": None,
                "whatsapp_url": None,
                "ics_payload": None,
            }
            if cls == "hard":
                cowork_data = generate_first_mile_pack(title, quote, direction, counterparty, due_iso)

            c = Commitment(
                id=f"cmt_{uuid.uuid4().hex[:10]}",
                utterance_id=utterance_id,
                title=title,
                direction=direction,
                counterparty=counterparty,
                due_iso=due_iso,
                status=gate["status"],
                sincerity_prob=gate["sincerity_prob"],
                deferral_count=0,
                deferral_risk_prob=0.0,
                collision_with_id=collision_id,
                cowork_draft_text=cowork_data.get("cowork_draft_text"),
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
                    f"Arre! {t_label} pe '{c.title}' aur '{other_title}' overlap kar rahe hain — ek ko shift kar lein?"
                    if detected_lang == "hi-IN"
                    else f"Heads up! At {t_label}, '{c.title}' overlaps with '{other_title}' — want to move one?"
                )
                audio_b64 = None
                audio_fmt = "wav"
                if source_type in ("ambient_mic", "manual_text", "demo_replay"):
                    tts = synthesize_speech(alert_msg, language_code=detected_lang)
                    audio_b64 = tts.get("audio_base64")
                    audio_fmt = tts.get("format", "wav")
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

    # Deterministic safety net: if a newly created task has no exact clock time (None or midnight 00:00),
    # proactively ask the user for clarity so scheduling stays sharp!
    if not clarification_q and created_or_updated and source_type in ("ambient_mic", "manual_text"):
        missing_time = next(
            (c for c in created_or_updated if not c.due_iso or "T00:00:00" in c.due_iso),
            None,
        )
        if missing_time:
            clarification_q = (
                f"'{missing_time.title}' ke liye exact time ya details batao (kab/kahan), toh sahi set kar doon?"
                if detected_lang == "hi-IN"
                else f"What time or details should I set for '{missing_time.title}'?"
            )

    # If the model detected a missing critical detail (when/where/what/who/company), proactively ask & speak!
    if clarification_q and source_type in ("ambient_mic", "manual_text"):
        tts = synthesize_speech(clarification_q, language_code=detected_lang)
        assistant_reply = {
            "question": clean,
            "answer": clarification_q,
            "today_free_slots": [],
            "tomorrow_free_slots": [],
            "audio_base64": tts.get("audio_base64"),
            "audio_format": tts.get("format", "wav"),
        }

    return {
        "utterance": serialize_utterance(utt),
        "commitments": [serialize_commitment(c) for c in created_or_updated],
        "notes": saved_notes,
        "audio_purged": True,
        "bytes_saved": 0,
        "events_emitted": events_emitted,
        "assistant_reply": assistant_reply,
    }
