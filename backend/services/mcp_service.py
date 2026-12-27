from __future__ import annotations

import json
from typing import Any, Dict, List

from datetime import timedelta

from sqlalchemy.orm import Session

from backend.db import now_ist
from backend.services.action_agent_service import _build_upi_link, _detect_amount_inr
from backend.services.assistant_service import find_free_slots
from backend.services.cowork_service import build_calendar_and_wa_links
from backend.services.pipeline import _detect_collision, is_protected_commitment

MCP_PROTOCOL_VERSION = "2024-11-05"

MCP_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "check_commitment",
        "description": (
            "Deterministically checks whether a commitment is protected against delays (e.g. tuition, exam, "
            "interview, deadline, bill), extracts any INR amount, checks IST calendar collisions, and builds "
            "Google Calendar, WhatsApp, .ics, and safe approval-gated UPI deep links."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Short commitment title."},
                "counterparty": {"type": "string", "description": "Person or org involved (optional)."},
                "direction": {"type": "string", "enum": ["outbound", "inbound"], "default": "outbound"},
                "due_iso": {"type": "string", "description": "IST ISO-8601 datetime (optional)."},
                "draft_text": {"type": "string", "description": "Draft WhatsApp/email note (optional)."},
            },
            "required": ["title"],
        },
    },
    {
        "name": "find_free_ist_slots",
        "description": "Computes deterministic free 60-minute IST slots from Pakka's live SQLite calendar for today and tomorrow.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "create_safe_upi_intent",
        "description": "Generates a pre-filled upi://pay deep link for manual user approval. Never auto-pays.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payee_name": {"type": "string"},
                "amount_inr": {"type": "number"},
                "note": {"type": "string"},
            },
            "required": ["payee_name", "amount_inr"],
        },
    },
]


def _call_tool(db: Session, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    if name == "check_commitment":
        title = str(arguments.get("title") or "").strip()
        if not title:
            raise ValueError("title is required")
        counterparty = arguments.get("counterparty")
        direction = str(arguments.get("direction") or "outbound")
        if direction not in ("outbound", "inbound"):
            direction = "outbound"
        due_iso = arguments.get("due_iso")
        draft_text = str(arguments.get("draft_text") or title)

        protected = is_protected_commitment(title)
        collision_id = _detect_collision(db, due_iso)
        amount_inr = _detect_amount_inr(f"{title} {draft_text}")
        links = build_calendar_and_wa_links(title, counterparty, direction, due_iso, draft_text)
        upi_link = _build_upi_link(str(counterparty or title), amount_inr, title) if amount_inr else None

        return {
            "title": title,
            "direction": direction,
            "protected_no_delay": protected,
            "collision_with_id": collision_id,
            "amount_inr": amount_inr,
            "upi_link": upi_link,
            "gcal_url": links["gcal_url"],
            "whatsapp_url": links["whatsapp_url"],
            "ics_ready": True,
            "auto_send": False,
            "auto_pay": False,
        }

    if name == "find_free_ist_slots":
        today = now_ist()
        tomorrow = today + timedelta(days=1)
        return {
            "today_free": find_free_slots(db, today.strftime("%Y-%m-%d")),
            "tomorrow_free": find_free_slots(db, tomorrow.strftime("%Y-%m-%d")),
        }

    if name == "create_safe_upi_intent":
        payee = str(arguments.get("payee_name") or "Pakka Payment")
        amount = float(arguments.get("amount_inr") or 0)
        if amount <= 0:
            raise ValueError("amount_inr must be greater than 0")
        note = str(arguments.get("note") or "Payment via Pakka")
        return {
            "upi_link": _build_upi_link(payee, amount, note),
            "auto_pay": False,
            "note": "Approval required — user taps and confirms in their UPI app.",
        }

    raise KeyError(f"Unknown MCP tool: {name}")


def handle_mcp_request(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Lightweight JSON-RPC 2.0 Model Context Protocol (MCP) handler for Sarvam Cowork
    and any MCP-compatible agent. Purely deterministic: never auto-sends or auto-pays.
    """
    req_id = payload.get("id")
    method = str(payload.get("method") or "")
    params = payload.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "serverInfo": {"name": "pakka-mcp", "version": "1.0.0"},
                "capabilities": {"tools": {}},
            },
        }

    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"tools": MCP_TOOLS},
        }

    if method == "tools/call":
        tool_name = str(params.get("name") or "")
        arguments = params.get("arguments") or {}
        try:
            data = _call_tool(db, tool_name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                    "structuredContent": data,
                    "isError": False,
                },
            }
        except (ValueError, KeyError, TypeError) as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }
