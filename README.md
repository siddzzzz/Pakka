<p align="center">
  <img src="docs/logo.svg" width="88" alt="Pakka logo — quiet ambient listening ring with a locked checkmark" />
</p>

<h1 align="center">Pakka</h1>

<p align="center"><b>Keep the promises that matter. Drop the rest.</b></p>

<p align="center">
  A privacy-first ambient commitment agent that listens to messy Hinglish &amp; regional days,<br/>
  drops Indian polite filler, locks real deadlines onto a visual overlap calendar, and stops you from snoozing twice.<br/>
  Built solo on all <b>11 Sarvam AI products</b> for <b>Stop Procrastinating</b> (Resolution 05).
</p>

<p align="center">
  <a href="https://pakka-indol.vercel.app"><b>Open the live app →</b></a> ·
  <a href="docs/pakka-demo.mp4">Watch the 43s narrated demo (Bulbul v3)</a> ·
  <a href="#live-eval-and-audio-round-trip-results">Evals</a> ·
  <a href="#how-sarvam-is-used">How Sarvam is used</a> ·
  <a href="#architecture">Architecture</a>
</p>

<p align="center">
  <a href="https://github.com/siddzzzz/Pakka/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/siddzzzz/Pakka/actions/workflows/ci.yml/badge.svg" /></a>
  <img alt="Live on Vercel" src="https://img.shields.io/badge/Live_Demo-pakka--indol.vercel.app-000000?logo=vercel&logoColor=white" />
  <img alt="Sarvam Products" src="https://img.shields.io/badge/Sarvam_AI-11%2F11_products-10B981" />
  <img alt="Indian Languages" src="https://img.shields.io/badge/Indian_Languages-10_%2B_English-18181B" />
  <img alt="Prism Eval" src="https://img.shields.io/badge/Prism_Eval-95.2%25_(0%2F20_false_pos)-10B981" />
  <img alt="Audio Privacy" src="https://img.shields.io/badge/Audio_Saved-0_bytes_(RAM_only)-18181B" />
  <img alt="Tests Passing" src="https://img.shields.io/badge/tests-154_passing-10B981" />
</p>

> **One promise:** Pakka removes starting friction without making you passive — it never auto-sends messages, never moves money, and never interrupts family conversations unless you address it.

<p align="center">
  <a href="docs/pakka-demo.mp4"><img src="docs/pakka-demo.webp" alt="Pakka 43-second narrated product walkthrough (click for MP4 with real Bulbul v3 voiceover)" width="100%" /></a><br/>
  <sub>Click the preview above to play <b><code>docs/pakka-demo.mp4</code></b> (43 s, narrated end-to-end by <b>Sarvam Bulbul v3</b>).</sub>
</p>

---

## The Problem

Half of what Indians say in a day sounds like a promise (*"haan yaar, kal pakka milte hain"*) when it is really just polite filler. The other half — real deadlines buried inside long Hinglish conversations, family plans, and notices — gets forgotten by evening.

Existing to-do apps force manual typing and politely let you hit **Snooze** forever.

## The Core Loop (5 Steps)

1. **Listen quietly in RAM (0 bytes saved):** Client-side VAD stays local during silence; speech is auto-detected across **10 Indian languages + English** (`Saaras v4` `language_code="unknown"`), transcribed in `io.BytesIO`, and zeroed out before the HTTP response returns.
2. **Stay silent in multi-person chats:** Long group conversations are split into numbered turns with a rolling 3-minute context window so timings buried mid-chat (*"dinner at 7"*, *"raat ko"*, *"shaam ko"*) stay anchored to the right plan — without interrupting your family aloud unless you ask Pakka directly.
3. **Drop polite filler (`Sarvam Prism`):** Calibrated sincerity gates filter *"haan yaar pakka milte hain"* in **`74 ms` median** (`0 / 20` false positives), while keeping a **1-tap `Keep` rescue** inside the Privacy Filter.
4. **Lock both sides & catch clashes:** Real tasks split into **You Owe (Outbound)**, **Owed to You (Inbound)**, and **Maybe**. Two distinct tasks at the same hour **always both get scheduled** side-by-side on the MS Teams–style `7 AM – 11 PM IST` overlap grid with 1-tap **Auto-Resolve**.
5. **Stop procrastination twice:** Important commitments (`tuition`, `exam`, `interview`, `deadline`, `bill`, `doctor`) carry a **`No delay`** lock; postponing any task twice triggers the **60-Second Voice Agent Circuit Breaker** to lock your first 2 lines immediately.

---

## Inside the App

| Today — Ambient Ledger & `No delay` Locks | Visual Overlap Calendar (MS Teams–Style IST Grid) |
| :---: | :---: |
| ![Pakka Today tab showing zero-audio-saved ledger, No delay electricity bill, and Saved Notes](docs/today.png) | ![Pakka Calendar tab showing side-by-side 10 AM overlap and Auto-Resolve Overlap button](docs/calendar-overlap.png) |
| **Activity & Privacy Filter (with 1-Tap `Keep` Rescue)** | **Insights — 11/11 Sarvam Stack & Private Session** |
| ![Pakka Activity and Privacy Filter showing ignored chat, dropped polite filler, Saved note badge, and Keep button](docs/privacy-filter.png) | ![Pakka Insights tab showing all 11 live Sarvam products, credit guard, and private browser session](docs/insights.png) |
| **Expanded Card — 1-Tap Actions & `Mayura` Translate** | **60-Second Circuit Breaker (`No delay` Protection)** |
| ![Expanded commitment card showing Copy, WhatsApp, Google Calendar, .ics download, Mayura translation, and Defer controls](docs/card-expanded.png) | ![60-second Voice Agent Circuit Breaker modal refusing deferral of a protected electricity bill](docs/circuit-breaker.png) |

<p align="center">
  <img src="docs/overlap-before-after.png" alt="Side-by-side comparison before and after tapping Auto-Resolve Overlap on the 10 AM IST clash" width="100%" />
</p>

<p align="center">
  <img src="docs/mobile-showcase.png" alt="Pakka mobile-first 390x844 interface showing Today ledger and Calendar 10 AM overlap side-by-side" width="92%" />
</p>

---

## Try It in 60 Seconds

1. Open **[pakka-indol.vercel.app](https://pakka-indol.vercel.app)** *(live API: [health](https://pakka-api-oz62.onrender.com/api/health) · [Swagger docs](https://pakka-api-oz62.onrender.com/docs))*. Every browser gets its own isolated private session.
2. Click **Demo** (top right) for an instant, **zero-API-cost** sample day (chatter, polite filler, `No delay` bill, outbound deck, inbound rent receipt, 10 AM overlap, and saved note).
3. Open **Calendar** → tap **Tmrw** to see the side-by-side **10:00 AM IST** overlap and click **Auto-Resolve Overlap**.
4. Expand any card to **Copy**, open **WhatsApp** / **Google Calendar**, download **`.ics`**, **Translate** into 10 Indian languages (with deterministic number integrity verification), or click **Defer** twice to trigger the **60s Reset**.
5. Open **Insights** to play the **9 PM Daily Debrief** (`Bulbul v3`), record a **10s Voice Clone** (`Content Studio`), test the live **Cowork Managed Agent**, or race **Prism vs. Token Factory**.

---

## Live Eval and Audio Round-Trip Results

All real live results saved in [`evals/results_latest.json`](evals/results_latest.json) — re-score for free anytime with `python evals/run_eval.py --saved`.

### 1. 42-Case Hinglish Sincerity Eval (`Sarvam Prism`)

| Category | Cases | Correct | False Positives (put on calendar) | Latency |
| --- | :---: | :---: | :---: | :---: |
| **Hard commitments** (incl. mid-chat, `raat`, family dinner) | 12 | **11 / 12** | — | `74–97 ms` |
| **Indian polite filler** (*"haan yaar pakka milte hain"*) | 12 | **12 / 12** | **0 / 12** | `63–82 ms` |
| **Soft / conditional maybes** | 10 | **10 / 10** | — | `63–77 ms` |
| **Pure casual chatter** | 8 | **7 / 8** | **0 / 8** | `63–73 ms` |
| **Overall** | **42** | **40 / 42 (`95.2%`)** | **0 / 20 (`0%`)** | **`74 ms` median · `91 ms` p95** |

*Honest misses (2/42):* `"Let's have dinner at 7 PM tonight with didi."` scored `soft` (lands safely in **Maybe** rather than being dropped), and `"Dinner mein paneer butter masala order karein kya?"` scored `soft` instead of `chatter` when sent to Prism without `105B` pre-filtering.

### 2. 5-Language Live Audio Round-Trip (`Bulbul v3` → RAM `Saaras v4` Auto-Detect)

| Input Language | Auto-Detected | Bulbul TTS | Saaras STT | Transcript Returned |
| --- | :---: | :---: | :---: | :--- |
| English (`en-IN`) | `en-IN` | `515 ms` | `172 ms` | `Send the pitch deck by 6 p.m. today.` |
| Hindi (`hi-IN`) | `hi-IN` | `554 ms` | `151 ms` | `कल सुबह 10:00 बजे बिजली का bill भरना है।` |
| Tamil (`ta-IN`) | `ta-IN` | `595 ms` | `157 ms` | `நாளை காலை 10 மணிக்கு bill கட்ட வேண்டும்.` |
| Telugu (`te-IN`) | `te-IN` | `554 ms` | `163 ms` | `రేపు ఉదయం 10 గంటలకు bill కట్టాలి.` |
| Bengali (`bn-IN`) | `bn-IN` | `589 ms` | `153 ms` | `কাল সকাল 10-টায় bill জমা দিতে হবে।` |

**5 / 5 exact auto-language detections** in `151–172 ms` with **0 bytes of audio saved to disk**. *Real beta finding:* in `codemix` mode, `Saaras v4` cleanly normalizes English loanwords (`bill`) and clock times (`10:00`) across all four Indic scripts.

### 3. Speed Race: Sarvam Prism vs. Token Factory

On `"Haan yaar pakka, kabhi milte hain jaldi."` (`POST /api/benchmark/race`): **`sarvam-prism`** returned **`filler` (`92.9%`) in `123 ms`** vs. Token Factory LLM average **`1,224 ms`** (`qwen38-27b`: `2,141 ms`, `gemma4`: `363 ms`, `deepseekv4.1-flash-1214`: `1,169 ms` — all three hedged to `soft`). **Prism was `9.95×` faster and got the verdict right.**

---

## How Sarvam Is Used

Every core model, speech, translation, agent, and verification step runs on Sarvam AI's official SDKs (`sarvamai`, `sarvam-managed-agents`, `sarvam-conv-ai-sdk`, and Token Factory).

| # | Product | Role in the Core Loop | Code |
| --- | --- | --- | --- |
| 1 | **Dictate** | Hinglish/English ambient speech-to-text (RAM-only) | [`stt_service.py`](backend/services/stt_service.py) |
| 2 | **Saaras v4** | Automatic 10-language detection (`language_code="unknown"`) & regional STT | [`stt_service.py`](backend/services/stt_service.py) |
| 3 | **Sarvam 105B** | Numbered-turn extraction (`sarvam-105b-conversations`), multi-person time anchoring & 9 PM debrief synthesis | [`llm_service.py`](backend/services/llm_service.py) |
| 4 | **Sarvam Prism** | Dual calibrated gates: Sincerity (`0.80` / `0.40`) & Deferral Risk (`>= 0.65`) | [`prism_service.py`](backend/services/prism_service.py) |
| 5 | **Cowork** | Live Managed Agent (`pakka-first-mile-agent` with `@function_tool`) + MCP server (`POST /api/mcp`) | [`cowork_service.py`](backend/services/cowork_service.py) · [`mcp_service.py`](backend/services/mcp_service.py) |
| 6 | **Voice Agents** | 60s Circuit Breaker coaching (`AsyncSamvaadAgent` + 3 `SarvamTool`s + `WS /ws/voice-agent/{id}`) | [`voice_agent_service.py`](backend/services/voice_agent_service.py) |
| 7 | **Document AI** | PDF/image notice parsing into calendar obligations | [`doc_service.py`](backend/services/doc_service.py) |
| 8 | **Mayura / Translate** | Auto-translated drafts & alerts across 10 Indian languages with number integrity checks | [`translate_service.py`](backend/services/translate_service.py) |
| 9 | **Bulbul v3** | Narrated demo, 9 PM daily debrief, and direct-address spoken replies (MP3, ~85% smaller than WAV) | [`tts_service.py`](backend/services/tts_service.py) |
| 10 | **Content Studio** | 10s Future-You voice clone, voice library & RAM-only dubbing pipeline | [`clone_service.py`](backend/services/clone_service.py) |
| 11 | **Token Factory** | Multi-model cross-verification (`Qwen`, `Gemma`, `DeepSeek`) & live Speed Race | [`token_factory_service.py`](backend/services/token_factory_service.py) |

**10 Indian languages + English:** Hindi · Bengali · Tamil · Telugu · Kannada · Malayalam · Marathi · Gujarati · Punjabi · Odia · English.

---

## Architecture

```mermaid
flowchart LR
  U([You · Mic / Text / PDF]) --> W[Pakka Web UI<br/>Echo-safe VAD · 1.5s RAM buffer]
  W --> API[FastAPI Backend<br/>Session-isolated · 0B audio saved · Credit Guard]
  API --> IN[Saaras v4 Auto · Dictate · Document AI]
  IN --> LLM[Sarvam 105B<br/>Numbered turns · 3-min window]
  LLM --> PRISM[Sarvam Prism<br/>74 ms median Sincerity & Deferral Gates]
  PRISM --> DET{{Deterministic Python<br/>Indian time slots · 45m collisions<br/>No-delay lock · Translation number check}}
  DET --> COWORK[Cowork Agent & MCP<br/>First-mile drafts · Safe UPI intent]
  DET --> VOICE[Bulbul v3 · Content Studio<br/>Sanitized MP3 replies · 9 PM debrief]
  W <-->|60s Circuit Breaker| SAMVAAD[Voice Agents · Samvaad<br/>WS /ws/voice-agent]
  PRISM -.->|Speed Race| TF[Token Factory<br/>Qwen · Gemma · DeepSeek]
```

- **Plain code enforces all rules:** Dates, Indian time-of-day slots (`subah` `09:00`, `dopahar` `14:00`, `shaam` `18:00`, `raat`/`dinner` `21:00`, explicit clock always wins), 45-minute collision detection, `No delay` protection, subject-match merge guards, translation number checks, and TTS sanitization run strictly in Python.
- **Privacy & safety by default:** 0 bytes of audio written to disk; per-browser `localStorage` session isolation (`X-Pakka-Session`); per-IP rate limiting (`20/min`) and daily cap (`200/day`); no auto-send or auto-pay.

---

## Also Included

- **Action Prep & Interview Briefs:** Direct requests (*"Prepare an interview prep doc for Razorpay"* or Hinglish *"मुझे analysis group के associate role का job interview में help कर दो prepare करने के लिए"*) run **live web research** (Google News RSS `en-IN` + fallback) and generate a downloadable `.md` brief with real source links.
- **Read-Only Email Auto-Schedule:** Scans Gmail IMAP (or built-in sample inbox), drops promotional newsletters, and schedules real bills & deadlines.
- **Automatic Saved Notes:** Important non-schedule facts (Wi-Fi passwords, preferences, references) save quietly under **Saved Notes**.
- **Tomorrow Review in 9 PM Debrief:** Unscheduled tomorrow items surface cleanly under *`5. Tomorrow — Needs a Time Slot`* instead of interrupting your day.

---

## Run Locally & Verify

```bash
git clone https://github.com/siddzzzz/Pakka.git
cd Pakka
cp .env.example .env            # Add SARVAM_API_KEY=...
pip install -r requirements.txt

# Windows 1-click launcher (starts both API :8765 + UI :5199)
start-windows.bat

# Or start manually in two terminals (macOS / Linux / Windows):

# Terminal 1 — Backend API (FastAPI + SQLite on :8765)
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8765

# Terminal 2 — Frontend UI (Vite + React on :5199)
cd frontend
npm install
npm run dev -- --port 5199
# Open http://localhost:5199 (Swagger API docs: http://localhost:8765/docs)

# Verification commands
python -m unittest discover -s tests -v         # 154 offline unit & API tests
python evals/run_eval.py --saved                 # Re-score 42-case eval + 5-lang audio (0 credits)
python scripts/audit_score.py                    # Local Sarvam-powered rubric self-audit
python cowork/pakka_agent.py "Pay BESCOM bill Rs 2450 by tomorrow 6 PM IST"
```

Every push to `main` runs **GitHub Actions CI** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)): secret-leak scan, Python unit/API tests, TypeScript `tsc --noEmit`, and production Vite build.

---

## Known Limits & Honest Disclosures

- **Render free tier cold starts & ephemeral SQLite:** The live API sleeps after 15 minutes of inactivity (~30–50s wake-up) and SQLite resets on redeploy (each browser gets its own isolated session while running).
- **Text eval vs. real noisy rooms:** The 42-case eval is text-based, and the 5-language audio round-trip used clean `Bulbul v3` speech rather than noisy multi-speaker room microphones.
- **No silent auto-execution:** Pakka cannot pay UPI bills, send WhatsApp/emails, or read banks directly — it stages safe links for manual approval.
- **Live voice agent (`Samvaad`):** `WS /ws/voice-agent/{id}` works out of the box with `sarvam-105b-conversations` + `Bulbul v3`; dedicated hosted Samvaad requires optional workspace env IDs.
- **Demo content:** Sample day entries, inbox emails, and names (`Rohan`, `Priya`, `BESCOM Account #4419`) are fictional.

---

## Documentation

[Cowork Setup (MCP + Managed Agent)](cowork/README.md) · [Cowork `SKILL.md`](cowork/SKILL.md) · [OpenAPI 3.1](cowork/openapi.json) · [Samvaad Voice Agent](voice-agent/README.md)

<p align="center">Built solo by <b>Siddharth Sahay</b> for the Sarvam AI Year-End Hackathon (Dec 25–30, 2026)</p>
