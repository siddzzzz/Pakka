from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from fastapi import HTTPException, Request

from backend.config import settings
from backend.db import now_ist

_LOCK = threading.Lock()
_IP_HITS: Dict[str, Deque[float]] = defaultdict(deque)
_DAILY_DAY: str = ""
_DAILY_COUNT: int = 0


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for") or ""
    if fwd:
        return fwd.split(",")[0].strip()
    cf = request.headers.get("cf-connecting-ip") or ""
    if cf:
        return cf.strip()
    return (request.client.host if request.client else "unknown") or "unknown"


def _roll_day_locked() -> str:
    global _DAILY_DAY, _DAILY_COUNT
    today = now_ist().strftime("%Y-%m-%d")
    if _DAILY_DAY != today:
        _DAILY_DAY = today
        _DAILY_COUNT = 0
    return today


def check_and_record_paid_call(request: Request, units: int = 1) -> Tuple[int, int]:
    """
    Enforce per-IP sliding-window rate limit (1 min) and daily global paid-call cap
    when `PAKKA_ENABLE_CREDIT_GUARD=true`. Raises HTTP 429 on limit exceeded.
    """
    global _DAILY_COUNT
    if not settings.pakka_enable_credit_guard:
        return (0, settings.pakka_daily_paid_limit)

    now = time.monotonic()
    ip = _client_ip(request)
    per_min_limit = max(1, int(settings.pakka_rate_limit_per_min))
    daily_limit = max(1, int(settings.pakka_daily_paid_limit))

    with _LOCK:
        _roll_day_locked()
        if _DAILY_COUNT + units > daily_limit:
            raise HTTPException(
                status_code=429,
                detail=(
                    f"Daily safety limit reached ({daily_limit} paid calls/day). "
                    "Use the free Instant Demo or try again after midnight IST."
                ),
            )

        bucket = _IP_HITS[ip]
        cutoff = now - 60.0
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        if len(bucket) + units > per_min_limit:
            raise HTTPException(
                status_code=429,
                detail=f"Slow down — limit is {per_min_limit} AI requests per minute. Try again in a few seconds.",
            )
        for _ in range(units):
            bucket.append(now)
        _DAILY_COUNT += units
        return (_DAILY_COUNT, daily_limit)


def get_usage_snapshot(request: Request | None = None) -> dict:
    now = time.monotonic()
    with _LOCK:
        day = _roll_day_locked()
        ip_last_min = 0
        if request is not None:
            ip = _client_ip(request)
            bucket = _IP_HITS.get(ip)
            if bucket:
                cutoff = now - 60.0
                ip_last_min = sum(1 for ts in bucket if ts >= cutoff)
        return {
            "guard_enabled": bool(settings.pakka_enable_credit_guard),
            "date_ist": day,
            "daily_used": _DAILY_COUNT,
            "daily_limit": int(settings.pakka_daily_paid_limit),
            "daily_remaining": max(0, int(settings.pakka_daily_paid_limit) - _DAILY_COUNT),
            "per_min_used": ip_last_min,
            "per_min_limit": int(settings.pakka_rate_limit_per_min),
        }


def reset_limits_for_tests() -> None:
    global _DAILY_DAY, _DAILY_COUNT
    with _LOCK:
        _IP_HITS.clear()
        _DAILY_DAY = ""
        _DAILY_COUNT = 0
