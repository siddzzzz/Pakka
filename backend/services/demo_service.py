from __future__ import annotations

import json
import uuid
from datetime import timedelta
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from backend.db import Commitment, IfThenRule, Note, UtteranceLog, get_current_session_id, now_ist, now_ist_iso, reset_session_data
from backend.services.cowork_service import build_calendar_and_wa_links
from backend.services.pipeline import serialize_commitment, serialize_utterance

DEMO_SCENARIOS: List[Dict[str, str]] = [
    {
        "text": "Yaar aaj Bangalore mein traffic bahut zyada tha, shaam ko filter coffee peete hain.",
        "language_code": "hi-IN",
        "stt_engine": "dictate",
    },
    {
        "text": "Haan yaar pakka, kabhi jaldi milte hain, chill scene hai.",
        "language_code": "hi-IN",
        "stt_engine": "dictate",
    },
    {
        "text": "Aaj match mast tha yaar, waise suno kal subah 10 baje tak electricity bill bharna hai, baaki dinner mein kya order karein?",
        "language_code": "hi-IN",
        "stt_engine": "dictate",
    },
    {
        "text": "Aaj shaam 6 baje tak Rohan ko investor pitch deck bhej dunga.",
        "language_code": "hi-IN",
        "stt_engine": "dictate",
    },
    {
        "text": "Priya said she will send the revised hostel rent receipt by tomorrow 10 AM IST.",
        "language_code": "ta-IN",
        "stt_engine": "saaras",
    },
]


def load_instant_demo(db: Session, reset_first: bool = True) -> Dict[str, Any]:
    """
    Zero-credit instant demo loader (0 Sarvam API calls, ~20 ms).
    Populates ONLY the caller's isolated browser session with a realistic day:
    ignored chatter, dropped polite filler, outbound tasks, inbound promise,
    a real 10:00 AM IST visual overlap, a soft maybe, and an auto-captured note.
    """
    sid = get_current_session_id()
    if reset_first:
        reset_session_data(db, sid)

    base = now_ist()
    now_iso = now_ist_iso()
    today = base.strftime("%Y-%m-%d")
    tmrw = (base + timedelta(days=1)).strftime("%Y-%m-%d")

    def _utt(text: str, stt: str, lang: str, cls: str, scores: Dict[str, float]) -> UtteranceLog:
        u = UtteranceLog(
            id=f"utt_{uuid.uuid4().hex[:10]}",
            session_id=sid,
            timestamp_ist=now_iso,
            source_type="instant_demo",
            stt_engine=stt,
            detected_lang=lang,
            transcript_text=text,
            audio_purged=True,
            classification=cls,
            prism_scores_json=json.dumps(scores),
        )
        db.add(u)
        return u

    u_chat = _utt(
        "Yaar aaj Bangalore mein traffic bahut zyada tha, shaam ko filter coffee peete hain.",
        "dictate",
        "hi-IN",
        "chatter",
        {"hard": 0.03, "soft": 0.12, "filler": 0.85},
    )
    u_filler = _utt(
        "Haan yaar pakka, kabhi jaldi milte hain, chill scene hai.",
        "dictate",
        "hi-IN",
        "filler",
        {"hard": 0.01, "soft": 0.06, "filler": 0.93},
    )
    u_bill = _utt(
        "Aaj match mast tha yaar, waise suno kal subah 10 baje tak electricity bill Rs 2,450 bharna hai, baaki dinner mein kya order karein?",
        "dictate",
        "hi-IN",
        "hard",
        {"hard": 0.94, "soft": 0.04, "filler": 0.02},
    )
    u_deck = _utt(
        "Aaj shaam 6 baje tak Rohan ko investor pitch deck bhej dunga.",
        "dictate",
        "hi-IN",
        "hard",
        {"hard": 0.96, "soft": 0.03, "filler": 0.01},
    )
    u_inbound = _utt(
        "Priya said she will send the revised hostel rent receipt by tomorrow 10 AM IST.",
        "saaras",
        "ta-IN",
        "hard",
        {"hard": 0.95, "soft": 0.03, "filler": 0.02},
    )
    u_soft = _utt(
        "Shayad weekend pe resume update karne ka try karunga.",
        "dictate",
        "hi-IN",
        "soft",
        {"hard": 0.54, "soft": 0.39, "filler": 0.07},
    )
    u_note = _utt(
        "Wi-Fi password for the Indiranagar studio is pakka2026.",
        "dictate",
        "en-IN",
        "note",
        {"hard": 0.0, "soft": 0.0, "filler": 0.0},
    )

    bill_id = f"cmt_{uuid.uuid4().hex[:10]}"
    deck_id = f"cmt_{uuid.uuid4().hex[:10]}"
    rent_id = f"cmt_{uuid.uuid4().hex[:10]}"
    soft_id = f"cmt_{uuid.uuid4().hex[:10]}"

    bill_draft = (
        "Quick reminder to pay the BESCOM electricity bill (Rs 2,450) before tomorrow 10:00 AM IST.\n\n"
        "1. Open Bharat BillPay or your UPI app (under 2 min).\n"
        "2. Verify Account #4419 and Rs 2,450 amount.\n"
        "3. Tap Approve & Pay manually inside your UPI app."
    )
    deck_draft = (
        "Hi Rohan, sending the investor pitch deck across by 6:00 PM IST today.\n\n"
        "1. Open the deck file and confirm Slide 1 date (under 2 min).\n"
        "2. Export final PDF.\n"
        "3. Send on WhatsApp or email before 6 PM."
    )
    rent_draft = (
        "Hi Priya, gentle follow-up on the revised hostel rent receipt promised for tomorrow 10:00 AM IST.\n\n"
        "1. Check WhatsApp/email for Priya's reply (under 2 min).\n"
        "2. Send the polite nudge below if overdue.\n"
        "3. Save the receipt PDF once received."
    )

    bill_links = build_calendar_and_wa_links("Pay electricity bill (Rs 2,450)", "BESCOM", "outbound", f"{tmrw}T10:00:00+05:30", bill_draft)
    deck_links = build_calendar_and_wa_links("Send investor pitch deck to Rohan", "Rohan", "outbound", f"{today}T18:00:00+05:30", deck_draft)
    rent_links = build_calendar_and_wa_links("Revised hostel rent receipt from Priya", "Priya", "inbound", f"{tmrw}T10:00:00+05:30", rent_draft)

    commitments = [
        Commitment(
            id=bill_id,
            session_id=sid,
            utterance_id=u_bill.id,
            title="Pay electricity bill (Rs 2,450)",
            direction="outbound",
            counterparty="BESCOM",
            due_iso=f"{tmrw}T10:00:00+05:30",
            status="scheduled",
            sincerity_prob=0.94,
            deferral_count=0,
            deferral_risk_prob=0.05,
            collision_with_id=rent_id,
            cowork_draft_text=bill_draft,
            gcal_url=bill_links["gcal_url"],
            whatsapp_url=bill_links["whatsapp_url"],
            ics_payload=bill_links["ics_payload"],
            reminder_sent=False,
            created_at=now_iso,
        ),
        Commitment(
            id=deck_id,
            session_id=sid,
            utterance_id=u_deck.id,
            title="Send investor pitch deck to Rohan",
            direction="outbound",
            counterparty="Rohan",
            due_iso=f"{today}T18:00:00+05:30",
            status="scheduled",
            sincerity_prob=0.96,
            deferral_count=0,
            deferral_risk_prob=0.04,
            collision_with_id=None,
            cowork_draft_text=deck_draft,
            gcal_url=deck_links["gcal_url"],
            whatsapp_url=deck_links["whatsapp_url"],
            ics_payload=deck_links["ics_payload"],
            reminder_sent=False,
            created_at=now_iso,
        ),
        Commitment(
            id=rent_id,
            session_id=sid,
            utterance_id=u_inbound.id,
            title="Revised hostel rent receipt from Priya",
            direction="inbound",
            counterparty="Priya",
            due_iso=f"{tmrw}T10:00:00+05:30",
            status="scheduled",
            sincerity_prob=0.95,
            deferral_count=0,
            deferral_risk_prob=0.0,
            collision_with_id=bill_id,
            cowork_draft_text=rent_draft,
            gcal_url=rent_links["gcal_url"],
            whatsapp_url=rent_links["whatsapp_url"],
            ics_payload=rent_links["ics_payload"],
            reminder_sent=False,
            created_at=now_iso,
        ),
        Commitment(
            id=soft_id,
            session_id=sid,
            utterance_id=u_soft.id,
            title="Update resume over the weekend",
            direction="outbound",
            counterparty="Self",
            due_iso=f"{tmrw}T00:00:00+05:30",
            status="soft_maybe",
            sincerity_prob=0.54,
            deferral_count=0,
            deferral_risk_prob=0.0,
            collision_with_id=None,
            cowork_draft_text=None,
            gcal_url=None,
            whatsapp_url=None,
            ics_payload=None,
            reminder_sent=False,
            created_at=now_iso,
        ),
    ]
    for c in commitments:
        db.add(c)

    note = Note(
        id=f"note_{uuid.uuid4().hex[:10]}",
        session_id=sid,
        utterance_id=u_note.id,
        title="Studio Wi-Fi password",
        content="Indiranagar studio Wi-Fi password is pakka2026.",
        category="reference",
        created_at=now_iso,
    )
    db.add(note)

    # Seed realistic Trust Memory & Excuses Mirror history + 2 sample If-Then rules
    past_day = (base - timedelta(days=2)).strftime("%Y-%m-%d")
    hist_rohan_late = Commitment(
        id=f"cmt_{uuid.uuid4().hex[:10]}",
        session_id=sid,
        utterance_id=None,
        title="API schema draft from Rohan",
        direction="inbound",
        counterparty="Rohan",
        due_iso=f"{past_day}T17:00:00+05:30",
        status="scheduled",
        sincerity_prob=0.90,
        deferral_count=2,
        deferral_risk_prob=0.72,
        deferral_history_json=json.dumps([
            {"reason": "traffic bahut tha, kal dekhunga", "timestamp_ist": f"{past_day}T18:00:00+05:30", "category": "work"},
            {"reason": "mood nahi hai aaj, tomorrow morning", "timestamp_ist": f"{past_day}T21:00:00+05:30", "category": "work"},
        ]),
        created_at=f"{past_day}T10:00:00+05:30",
    )
    hist_mom_done = Commitment(
        id=f"cmt_{uuid.uuid4().hex[:10]}",
        session_id=sid,
        utterance_id=None,
        title="Send train ticket screenshot to Mom",
        direction="outbound",
        counterparty="Mom",
        due_iso=f"{past_day}T19:00:00+05:30",
        status="completed",
        completed_at=f"{past_day}T18:20:00+05:30",
        proof_verified=True,
        proof_summary="Verified IRCTC ticket confirmation screenshot.",
        sincerity_prob=0.97,
        deferral_count=0,
        deferral_risk_prob=0.0,
        created_at=f"{past_day}T09:00:00+05:30",
    )
    db.add(hist_rohan_late)
    db.add(hist_mom_done)

    # Seed 2 extra today tasks so Morning 3-Promise Cap triage triggers live on Demo
    extra_1 = Commitment(
        id=f"cmt_{uuid.uuid4().hex[:10]}",
        session_id=sid,
        utterance_id=None,
        title="Organize hackathon screenshots folder",
        direction="outbound",
        counterparty="Self",
        due_iso=f"{today}T21:00:00+05:30",
        status="scheduled",
        sincerity_prob=0.84,
        deferral_count=1,
        deferral_risk_prob=0.48,
        deferral_history_json=json.dumps([
            {"reason": "mood nahi hai, kal kar lunga", "timestamp_ist": now_iso, "category": "errand"},
        ]),
        created_at=now_iso,
    )
    extra_2 = Commitment(
        id=f"cmt_{uuid.uuid4().hex[:10]}",
        session_id=sid,
        utterance_id=None,
        title="Reply to mentor feedback thread",
        direction="outbound",
        counterparty="Ananya",
        due_iso=f"{today}T16:00:00+05:30",
        status="scheduled",
        sincerity_prob=0.88,
        deferral_count=0,
        deferral_risk_prob=0.10,
        created_at=now_iso,
    )
    extra_3 = Commitment(
        id=f"cmt_{uuid.uuid4().hex[:10]}",
        session_id=sid,
        utterance_id=None,
        title="Draft demo script bullet points",
        direction="outbound",
        counterparty="Self",
        due_iso=f"{today}T20:00:00+05:30",
        status="scheduled",
        sincerity_prob=0.85,
        deferral_count=0,
        deferral_risk_prob=0.12,
        created_at=now_iso,
    )
    db.add(extra_1)
    db.add(extra_2)
    db.add(extra_3)

    r1 = IfThenRule(
        id=f"trg_{uuid.uuid4().hex[:10]}",
        session_id=sid,
        trigger_phrase="Ghar pahunchte hi",
        trigger_type="context",
        action_text="Call Mom and share tonight's train update",
        counterparty="Mom",
        active=True,
        created_at=now_iso,
    )
    r2 = IfThenRule(
        id=f"trg_{uuid.uuid4().hex[:10]}",
        session_id=sid,
        trigger_phrase="Free 15-min gap mile toh",
        trigger_type="gap",
        action_text="Send investor pitch deck to Rohan",
        counterparty="Rohan",
        active=True,
        created_at=now_iso,
    )
    db.add(r1)
    db.add(r2)
    db.commit()

    utterances = [u_chat, u_filler, u_bill, u_deck, u_inbound, u_soft, u_note]
    return {
        "mode": "instant_free_demo",
        "api_calls_used": 0,
        "commitments": [serialize_commitment(c) for c in commitments],
        "utterances": [serialize_utterance(u) for u in utterances],
        "note": {"id": note.id, "title": note.title, "content": note.content, "category": note.category},
    }
