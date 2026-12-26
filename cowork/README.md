# Pakka in Sarvam Cowork

Pakka integrates with **Sarvam Cowork (`sarvam-managed-agents`)** in two ways:

1. **Programmatic Managed Agent (`pakka-first-mile-agent`):** Built with `AgentSpec`, `Limits(max_turns=3)`, and `@function_tool` helpers (`format_first_mile_calendar_pack`, `create_safe_upi_intent`) in [`backend/services/cowork_service.py`](../backend/services/cowork_service.py). Run it from the **Insights** tab (`Test Cowork Agent`) or via CLI:
   ```bash
   python cowork/pakka_agent.py "Pay BESCOM electricity bill Rs 2450 by tomorrow 6 PM IST"
   ```
2. **Model Context Protocol (MCP) Connector (`POST /api/mcp`):** Any Sarvam Cowork workspace agent can attach Pakka directly as a custom connector so Cowork checks your live IST calendar, detects overlaps, locks non-negotiable tasks, and drafts approval-gated UPI/WhatsApp packs without ever auto-sending or auto-paying.

---

## Connect Pakka to Sarvam Cowork (MCP)

1. Use the live MCP endpoint **`https://pakka-api-oz62.onrender.com/api/mcp`** (or deploy your own via [`render.yaml`](../render.yaml)).
2. In [Sarvam Indus / Cowork](https://indus.sarvam.ai/indus), open **Connectors** → **Add Custom Connector**, paste `https://pakka-api-oz62.onrender.com/api/mcp`, and select no sign-in.
3. Create a Cowork agent, attach the Pakka connector (and optionally Gmail), and paste the instructions below.

### Agent Instructions

> You are Pakka's First-Mile Commitment Coach. Every time you run:
>
> 1. Inspect upcoming commitments or inbox deadlines for concrete dates, times (IST), counterparties, and INR amounts. Ignore promotional offers and polite filler.
> 2. Call `check_commitment` for each real commitment so deterministic Python code checks protected rules (`tuition`, `exam`, `interview`, `deadline`, `bill`), calendar collisions, and generates `.ics`, Google Calendar, and WhatsApp links.
> 3. If a collision is detected, call `find_free_ist_slots` and propose the earliest open 60-minute IST slot.
> 4. If an INR bill or payment is present, call `create_safe_upi_intent` to attach a pre-filled `upi://pay` link.
> 5. Present a crisp 3-step micro-checklist (Step 1 under 2 minutes) and the ready-to-send message. Never claim to auto-send or auto-pay — the user always approves.

---

## MCP Tools Exposed at `POST /api/mcp`

| Tool | What it does |
| --- | --- |
| `check_commitment` | Deterministically checks protected non-negotiable rules, calendar collisions, INR amounts, and generates GCal, WhatsApp, `.ics`, and safe UPI links. |
| `find_free_ist_slots` | Reads Pakka's SQLite schedule and returns open 60-minute IST slots for today and tomorrow. |
| `create_safe_upi_intent` | Generates a pre-filled `upi://pay` deep link for manual user approval (`auto_pay: false`). |

All three tools are pure deterministic Python — no model guesses dates, sums, or collision windows.
