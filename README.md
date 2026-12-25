# Pakka

**Ambient Hinglish Commitment Agent — Sarvam AI Year-End Hackathon (Track 05: Stop Procrastinating)**

Pakka is a privacy-first, always-on ambient commitment agent built natively on **all 11 Sarvam AI products**. It listens continuously using client-side Voice Activity Detection (purging every audio buffer in RAM with **0 bytes written to disk**), parses pending PDFs/notices, filters out Indian polite filler (*"haan yaar, pakka milte hain"*), tracks both **what you owe (outbound)** and **what is owed to you (inbound)**, drafts first-mile actions before deadlines, delivers a nightly spoken debrief, and refuses to let you reschedule the same task twice.

---

## Architecture Overview

```
Browser HUD (Vite + React + Tailwind — Stark B&W Telemetry UI)
  ├── Always-On VAD (Web Audio API RMS + 1.5s RAM pre-speech ring buffer -> 16kHz WAV)
  ├── PDF / Image Dropzone (Document AI)
  ├── Live Prism Stream (Hard / Soft / Filler probability bars)
  ├── Bilateral Promise Ledger (You Owe / Owed to You / 1-Tap Confirm)
  └── 60s Circuit Breaker Modal + 9 PM Bulbul Debrief + Telemetry Drawer
           │
           ▼  REST + WebSocket (/ws/events)
FastAPI Orchestrator (Python 3.13 + Official Sarvam SDKs)
  ├── Dictate & Saaras v4     -> Ephemeral RAM-only STT (io.BytesIO zeroed in finally:)
  ├── Sarvam 105B             -> Strict JSON extraction, IST resolution, collision check
  ├── Sarvam Prism            -> Dual probability gates (Sincerity & Deferral Risk)
  ├── Cowork (Managed Agents) -> First-Mile Action Packs (.ics, GCal, wa.me, checklist)
  ├── Voice Agents (Samvaad)  -> 60-second Circuit Breaker sprint coach
  ├── Document AI             -> PDF/image notices -> structured obligations
  ├── Mayura / Translate      -> 10 Indian languages + English
  ├── Bulbul TTS              -> Spoken 9 PM debrief & T-0 reminders
  ├── Content Studio          -> Instant Voice Cloning for Future-You nudges
  └── Token Factory           -> Multi-model verification (Qwen, Gemma, DeepSeek)
```

---

## Supported Indian Languages (10 + English)

`hi-IN` (Hindi) · `bn-IN` (Bengali) · `ta-IN` (Tamil) · `te-IN` (Telugu) · `kn-IN` (Kannada) · `ml-IN` (Malayalam) · `mr-IN` (Marathi) · `gu-IN` (Gujarati) · `pa-IN` (Punjabi) · `od-IN` (Odia) · `en-IN` (English)

---

## Local Setup

### 1. Configure Environment

```bash
cp .env.example .env
# Edit .env and add your SARVAM_API_KEY from https://indus.sarvam.ai/key-management
```

### 2. Run Backend (FastAPI)

**Windows (PowerShell):**
```powershell
python -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
backend\.venv\Scripts\uvicorn.exe backend.main:app --reload --port 8000
```

**macOS / Linux:**
```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.main:app --reload --port 8000
```

API docs will be available at `http://localhost:8000/docs`.

### 3. Run Frontend (Vite + React)

**Windows (PowerShell):**
```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

**macOS / Linux:**
```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

---

## Privacy Guarantee

- Audio captured by the browser microphone is kept strictly in RAM.
- On the backend (`backend/services/stt_service.py`), uploaded bytes are held in `io.BytesIO`, sent to Sarvam Dictate/Saaras, and **explicitly zeroed, truncated, closed, and deleted** in a `finally:` block before the HTTP response returns.
- Zero audio files are ever written to disk or stored in SQLite.

---

## All 11 Sarvam AI Products

| # | Product | Role in Pakka | Implementation |
|---|---|---|---|
| 1 | **Dictate** | Default Hinglish/English ambient STT | `backend/services/stt_service.py` |
| 2 | **Saaras** | Regional 10-language STT | `backend/services/stt_service.py` |
| 3 | **Sarvam 105B** | Extraction, IST time resolution, collision check & debrief | `backend/services/llm_service.py` |
| 4 | **Sarvam Prism** | Dual probability gates (Sincerity & Deferral Risk) | `backend/services/prism_service.py` |
| 5 | **Cowork** | Managed Agent First-Mile Action Packs | `backend/services/cowork_service.py` |
| 6 | **Voice Agents** | 60s Circuit Breaker sprint (`sarvam-conv-ai-sdk`) | `backend/services/voice_agent_service.py` |
| 7 | **Document AI** | PDF/image notice parsing | `backend/services/doc_service.py` |
| 8 | **Mayura / Translate** | Draft & debrief localization across 10 languages | `backend/services/translate_service.py` |
| 9 | **Bulbul** | 9 PM spoken debrief & reminder TTS | `backend/services/tts_service.py` |
| 10 | **Content Studio** | Instant voice cloning (`Future-You` nudges) | `backend/services/clone_service.py` |
| 11 | **Token Factory** | Multi-model cross-verification (`Qwen`/`Gemma`/`DeepSeek`) | `backend/services/token_factory_service.py` |

---

## Built Solo

Solo submission for the Sarvam AI Year-End Hackathon (Dec 25–30, 2026) — Track 05 (*Stop Procrastinating*).
