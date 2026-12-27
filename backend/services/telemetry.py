from __future__ import annotations

import uuid
from typing import Any, Dict, List

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.config import SARVAM_PRODUCTS_CATALOG
from backend.db import SessionLocal, TelemetryEvent, now_ist_iso
from backend.services.errors import DB_ERRORS


def log_telemetry(
    product: str,
    model: str,
    operation: str,
    latency_ms: int,
    status: str = "ok",
    detail: str = "",
) -> None:
    db = SessionLocal()
    try:
        ev = TelemetryEvent(
            id=f"tel_{uuid.uuid4().hex[:10]}",
            timestamp_ist=now_ist_iso(),
            product=product,
            model=model,
            operation=operation,
            latency_ms=int(latency_ms),
            status=status,
            detail=(detail or "")[:400],
        )
        db.add(ev)
        db.commit()
    except DB_ERRORS:
        db.rollback()
    finally:
        db.close()


def get_telemetry_summary(db: Session) -> Dict[str, Any]:
    rows = (
        db.query(
            TelemetryEvent.product,
            func.count(TelemetryEvent.id),
            func.avg(TelemetryEvent.latency_ms),
        )
        .group_by(TelemetryEvent.product)
        .all()
    )
    stats_by_product: Dict[str, Dict[str, Any]] = {
        row[0]: {"calls": int(row[1]), "avg_latency_ms": round(float(row[2] or 0), 1)}
        for row in rows
    }

    last_status_rows = (
        db.query(TelemetryEvent)
        .order_by(TelemetryEvent.timestamp_ist.desc())
        .all()
    )
    last_status: Dict[str, str] = {}
    last_model: Dict[str, str] = {}
    for idx, ev in enumerate(last_status_rows):
        if ev.product not in last_status:
            last_status[ev.product] = ev.status
            last_model[ev.product] = ev.model
        if idx >= 25 and len(last_status) >= len(SARVAM_PRODUCTS_CATALOG):
            break

    products: List[Dict[str, Any]] = []
    for item in SARVAM_PRODUCTS_CATALOG:
        pid = item["id"]
        st = stats_by_product.get(pid, {"calls": 0, "avg_latency_ms": 0.0})
        products.append(
            {
                **item,
                "calls": st["calls"],
                "avg_latency_ms": st["avg_latency_ms"],
                "last_status": last_status.get(pid, "ready"),
                "last_model": last_model.get(pid, ""),
            }
        )

    total_calls = sum(p["calls"] for p in products)
    active_products = sum(1 for p in products if p["calls"] > 0)

    recent = [
        {
            "id": ev.id,
            "timestamp_ist": ev.timestamp_ist,
            "product": ev.product,
            "model": ev.model,
            "operation": ev.operation,
            "latency_ms": ev.latency_ms,
            "status": ev.status,
            "detail": ev.detail,
        }
        for ev in last_status_rows[:25]
    ]

    return {
        "total_calls": total_calls,
        "active_products": active_products,
        "total_products": len(SARVAM_PRODUCTS_CATALOG),
        "products": products,
        "recent_events": recent,
    }
