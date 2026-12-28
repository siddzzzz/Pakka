from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from backend.config import settings
from backend.db import CalendarFeed, Commitment, get_current_session_id, now_ist, now_ist_iso
from backend.services.cowork_service import build_calendar_and_wa_links
from backend.services.pipeline import _detect_collision

IST = ZoneInfo(settings.pakka_timezone)


def _unfold_ics(text: str) -> List[str]:
    """Unfold RFC 5545 folded lines (CRLF/LF followed by space or tab)."""
    raw = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    unfolded = re.sub(r"\n[ \t]", "", raw)
    return unfolded.splitlines()


def _parse_ics_dt(prop_params: str, val: str) -> tuple[Optional[datetime], bool]:
    """Parse RFC 5545 DTSTART/DTEND into IST datetime. Returns (dt, is_all_day)."""
    clean_val = (val or "").strip()
    if not clean_val:
        return None, False

    # Date-only: YYYYMMDD
    if re.fullmatch(r"\d{8}", clean_val):
        try:
            d = datetime.strptime(clean_val, "%Y%m%d").replace(tzinfo=IST)
            return d, True
        except ValueError:
            return None, False

    # UTC: YYYYMMDDTHHMMSSZ
    if re.fullmatch(r"\d{8}T\d{6}Z", clean_val):
        try:
            d = datetime.strptime(clean_val, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            return d.astimezone(IST), False
        except ValueError:
            return None, False

    # Local / TZID: YYYYMMDDTHHMMSS
    m_dt = re.match(r"^(\d{8}T\d{6})", clean_val)
    if m_dt:
        tz = IST
        m_tz = re.search(r"TZID=([^;:]+)", prop_params or "", re.IGNORECASE)
        if m_tz:
            try:
                tz = ZoneInfo(m_tz.group(1).strip().strip('"'))
            except (KeyError, ValueError):
                tz = IST
        try:
            d = datetime.strptime(m_dt.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=tz)
            return d.astimezone(IST), False
        except ValueError:
            return None, False

    return None, False


def _unescape_ics(val: str) -> str:
    return (
        (val or "")
        .replace("\\n", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
        .strip()
    )


def parse_ics_events(ics_text: str, days_ahead: int = 14) -> List[Dict[str, Any]]:
    """Pure-Python RFC 5545 VEVENT parser filtered to [-1 day, +days_ahead] IST."""
    lines = _unfold_ics(ics_text)
    now = now_ist()
    win_start = now - timedelta(days=1)
    win_end = now + timedelta(days=days_ahead)

    events: List[Dict[str, Any]] = []
    cur: Optional[Dict[str, Any]] = None

    for line in lines:
        up = line.strip().upper()
        if up == "BEGIN:VEVENT":
            cur = {}
            continue
        if up == "END:VEVENT":
            if cur and cur.get("summary") and cur.get("start_dt"):
                s_dt: datetime = cur["start_dt"]
                if win_start <= s_dt <= win_end:
                    e_dt: Optional[datetime] = cur.get("end_dt")
                    if cur.get("all_day"):
                        dur = 60
                        end_iso = None
                    elif e_dt and e_dt > s_dt:
                        dur = max(15, min(720, int((e_dt - s_dt).total_seconds() // 60)))
                        end_iso = e_dt.isoformat(timespec="seconds")
                    else:
                        dur = 60
                        end_iso = (s_dt + timedelta(minutes=60)).isoformat(timespec="seconds")
                    uid = cur.get("uid") or f"ics_{s_dt.strftime('%Y%m%d%H%M')}_{abs(hash(cur['summary'])) % 99999}"
                    events.append(
                        {
                            "uid": uid[:120],
                            "summary": cur["summary"][:160],
                            "due_iso": s_dt.isoformat(timespec="seconds"),
                            "end_iso": end_iso,
                            "duration_minutes": dur,
                            "description": (cur.get("description") or "")[:300],
                        }
                    )
            cur = None
            continue
        if cur is None or ":" not in line:
            continue

        left, val = line.split(":", 1)
        parts = left.split(";", 1)
        prop = parts[0].strip().upper()
        params = parts[1] if len(parts) > 1 else ""

        if prop == "UID":
            cur["uid"] = val.strip()
        elif prop == "SUMMARY":
            cur["summary"] = _unescape_ics(val)
        elif prop == "DESCRIPTION":
            cur["description"] = _unescape_ics(val)
        elif prop == "DTSTART":
            dt, is_all = _parse_ics_dt(params, val)
            cur["start_dt"] = dt
            cur["all_day"] = is_all
        elif prop == "DTEND":
            dt, _ = _parse_ics_dt(params, val)
            cur["end_dt"] = dt

    return events


def sync_ics_feed(db: Session, feed: CalendarFeed, raw_ics_text: Optional[str] = None) -> Dict[str, Any]:
    """Fetch (or read pasted) .ics feed, upsert into Commitments, and flag overlaps against Pakka tasks."""
    ics_body = raw_ics_text
    if ics_body is None:
        if not feed.url or not feed.url.startswith(("https://", "http://")):
            raise ValueError("Feed URL must start with https:// or http:// (or paste .ics text).")
        resp = httpx.get(feed.url, timeout=6.0, follow_redirects=True, headers={"User-Agent": "PakkaCalendarSync/1.0"})
        resp.raise_for_status()
        ics_body = resp.text

    parsed = parse_ics_events(ics_body, days_ahead=14)
    sid = get_current_session_id()
    synced = 0
    collisions = 0
    ts = now_ist_iso()

    for ev in parsed:
        ext_uid = f"{feed.id}:{ev['uid']}"
        existing = (
            db.query(Commitment)
            .filter(Commitment.session_id == sid, Commitment.external_uid == ext_uid)
            .first()
        )
        col_id = _detect_collision(
            db,
            ev["due_iso"],
            exclude_id=existing.id if existing else None,
            duration_minutes=ev["duration_minutes"],
        )
        if existing:
            existing.title = ev["summary"]
            existing.due_iso = ev["due_iso"]
            existing.end_iso = ev["end_iso"]
            existing.duration_minutes = ev["duration_minutes"]
            existing.collision_with_id = col_id
            if col_id:
                collisions += 1
        else:
            links = build_calendar_and_wa_links(
                ev["summary"], feed.name, "inbound", ev["due_iso"], ev["description"] or f"Synced from {feed.name}", duration_minutes=ev["duration_minutes"]
            )
            row = Commitment(
                id=f"cmt_{uuid.uuid4().hex[:10]}",
                session_id=sid,
                utterance_id=None,
                title=ev["summary"],
                direction="inbound",
                counterparty=feed.name,
                due_iso=ev["due_iso"],
                end_iso=ev["end_iso"],
                duration_minutes=ev["duration_minutes"],
                status="scheduled",
                sincerity_prob=1.0,
                deferral_count=0,
                deferral_risk_prob=0.0,
                external_uid=ext_uid,
                collision_with_id=col_id,
                cowork_draft_text=ev["description"] or f"Synced from {feed.name} calendar.",
                gcal_url=links["gcal_url"],
                whatsapp_url=links["whatsapp_url"],
                ics_payload=links["ics_payload"],
                reminder_sent=False,
                created_at=ts,
            )
            db.add(row)
            db.flush()
            if col_id:
                collisions += 1
                partner = db.query(Commitment).filter(Commitment.id == col_id).first()
                if partner and not partner.collision_with_id:
                    partner.collision_with_id = row.id
        synced += 1

    feed.last_synced_at = ts
    feed.event_count = synced
    db.commit()
    return {"feed_id": feed.id, "name": feed.name, "synced_count": synced, "collisions_found": collisions, "events": parsed}
