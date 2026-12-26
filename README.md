<p align="center">
  <img src="docs/logo.svg" width="88" alt="Pakka logo — quiet ambient listening ring with a locked checkmark" />
</p>

<h1 align="center">Pakka</h1>

<p align="center"><b>Keep the promises that matter. Drop the rest.</b></p>

<p align="center">
  A privacy-first ambient commitment agent for Indian Hinglish &amp; regional conversations.<br/>
  Built solo end-to-end on all <b>11 Sarvam AI products</b> for the <b>Stop Procrastinating</b> track (Resolution 05).
</p>

<p align="center">
  <a href="https://pakka-indol.vercel.app"><b>Open the live app →</b></a> ·
  <a href="#try-it-in-60-seconds">Try it in 60 seconds</a> ·
  <a href="#how-sarvam-is-used">How Sarvam is used</a> ·
  <a href="#live-benchmark-sarvam-prism-vs-token-factory">Benchmarks</a> ·
  <a href="#architecture">Architecture</a>
</p>

<p align="center">
  <img alt="Live on Vercel" src="https://img.shields.io/badge/Live_Demo-pakka--indol.vercel.app-000000?logo=vercel&logoColor=white" />
  <img alt="Sarvam Products" src="https://img.shields.io/badge/Sarvam_AI-11%2F11_products-10B981" />
  <img alt="Indian Languages" src="https://img.shields.io/badge/Indian_Languages-10_%2B_English-18181B" />
  <img alt="Prism Speedup" src="https://img.shields.io/badge/Sarvam_Prism-9.95x_faster-10B981" />
  <img alt="Audio Privacy" src="https://img.shields.io/badge/Audio_Saved-0_bytes_(RAM_only)-18181B" />
  <img alt="Tests Passing" src="https://img.shields.io/badge/tests-25_passing-10B981" />
  <img alt="MCP Ready" src="https://img.shields.io/badge/Cowork_MCP-enabled-18181B" />
</p>

> Pakka removes starting friction without making you passive — it prepares drafts, calendars, research packs, and safe `upi://pay` intents, and **never** auto-sends messages or moves money without your tap.

---

## The Problem

Half of what people say in an Indian day isn't actually a promise (*"haan yaar, kal pakka milte hain"*, *"done boss, dekh lenge"*). The other half — real deadlines buried inside casual Hinglish calls, PDF notices, and emails — gets forgotten by evening.

Existing to-do apps fail twice: they force manual typing, and when you fall behind, they politely let you hit **Snooze** forever.

## Philosophy: Coach, Don't Make People Lazy

- **Remove starting friction, keep human ownership:** Pakka handles ambient capture, filler filtering, IST scheduling, research prep, and first-mile drafts — **you** approve every payment (`upi://pay`), send every message, and take the final action.
- **No delays on non-negotiables:** Important commitments like **tuition, classes, exams, interviews, doctor visits, deadlines, and bills** are locked with a **`No delay`** rule — trying to push them off immediately opens a **60-Second Reset**.
- **Speak up on overlaps:** Double-book yourself at `10:00 AM`? Pakka tells you directly out loud via **Bulbul** (*"Arre! 10:00 AM pe yeh dono overlap kar rahe hain"*) and offers a 1-tap slot fix.
- **Ask when unclear:** Say *"Kal report submit karna hai"* without a time and Pakka actively asks out loud when it's due.

---

## What Pakka Catches

| Moment in your day | What Pakka does | Powered by |
| --- | --- | --- |
| *"Haan yaar pakka, kabhi milte hain jaldi."* | Dropped silently as **Polite Filler** (`92.9%` in `123 ms`) — zero calendar spam | `Sarvam Prism` |
| *"Match mast tha yaar… kal subah 10 baje electricity bill Rs 2450 bharna hai…"* | Ignores cricket & dinner chat, locks the bill with a `No delay` tag and safe `upi://pay` link | `Dictate` + `105B` + `Prism` + `Cowork` |
| *"Priya said she'll send the rent receipt tomorrow 10 AM."* | Filed under **Owed to You (Inbound)** with a 1-tap polite WhatsApp follow-up | `Saaras` + `105B` + `Mayura` |
| Two tasks booked within 45 min | Shown **side-by-side** on the MS Teams–style hourly grid + spoken overlap warning + **Auto-Resolve** | `Bulbul` + deterministic IST engine |
| Same task deferred twice | Blocks rescheduling and opens the **60-Second Voice Circuit Breaker** | `Prism` + `Voice Agents` + `Content Studio` |
| College PDF notice or bill photo | Extracts obligations straight onto your calendar | `Document AI` |
| Gmail / Sample inbox scan | Ignores *"Flat 40% off"* promos; auto-schedules real bills & capstone deadlines | `IMAP` + `105B` + `Prism` |
| *"Prepare an interview prep doc for Razorpay"* | Generates a downloadable `.md` brief (technical Qs, STAR prompts, smart questions) | `105B` + `Cowork` |
| *"Kal mera kaunsa time free hai?"* | Reads your live SQLite IST calendar and replies aloud via Bulbul | `105B` + `Bulbul` |
| Important non-schedule facts | Saved automatically to **Saved Notes** without cluttering your calendar | `105B` |

---

## Try It in 60 Seconds

1. Open **[pakka-indol.vercel.app](https://pakka-indol.vercel.app)** *(live API: [health](https://pakka-api-oz62.onrender.com/api/health) · [Swagger docs](https://pakka-api-oz62.onrender.com/docs))* — or run locally with [`start-windows.bat`](start-windows.bat).
2. Click **Demo** (top right) or tap the **Try** chips (**Polite filler** → **Mid-chat promise** → **Overlap test** → **Interview prep**).
3. Open the **Calendar** tab to see the **MS Teams–style `7 AM – 11 PM IST` overlap grid** — click **Auto-Resolve Overlap** to move a collision into the next free IST slot with a drafted reschedule note.
4. Expand any promise card to **Copy**, open **WhatsApp** / **Google Calendar**, download **`.ics`**, **Translate** into 10 Indian languages, click **Research & Prep**, or click **Defer** twice to trigger the **60s Reset**.
5. Open **Insights** to:
   - Run the **Prism vs. Token Factory Speed Race** on any Hinglish line,
   - Click **Test Cowork Agent** to run `pakka-first-mile-agent` live with `@function_tool` helpers,
   - Play the **9 PM Daily Debrief** (`Bulbul`), record a **10s Future-You Voice Clone** (`Content Studio`), or scan a **Sample Inbox**.

---

## How Sarvam Is Used

Every core intelligence, voice, translation, agent, and verification loop runs on Sarvam AI's official SDKs (`sarvamai`, `sarvam-managed-agents`, `sarvam-conv-ai-sdk`, and OpenAI-compatible Token Factory).

| # | Product | What it does in Pakka | Code |
| --- | --- | --- | --- |
| 1 | **Sarvam 105B** | Multi-item Hinglish extraction (`sarvam-105b-conversations`), cross-chunk stitching, schedule QA, interview prep & debrief synthesis | [`llm_service.py`](backend/services/llm_service.py) · [`assistant_service.py`](backend/services/assistant_service.py) |
| 2 | **Sarvam Prism** | Calibrated sincerity gate (`hard` / `soft` / `filler` at `0.80` / `0.40`) & procrastination loop gate (`>= 0.65`) | [`prism_service.py`](backend/services/prism_service.py) |
| 3 | **Dictate** | Default RAM-only Hinglish/English ambient speech-to-text | [`stt_service.py`](backend/services/stt_service.py) |
| 4 | **Saaras** | Regional 10-language speech-to-text & translation (`saaras:v4`) | [`stt_service.py`](backend/services/stt_service.py) |
| 5 | **Cowork** | Live Managed Agent (`pakka-first-mile-agent`) with `@function_tool` helpers + MCP server (`POST /api/mcp`) | [`cowork_service.py`](backend/services/cowork_service.py) · [`cowork/pakka_agent.py`](cowork/pakka_agent.py) · [`mcp_service.py`](backend/services/mcp_service.py) |
| 6 | **Voice Agents** | 60-second Circuit Breaker coaching (`AsyncSamvaadAgent`, `BrowserWebSocketAudioInterface`, 3 `SarvamTool`s, `WS /ws/voice-agent/{id}`) | [`voice_agent_service.py`](backend/services/voice_agent_service.py) |
| 7 | **Document AI** | Parses PDF notices, landlord letters & bills into structured obligations | [`doc_service.py`](backend/services/doc_service.py) |
| 8 | **Mayura / Translate** | Translates drafts, reschedule notes & debriefs across 10 Indian languages | [`translate_service.py`](backend/services/translate_service.py) |
| 9 | **Bulbul** | Spoken 9 PM daily debrief, schedule Q&A answers, overlap callouts & clarification questions (`bulbul:v3`) | [`tts_service.py`](backend/services/tts_service.py) |
| 10 | **Content Studio** | 10s instant voice clone, voice library (`GET /api/content-studio/voices`) & RAM-only dubbing (`POST /api/content-studio/dub`) | [`clone_service.py`](backend/services/clone_service.py) |
| 11 | **Token Factory** | Multi-model cross-verification (`Qwen`, `Gemma`, `DeepSeek`) & live **Prism vs. Token Factory Speed Race** | [`token_factory_service.py`](backend/services/token_factory_service.py) |

**Supported languages (10 Indian + English):** `hi-IN` Hindi · `bn-IN` Bengali · `ta-IN` Tamil · `te-IN` Telugu · `kn-IN` Kannada · `ml-IN` Malayalam · `mr-IN` Marathi · `gu-IN` Gujarati · `pa-IN` Punjabi · `od-IN` Odia · `en-IN` English.

---

## Live Benchmark: Sarvam Prism vs. Token Factory

Measured live on `"Haan yaar pakka, kabhi milte hain jaldi."` via `POST /api/benchmark/race`:

| Model | Engine | Predicted | Latency |
| --- | --- | --- | --- |
| **`sarvam-prism`** | Sarvam Prism (Decisions API) | **`filler` (92.9% conf)** | **`123 ms`** (`116 ms` raw gate) |
| `qwen38-27b` | Token Factory | `soft` (70%) | `2,141 ms` |
| `gemma4` | Token Factory | `soft` (95%) | `363 ms` |
| `deepseekv4.1-flash-1214` | Token Factory | `soft` (70%) | `1,169 ms` |

**Result:** Dedicated **Sarvam Prism** ran **9.95× faster** than the Token Factory LLM average (`1,224 ms`) *and* nailed the culturally nuanced Indian polite-filler verdict (`filler` at `92.9%`) where general open-weight models hedged to `soft`.

---

## Architecture

```mermaid
flowchart LR
  U([You · Mic / Text / PDF / Email]) --> W[Pakka Web UI<br/>Pause-aware VAD · 1.5s RAM ring buffer]
  W --> API[FastAPI Backend<br/>0 bytes audio saved · io.BytesIO purged]
  API --> IN[Dictate · Saaras v4 · Document AI]
  IN --> LLM[Sarvam 105B<br/>extract · stitch · Q&A]
  LLM --> PRISM[Sarvam Prism<br/>Sincerity & Deferral Gates]
  PRISM --> DET{{Deterministic Python<br/>IST slots · 45m collisions<br/>No-delay lock · UPI/ICS}}
  DET --> COWORK[Cowork Managed Agent & MCP<br/>first-mile drafts & checklists]
  DET --> VOICE[Bulbul v3 · Content Studio<br/>overlap alerts · 9 PM debrief]
  W <-->|60s Circuit Breaker| SAMVAAD[Voice Agents · Samvaad<br/>WS /ws/voice-agent]
  PRISM -.->|Speed Race| TF[Token Factory<br/>Qwen · Gemma · DeepSeek]
```

- **Models never guess IST math, overlaps, or payment links.** Free-slot windows, 45-minute collision detection, `No delay` protection, `.ics` timestamps, and `upi://pay` links are computed in deterministic Python ([`assistant_service.py`](backend/services/assistant_service.py), [`pipeline.py`](backend/services/pipeline.py), [`action_agent_service.py`](backend/services/action_agent_service.py), [`mcp_service.py`](backend/services/mcp_service.py)).
- **0 bytes of audio ever touch disk.** Client-side RMS VAD keeps silence local; uploaded bytes live in `io.BytesIO` and are explicitly zeroed, truncated, and closed in `finally:`.
- **Never auto-sends or auto-pays.** Every WhatsApp link, email draft, and `upi://pay` deep link requires explicit human confirmation.

---

## Run It Locally

### Prerequisites
- **Python** `3.10+` · **Node.js** `18+`
- **Sarvam AI API Key** from [indus.sarvam.ai/key-management](https://indus.sarvam.ai/key-management)

### Setup
```bash
git clone https://github.com/siddzzzz/Pakka.git
cd Pakka
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
# Add SARVAM_API_KEY=... to .env
pip install -r requirements.txt
```

**Windows (1-click):** double-click [`start-windows.bat`](start-windows.bat) (starts API on `:8765`, UI on `:5199`, and opens your browser).

**Manual (2 terminals):**
```bash
# Terminal 1 — Backend (:8765)
uvicorn backend.main:app --reload --port 8765

# Terminal 2 — Frontend (:5199)
cd frontend && npm install && npm run dev   # Windows PowerShell: npm.cmd install; npm.cmd run dev
```

- Web UI: `http://localhost:5199`
- API Health: `http://localhost:8765/api/health` · Swagger Docs: `http://localhost:8765/docs`

---

## Deploy Your Own

Pakka ships with ready-to-use deployment blueprints for **Render** ([`render.yaml`](render.yaml)) and **Vercel** ([`frontend/vercel.json`](frontend/vercel.json)):

1. **Backend (Render):** Create a Blueprint from this repo (`render.yaml` installs `requirements.txt` and starts `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`). Add `SARVAM_API_KEY` and set `PAKKA_CORS_ORIGINS` to your Vercel URL.
2. **Frontend (Vercel):** Import this repo with **Root Directory** = `frontend`, add `VITE_API_BASE=https://your-render-api.onrender.com` (no trailing slash), and deploy. WebSockets automatically upgrade to `wss://`.

| Variable | Required | Enables |
| --- | --- | --- |
| `SARVAM_API_KEY` | Yes | All 11 Sarvam AI products |
| `PAKKA_CORS_ORIGINS` | Prod | Allows your deployed Vercel domain |
| `VITE_API_BASE` | Prod (Vercel) | Points frontend REST & WS to Render backend |
| `SARVAM_VOICE_AGENT_APP_ID`, `_ORG_ID`, `_WORKSPACE_ID` | No | Dedicated live [Samvaad Voice Agent](voice-agent/README.md) |
| `GMAIL_IMAP_USER`, `GMAIL_IMAP_APP_PASSWORD` | No | Live read-only Gmail inbox scan (sample inbox works without it) |

---

## Quality & Verification

```bash
python -m unittest tests/test_pakka_core.py -v   # 25 offline unit & API tests (0.1s)
python scripts/verify_live.py                    # Live smoke test across Sarvam APIs
python scripts/pakka_bench.py                    # 12-case Hinglish Prism vs. Token Factory benchmark
python cowork/pakka_agent.py "Pay BESCOM bill Rs 2450 by tomorrow 6 PM IST"
```

---

## Documentation

[Set up Pakka in Sarvam Cowork (MCP + Managed Agent)](cowork/README.md) · [Set up the Samvaad Voice Agent](voice-agent/README.md)

<p align="center">Built solo by <b>Siddharth Sahay</b> for the Sarvam AI Year-End Hackathon (Dec 25–30, 2026)</p>
