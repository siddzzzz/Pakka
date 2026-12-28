from __future__ import annotations

import re
import time
import urllib.parse
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.config import get_sarvam_client, settings
from backend.db import Commitment, Contact, Note, now_ist_iso
from backend.services.action_agent_service import (
    _clean_search_query,
    _parse_json_safely,
    _search_web_snippets,
)
from backend.services.errors import UPSTREAM_ERRORS
from backend.services.conversation_memory import (
    build_day_context,
    clear_pending_slot,
    record_turn,
    set_pending_slot,
)
from backend.services.telemetry import log_telemetry
from backend.services.translate_service import translate_text
from backend.services.tts_service import synthesize_speech

# Indian family nickname equivalence groups so "call mamam", "call mumma",
# "मम्मी को call करो", and "call Mom" all resolve to the same saved contact!
_ALIAS_GROUPS: List[tuple[str, ...]] = (
    ("mamma", "mumma", "mummy", "mama", "mamam", "mom", "maa", "ma", "ammi", "aai", "amma", "मम्मी", "मम्मा", "माँ", "मां", "आई", "అమ్మ", "அம்மா"),
    ("papa", "dad", "daddy", "abba", "baba", "appa", "pa", "पापा", "डैड", "अब्बा", "నాన్న", "அப்பா"),
    ("didi", "di", "sister", "sis", "behen", "akka", "दीदी", "बहन"),
    ("bhaiya", "bhai", "brother", "bro", "anna", "भैया", "भाई"),
    ("nani", "grandma", "dadi", "दादी", "नानी"),
    ("nana", "dada", "grandpa", "दादा", "नाना"),
)

_PHONE_DIGITS_RE = re.compile(r"(?:\+?91[\s\-]?)?([6-9]\d{9})\b|\b(\d{10,12})\b")


def _normalize_token(s: str) -> str:
    return re.sub(r"[^\w\u0900-\u0D7F]+", "", (s or "").lower()).strip()


def _expand_aliases(name: str) -> set[str]:
    norm = _normalize_token(name)
    out = {norm} if norm else set()
    for grp in _ALIAS_GROUPS:
        norm_grp = {_normalize_token(g) for g in grp}
        if norm in norm_grp:
            out.update(norm_grp)
    return out


def default_aliases_for(name: str) -> str:
    expanded = _expand_aliases(name)
    expanded.discard(_normalize_token(name))
    return ",".join(sorted(a for a in expanded if a))


def serialize_contact(c: Contact) -> Dict[str, Any]:
    return {
        "id": c.id,
        "name": c.name,
        "aliases": c.aliases or "",
        "phone": c.phone or "",
        "email": c.email or "",
        "relation": c.relation or "family",
        "created_at": c.created_at,
    }


def upsert_contact(
    db: Session,
    name: str,
    phone: str | None = None,
    email: str | None = None,
    relation: str = "family",
    aliases: str = "",
) -> Contact:
    clean_name = (name or "").strip()[:60]
    if not clean_name:
        raise ValueError("Contact name is required")
    existing = find_contact(db, clean_name)
    merged_aliases = aliases.strip() or default_aliases_for(clean_name)
    clean_phone = re.sub(r"[^\d+]", "", phone or "") or None
    clean_email = (email or "").strip() or None

    if existing:
        if clean_phone:
            existing.phone = clean_phone
        if clean_email:
            existing.email = clean_email
        if merged_aliases:
            old_set = {a.strip() for a in (existing.aliases or "").split(",") if a.strip()}
            old_set.update(a.strip() for a in merged_aliases.split(",") if a.strip())
            existing.aliases = ",".join(sorted(old_set))
        db.commit()
        db.refresh(existing)
        return existing

    row = Contact(
        id=f"cnt_{uuid.uuid4().hex[:10]}",
        name=clean_name,
        aliases=merged_aliases,
        phone=clean_phone,
        email=clean_email,
        relation=relation or "family",
        created_at=now_ist_iso(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def find_contact(db: Session, query_name: str) -> Optional[Contact]:
    """Match a spoken name against saved contacts + Indian family alias groups."""
    q_norm = _normalize_token(query_name)
    if not q_norm:
        return None
    q_expanded = _expand_aliases(query_name)

    contacts = db.query(Contact).all()
    for c in contacts:
        c_terms = {_normalize_token(c.name)}
        for a in (c.aliases or "").split(","):
            if a.strip():
                c_terms.add(_normalize_token(a))
        c_terms.update(_expand_aliases(c.name))
        if q_norm in c_terms or (q_expanded & c_terms):
            return c

    # Soft substring fallback for partial names (e.g. "Rohan Sharma" vs "Rohan")
    for c in contacts:
        cn = _normalize_token(c.name)
        if len(cn) >= 3 and len(q_norm) >= 3 and (cn in q_norm or q_norm in cn):
            return c
    return None


def _extract_phone_from_text(text: str) -> Optional[str]:
    m = _PHONE_DIGITS_RE.search(text or "")
    if not m:
        return None
    digits = m.group(1) or m.group(2)
    if len(digits) == 10:
        return f"+91{digits}"
    return f"+{digits}" if not digits.startswith("+") else digits


def _normalize_tel_for_wa(phone: str | None) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 10:
        return f"91{digits}"
    return digits


# ---------------------------------------------------------------------------
# Fast, accurate Devanagari + Hinglish + English Personal Assistant Classifier
# ---------------------------------------------------------------------------

_CALL_PATTERNS = (
    # English / Hinglish: "call mamma", "call mumma right now", "ring rohan", "dial 9876543210"
    re.compile(r"^(?:hey\s+pakka[,:\s]+|ok\s+pakka[,:\s]+|pakka[,:\s]+|please\s+|can\s+you\s+|plz\s+)?(?:call|ring|dial|phone|फोन|कॉल)\s+(?:to\s+)?([a-zA-Z\u0900-\u0D7F0-9+\s]{2,28}?)(?:\s+(?:right\s+now|now|abhi|please|pls|plz|ko|करो|कर\s*दो|लगाओ|लगा\s*दो))?[.!?।]*$", re.IGNORECASE),
    # Hindi/Hinglish SOV: "mummy ko call karo", "मम्मी को कॉल कर दो", "पापा को फोन लगाओ"
    re.compile(r"(?:^|\b)(?:hey\s+pakka[,:\s]+|pakka[,:\s]+)?([a-zA-Z\u0900-\u0D7F]{2,22})\s+(?:ko|को)\s+(?:call|phone|ring|कॉल|फोन)\s*(?:karo|kar\s*do|kar\s*de|laga\s*do|lagao|करो|कर\s*दो|लगाओ|लगा\s*दो)", re.IGNORECASE),
)

_FUTURE_PROMISE_MARKERS = (
    "karunga", "karungi", "kar lunga", "kar lungi", "baad mein", "kal ", "parso",
    "baje", "shaam", "raat", "subah", "tomorrow", "tonight", "later",
    "करूँगा", "करूंगा", "करूँगी", "करूंगी", "कर लूँगा", "कर लूंगा", "कल ", "परसों", "बजे", "शाम", "रात", "सुबह",
)

_MESSAGE_PATTERNS = (
    re.compile(r"^(?:hey\s+pakka[,:\s]+|pakka[,:\s]+|please\s+)?(?:whatsapp|message|msg|text|dm|मैसेज|व्हाट्सएप)\s+(?:to\s+)?([a-zA-Z\u0900-\u0D7F]{2,22})\s+(?:that|saying|ki|कि|ko)?\s*(.+)$", re.IGNORECASE),
    re.compile(r"([a-zA-Z\u0900-\u0D7F]{2,22})\s+(?:ko|को)\s+(?:whatsapp|message|msg|text|मैसेज)\s*(?:kar\s*do|karo|bhej\s*do|कर\s*दो|भेज\s*दो|करो)?\s*(?:ki|कि|that|:)?\s*(.*)$", re.IGNORECASE),
)

_NOTE_PATTERNS = (
    re.compile(r"^(?:hey\s+pakka[,:\s]+|pakka[,:\s]+)?(?:note(?:\s+down|\s+this)?|save\s+(?:a\s+)?note|remember(?:\s+that)?|yaad\s+rakh(?:na|o)?|नोट\s*(?:करो|लिखो|कर\s*दो)|याद\s+रखना)\s*[:,\-–]?\s*(.+)$", re.IGNORECASE),
)

_SEARCH_PATTERNS = (
    re.compile(r"^(?:hey\s+pakka[,:\s]+|pakka[,:\s]+)?(?:search|google|look\s+up|find\s+out(?:\s+about)?|सर्च\s*(?:करो|कर\s*दो))\s+(?:for\s+|about\s+)?(.+)$", re.IGNORECASE),
)

_PROMISE_ACTION_GUARD_RE = re.compile(
    r"\b(?:i\s+will|i'll|we\s+will|we'll|let'?s|remind\s+me|schedule|watch\s+.+\s+with|book\s+me|pakadni|dekhni|dekhunga|dekhungi|jaunga|jaungi|milte\s+hain|chalenge|plan\s+to)\b",
    re.IGNORECASE,
)

_PREP_DOC_GUARD_VERBS = (
    "prep", "prepare", "guide", "document", "brief", "doc", "taiyari", "तैयारी", "तैयार", "बना दो", "बना दे",
)
_PREP_DOC_GUARD_TOPICS = ("interview", "इंटरव्यू", "bill", "passport", "visa", "tax", "itr", "exam", "rent")

_MARK_DONE_RE = re.compile(
    r"(?:\b(?:i(?:'ve|\s+have)?\s+(?:done|finished|completed)|already\s+(?:done|finished|completed)|mark\s+.{1,50}\s+(?:as\s+)?(?:done|complete|completed)|check\s+off|completed\s+the|finished\s+the)\b)|"
    r"(?:\b(?:maine|mein\s+ne)\b.{0,80}\b(?:kar\s+(?:liya|diya|liye|diye|chuka|chuki)|khatam|finish|complete|ho\s+gaya|ho\s+gayi|check\s+kar)\b)|"
    r"(?:\b(?:khatam\s+kar\s+diya|kar\s+diya\s+tha|kar\s+liya\s+tha|check\s+kar\s+(?:do|lo)|complete\s+ho\s+gaya|done\s+with)\b)|"
    r"(?:(?:मैंने|मैने).{0,90}(?:कर\s*दिया|कर\s*लिया|खत्म|ख़त्म|पूरा|check\s*कर))|"
    r"(?:(?:खत्म|ख़त्म|पूरा)\s*(?:कर\s*दिया|हो\s*गया|हो\s*गई))|"
    r"(?:(?:check|टिक|मार्क)\s*कर\s*(?:दो|लो|दे)\s*(?:कि\s*)?(?:मैंने|हो\s*गया|कर\s*दिया))",
    re.IGNORECASE,
)

_UNIVERSAL_DOMAIN_RULES: List[tuple[str, re.Pattern[str]]] = [
    ("trains", re.compile(r"\b(?:trains?|irctc|railways?|pnr|confirmtkt|vande\s+bharat|rajdhani|shatabdi)\b|ट्रेन|रेलवे", re.IGNORECASE)),
    ("flights", re.compile(r"\b(?:flights?|airlines?|airfare|indigo|air\s+india|vistara|akasa)\b|फ्लाइट", re.IGNORECASE)),
    ("nearby_places", re.compile(r"\b(?:restaurants?|cafes?|near\s+me|nearby|zomato|swiggy|pizza|coffee|biryani|clinics?|hospitals?|pharmac(?:y|ies)|atms?|petrol\s+pumps?|hotels?)\b|रेस्टोरेंट|खाना|होटल|अस्पताल", re.IGNORECASE)),
    ("weather", re.compile(r"\b(?:weather|temperature|rain\s+forecast|forecast|mausam|humidity|aqi)\b|मौसम|बारिश", re.IGNORECASE)),
    ("directions", re.compile(r"\b(?:directions?\s+to|route\s+to|distance\s+(?:from|to|between)|how\s+far|navigate\s+to|map\s+of)\b|रास्ता|कहाँ\s+है|दूरी", re.IGNORECASE)),
    ("sports", re.compile(r"\b(?:score|scores|match|ipl|cricket|football|standings|points\s+table)\b|स्कोर|मैच|क्रिकेट", re.IGNORECASE)),
    ("movie_timings", re.compile(r"\b(?:movies?|films?|showtimes?|show\s+timings?|movie\s+timings?|where\s+to\s+watch|theat(?:re|er)s?|cinemas?|bookmyshow|pvr|inox|cinepolis|imax|multiplex|screenings?|tickets?\s+available|shows?\s+(?:available|timings?|near|today|list|at))\b|मूवी|फिल्म|शो\s*टाइम|सिनेमा|कहाँ\s+देख|कहां\s+देख|कौन\s*स[ाेी]\s+show\b|show\s+(?:है|हैं)\s*available", re.IGNORECASE)),
    ("shopping", re.compile(r"\b(?:prices?|rates?|cost\s+of|amazon|flipkart|best\s+(?:laptop|phone|mobile|earbuds|headphones|watch|shoes|tv|tablet)|gold\s+rate|silver\s+rate|petrol\s+price|under\s+\d+)\b|कीमत|भाव|सस्ता", re.IGNORECASE)),
    ("media", re.compile(r"\b(?:youtube|trailer|song|songs|music|lyrics|video|podcast)\b|गाना|वीडियो|ट्रेलर", re.IGNORECASE)),
]

_UNIVERSAL_TRIGGER_RE = re.compile(
    r"(?:^(?:hey\s+pakka[,:\s]+|ok\s+pakka[,:\s]+|pakka[,:\s]+|please\s+|can\s+you\s+|could\s+you\s+|plz\s+)?(?:find|check|show|get|tell\s+me|give\s+me|suggest|recommend|compare|convert|calculate|define|explain|what(?:'s|\s+is|\s+are)|who(?:'s|\s+is)|where(?:'s|\s+is|\s+can\s+i|\s+to\s+watch)|when(?:'s|\s+is)|which\s+(?:show|movie|film|train|flight)|how\s+(?:to|do|much|many|long|is)|latest|best)\b)|"
    r"\b(?:where\s+to\s+watch|cost|fare|fares|ticket|tickets|available|kitna|kitni|kitne|batao|bata\s+do|bataiye|dhundo|dhundh\s+do|khojo|pata\s+karo|check\s+karo|dikhao|show\s+timings?|movie\s+timings?|ke\s+timings?|ka\s+rate|ki\s+keemat|kya\s+hai|kahan\s+hai|kaun\s*s[aei]|show\s+(?:available|है|हैं)|kaise\s+kare|kab\s+hai)\b|"
    r"(?:कितना|कितनी|कितने|कीमत|किराया|बताओ|बता\s*दो|ढूंढो|ढूँढो|खोजो|पता\s*करो|दिखाओ|क्या\s*है|कहाँ\s*है|कहां\s+देख|कहाँ\s+देख|कौन\s*स[ाेी]|कैसे\s*करें|कब\s*है)",
    re.IGNORECASE,
)

_UNIVERSAL_STRIP_RE = re.compile(
    r"^(?:hey\s+pakka[,:\s]+|ok\s+pakka[,:\s]+|pakka[,:\s]+|please\s+|can\s+you\s+|could\s+you\s+|plz\s+)?(?:find|check|show|get|tell\s+me|give\s+me|look\s+up|search(?:\s+for)?)\s+(?:me\s+)?",
    re.IGNORECASE,
)


def _detect_universal_category(text: str) -> Optional[str]:
    for cat, pat in _UNIVERSAL_DOMAIN_RULES:
        if pat.search(text or ""):
            return cat
    return None


def _extract_movie_title(text: str) -> str:
    cleaned = _UNIVERSAL_STRIP_RE.sub("", (text or "").strip())
    cleaned = re.sub(
        r"\b(?:movie|movies|film|films|show|shows|showtime|showtimes|timing|timings|tickets?|theatre|theater|theatres|theaters|cinema|cinemas|near\s+me|nearby|today|tonight|where|to|watch|which|available|is|are|on|the|of|for|in|at|a|an|tell|me|aaj|kal|ke|ka|ki|ko|mein|me|se|kaun|sa|si|hai|hain|batao|bata\s+do|dikhao|check|karo|please|pls|plz)\b|"
        r"मूवी|फिल्म|शो|टाइम|सिनेमा|आज|कल|का|की|के|को|में|से|कौन|सा|सी|है|हैं|मुझे|देखना|देखने|कहाँ|कहां|बताओ|दिखाओ|उपलब्ध",
        " ",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"[?!.,।]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:60]


def _build_universal_deep_links(query: str, category: str) -> List[Dict[str, str]]:
    """Build India-first 1-tap deep links for everyday universal agent queries."""
    clean_q = _UNIVERSAL_STRIP_RE.sub("", (query or "").strip()).strip(" ?!.,।") or (query or "").strip()
    enc_q = urllib.parse.quote_plus(clean_q)
    links: List[Dict[str, str]] = []

    if category == "movie_timings":
        movie_title = _extract_movie_title(clean_q)
        bms_term = urllib.parse.quote_plus(movie_title or clean_q)
        show_term = urllib.parse.quote_plus(f"{movie_title or clean_q} showtimes today")
        links.extend([
            {"type": "link", "label": f"BookMyShow: {(movie_title or 'Movies')[:24]}", "url": f"https://in.bookmyshow.com/explore/movies?q={bms_term}", "meta": "Live showtimes & tickets"},
            {"type": "link", "label": "District / Paytm Movies", "url": f"https://www.district.in/movies?q={bms_term}", "meta": "Nearby cinema shows"},
            {"type": "link", "label": "Google Showtimes", "url": f"https://www.google.com/search?q={show_term}", "meta": "Showtimes near you"},
        ])
    elif category == "trains":
        links.extend([
            {"type": "link", "label": "IRCTC Official", "url": "https://www.irctc.co.in/nget/train-search", "meta": "Book & live availability"},
            {"type": "link", "label": "ConfirmTkt Schedule", "url": f"https://www.confirmtkt.com/trains?q={enc_q}", "meta": "Train timings"},
            {"type": "link", "label": "Google Trains", "url": f"https://www.google.com/search?q={enc_q}", "meta": "Live status & timings"},
        ])
    elif category == "flights":
        links.extend([
            {"type": "link", "label": "Google Flights", "url": f"https://www.google.com/travel/flights?q={enc_q}", "meta": "Compare fares"},
            {"type": "link", "label": "MakeMyTrip Flights", "url": "https://www.makemytrip.com/flights/", "meta": "Indian routes & offers"},
        ])
    elif category == "nearby_places":
        links.append({"type": "link", "label": "Google Maps", "url": f"https://www.google.com/maps/search/{enc_q}", "meta": "Ratings & hours"})
        if re.search(r"restaurant|cafe|pizza|coffee|biryani|food|zomato|swiggy|खाना|रेस्टोरेंट", clean_q, re.IGNORECASE):
            links.append({"type": "link", "label": "Zomato Search", "url": f"https://www.zomato.com/search?q={enc_q}", "meta": "Menus & delivery"})
            links.append({"type": "link", "label": "Swiggy Search", "url": f"https://www.swiggy.com/search?query={enc_q}", "meta": "Order online"})
    elif category == "weather":
        links.append({"type": "link", "label": "Google Weather", "url": f"https://www.google.com/search?q={urllib.parse.quote_plus(clean_q if 'weather' in clean_q.lower() else f'{clean_q} weather')}", "meta": "Live forecast"})
    elif category == "directions":
        links.append({"type": "link", "label": "Open Google Maps", "url": f"https://www.google.com/maps/search/{enc_q}", "meta": "Routes & ETA"})
    elif category == "sports":
        links.append({"type": "link", "label": "Google Live Score", "url": f"https://www.google.com/search?q={enc_q}", "meta": "Live match update"})
        if re.search(r"cricket|ipl|क्रिकेट", clean_q, re.IGNORECASE):
            links.append({"type": "link", "label": "ESPNcricinfo", "url": f"https://www.google.com/search?q=site:espncricinfo.com+{enc_q}", "meta": "Ball-by-ball score"})
    elif category == "shopping":
        links.extend([
            {"type": "link", "label": "Amazon India", "url": f"https://www.amazon.in/s?k={enc_q}", "meta": "Prices & reviews"},
            {"type": "link", "label": "Flipkart", "url": f"https://www.flipkart.com/search?q={enc_q}", "meta": "Compare deals"},
            {"type": "link", "label": "Google Shopping", "url": f"https://www.google.com/search?q={enc_q}", "meta": "All stores"},
        ])
    elif category == "media":
        links.extend([
            {"type": "link", "label": "YouTube Search", "url": f"https://www.youtube.com/results?search_query={enc_q}", "meta": "Play videos & trailers"},
            {"type": "link", "label": "Google Search", "url": f"https://www.google.com/search?q={enc_q}", "meta": "More info"},
        ])
    else:
        links.append({"type": "link", "label": f"Google: {clean_q[:28]}", "url": f"https://www.google.com/search?q={enc_q}", "meta": "Full web results"})

    return links


def _has_city_mention(text: str) -> bool:
    """Detect whether a movie/weather/nearby query already mentions a city or locality."""
    return bool(
        re.search(
            r"\b(?:in|at|near)\s+[a-zA-Z\u0900-\u0D7F]{3,}\b|"
            r"\b(?:bangalore|bengaluru|mumbai|delhi|ncr|noida|gurgaon|gurugram|hyderabad|chennai|kolkata|pune|jaipur|ahmedabad|surat|lucknow|kochi|chandigarh|indore|bhopal|patna|nagpur|coimbatore|indiranagar|koramangala|bandra|andheri|saket|connaught|whitefield)\b|"
            r"(?:दिल्ली|मुंबई|बेंगलुरु|बंगलौर|हैदराबाद|पुणे|चेन्नई|कोलकाता|नोएडा|गुरुग्राम|जयपुर)",
            text or "",
            re.IGNORECASE,
        )
    )


def _synthesize_universal_answer(
    query: str,
    category: str,
    hits: List[Dict[str, str]],
    language_code: str,
    day_context: str = "",
) -> Dict[str, Any]:
    """Use Sarvam 105B grounded strictly in live snippets + full day context (never fabricate live times/prices)."""
    client = None
    if settings.sarvam_api_key:
        try:
            client = get_sarvam_client()
        except RuntimeError:
            client = None
    snippets_text = "\n".join(
        f"- {h['label']}: {h['snippet']}" for h in hits[:4]
    ) or "(No live RSS snippets returned.)"

    if client is not None:
        t0 = time.perf_counter()
        style = (
            "Reply in polite, respectful Hinglish using 'aap' (e.g. 'kijiye', 'dekh sakte hain' — NEVER 'karo'/'tum'/'yaar'; 1-2 short sentences under 125 chars)."
            if language_code == "hi-IN"
            else "Reply in warm, polite, respectful English (1-2 very short spoken sentences, under 125 characters)."
        )
        system_prompt = (
            "You are Mochi, the polite companion inside Pakka (if asked your name, say you are Mochi). "
            "Answer grounded ONLY in the live web snippets below and general knowledge. "
            "CRITICAL: NEVER invent exact live movie showtimes, ticket prices, flight fares, train numbers, "
            "scores, or weather numbers unless explicitly in the snippets. "
            "If live prices/timings aren't in the snippets, point to the 1-tap app links right below! "
            f"{style} "
            "Return STRICT JSON: "
            '{"answer": "under 125 chars", "tips": ["short point 1", "point 2", "point 3"]}'
        )
        user_msg = (
            f"Category: {category}\nUser request: {query}\n\n"
            f"Today's full context:\n{day_context or '(No tasks logged yet.)'}\n\n"
            f"Live web snippets:\n{snippets_text}"
        )
        try:
            resp = client.chat.completions(
                model=settings.sarvam_llm_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_msg},
                ],
                temperature=0.2,
                max_tokens=180,
            )
            raw = resp.choices[0].message.content or ""
            parsed = _parse_json_safely(raw)
            answer = str(parsed.get("answer") or "").strip()
            tips = [str(t).strip()[:160] for t in (parsed.get("tips") or []) if str(t).strip()][:4]
            latency = int((time.perf_counter() - t0) * 1000)
            log_telemetry("universal", settings.sarvam_llm_model, category, latency, "ok", f"{len(hits)} hits")
            if answer:
                if language_code not in ("en-IN", "hi-IN"):
                    answer = translate_text(answer, target_language_code=language_code)["translated_text"]
                return {"answer": answer, "tips": tips}
        except UPSTREAM_ERRORS as exc:
            log_telemetry("universal", settings.sarvam_llm_model, category, int((time.perf_counter() - t0) * 1000), "degraded", str(exc)[:120])

    # Crisp offline / fallback summary (never fabricates live times!)
    label_map = {
        "movie_timings": "showtimes & cinema links",
        "trains": "IRCTC & train timing links",
        "flights": "flight comparison links",
        "nearby_places": "Maps & nearby place links",
        "weather": "live weather link",
        "directions": "Google Maps directions",
        "sports": "live score links",
        "shopping": "price comparison links",
        "media": "YouTube & media links",
    }
    what = label_map.get(category, "live search links")
    if hits:
        first_title = hits[0]["label"][:75]
        answer = (
            f"Live check ke anusaar '{first_title}' mila hai — exact details ke liye kripya neeche {what} tap kijiye."
            if language_code == "hi-IN"
            else f"Here's what came up: '{first_title}'. Please tap the {what} right below for real-time details."
        )
    else:
        answer = (
            f"Exact live data abhi fetch nahi hua, par maine {what} ready kar diye hain — kripya neeche tap kijiye."
            if language_code == "hi-IN"
            else f"I couldn't fetch live timings directly, so I put the {what} right below — please tap to view live."
        )
    if language_code not in ("en-IN", "hi-IN"):
        answer = translate_text(answer, target_language_code=language_code)["translated_text"]
    tips = [h["snippet"][:140] for h in hits[:3]] or ["Tap the direct app links below for real-time timings, prices, and availability."]
    return {"answer": answer, "tips": tips}

_SCHEDULE_Q_RE = re.compile(
    r"(?:what(?:'s|\s+is|\s+do\s+i\s+have)\s+(?:upcoming|next|on\s+my\s+calendar|scheduled|today|tomorrow|this\s+(?:morning|afternoon|evening|tonight)|tonight))|"
    r"(?:when\s+am\s+i\s+free|free\s+(?:slots?|time)\s+(?:today|tomorrow|kal|aaj))|"
    r"(?:(?:next|agla|agli)\s+(?:mera|meri|kya|kaun\s*sa|kaam|plan|event|schedule|task|मेरा|मेरी|कौन\s*सा|क्या|काम))|"
    r"(?:(?:ab|अब|aage|आगे)\s+(?:kya|क्या)\s+(?:karna|करना|hai|है))|"
    r"(?:(?:mera|meri|aaj|kal|calendar|मेरा|मेरी|आज|कल)\s+(?:mein|me|में)?\s*(?:kya|next|agla|agli|क्या|कौन\s*सा)\s*(?:kaam|hai|scheduled|event|काम|है)?)|"
    r"(?:(?:subah|dopahar|shaam|raat|morning|afternoon|evening|tonight|night|सुबह|दोपहर|शाम|रात)\s*(?:ko|mein|me|को|में)?\s*(?:kya|koi|क्या|कोई)\s*(?:kaam|hai|scheduled|plan|karna|काम|है|प्लान)?)",
    re.IGNORECASE,
)


def is_schedule_question(text: str) -> bool:
    clean = (text or "").strip()
    if not clean:
        return False
    # Never hijack live ticket/flight/train/movie price lookups as calendar Q&A
    if re.search(r"\b(?:flight|flights|train|trains|movie|movies|show|ticket|tickets|cost|fare|price|weather|mausam|hotel|restaurant)\b|फ्लाइट|ट्रेन|मूवी|मौसम|किराया", clean, re.IGNORECASE):
        return False
    return bool(_SCHEDULE_Q_RE.search(clean))


def _trim_for_speech(text: str, max_chars: int = 140) -> str:
    """Keep Bulbul TTS concise so audio comes back ~2x faster (~1s instead of 2.5s)."""
    s = re.sub(r"\s+", " ", (text or "").strip())
    if len(s) <= max_chars:
        return s
    cut = s[:max_chars]
    for sep in (". ", "! ", "? ", " — ", ", "):
        idx = cut.rfind(sep)
        if idx >= 45:
            return cut[: idx + 1].strip()
    return cut.rsplit(" ", 1)[0].strip()


def _match_open_commitments_to_complete(raw_text: str, open_rows: List[Commitment]) -> List[Commitment]:
    """
    Match spoken completion statements ("I finished calling Mamma", "maine go out aur mother return khatam kar diya")
    against ALL open commitments using Sarvam 105B (fuzzy STT resilient!) + fast token fallback.
    """
    if not open_rows:
        return []
    client = None
    if settings.sarvam_api_key:
        try:
            client = get_sarvam_client()
        except RuntimeError:
            client = None
    if client is not None:
        t0 = time.perf_counter()
        listing = "\n".join(
            f"- id={c.id} | title={c.title} | time={c.due_iso or 'anytime'} | with={c.counterparty or '-'}"
            for c in open_rows[:25]
        )
        prompt = (
            "The user says they COMPLETED one or more tasks. STT may contain Hindi/English typos "
            "(e.g. 'go out' for 'GoSome', 'mother' for 'Mamma', '12:30 call').\n"
            f"User said: {raw_text}\n\n"
            f"Open tasks:\n{listing}\n\n"
            'Return STRICT JSON ONLY: {"completed_ids": ["cmt_..."]}. '
            "Only include tasks clearly mentioned as finished. Return [] if none match."
        )
        try:
            resp = client.chat.completions(
                model=settings.sarvam_llm_model,
                messages=[
                    {"role": "system", "content": "Match completed tasks accurately. Return STRICT JSON only."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.0,
                max_tokens=120,
            )
            parsed = _parse_json_safely(resp.choices[0].message.content or "")
            ids = {str(x).strip() for x in (parsed.get("completed_ids") or [])}
            log_telemetry("sarvam_105b", settings.sarvam_llm_model, "mark_done_match", int((time.perf_counter() - t0) * 1000), "ok", f"{len(ids)} matched")
            matched = [c for c in open_rows if c.id in ids]
            if matched:
                return matched
        except UPSTREAM_ERRORS as exc:
            log_telemetry("sarvam_105b", settings.sarvam_llm_model, "mark_done_match", int((time.perf_counter() - t0) * 1000), "degraded", str(exc)[:100])

    # Fast offline / fuzzy token fallback (handles English, Hinglish & Hindi family aliases!)
    low = (raw_text or "").lower()
    raw_words = set(re.findall(r"[a-zA-Z0-9\u0900-\u0D7F]+", low))
    # Expand Hindi/family aliases (e.g. "मम्मी" <-> "mamma")
    expanded = set(raw_words)
    for grp in _ALIAS_GROUPS:
        norm_grp = {_normalize_token(g) for g in grp}
        if expanded & norm_grp:
            expanded.update(norm_grp)
    # Remove ultra-common noise words
    noise = {
        "the", "and", "for", "with", "today", "aaj", "maine", "done", "finished", "completed",
        "mark", "check", "kar", "diya", "liya", "tha", "thi", "khatam", "ho", "gaya", "gayi",
        "hai", "ko", "ki", "ka", "ke", "mein", "me", "sab", "ye", "वो", "मैंने", "आज", "को",
        "कर", "दिया", "लिया", "था", "खत्म", "ख़त्म", "चेक", "सब", "है", "हैं", "भी", "तो",
    }
    expanded -= noise

    matched: List[Commitment] = []
    for c in open_rows:
        t_words = {
            w for w in re.findall(r"[a-zA-Z0-9\u0900-\u0D7F]+", (c.title or "").lower())
            if len(w) >= 3 and w not in noise
        }
        if not t_words:
            continue
        overlap = expanded & t_words
        if len(overlap) >= 2 or (len(overlap) == 1 and any(len(w) >= 4 for w in overlap)):
            matched.append(c)
        elif c.due_iso:
            hhmm = c.due_iso[11:16]
            if hhmm in low and len(overlap) >= 1:
                matched.append(c)
    return matched


def detect_direct_command(text: str) -> Optional[Dict[str, Any]]:
    """
    Detect immediate, executable Personal Assistant commands in English, Hinglish, or Devanagari:
      - Call someone right now ("Call Mamma", "मम्मी को कॉल करो")
      - Message / WhatsApp someone ("WhatsApp Rohan I'm 10 min late")
      - Save a quick note ("Note down gate code 4419", "याद रखना wifi 1234")
      - Live web search ("Search passport renewal docs")
    Never hijacks future-tense promises like "Call करूँगा मम्मी को शाम 6 बजे"!
    """
    clean = (text or "").strip()
    if not clean:
        return None
    low = clean.lower()

    # 0. Direct Completion command ("I finished X", "Maine X khatam kar diya", "check kar do ki maine kar diya hai")
    if not any(fp in low for fp in ("karunga", "karungi", "kar lunga", "kar lungi", "करूँगा", "करूंगा", "करूँगी", "करूंगी", "kal ", "tomorrow", "कल ")):
        if _MARK_DONE_RE.search(clean):
            return {"intent": "mark_done", "raw": clean}

    # 1. Explicit Note command
    for pat in _NOTE_PATTERNS:
        m = pat.match(clean)
        if m and m.group(1).strip():
            return {"intent": "save_note", "content": m.group(1).strip()}

    # 2. Explicit Search command
    for pat in _SEARCH_PATTERNS:
        m = pat.match(clean)
        if m and m.group(1).strip():
            return {"intent": "search", "query": m.group(1).strip()}

    # 3. Direct Message / WhatsApp command (unless it's a future promise)
    if not any(fp in low for fp in _FUTURE_PROMISE_MARKERS):
        for pat in _MESSAGE_PATTERNS:
            m = pat.search(clean)
            if m:
                target = m.group(1).strip()
                msg_body = (m.group(2) or "").strip()
                if target.lower() not in ("me", "mera", "meri", "karo", "do"):
                    return {"intent": "message", "target": target, "body": msg_body}

    # 4. Direct Call command (skip future-tense promises like "Call करूँगा मम्मी को")
    if not any(fp in low for fp in _FUTURE_PROMISE_MARKERS):
        for pat in _CALL_PATTERNS:
            m = pat.search(clean)
            if m:
                target = m.group(1).strip()
                if target.lower() not in ("it", "this", "that", "me", "back", "aaj", "kal", "kya"):
                    return {"intent": "call", "target": target}

    # 5. Universal Agent (movie timings, trains, flights, weather, nearby food, prices, live Q&A)
    #    Strictly guard against hijacking schedule questions, prep-doc requests, or future promises!
    if is_schedule_question(clean):
        return None
    if any(v in low for v in _PREP_DOC_GUARD_VERBS) and any(t in low for t in _PREP_DOC_GUARD_TOPICS):
        return None
    if any(fp in low for fp in _FUTURE_PROMISE_MARKERS) or _PROMISE_ACTION_GUARD_RE.search(clean):
        return None

    u_cat = _detect_universal_category(clean)
    if u_cat is not None:
        # Avoid hijacking bare nouns unless user asks to look it up or it's an obvious lookup phrase
        if (
            u_cat == "movie_timings"
            and re.search(r"\b(?:where\s+to\s+watch|showtimes?|timings?|available|tickets?|shows?)\b|कहाँ\s+देख|कहां\s+देख|कौन\s*स[ाेी]\s+show", clean, re.IGNORECASE)
        ) or (
            u_cat in ("flights", "trains", "shopping")
            and re.search(r"\b(?:cost|fare|fares|ticket|tickets|price|rate|available|kitna|kitni|from\s+\w+|to\s+\w+)\b|कितना|कितनी|कीमत|किराया|से\s+", clean, re.IGNORECASE)
        ) or _UNIVERSAL_TRIGGER_RE.search(clean) or re.search(
            r"\b(?:timings?|showtimes?|available|weather|forecast|mausam|score|price|rate|near\s+\w+|nearby|directions?|route|distance|under\s+\d+|next\s+(?:train|flight|bus|metro)|(?:trains?|flights?)\s+from\s+\w+)\b|मौसम|स्कोर|कीमत|भाव",
            clean,
            re.IGNORECASE,
        ):
            return {"intent": "universal", "category": u_cat, "query": clean}
    elif _UNIVERSAL_TRIGGER_RE.search(clean) and len(clean.split()) >= 3:
        return {"intent": "universal", "category": "universal_agent", "query": clean}

    return None


def _display_name_for_target(target: str) -> str:
    norm = _normalize_token(target)
    if norm in {_normalize_token(x) for x in _ALIAS_GROUPS[0]}:
        return "Mamma"
    if norm in {_normalize_token(x) for x in _ALIAS_GROUPS[1]}:
        return "Papa"
    return target.strip().title()


def execute_personal_action(
    db: Session,
    cmd: Dict[str, Any],
    raw_text: str,
    language_code: str = "hi-IN",
    utterance_id: str | None = None,
) -> Dict[str, Any]:
    """
    Execute a direct Personal Assistant action safely with 1-tap clickable links
    (never auto-dials or auto-sends without user tap!).
    """
    intent = cmd.get("intent")
    actions: List[Dict[str, Any]] = []
    answer = ""
    missing_contact: Optional[Dict[str, str]] = None
    saved_note: Optional[Dict[str, Any]] = None
    completed_commitments: List[Dict[str, Any]] = []
    research_pack = None

    if intent == "mark_done":
        open_rows = (
            db.query(Commitment)
            .filter(Commitment.status.in_(["scheduled", "soft_maybe", "circuit_broken"]))
            .order_by(Commitment.due_iso.asc())
            .all()
        )
        matched = _match_open_commitments_to_complete(raw_text, open_rows)
        if matched:
            ts = now_ist_iso()
            for c in matched:
                c.status = "completed"
                c.completed_at = ts
                c.collision_with_id = None
                completed_commitments.append({"id": c.id, "title": c.title, "due_iso": c.due_iso})
            db.commit()
            names = ", ".join(c.title[:32] for c in matched[:3])
            extra = f" (+{len(matched) - 3} more)" if len(matched) > 3 else ""
            answer = (
                f"Ji, check kar diya hai: {names}{extra}."
                if language_code == "hi-IN"
                else f"Done! I've checked off: {names}{extra}."
            )
        else:
            sample = ", ".join(c.title[:28] for c in open_rows[:3])
            answer = (
                f"Kripya bataiye kaunsa task complete mark karoon? Open list: {sample or 'abhi koi open task nahi hai'}."
                if language_code == "hi-IN"
                else f"Could you let me know which task to mark done? Open right now: {sample or 'none'}."
            )

    elif intent == "call":
        raw_target = str(cmd.get("target") or "").strip()
        inline_phone = _extract_phone_from_text(raw_text)
        contact = find_contact(db, raw_target)
        display_name = contact.name if contact else _display_name_for_target(raw_target)
        phone = (contact.phone if contact and contact.phone else None) or inline_phone

        if phone:
            wa_digits = _normalize_tel_for_wa(phone)
            actions.append({"type": "call", "label": f"Call {display_name}", "url": f"tel:{phone}", "meta": phone})
            if wa_digits:
                actions.append(
                    {
                        "type": "whatsapp",
                        "label": f"WhatsApp {display_name}",
                        "url": f"https://wa.me/{wa_digits}",
                        "meta": phone,
                    }
                )
            answer = (
                f"Ji, {display_name} ko call ready hai ({phone}) — kripya neeche Call tap kijiye."
                if language_code == "hi-IN"
                else f"Ready to call {display_name} ({phone}) — please tap Call below."
            )
        else:
            missing_contact = {"name": display_name, "relation": "family" if display_name in ("Mamma", "Papa") else "friend"}
            answer = (
                f"Mere paas {display_name} ka number saved nahi hai. Kripya number bata dijiye ya neeche save kar dijiye — aage se seedha Call khol dunga."
                if language_code == "hi-IN"
                else f"I don't have {display_name}'s number saved yet. Please share it or add it below so I can dial them right away."
            )
            set_pending_slot(
                slot_type="phone",
                original_query=raw_text,
                original_intent="call",
                prompt_text=answer,
                meta={"contact_name": display_name, "relation": missing_contact["relation"]},
            )

    elif intent == "message":
        raw_target = str(cmd.get("target") or "").strip()
        body = str(cmd.get("body") or "").strip()
        contact = find_contact(db, raw_target)
        display_name = contact.name if contact else _display_name_for_target(raw_target)
        phone = contact.phone if contact else None
        if body and language_code not in ("en-IN", "hi-IN"):
            body = translate_text(body, target_language_code=language_code)["translated_text"]
        draft = body or (f"Hi {display_name}!" if language_code != "hi-IN" else f"Hey {display_name}!")
        wa_digits = _normalize_tel_for_wa(phone)
        wa_url = f"https://wa.me/{wa_digits}?text={urllib.parse.quote(draft)}" if wa_digits else f"https://wa.me/?text={urllib.parse.quote(draft)}"
        actions.append({"type": "whatsapp", "label": f"Send to {display_name} (WA)", "url": wa_url, "meta": draft[:60]})
        if phone:
            actions.append({"type": "call", "label": f"Call {display_name}", "url": f"tel:{phone}", "meta": phone})
        else:
            missing_contact = {"name": display_name, "relation": "friend"}
        answer = (
            f"{display_name} ke liye WhatsApp message ready hai: \"{draft}\" — tap to send!"
            if language_code == "hi-IN"
            else f"WhatsApp draft ready for {display_name}: \"{draft}\" — tap to send!"
        )

    elif intent == "save_note":
        content = str(cmd.get("content") or raw_text).strip()
        title = content[:56].rstrip(".,;:!? ")
        note = save_note_dedup(db, title=title, content=content, category="reference", utterance_id=utterance_id)
        saved_note = {
            "id": note.id,
            "title": note.title,
            "content": note.content,
            "category": note.category,
            "created_at": note.created_at,
        }
        answer = (
            f"Ji, note save kar diya hai: \"{content[:80]}\""
            if language_code == "hi-IN"
            else f"Saved your note: \"{content[:80]}\""
        )

    elif intent == "search":
        q = _clean_search_query(str(cmd.get("query") or raw_text), is_interview=False)
        hits = _search_web_snippets(q, max_results=4)
        for h in hits:
            actions.append({"type": "link", "label": h["label"][:44], "url": h["url"], "meta": h["snippet"][:80]})
        answer = (
            f"'{q}' ke liye {len(hits)} live results mil gaye hain — kripya neeche dekh lijiye."
            if hits
            else f"No live results found for '{q}' right now — please tap Google search below."
        )
        if not hits:
            actions.append(
                {
                    "type": "link",
                    "label": f"Google: {q[:28]}",
                    "url": f"https://www.google.com/search?q={urllib.parse.quote(q)}",
                    "meta": "",
                }
            )
        research_pack = {
            "category": "web_search",
            "summary": answer,
            "checklist": [h["snippet"][:120] for h in hits[:3]] or ["Open the search link above."],
            "docs_needed": [],
            "links": [{"label": h["label"], "url": h["url"]} for h in hits[:3]],
            "amount_inr": None,
            "upi_link": None,
            "mailto_link": "",
            "safety_note": f"Live web results for '{q}'.",
        }

    elif intent == "universal":
        category = str(cmd.get("category") or "universal_agent")
        raw_q = str(cmd.get("query") or raw_text).strip()
        deep_links = _build_universal_deep_links(raw_q, category)
        search_q = (
            f"{_extract_movie_title(raw_q) or raw_q} movie showtimes India"
            if category == "movie_timings"
            else _clean_search_query(raw_q, is_interview=False)
        )
        # Fast path: skip slow RSS fetch on transactional lookup categories where official deep links are instant
        skip_rss = category in ("flights", "trains", "directions", "weather")
        hits = [] if skip_rss else _search_web_snippets(search_q, max_results=3, allow_ddg=False, rss_timeout=1.8)
        day_ctx = build_day_context(db)
        synth = _synthesize_universal_answer(
            raw_q,
            category,
            hits,
            language_code=language_code,
            day_context=day_ctx,
        )
        answer = synth["answer"]

        # Smooth multi-turn follow-up: ask for the city once if missing so replying "Bangalore" updates links instantly!
        if category in ("movie_timings", "weather", "nearby_places") and not _has_city_mention(raw_q):
            follow_q = (
                "Kripya apne city ka naam bata dijiye, main exact local links nikaal dunga."
                if language_code == "hi-IN"
                else "Which city are you in? Please share the city name and I'll narrow it down."
            )
            if follow_q.lower() not in answer.lower() and "city" not in answer.lower():
                answer = f"{answer} {follow_q}"
            set_pending_slot(
                slot_type="city",
                original_query=raw_q,
                original_intent="universal",
                prompt_text=follow_q,
                meta={"category": category, "movie_title": _extract_movie_title(raw_q) if category == "movie_timings" else ""},
            )
        else:
            clear_pending_slot()

        seen_urls: set[str] = set()
        for dl in deep_links[:3]:
            actions.append(dl)
            seen_urls.add(dl["url"])
        for h in hits[:2]:
            if h["url"] not in seen_urls:
                actions.append({"type": "link", "label": h["label"][:44], "url": h["url"], "meta": h["snippet"][:80]})
                seen_urls.add(h["url"])

        pack_links = [{"label": a["label"], "url": a["url"]} for a in actions]
        research_pack = {
            "category": category,
            "summary": answer,
            "checklist": synth["tips"],
            "docs_needed": [],
            "links": pack_links,
            "amount_inr": None,
            "upi_link": None,
            "mailto_link": "",
            "safety_note": "Pakka never fabricates live showtimes, fares, or prices — tap the official links for real-time updates.",
            "web_sources_count": len(hits),
        }

    record_turn("user", raw_text, intent=str(intent or ""))
    record_turn("assistant", answer, intent=str(intent or ""))

    tts = synthesize_speech(_trim_for_speech(answer, max_chars=135), language_code=language_code)
    return {
        "question": raw_text,
        "answer": answer,
        "intent": intent,
        "actions": actions,
        "missing_contact": missing_contact,
        "saved_note": saved_note,
        "completed_commitments": completed_commitments,
        "today_free_slots": [],
        "tomorrow_free_slots": [],
        "audio_base64": tts.get("audio_base64"),
        "audio_format": tts.get("format", "mp3"),
        "research_pack": research_pack,
    }


def save_note_dedup(
    db: Session,
    title: str,
    content: str,
    category: str = "general",
    utterance_id: str | None = None,
) -> Note:
    """Save a Note while preventing duplicate identical entries."""
    clean_title = (title or content[:56]).strip()
    clean_content = (content or clean_title).strip()
    existing = (
        db.query(Note)
        .filter(Note.content == clean_content)
        .first()
    )
    if existing:
        return existing
    row = Note(
        id=f"note_{uuid.uuid4().hex[:10]}",
        utterance_id=utterance_id,
        title=clean_title,
        content=clean_content,
        category=category or "general",
        created_at=now_ist_iso(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row
