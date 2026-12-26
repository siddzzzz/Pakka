# Pakka Voice Agent (Samvaad 60-Second Circuit Breaker)

When a user postpones the same task twice (and **Sarvam Prism** flags `P(procrastination_loop) >= 0.65`) — or attempts to delay a protected non-negotiable task like **tuition, exams, interviews, doctor visits, deadlines, or bills** — Pakka refuses to reschedule and launches a **60-Second Circuit Breaker** voice session.

---

## Architecture

- **SDK:** Official `sarvam-conv-ai-sdk` (`AsyncSamvaadAgent`, `AsyncAudioInterface`, `InteractionConfig`, `SarvamTool`).
- **Audio Bridge:** [`BrowserWebSocketAudioInterface`](../backend/services/voice_agent_service.py) connects a browser WebSocket (`WS /ws/voice-agent/{commitment_id}`) directly to `AsyncSamvaadAgent`.
- **Fallback:** If Samvaad workspace IDs are not set in `.env`, the exact same WebSocket and REST endpoints fall back cleanly to low-latency `sarvam-105b-conversations` + **Bulbul v3** (or your **Content Studio** cloned voice).

---

## Registered `SarvamTool` Classes

| Tool Name | Class | Purpose |
| --- | --- | --- |
| `lock_commitment_draft` | `LockCommitmentDraftTool` | Locks the user's spoken 2-line rough draft straight into Cowork to break inertia. |
| `check_free_ist_slots` | `CheckFreeISTSlotsTool` | Inspects open IST slots before discussing any legitimate reschedule. |
| `reschedule_commitment` | `RescheduleCommitmentTool` | Requests moving an unprotected commitment once confirmed by the user. |

---

## Optional Live Samvaad Setup

Pakka works out of the box with just `SARVAM_API_KEY`. To connect a dedicated Samvaad app in [Sarvam Indus](https://indus.sarvam.ai/), add these optional variables to `.env`:

```env
SARVAM_VOICE_AGENT_APP_ID=your_app_id
SARVAM_VOICE_AGENT_ORG_ID=your_org_id
SARVAM_VOICE_AGENT_WORKSPACE_ID=your_workspace_id
```

Once set, `WS /ws/voice-agent/{commitment_id}` reports `"mode": "samvaad_live"` and streams audio directly through `AsyncSamvaadAgent`.
