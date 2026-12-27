from __future__ import annotations

import email
import imaplib
import time
from email.header import decode_header
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from backend.config import settings
from backend.services.pipeline import process_utterance
from backend.services.telemetry import log_telemetry

SAMPLE_EMAILS: List[Dict[str, str]] = [
    {
        "sender": "BESCOM Alerts <alerts@bescom.example>",
        "subject": "Electricity Bill Due — Rs 2,450",
        "body": "Dear Customer, your electricity bill of Rs 2,450 for Account #4419 is due on December 28, 2026 at 6:00 PM IST. Please pay online to avoid late fees.",
    },
    {
        "sender": "Academic Office <exams@college.example>",
        "subject": "Reminder: Final Year Capstone Report Submission",
        "body": "All students must submit the final year capstone report PDF by December 27, 2026 at 5:00 PM IST on the department portal.",
    },
    {
        "sender": "MegaDeals Store <offers@deals.example>",
        "subject": "Flat 40% off Winter Jackets — Weekend Sale!",
        "body": "Shop the biggest sale of the season! Use code WINTER40 before stocks run out. Free shipping on all orders.",
    },
]


def is_gmail_configured() -> bool:
    return bool(settings.gmail_imap_user.strip() and settings.gmail_imap_app_password.strip())


def get_email_status() -> Dict[str, Any]:
    configured = is_gmail_configured()
    hint = None
    if configured:
        user = settings.gmail_imap_user.strip()
        if "@" in user:
            local, domain = user.split("@", 1)
            hint = f"{local[:2]}***@{domain}"
        else:
            hint = f"{user[:2]}***"
    return {
        "configured": configured,
        "host": settings.gmail_imap_host,
        "user_hint": hint,
    }


def _decode_str(value: str | None) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    out: List[str] = []
    for raw, enc in parts:
        if isinstance(raw, bytes):
            out.append(raw.decode(enc or "utf-8", errors="ignore"))
        else:
            out.append(str(raw))
    return "".join(out).strip()


def _extract_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if ctype == "text/plain" and "attachment" not in disp:
                payload = part.get_payload(decode=True)
                if payload:
                    return payload.decode(part.get_content_charset() or "utf-8", errors="ignore").strip()
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            return payload.decode(msg.get_content_charset() or "utf-8", errors="ignore").strip()
    return ""


def fetch_recent_emails(limit: int = 8) -> List[Dict[str, str]]:
    """Read-only Gmail IMAP fetch (never sends, deletes, or modifies emails)."""
    t0 = time.perf_counter()
    conn = imaplib.IMAP4_SSL(settings.gmail_imap_host)
    try:
        conn.login(settings.gmail_imap_user.strip(), settings.gmail_imap_app_password.strip())
        conn.select("INBOX", readonly=True)
        _typ, data = conn.search(None, "ALL")
        ids = (data[0] or b"").split()
        latest_ids = ids[-limit:][::-1]
        emails: List[Dict[str, str]] = []
        for eid in latest_ids:
            _ftyp, msg_data = conn.fetch(eid, "(RFC822)")
            if not msg_data or not isinstance(msg_data[0], tuple):
                continue
            msg = email.message_from_bytes(msg_data[0][1])
            subject = _decode_str(msg.get("Subject"))
            sender = _decode_str(msg.get("From"))
            body = _extract_body(msg)[:1200]
            if subject or body:
                emails.append({"sender": sender, "subject": subject, "body": body})
        log_telemetry("cowork", "gmail-imap-readonly", "fetch_emails", int((time.perf_counter() - t0) * 1000), "ok", f"{len(emails)} emails")
        return emails
    finally:
        try:
            conn.logout()
        except (imaplib.IMAP4.error, OSError):
            pass


def _is_promotional_email(subject: str, body: str) -> bool:
    blob = f"{subject} {body}".lower()
    promo_markers = ("% off", "weekend sale", "flash sale", "use code", "promo code", "coupon", "unsubscribe", "limited time offer", "shop now")
    return any(m in blob for m in promo_markers)


def scan_and_schedule_emails(
    db: Session,
    use_sample: bool = False,
    language_code: str = "en-IN",
) -> Dict[str, Any]:
    """
    Scan recent Gmail inbox (read-only IMAP) or realistic sample Indian inbox emails,
    ignore newsletters/promos, and automatically schedule real deadlines into Pakka.
    """
    if not use_sample and is_gmail_configured():
        mode = "gmail_imap"
        inbox = fetch_recent_emails(limit=max(1, min(15, settings.gmail_max_scan)))
    else:
        mode = "sample_inbox"
        inbox = SAMPLE_EMAILS

    results: List[Dict[str, Any]] = []
    scheduled_count = 0
    ignored_count = 0

    for item in inbox:
        if _is_promotional_email(item["subject"], item["body"]):
            ignored_count += 1
            results.append(
                {
                    "subject": item["subject"],
                    "sender": item["sender"],
                    "outcome": "ignored",
                    "commitments": [],
                }
            )
            continue

        combined = f"EMAIL from {item['sender']} | Subject: {item['subject']} | Body: {item['body']}"
        res = process_utterance(
            db=db,
            transcript=combined[:1800],
            source_type="email_scan",
            stt_engine="email",
            detected_lang=language_code,
            audio_purged=True,
            use_recent_context=False,
        )
        cmts = res.get("commitments") or []
        if cmts:
            scheduled_count += len(cmts)
            outcome = "scheduled"
        else:
            ignored_count += 1
            outcome = "ignored"
        results.append(
            {
                "subject": item["subject"],
                "sender": item["sender"],
                "outcome": outcome,
                "commitments": [c["title"] for c in cmts],
            }
        )

    return {
        "mode": mode,
        "emails_scanned": len(inbox),
        "scheduled_count": scheduled_count,
        "ignored_count": ignored_count,
        "items": results,
    }
