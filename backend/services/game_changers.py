from __future__ import annotations

import json
import re
import time
import urllib.parse
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from backend.config import get_sarvam_client, settings
from backend.db import Commitment, now_ist, now_ist_iso
from backend.services.assistant_service import _fmt_min, find_free_slots
from backend.services.cowork_service import build_calendar_and_wa_links
from backend.services.doc_service import parse_document_bytes
from backend.services.errors import PARSE_ERRORS, UPSTREAM_ERRORS
from backend.services.pipeline import is_protected_commitment, serialize_commitment
from backend.services.prism_service import _extract_choice_probs
from backend.services.telemetry import log_telemetry
from backend.services.translate_service import translate_text
from backend.services.tts_service import synthesize_speech

IST = ZoneInfo(settings.pakka_timezone)


def _categorize_title(title: str) -> str:
    low = (title or "").lower()
    if is_protected_commitment(title):
        return "protected"
    if any(k in low for k in ("deck", "pitch", "pr", "code", "resume", "report", "slide", "interview", "meeting")):
        return "work"
    if any(k in low for k in ("mom", "mummy", "dad", "papa", "sister", "didi", "dinner", "home", "family", "gym", "walk")):
        return "personal"
    return "errand"


def _time_bucket(due_iso: str | None) -> str:
    if not due_iso:
        return "anytime"
    try:
        dt = datetime.fromisoformat(due_iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=IST)
        h = dt.astimezone(IST).hour
        if 5 <= h < 12:
            return "morning"
        if 12 <= h < 17:
            return "afternoon"
        if 17 <= h < 20:
            return "evening"
        return "night"
    except PARSE_ERRORS:
        return "anytime"


def record_deferral_reason(commitment: Commitment, reason: str) -> List[Dict[str, str]]:
    """Persist structured excuse history onto the commitment for the Excuses Mirror."""
    raw = getattr(commitment, "deferral_history_json", None) or "[]"
    try:
        hist = json.loads(raw) if isinstance(raw, str) else list(raw)
    except (json.JSONDecodeError, TypeError, ValueError):
        hist = []
    hist.append(
        {
            "reason": (reason or "Later").strip()[:160],
            "timestamp_ist": now_ist_iso(),
            "category": _categorize_title(commitment.title),
        }
    )
    commitment.deferral_history_json = json.dumps(hist[-25:], ensure_ascii=False)
    return hist


# ---------------------------------------------------------------------------
# 1. Private Promise Score & Bilateral Trust Memory
# ---------------------------------------------------------------------------

def compute_trust_memory(db: Session) -> Dict[str, Any]:
    rows = db.query(Commitment).all()
    now = now_ist()

    by_person: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"name": "", "direction": "inbound", "total": 0, "completed": 0, "overdue": 0, "deferred_sum": 0}
    )
    self_cats: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "completed": 0, "deferred": 0})
    self_slots: Dict[str, Dict[str, int]] = defaultdict(lambda: {"total": 0, "completed": 0, "deferred": 0})

    for c in rows:
        cp = (c.counterparty or "Self").strip()
        is_completed = c.status == "completed"
        defers = int(c.deferral_count or 0)

        overdue = False
        if not is_completed and c.status in ("scheduled", "circuit_broken") and c.due_iso:
            try:
                dt = datetime.fromisoformat(c.due_iso)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=IST)
                if dt.astimezone(IST) < now - timedelta(minutes=30):
                    overdue = True
            except PARSE_ERRORS:
                pass

        if cp.lower() != "self":
            entry = by_person[cp]
            entry["name"] = cp
            entry["direction"] = c.direction
            entry["total"] += 1
            entry["completed"] += int(is_completed)
            entry["overdue"] += int(overdue)
            entry["deferred_sum"] += defers

        if c.direction == "outbound":
            cat = _categorize_title(c.title)
            slot = _time_bucket(c.due_iso)
            self_cats[cat]["total"] += 1
            self_cats[cat]["completed"] += int(is_completed)
            self_cats[cat]["deferred"] += int(defers > 0)
            self_slots[slot]["total"] += 1
            self_slots[slot]["completed"] += int(is_completed)
            self_slots[slot]["deferred"] += int(defers > 0)

    people: List[Dict[str, Any]] = []
    for data in by_person.values():
        tot = max(1, data["total"])
        raw_score = 100.0 * ((data["completed"] + 0.55 * (data["total"] - data["completed"] - data["overdue"])) / tot)
        raw_score -= min(30.0, data["deferred_sum"] * 8.0)
        score = max(5, min(100, round(raw_score)))
        if score >= 80:
            tip = "Reliable — standard reminder is enough."
        elif score >= 55:
            tip = "Occasional slips — check in 2 hours early."
        else:
            tip = "Often slips — add a gentle buffer nudge 3+ hrs early."
        people.append(
            {
                "counterparty": data["name"],
                "direction": data["direction"],
                "total": data["total"],
                "completed": data["completed"],
                "overdue": data["overdue"],
                "deferrals": data["deferred_sum"],
                "score": score,
                "buffer_tip": tip,
            }
        )
    people.sort(key=lambda x: (x["score"], -x["total"]))

    out_total = sum(v["total"] for v in self_cats.values())
    out_done = sum(v["completed"] for v in self_cats.values())
    out_def = sum(v["deferred"] for v in self_cats.values())
    self_score = max(10, min(100, round(100.0 * (out_done + 0.5 * max(0, out_total - out_done - out_def)) / max(1, out_total)))) if out_total else 100

    slot_insights: List[Dict[str, Any]] = []
    for slot, st in self_slots.items():
        if slot == "anytime" or st["total"] == 0:
            continue
        drop_pct = round(100.0 * st["deferred"] / st["total"])
        slot_insights.append(
            {
                "slot": slot,
                "total": st["total"],
                "completed": st["completed"],
                "deferred": st["deferred"],
                "slip_rate_pct": drop_pct,
            }
        )
    slot_insights.sort(key=lambda x: -x["slip_rate_pct"])

    weakest = next((s for s in slot_insights if s["slip_rate_pct"] >= 40), None)
    self_tip = (
        f"You slip on {weakest['slip_rate_pct']}% of {weakest['slot']} promises — try scheduling tough work earlier."
        if weakest
        else "Keep promises small and realistic — 3 hard promises/day beats 10 snoozed ones."
    )

    return {
        "self_promise_score": self_score,
        "self_total": out_total,
        "self_completed": out_done,
        "self_deferred": out_def,
        "self_tip": self_tip,
        "categories": [{"category": k, **v} for k, v in self_cats.items()],
        "time_slots": slot_insights,
        "counterparties": people,
        "private_note": "Strictly private to your browser session — never shared with anyone.",
    }


# ---------------------------------------------------------------------------
# 2. The Excuses Mirror (Pattern Breaker)
# ---------------------------------------------------------------------------

_EXCUSE_PATTERNS = (
    ("mood_fatigue", ("mood nahi", "not feeling", "tired", "thak", "bore", "lazy", "energy nahi"), "Shrink it to a 2-minute ugly opener before thinking about finishing."),
    ("tomorrow_kick", ("kal dekh", "kal kar", "tomorrow", "later", "baad mein", "next week", "weekend pe"), "Move it to a concrete morning slot right now — or drop it to Maybe honestly."),
    ("external_busy", ("traffic", "busy", "meeting", "stuck", "time nahi", "out of", "travel"), "Switch to a context trigger ('Ghar pahunchte hi') instead of a rigid clock."),
    ("perfectionism", ("perfect", "ready nahi", "properly", "later polish", "big task"), "Use the 60s Reset to dictate 2 rough lines first — polish comes after."),
)


def _classify_excuse(reason: str) -> tuple[str, str]:
    low = (reason or "").lower()
    for label, markers, counter in _EXCUSE_PATTERNS:
        if any(m in low for m in markers):
            return label, counter
    return "vague_delay", "Name the exact 2-minute first step right now instead of pushing the whole task."


def compute_excuses_mirror(db: Session) -> Dict[str, Any]:
    rows = db.query(Commitment).all()
    phrase_counts: Counter[str] = Counter()
    pattern_counts: Counter[str] = Counter()
    pattern_counter: Dict[str, str] = {}
    cat_counts: Counter[str] = Counter()
    recent: List[Dict[str, str]] = []

    for c in rows:
        raw = getattr(c, "deferral_history_json", None) or "[]"
        try:
            hist = json.loads(raw) if isinstance(raw, str) else list(raw)
        except (json.JSONDecodeError, TypeError, ValueError):
            hist = []
        for entry in hist:
            reason = str(entry.get("reason") or "").strip()
            if not reason:
                continue
            phrase_counts[reason.lower()] += 1
            pat, counter_move = _classify_excuse(reason)
            pattern_counts[pat] += 1
            pattern_counter[pat] = counter_move
            cat = str(entry.get("category") or _categorize_title(c.title))
            cat_counts[cat] += 1
            recent.append(
                {
                    "task": c.title,
                    "reason": reason,
                    "pattern": pat,
                    "category": cat,
                    "timestamp_ist": str(entry.get("timestamp_ist") or ""),
                }
            )

    recent.sort(key=lambda x: x["timestamp_ist"], reverse=True)
    patterns = [
        {
            "pattern": pat,
            "label": pat.replace("_", " ").title(),
            "count": cnt,
            "counter_move": pattern_counter[pat],
        }
        for pat, cnt in pattern_counts.most_common(5)
    ]
    top_phrases = [{"phrase": p, "count": cnt} for p, cnt in phrase_counts.most_common(5)]
    top_category = cat_counts.most_common(1)[0][0] if cat_counts else None

    total_excuses = sum(pattern_counts.values())
    mirror_line = (
        f"You've delayed {total_excuses} time(s), most often on '{top_category}' tasks ({patterns[0]['label']}). {patterns[0]['counter_move']}"
        if patterns
        else "Clean slate — no repeat excuse patterns spotted yet."
    )

    return {
        "total_excuses": total_excuses,
        "top_category": top_category,
        "mirror_line": mirror_line,
        "patterns": patterns,
        "top_phrases": top_phrases,
        "recent": recent[:10],
    }


# ---------------------------------------------------------------------------
# 3. Proof-to-Unlock (Document AI + Sarvam Prism Verification)
# ---------------------------------------------------------------------------

def evaluate_proof_match(title: str, counterparty: str | None, extracted_text: str) -> Dict[str, Any]:
    """Verify whether extracted receipt/screenshot/work text proves completion of a commitment."""
    clean_text = (extracted_text or "").strip()
    if not clean_text:
        return {"verified": False, "confidence": 0.0, "verdict": "unrelated", "summary": "No readable text found in the uploaded proof."}

    t0 = time.perf_counter()
    try:
        client = get_sarvam_client()
        resp = client.decisions.create(
            model=settings.sarvam_prism_model,
            state={
                "commitment_title": title,
                "counterparty": counterparty or "Self",
                "proof_document_text": clean_text[:2000],
            },
            questions={
                "proof_match": {
                    "type": "choice",
                    "instructions": (
                        "Does this uploaded receipt, screenshot, confirmation, or draft text reasonably prove "
                        "that the user completed (or genuinely made tangible progress on) the commitment?"
                    ),
                    "criteria": {
                        "valid_proof": "Contains matching keywords, payment/transaction success, submitted confirmation, invoice/receipt details, or a real finished draft matching the commitment.",
                        "partial_or_unclear": "Looks loosely related or incomplete (e.g. pending status or blurry snippet).",
                        "unrelated": "Completely unrelated document, blank page, or random photo with no link to the commitment.",
                    },
                }
            },
        )
        ans = resp.answers["proof_match"]
        probs = _extract_choice_probs(ans, ["valid_proof", "partial_or_unclear", "unrelated"])
        valid_p = probs["valid_proof"]
        verified = valid_p >= 0.55
        verdict = "valid_proof" if verified else ("partial_or_unclear" if probs["partial_or_unclear"] >= probs["unrelated"] else "unrelated")
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("sarvam_prism", settings.sarvam_prism_model, "proof_verify", latency, "ok", f"{verdict} ({valid_p:.2f})")
        snippet = re.sub(r"\s+", " ", clean_text)[:140]
        return {
            "verified": verified,
            "confidence": round(valid_p, 3),
            "verdict": verdict,
            "scores": probs,
            "summary": (
                f"Proof verified ({int(valid_p * 100)}% match): \"{snippet}\""
                if verified
                else f"Not quite a match yet ({int(valid_p * 100)}% confidence) — upload the confirmation or clearer draft."
            ),
        }
    except UPSTREAM_ERRORS as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("sarvam_prism", settings.sarvam_prism_model, "proof_verify", latency, "degraded", str(exc)[:120])
        # Deterministic keyword overlap check when Prism API is temporarily unreachable
        title_words = {w for w in re.findall(r"[a-zA-Z0-9]{3,}", title.lower()) if w not in ("the", "and", "for", "with", "pay", "send")}
        doc_low = clean_text.lower()
        hits = [w for w in title_words if w in doc_low]
        success_markers = ("paid", "success", "completed", "receipt", "confirmed", "transaction", "submitted", "utr")
        has_marker = any(m in doc_low for m in success_markers)
        verified = bool(hits) or has_marker
        return {
            "verified": verified,
            "confidence": 0.72 if verified else 0.25,
            "verdict": "valid_proof" if verified else "unrelated",
            "summary": (
                f"Proof matched keywords ({', '.join(hits[:3]) or 'confirmation'}) — marked done!"
                if verified
                else "Couldn't confirm matching proof text — try a clearer confirmation screenshot."
            ),
        }


def verify_proof_for_commitment(
    db: Session,
    commitment: Commitment,
    file_bytes: bytes,
    filename: str = "proof.png",
    language_code: str = "en-IN",
) -> Dict[str, Any]:
    parsed = parse_document_bytes(file_bytes=file_bytes, filename=filename, language_code=language_code)
    verdict = evaluate_proof_match(commitment.title, commitment.counterparty, parsed.get("text") or "")
    if verdict["verified"]:
        commitment.proof_verified = True
        commitment.proof_summary = verdict["summary"][:280]
        commitment.status = "completed"
        commitment.completed_at = now_ist_iso()
        db.commit()
        db.refresh(commitment)
    return {
        **verdict,
        "document_chars": len(parsed.get("text") or ""),
        "audio_purged": True,
        "commitment": serialize_commitment(commitment),
    }


# ---------------------------------------------------------------------------
# 4. Morning "3-Promise Cap" Negotiation
# ---------------------------------------------------------------------------

def compute_morning_triage(db: Session, max_cap: int = 3) -> Dict[str, Any]:
    today_key = now_ist().strftime("%Y-%m-%d")
    rows = (
        db.query(Commitment)
        .filter(
            Commitment.direction == "outbound",
            Commitment.status.in_(["scheduled", "circuit_broken"]),
        )
        .order_by(Commitment.due_iso.asc())
        .all()
    )
    today_items = [
        c for c in rows
        if not c.due_iso or c.due_iso.startswith(today_key)
    ]
    serialized = []
    protected_ids: List[str] = []
    for c in today_items:
        prot = is_protected_commitment(c.title)
        if prot:
            protected_ids.append(c.id)
        item = serialize_commitment(c)
        item["protected_no_delay"] = prot
        serialized.append(item)

    needs_triage = len(today_items) > max_cap
    suggested_keep = list(protected_ids)
    for item in serialized:
        if len(suggested_keep) >= max_cap:
            break
        if item["id"] not in suggested_keep:
            suggested_keep.append(item["id"])

    return {
        "date_ist": today_key,
        "cap": max_cap,
        "today_count": len(today_items),
        "needs_triage": needs_triage,
        "protected_ids": protected_ids,
        "suggested_keep_ids": suggested_keep[:max_cap],
        "items": serialized,
    }


def apply_morning_triage(
    db: Session,
    keep_ids: List[str],
    overflow_mode: str = "tomorrow",  # 'tomorrow' | 'parking_lot'
    max_cap: int = 3,
) -> Dict[str, Any]:
    keep_set = set(keep_ids[:max_cap])
    triage = compute_morning_triage(db, max_cap=max_cap)
    # Never push protected No-Delay items out
    for pid in triage["protected_ids"]:
        keep_set.add(pid)

    tmrw_iso = f"{(now_ist() + timedelta(days=1)).strftime('%Y-%m-%d')}T10:00:00+05:30"
    moved: List[Dict[str, Any]] = []
    kept: List[str] = []

    for item in triage["items"]:
        cid = item["id"]
        if cid in keep_set:
            kept.append(cid)
            continue
        c = db.query(Commitment).filter(Commitment.id == cid).first()
        if not c:
            continue
        if overflow_mode == "parking_lot":
            c.status = "soft_maybe"
            c.collision_with_id = None
        else:
            c.due_iso = tmrw_iso
            c.collision_with_id = None
            links = build_calendar_and_wa_links(c.title, c.counterparty, c.direction, c.due_iso, c.cowork_draft_text or c.title)
            c.gcal_url = links["gcal_url"]
            c.whatsapp_url = links["whatsapp_url"]
            c.ics_payload = links["ics_payload"]
        moved.append(serialize_commitment(c))

    db.commit()
    return {
        "kept_count": len(kept),
        "moved_count": len(moved),
        "overflow_mode": overflow_mode,
        "kept_ids": kept,
        "moved": moved,
    }


# ---------------------------------------------------------------------------
# 5. One-Tap Voice Note -> WhatsApp Forward (Mayura + Bulbul v3)
# ---------------------------------------------------------------------------

def generate_voice_note_followup(commitment: Commitment, target_language_code: str = "hi-IN") -> Dict[str, Any]:
    base_text = (
        commitment.cowork_draft_text.strip().splitlines()[0]
        if (commitment.cowork_draft_text or "").strip()
        else (
            f"Hi {commitment.counterparty or 'there'}, gentle reminder regarding {commitment.title}."
            if commitment.direction == "inbound"
            else f"Hi {commitment.counterparty or 'there'}, quick update about {commitment.title}."
        )
    )
    translated_text = base_text
    integrity_ok = True
    warnings: List[str] = []
    if target_language_code and target_language_code != "en-IN":
        tr = translate_text(base_text, target_language_code=target_language_code)
        translated_text = tr["translated_text"]
        integrity_ok = bool(tr.get("integrity_ok", True))
        warnings = list(tr.get("warnings") or [])

    tts = synthesize_speech(translated_text, language_code=target_language_code or "hi-IN")
    return {
        "commitment_id": commitment.id,
        "target_language_code": target_language_code,
        "source_text": base_text,
        "translated_text": translated_text,
        "integrity_ok": integrity_ok,
        "warnings": warnings,
        "audio_base64": tts.get("audio_base64"),
        "audio_format": tts.get("format", "mp3"),
        "filename": f"pakka-voicenote-{commitment.id}-{target_language_code}.mp3",
    }


# ---------------------------------------------------------------------------
# 6. If-Then Trigger Rules & Live Free-Gap Matcher
# ---------------------------------------------------------------------------

def find_current_gap_suggestion(db: Session) -> Dict[str, Any]:
    now = now_ist()
    today_key = now.strftime("%Y-%m-%d")
    now_min = now.hour * 60 + now.minute
    slots = find_free_slots(db, today_key, min_slot_min=15)

    active_gap = next((s for s in slots if s["start_min"] <= now_min < s["end_min"]), None)
    if not active_gap:
        next_gap = next((s for s in slots if s["start_min"] > now_min), None)
        return {
            "in_gap_now": False,
            "free_minutes": 0,
            "gap_label": next_gap["label"] if next_gap else "Booked for today",
            "suggestion": None,
        }

    free_min = active_gap["end_min"] - now_min
    candidates = (
        db.query(Commitment)
        .filter(Commitment.direction == "outbound", Commitment.status.in_(["scheduled", "soft_maybe", "circuit_broken"]))
        .order_by(Commitment.deferral_count.desc(), Commitment.sincerity_prob.desc())
        .all()
    )
    # Pick the single easiest/highest-value quick win
    suggestion = serialize_commitment(candidates[0]) if candidates else None
    return {
        "in_gap_now": True,
        "free_minutes": free_min,
        "gap_label": f"{_fmt_min(now_min)} – {_fmt_min(active_gap['end_min'])}",
        "suggestion": suggestion,
    }


# ---------------------------------------------------------------------------
# 7. Accountability Ping ("Loop in a Friend")
# ---------------------------------------------------------------------------

def build_accountability_ping(
    db: Session,
    commitment: Commitment,
    friend_name: str,
    language_code: str = "en-IN",
) -> Dict[str, Any]:
    clean_friend = (friend_name or "buddy").strip()[:40]
    due_label = "tonight"
    if commitment.due_iso:
        try:
            dt = datetime.fromisoformat(commitment.due_iso)
            due_label = dt.strftime("%b %d, %I:%M %p IST").replace(" 0", " ")
        except PARSE_ERRORS:
            pass

    msg = f"Hey {clean_friend}, keeping myself accountable — if I don't send proof for '{commitment.title}' by {due_label}, call me out!"
    localized = None
    if language_code and language_code != "en-IN":
        tr = translate_text(msg, target_language_code=language_code)
        localized = tr["translated_text"]

    final_text = localized or msg
    wa_url = f"https://wa.me/?text={urllib.parse.quote(final_text)}"
    commitment.accountability_friend = clean_friend
    db.commit()
    db.refresh(commitment)
    return {
        "friend_name": clean_friend,
        "message": msg,
        "localized_message": localized,
        "whatsapp_url": wa_url,
        "commitment": serialize_commitment(commitment),
    }


# ---------------------------------------------------------------------------
# 8. 5-Minute Body-Doubling Soft Check-In
# ---------------------------------------------------------------------------

def body_double_checkin(
    title: str,
    elapsed_seconds: int = 120,
    progress_note: str = "",
    language_code: str = "hi-IN",
) -> Dict[str, Any]:
    mins = max(1, round(elapsed_seconds / 60))
    t0 = time.perf_counter()
    reply = (
        f"{mins} min done on '{title}'! Just drop 1 sentence of what you just typed or opened."
        if language_code != "hi-IN"
        else f"Badhiya, {mins} min ho gaye '{title}' pe! Abhi bas 1 line likh do kya khola ya progress kiya."
    )
    try:
        client = get_sarvam_client()
        resp = client.chat.completions(
            model="sarvam-105b-conversations",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are Pakka's calm, warm body-doubling focus companion. "
                        "Reply in 1-2 short natural spoken sentences (no markdown, no emojis). "
                        f"Match language style: {'Hinglish' if language_code == 'hi-IN' else 'concise English'}."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Task: {title}. Elapsed: {mins} min. User progress note: {progress_note or 'just working silently'}",
                },
            ],
            temperature=0.35,
            max_tokens=110,
        )
        candidate = (resp.choices[0].message.content or "").strip()
        if candidate:
            reply = candidate
        log_telemetry("voice_agents", "sarvam-105b-conversations", "body_double_checkin", int((time.perf_counter() - t0) * 1000), "ok", reply[:80])
    except UPSTREAM_ERRORS as exc:
        log_telemetry("voice_agents", "sarvam-105b-conversations", "body_double_checkin", int((time.perf_counter() - t0) * 1000), "degraded", str(exc)[:120])

    tts = synthesize_speech(reply, language_code=language_code)
    return {
        "reply_text": reply,
        "elapsed_seconds": elapsed_seconds,
        "audio_base64": tts.get("audio_base64"),
        "audio_format": tts.get("format", "mp3"),
    }
