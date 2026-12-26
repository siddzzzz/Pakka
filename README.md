# Pakka

**A quiet, privacy-first ambient commitment agent for Indian conversations.**
Built solo for the **Sarvam AI Year-End Hackathon** — Track 05 (*Stop Procrastinating*).

Pakka listens passively in the background without ever saving your audio to disk, ignores casual chatter and Indian polite filler (*"haan yaar, pakka milte hain"*), pulls real deadlines out of long Hinglish or regional speeches, schedules them onto a visual overlap calendar, drafts ready-to-send follow-ups, and nudges you with a 60-second reset when you try to postpone the same task twice.

---

## Philosophy: Coach, Don't Make People Lazy

Most AI agents aim to do *everything* for you — which quietly makes people more passive and procrastinate even more. **Pakka is deliberately built the opposite way:**

- **Remove starting friction, keep human ownership:** Pakka handles capture, filtering, scheduling, research, and first-mile drafts — **you** still approve every payment (`upi://pay`), send every message, and take the final action.
- **No delays on non-negotiables:** Important commitments like **tuition, classes, exams, interviews, doctor visits, deadlines, and bills** cannot be delayed — trying to push them off immediately opens a **60-Second Reset** to get you moving.
- **Speak up on overlaps:** When you accidentally double-book yourself (e.g., two things at `11:00 AM`), Pakka **tells you directly out loud** (*"Arre! 11:00 AM pe yeh dono overlap kar rahe hain"*) and offers a 1-tap slot fix.
- **Supportive nudges, never spam:** Pure casual chat and polite filler are quietly ignored so only meaningful promises ask for your attention.

---

## Key Features

- **Privacy-First Ambient Listening (0 Bytes Saved):** Client-side Voice Activity Detection keeps silence local in the browser with a 1.5s pre-speech RAM buffer and pause-aware chunking. On the backend, audio lives strictly in `io.BytesIO` and is zeroed, truncated, and deleted in a `finally:` block right after transcription.
- **Smart Hinglish Filtering (`Sarvam 105B` + `Sarvam Prism`):** Pure small talk is ignored, polite filler is dropped, and real commitments buried mid-conversation are extracted with exact IST timestamps and calibrated sincerity probabilities.
- **Bilateral Promise Ledger:** Separates **You Owe (Outbound)**, **Owed to You (Inbound)**, and **Maybe** (borderline promises that won't clutter your calendar).
- **MS Teams–Style Visual Overlap Calendar:** 7-day IST hourly grid (`7 AM – 11 PM`) with a live current-time line, an All-Day strip, side-by-side column packing for overlapping commitments, and tap-to-inspect drafts.
- **First-Mile Action Packs (`Cowork` + `Mayura`):** Every locked task gets a ready-to-send WhatsApp/email draft, 3-step micro-checklist, Google Calendar link, `.ics` download, and 1-tap translation across **10 Indian languages + English**.
- **60-Second Circuit Breaker (`Voice Agents`):** Deferring a task twice blocks rescheduling and launches a focused 60-second spoken reset to break inertia.
- **9 PM Spoken Debrief & Future-You Voice Clone (`Bulbul` + `Content Studio`):** Play a 30-second nightly summary of what's locked, owed to you, and filtered out — optionally spoken in your own voice from a 10-second sample.
- **Multi-Model Verification & Speed Race (`Token Factory`):** Double-check any commitment across open-weight models (`Qwen`, `Gemma`, `DeepSeek`) or race **Sarvam Prism** live against Token Factory right inside **Insights**.
- **Real Managed Agent (`Cowork`):** Standalone deployable `sarvam-managed-agents` agent (`cowork/pakka_agent.py` & `POST /api/cowork/run`) equipped with `@function_tool` helpers (`format_first_mile_calendar_pack`, `create_safe_upi_intent`).
- **Real-Time Voice Agent Bridge (`Voice Agents` / Samvaad):** Bidirectional WebSocket bridge (`WS /ws/voice-agent/{commitment_id}`) using `AsyncSamvaadAgent`, `BrowserWebSocketAudioInterface`, and 3 `SarvamTool` classes (`lock_commitment_draft`, `check_free_ist_slots`, `reschedule_commitment`).
- **Voice Library & Dubbing Pipeline (`Content Studio`):** List voices (`GET /api/content-studio/voices`), clone a 10s sample (`POST /api/voice-clone/register`), and start RAM-only audio dubbing jobs (`POST /api/content-studio/dub`).

---

## Live Benchmark: Sarvam Prism vs. Token Factory

Measured live on `"Haan yaar pakka, kabhi milte hain jaldi."` (classic Indian polite filler) via `POST /api/benchmark/race`:

| Model | Engine | Predicted | Latency |
|---|---|---|---|
| **`sarvam-prism`** | Sarvam Prism (Decisions API) | **`filler` (92.9% conf)** | **`123 ms`** (`116 ms` raw gate) |
| `qwen38-27b` | Token Factory | `soft` (70%) | `2,141 ms` |
| `gemma4` | Token Factory | `soft` (95%) | `363 ms` |
| `deepseekv4.1-flash-1214` | Token Factory | `soft` (70%) | `1,169 ms` |

**Result:** Dedicated **Sarvam Prism** ran **~9.95× faster** than the Token Factory LLM average (`1,224 ms`) *and* nailed the culturally nuanced Hinglish filler classification (`filler` at `92.9%`) where general LLMs hedged to `soft`.

Run the full 12-case Hinglish benchmark anytime:

```bash
python scripts/pakka_bench.py
```

Results save to `benchmarks/pakka_bench_latest.json`.

---

## Run the Standalone Cowork Agent & Tests

```bash
# Run Pakka's Sarvam Cowork Managed Agent directly (calls @function_tool helpers)
python cowork/pakka_agent.py "Pay BESCOM electricity bill Rs 2450 by tomorrow 6 PM IST"

# Run the offline unit test suite
python -m unittest tests/test_pakka_core.py -v
```

---

## Prerequisites

- **Python** `3.10+`
- **Node.js** `18+` (includes `npm`)
- **Sarvam AI API Key** from [indus.sarvam.ai/key-management](https://indus.sarvam.ai/key-management)

---

## Quick Start (Local Setup)

### 1. Clone the Repo & Configure `.env`

```bash
git clone https://github.com/siddzzzz/Pakka.git
cd Pakka
cp .env.example .env
```

*(Windows PowerShell: `Copy-Item .env.example .env`)*

Open `.env` and add your API key:

```env
SARVAM_API_KEY=your_sarvam_api_key_here
```

> Never commit `.env` — it is already listed in `.gitignore`. All optional platform IDs (`SARVAM_COWORK_AGENT_ID`, `SARVAM_VOICE_AGENT_*`, `SARVAM_CLONED_VOICE_ID`) can be left blank; Pakka runs cleanly out of the box using only `SARVAM_API_KEY`.

### 2. Install & Run the Backend (Port `8765`)

Pakka uses your system Python environment (no virtual environment required):

```bash
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8765
```

- Health check: `http://localhost:8765/api/health`
- Interactive API docs (Swagger): `http://localhost:8765/docs`

### 3. Install & Run the Frontend (Port `5199`)

Open a **second terminal**:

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

Open **`http://localhost:5199`** in your browser. *(Vite automatically proxies `/api` and `/ws` requests to `http://127.0.0.1:8765`.)*

---

## 60-Second Walkthrough

1. **Try the Sample Day:** Click **Demo** (top right) to run 5 realistic Hinglish/regional moments — casual chat (ignored), polite filler (dropped), mid-conversation promise (extracted), outbound pitch deck, and inbound rent receipt.
2. **Test the Live Mic:** Click the circular **Mic** button on the **Today** tab and speak naturally in Hindi, Hinglish, or English (or toggle **Hinglish / Regional** for 10-language `Saaras v4` mode). Tap **Pause** (or press `Space`) anytime for instant privacy mute.
3. **Scan a Notice (`Document AI`):** Click the **paperclip** icon in the input bar to upload a `.pdf`, `.png`, `.jpg`, or `.txt` notice and extract deadlines straight into your calendar.
4. **Explore Drafts & Translation:** Expand any promise card to **Copy** the draft, open **WhatsApp** / **Google Calendar**, download **`.ics`**, **Translate** into 10 Indian languages, run **Check** (Token Factory multi-model audit), or click **Defer** twice to trigger the **60s Reset**.
5. **View Visual Overlaps:** Open the **Calendar** tab to see timed tasks on the `7 AM – 11 PM IST` grid — overlapping tasks automatically render side-by-side in rose.
6. **Play Debrief & Clone Your Voice:** Open **Insights** to generate the **9 PM Daily Debrief** (`Bulbul`), record a **10-second Voice Clone** (`Content Studio`), and inspect live latencies & call counts across all **11 Sarvam AI products**.

---

## Supported Indian Languages (10 + English)

`hi-IN` (Hindi) · `bn-IN` (Bengali) · `ta-IN` (Tamil) · `te-IN` (Telugu) · `kn-IN` (Kannada) · `ml-IN` (Malayalam) · `mr-IN` (Marathi) · `gu-IN` (Gujarati) · `pa-IN` (Punjabi) · `od-IN` (Odia) · `en-IN` (English)

---

## All 11 Sarvam AI Products

| # | Product | Role in Pakka | Source File |
|---|---|---|---|
| 1 | **Sarvam 105B** | Multi-item extraction (`sarvam-105b-conversations`), cross-chunk stitching, IST date resolution & debrief synthesis | `backend/services/llm_service.py` |
| 2 | **Sarvam Prism** | Dual calibrated probability gates (Sincerity & Deferral Risk) | `backend/services/prism_service.py` |
| 3 | **Dictate** | Default RAM-only Hinglish/English ambient STT | `backend/services/stt_service.py` |
| 4 | **Saaras** | Regional 10-language speech-to-text & translation (`saaras:v4`) | `backend/services/stt_service.py` |
| 5 | **Cowork** | Managed Agents SDK (`sarvam-managed-agents`) with `@function_tool` calendar/UPI helpers (`POST /api/cowork/run`) | `backend/services/cowork_service.py`, `cowork/pakka_agent.py` |
| 6 | **Voice Agents** | 60-second Circuit Breaker coaching (`AsyncSamvaadAgent` + `WS /ws/voice-agent/{commitment_id}` + 3 `SarvamTool`s) | `backend/services/voice_agent_service.py` |
| 7 | **Document AI** | PDF/image notice parsing with Sarvam Vision | `backend/services/doc_service.py` |
| 8 | **Mayura / Translate** | Draft & debrief translation across 10 Indian languages | `backend/services/translate_service.py` |
| 9 | **Bulbul** | Spoken 9 PM daily debrief & voice reminders (`bulbul:v3`) | `backend/services/tts_service.py` |
| 10 | **Content Studio** | 10s voice clone, voice library (`GET /api/content-studio/voices`) & RAM-only dubbing (`POST /api/content-studio/dub`) | `backend/services/clone_service.py` |
| 11 | **Token Factory** | Multi-model cross-verification & **Prism vs. Token Factory Speed Race** (`POST /api/benchmark/race`) | `backend/services/token_factory_service.py` |

---

## Project Structure

```
Pakka/
├── .env.example                 # Environment variable template (copy to .env)
├── render.yaml                  # Render backend deployment blueprint
├── requirements.txt             # Python dependencies (including official Sarvam SDKs)
├── cowork/
│   └── pakka_agent.py           # Standalone Sarvam Cowork Managed Agent CLI runner
├── scripts/
│   └── pakka_bench.py           # 12-case Prism vs. Token Factory Hinglish benchmark
├── tests/
│   └── test_pakka_core.py       # Offline unit test suite
├── backend/
│   ├── config.py                # Settings, 10-language map & 11-product catalog
│   ├── db.py                    # SQLite schema (utterances, commitments, summaries, notes, telemetry)
│   ├── main.py                  # FastAPI REST endpoints, reminder loop, /ws/events & /ws/voice-agent
│   ├── schemas.py               # Pydantic v2 models
│   └── services/                # Modular wrappers for all 11 Sarvam AI products
└── frontend/
    ├── vercel.json              # Vercel SPA fallback rewrite config
    ├── vite.config.ts           # Dev server on :5199 proxying /api & /ws -> :8765
    └── src/
        ├── App.tsx              # Pause-aware VAD mic engine, WebSocket & app state
        ├── api.ts               # Typed REST client (supports VITE_API_BASE)
        ├── utils/audio.ts       # Pure in-browser 16kHz WAV encoder
        └── components/          # Today, Calendar (overlap grid), Insights (Speed Race), modals
```

---

## Deploying to Production (Render + Vercel)

### 1. Backend on Render (`render.yaml`)
1. Push this repo to GitHub and create a new **Blueprint** on [Render](https://render.com/).
2. Render automatically reads `render.yaml` (`pip install -r requirements.txt` and `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`).
3. Set `SARVAM_API_KEY` (and optional `GMAIL_IMAP_USER` / `GMAIL_IMAP_APP_PASSWORD`) in Render's Environment tab.
4. Update `PAKKA_CORS_ORIGINS` to your deployed Vercel frontend URL.

### 2. Frontend on Vercel (`frontend/vercel.json`)
1. Import the repo on [Vercel](https://vercel.com/) with **Root Directory** set to `frontend`.
2. Add environment variable `VITE_API_BASE` pointing to your Render backend URL (e.g. `https://pakka-api.onrender.com`, no trailing slash).
3. Deploy — `frontend/vercel.json` handles SPA routing, and WebSockets automatically switch to `wss://`.

---

## Troubleshooting

- **PowerShell blocks `npm`:** Use `npm.cmd install` and `npm.cmd run dev` instead of `npm`.
- **Port already in use:** Backend defaults to `8765` and frontend to `5199` specifically to avoid `8000` / `5173`. You can override them via `--port <PORT>` and `frontend/vite.config.ts`.
- **Timezone error on Windows (`Asia/Kolkata`):** Ensure `tzdata` is installed (`pip install -r requirements.txt` includes `tzdata>=2024.2`).
- **Clear local demo data:** Delete `backend/pakka.db` and restart the backend — SQLite recreates clean tables automatically on startup.
- **Mic access blocked:** Allow microphone permission for `http://localhost:5199` in your browser (or use HTTPS in production).

---

## Hackathon Info

Built solo by **Siddharth Sahay** for the **Sarvam AI Year-End Hackathon** (Dec 25–30, 2026) — Track 05 (*Stop Procrastinating*).
