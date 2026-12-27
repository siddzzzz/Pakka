from __future__ import annotations

import html
import json
import re
import time
import urllib.parse
from typing import Any, Dict, List

import httpx

from backend.config import get_sarvam_client, settings
from backend.services.errors import UPSTREAM_ERRORS
from backend.services.telemetry import log_telemetry

_DDG_LINK_RE = re.compile(
    r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_DDG_SNIPPET_RE = re.compile(
    r'<a[^>]*class="result__snippet"[^>]*>(.*?)</a>|<div[^>]*class="result__snippet"[^>]*>(.*?)</div>',
    re.IGNORECASE | re.DOTALL,
)
_TAG_RE = re.compile(r"<[^>]+>")


def _clean_html(raw: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG_RE.sub("", raw or ""))).strip()


def _unwrap_ddg_url(href: str) -> str:
    href = html.unescape(href or "")
    if "uddg=" in href:
        parsed = urllib.parse.urlparse(href)
        qs = urllib.parse.parse_qs(parsed.query)
        target = qs.get("uddg", [None])[0]
        if target:
            return urllib.parse.unquote(target)
    if href.startswith("//"):
        return f"https:{href}"
    return href


import xml.etree.ElementTree as ET

_SEARCH_CACHE: Dict[str, tuple[float, List[Dict[str, str]]]] = {}
_SEARCH_CACHE_TTL_SEC = 300.0


def _search_google_news_rss(query: str, max_results: int = 4, timeout: float = 1.8) -> List[Dict[str, str]]:
    """Fetch live India-localized web/news results from Google News RSS (zero API key, fast timeout)."""
    resp = httpx.get(
        "https://news.google.com/rss/search",
        params={"q": query, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"},
        headers={"User-Agent": "PakkaResearchAgent/1.0"},
        timeout=timeout,
        follow_redirects=True,
    )
    if resp.status_code != 200 or not resp.text:
        return []
    root = ET.fromstring(resp.text)
    results: List[Dict[str, str]] = []
    for item in root.findall("./channel/item"):
        title = _clean_html(item.findtext("title") or "")
        link = (item.findtext("link") or "").strip()
        desc = _clean_html(item.findtext("description") or "")
        if title and link.startswith("http"):
            results.append({"label": title[:62], "url": link, "snippet": desc[:260] or title})
        if len(results) >= max_results:
            break
    return results


_QUERY_NOISE_RE = re.compile(
    r"\b(?:prepare|make|create|write|build|generate|give|me|my|an?|the|for|doc|document|brief|guide|notes|prep|questions|help|with|about|coming|up|please|pakka|hey|taiyari|banao|batao)\b",
    re.IGNORECASE,
)


def _clean_search_query(raw_title: str, is_interview: bool) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\s]+", " ", raw_title or "")
    cleaned = _QUERY_NOISE_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    words = [w for w in cleaned.split() if len(w) > 1]
    if is_interview:
        # Keep top 2 meaningful words (usually the company name) + 'interview' for reliable live hits
        core = [
            w for w in words
            if w.lower() not in (
                "interview", "intern", "internship", "role", "job", "round",
                "backend", "frontend", "fullstack", "engineer", "developer", "sde", "analyst", "software",
            )
        ]
        topic = " ".join(core[:2]).strip()
        return f"{topic} interview".strip() if topic else "software interview"
    return " ".join(words[:4]).strip() or (raw_title or "")[:60]


def _search_web_snippets(
    query: str,
    max_results: int = 4,
    allow_ddg: bool = True,
    rss_timeout: float = 1.8,
) -> List[Dict[str, str]]:
    """
    Live internet search with 300s cache and tight timeouts so voice UX stays snappy:
      1) Cached hit -> 0 ms
      2) Google News RSS (en-IN, 1.8s timeout) — reliable on Indian ISPs & Render
      3) Optional DuckDuckGo HTML fallback (1.5s timeout; skipped on fast universal paths)
    Gracefully returns [] if offline.
    """
    clean_q = (query or "").strip()[:140]
    if not clean_q:
        return []
    cache_key = f"{clean_q.lower()}::{max_results}"
    cached = _SEARCH_CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < _SEARCH_CACHE_TTL_SEC:
        log_telemetry("cowork", "web-search/cache", "live_research", 0, "ok", f"{len(cached[1])} cached")
        return cached[1]

    t0 = time.perf_counter()
    results: List[Dict[str, str]] = []

    try:
        results = _search_google_news_rss(clean_q, max_results=max_results, timeout=rss_timeout)
        if results:
            _SEARCH_CACHE[cache_key] = (time.time(), results)
            latency = int((time.perf_counter() - t0) * 1000)
            log_telemetry("cowork", "web-search/gnews-rss", "live_research", latency, "ok", f"{len(results)} results")
            return results
    except (httpx.HTTPError, ET.ParseError, OSError, ValueError) as exc:
        log_telemetry("cowork", "web-search/gnews-rss", "live_research", int((time.perf_counter() - t0) * 1000), "degraded", str(exc)[:120])

    if not allow_ddg:
        return []

    try:
        resp = httpx.get(
            "https://html.duckduckgo.com/html/",
            params={"q": clean_q},
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
                )
            },
            timeout=1.5,
            follow_redirects=True,
        )
        if resp.status_code == 200 and resp.text:
            raw_links = _DDG_LINK_RE.findall(resp.text)
            raw_snippets = _DDG_SNIPPET_RE.findall(resp.text)
            for idx, (href, title_html) in enumerate(raw_links[: max_results * 2]):
                url = _unwrap_ddg_url(href)
                if not url.startswith("http"):
                    continue
                title = _clean_html(title_html)
                snippet = ""
                if idx < len(raw_snippets):
                    snippet = _clean_html(raw_snippets[idx][0] or raw_snippets[idx][1])
                if title:
                    results.append({"label": title[:55], "url": url, "snippet": snippet[:280]})
                if len(results) >= max_results:
                    break
        if results:
            _SEARCH_CACHE[cache_key] = (time.time(), results)
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("cowork", "web-search/ddg", "live_research", latency, "ok" if results else "degraded", f"{len(results)} results")
        return results
    except (httpx.HTTPError, OSError, ValueError) as exc:
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry("cowork", "web-search/ddg", "live_research", latency, "degraded", str(exc)[:120])
        return []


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
    Performs live web search (DuckDuckGo HTML) for interview/research queries,
    synthesizes a grounded prep brief via Sarvam 105B, and attaches real source URLs,
    official portals, a 3-step micro-checklist, mailto link, and safe upi://pay deep link.
    """
    combined = f"{title} {counterparty or ''} {draft_text or ''}"
    is_interview = any(
        k in combined.lower()
        for k in ("interview", "इंटरव्यू", "hr round", "technical round", "mock interview", "coding round", "system design")
    )
    detected_amount = _detect_amount_inr(combined)

    # Fetch live internet snippets for interview prep (or general research requests)
    web_query = _clean_search_query(title, is_interview=is_interview)
    web_results = _search_web_snippets(web_query, max_results=4)
    web_context = ""
    if web_results:
        web_context = "\n".join(
            f"- {r['label']}: {r['snippet']} ({r['url']})" for r in web_results
        )

    t0 = time.perf_counter()
    parsed: Dict[str, Any] = {}
    prep_doc_markdown: str | None = None
    try:
        client = get_sarvam_client()
        if is_interview:
            sys_prompt = (
                "You are Pakka's Research & Action Prep Agent. This task is a JOB INTERVIEW. "
                "Use the provided LIVE WEB RESEARCH SNIPPETS (when present) to ground your prep brief in real recent questions, "
                "rounds, and focus areas for the exact company and role mentioned. "
                "Never invent fake URLs. Return STRICT JSON ONLY with keys:\n"
                '- category: "interview_prep"\n'
                "- summary: 1-2 crisp sentences about the company/role focus (grounded in the web snippets if provided)\n"
                "- checklist: array of exactly 3 short prep steps (step 1 under 2 minutes)\n"
                "- docs_needed: array of 2-3 items (e.g. 'Updated Resume PDF', 'Project demos', 'Pen & paper')\n"
                "- amount_inr: null\n"
                "- prep_doc_markdown: clean structured markdown prep guide containing: "
                "## What Recent Candidates Mention (brief bullets from web results if available), "
                "## Likely Technical / Role Questions (5 items with 1-line hints), "
                "## Behavioral / STAR Prompts (3 items), and "
                "## Smart Questions to Ask Them (2 items)."
            )
            max_toks = 1150
        else:
            sys_prompt = (
                "You are Pakka's Research & Action Prep Agent for everyday tasks in India. "
                "Use the live web snippets if helpful. Never claim to have paid money or sent messages automatically. "
                "Return STRICT JSON ONLY with keys:\n"
                '- category: "bill_payment"|"travel"|"govt_admin"|"work"|"message"|"errand"\n'
                "- summary: 1-2 crisp practical sentences\n"
                "- checklist: array of exactly 3 short steps (step 1 takes under 2 minutes)\n"
                "- docs_needed: array of 1-3 short items to keep ready (e.g. 'Consumer ID', 'Invoice PDF')\n"
                "- amount_inr: number if an INR payment amount is mentioned, else null"
            )
            max_toks = 500

        user_content = (
            f"Task: {title}\n"
            f"Counterparty: {counterparty or 'Self'}\n"
            f"Due (IST): {due_iso or 'Soon'}\n"
            f"Context: {(draft_text or '')[:300]}\n"
        )
        if web_context:
            user_content += f"\nLive Web Research Results:\n{web_context}\n"

        resp = client.chat.completions(
            model=settings.sarvam_llm_model,
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_content},
            ],
            temperature=0.25,
            max_tokens=max_toks,
        )
        parsed = _parse_json_safely(resp.choices[0].message.content or "{}")
        if is_interview and isinstance(parsed.get("prep_doc_markdown"), str) and parsed["prep_doc_markdown"].strip():
            prep_doc_markdown = parsed["prep_doc_markdown"].strip()
        latency = int((time.perf_counter() - t0) * 1000)
        log_telemetry(
            "cowork",
            f"research-agent/{settings.sarvam_llm_model}",
            "interview_prep_web" if (is_interview and web_results) else ("interview_prep" if is_interview else "research_and_prep"),
            latency,
            "ok",
            f"{title[:45]} ({len(web_results)} web hits)",
        )
    except UPSTREAM_ERRORS as exc:
        log_telemetry("cowork", "research-agent/degraded", "research_and_prep", int((time.perf_counter() - t0) * 1000), "degraded", str(exc))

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

    # Merge real live web results with official portals (deduped by URL)
    links: List[Dict[str, str]] = []
    seen_urls = set()
    for r in web_results[:3]:
        if r["url"] not in seen_urls:
            seen_urls.add(r["url"])
            links.append({"label": r["label"], "url": r["url"]})
    for lk in _default_portals(combined):
        if lk["url"] not in seen_urls and len(links) < 4:
            seen_urls.add(lk["url"])
            links.append(lk)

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
        "web_sources_count": len(web_results),
        "amount_inr": amount_inr,
        "upi_link": upi_link,
        "mailto_link": mailto_link,
        "prep_doc_markdown": prep_doc_markdown,
        "safety_note": (
            f"Grounded with {len(web_results)} live web result(s). Approval required — Pakka prepares the groundwork, you execute."
            if web_results
            else "Approval required — Pakka prepares the groundwork, you still show up and execute."
        ),
    }
