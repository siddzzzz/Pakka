from __future__ import annotations

import json
import re
import time
import urllib.parse
from typing import Any, Dict, List

from backend.config import get_sarvam_client, settings
from backend.services.telemetry import log_telemetry


def _parse_json_safely(raw: str) -> Dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
    return {}


def _detect_amount_inr(text: str) -> float | None:
    patterns = [
        r"(?:rs\.?|inr|₹)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)",
        r"([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*(?:rs\.?|rupees|inr|₹)",
    ]
    for pat in patterns:
        m = re.search(pat, text or "", re.IGNORECASE)
        if m:
            try:
                val = float(m.group(1).replace(",", ""))
                if 1 <= val <= 10_000_000:
                    return val
            except ValueError:
                continue
    return None


def _build_upi_link(payee_name: str, amount: float, note: str) -> str:
    params = urllib.parse.urlencode(
        {
            "pn": (payee_name or "Pakka Payment")[:50],
            "am": f"{amount:.2f}",
            "cu": "INR",
            "tn": (note or "Payment via Pakka")[:80],
        }
    )
    return f"upi://pay?{params}"


def _build_mailto_link(subject: str, body: str) -> str:
    params = urllib.parse.urlencode({"subject": subject[:120], "body": body[:1200]})
    return f"mailto:?{params}"


def _default_portals(text: str) -> List[Dict[str, str]]:
    low = text.lower()
    links: List[Dict[str, str]] = []
    if any(k in low for k in ("electricity", "bescom", "power", "water", "gas", "bill", "recharge", "broadband")):
        links.append({"label": "Bharat BillPay (BBPS)", "url": "https://www.bharatbillpay.com/"})
    if "passport" in low:
        links.append({"label": "Passport Seva Portal", "url": "https://www.passportindia.gov.in/"})
    if "interview" in low or "इंटरव्यू" in low:
        q = urllib.parse.quote(f"{text[:60]} interview questions")
        links.append({"label": "Interview Prep Search", "url": f"https://www.google.com/search?q={q}"})
    if any(k in low for k in ("train", "irctc", "ticket")):
        links.append({"label": "IRCTC Official", "url": "https://www.irctc.co.in/"})
    if any(k in low for k in ("tax", "itr", "pan", "gst")):
        links.append({"label": "Income Tax e-Filing", "url": "https://www.incometax.gov.in/"})
    if any(k in low for k in ("rent", "hostel", "fee")):
        links.append({"label": "UPI / Bank Transfer Guide", "url": "https://www.npci.org.in/what-we-do/upi/product-overview"})
    if not links:
        q = urllib.parse.quote(text[:80])
        links.append({"label": "Search Official Info", "url": f"https://www.google.com/search?q={q}"})
    return links[:3]


def research_and_prepare_task(
    title: str,
    counterparty: str | None = None,
    due_iso: str | None = None,
    draft_text: str | None = None,
) -> Dict[str, Any]:
    """
    Research & Action Prep Agent:
    Gathers what the user needs ready, official portals, a 3-step micro-checklist,
    safe mailto link, and a pre-filled `upi://pay` deep link (never auto-pays!).
    """
    combined = f"{title} {counterparty or ''} {draft_text or ''}"
    is_interview = any(k in combined.lower() for k in ("interview", "इंटरव्यू", "hr round", "technical round", "mock interview"))
    detected_amount = _detect_amount_inr(combined)

    t0 = time.perf_counter()
    parsed: Dict[str, Any] = {}
    prep_doc_markdown: str | None = None
    try:
        client = get_sarvam_client()
        if is_interview:
            sys_prompt = (
                "You are Pakka's Research & Action Prep Agent. This task is a JOB INTERVIEW. "
                "Generate a crisp, genuinely useful interview prep brief tailored to the exact company and role mentioned. "
                "Return STRICT JSON ONLY with keys:\n"
                '- category: "interview_prep"\n'
                "- summary: 1-2 crisp sentences about the company/role focus\n"
                "- checklist: array of exactly 3 short prep steps (step 1 under 2 minutes)\n"
                "- docs_needed: array of 2-3 items (e.g. 'Updated Resume PDF', 'Project demos', 'Pen & paper')\n"
                "- amount_inr: null\n"
                "- prep_doc_markdown: clean structured markdown prep guide containing: "
                "## Likely Technical / Role Questions (5 items with 1-line hints), "
                "## Behavioral / STAR Prompts (3 items), and "
                "## Smart Questions to Ask Them (2 items)."
            )
            max_toks = 950
        else:
            sys_prompt = (
                "You are Pakka's Research & Action Prep Agent for everyday tasks in India. "
                "Given a task, prepare the user so they can finish it in 2 minutes. "
                "Never claim to have paid money or sent messages automatically. "
                "Return STRICT JSON ONLY with keys:\n"
                '- category: "bill_payment"|"travel"|"govt_admin"|"work"|"message"|"errand"\n'
                "- summary: 1-2 crisp practical sentences\n"
                "- checklist: array of exactly 3 short steps (step 1 takes under 2 minutes)\n"
                "- docs_needed: array of 1-3 short items to keep ready (e.g. 'Consumer ID', 'Invoice PDF')\n"
                "- amount_inr: number if an INR payment amount is mentioned, else null"
            )
            max_toks = 450

        resp = client.chat.completions(
            model=settings.sarvam_llm_model,
            messages=[
                {"role": "system", "content": sys_prompt},
                {
                    "role": "user",
                    "content": (
                        f"Task: {title}\n"
                        f"Counterparty: {counterparty or 'Self'}\n"
                        f"Due (IST): {due_iso or 'Soon'}\n"
                        f"Context: {(draft_text or '')[:300]}"
                    ),
                },
            ],
            temperature=0.25,
            max_tokens=max_toks,
        )
        parsed = _parse_json_safely(resp.choices[0].message.content or "{}")
        if is_interview and isinstance(parsed.get("prep_doc_markdown"), str) and parsed["prep_doc_markdown"].strip():
            prep_doc_markdown = parsed["prep_doc_markdown"].strip()
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("cowork", f"research-agent/{settings.sarvam_llm_model}", "interview_prep" if is_interview else "research_and_prep", latency, "ok", title[:60])
    except Exception as exc:
        log_telemetry("cowork", "research-agent/fallback", "research_and_prep", int((time.perf_counter() - t0) * 1000), "fallback", str(exc))

    amount_inr = detected_amount
    if amount_inr is None and isinstance(parsed.get("amount_inr"), (int, float)) and parsed["amount_inr"] > 0:
        amount_inr = float(parsed["amount_inr"])

    checklist = parsed.get("checklist")
    if not isinstance(checklist, list) or not checklist:
        checklist = [
            f"Open the official link or thread for '{title}' (under 2 min).",
            "Confirm details, recipient, and any required ID/bill number.",
            "Complete the action or approve the payment/message manually.",
        ]

    docs_needed = parsed.get("docs_needed")
    if not isinstance(docs_needed, list) or not docs_needed:
        docs_needed = ["Reference details"]

    summary = str(parsed.get("summary") or f"Everything staged so you can finish '{title}' in one go — review and approve manually.").strip()
    links = _default_portals(combined)
    upi_link = _build_upi_link(counterparty or title, amount_inr, title) if amount_inr else None
    mailto_link = _build_mailto_link(
        subject=title,
        body=(draft_text or f"Hi {counterparty or 'there'}, following up on: {title}."),
    )

    return {
        "category": str(parsed.get("category") or ("interview_prep" if is_interview else ("bill_payment" if amount_inr else "work"))),
        "summary": summary,
        "checklist": [str(s) for s in checklist[:3]],
        "docs_needed": [str(d) for d in docs_needed[:4]],
        "links": links,
        "amount_inr": amount_inr,
        "upi_link": upi_link,
        "mailto_link": mailto_link,
        "prep_doc_markdown": prep_doc_markdown,
        "safety_note": "Approval required — Pakka prepares the groundwork, you still show up and execute.",
    }
