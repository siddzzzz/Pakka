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
  <img alt="Tests Passing" src="https://img.shields.io/badge/tests-202_passing-10B981" />
  <img alt="Speak Gate Eval" src="https://img.shields.io/badge/Speak_Gate-96.4%25_(0%2F8_false_int)-10B981" />
  <img alt="Tool Sandbox" src="https://img.shields.io/badge/AST_Sandbox-12%2F12_blocked-18181B" />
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

<p align="center">
  <img src="docs/flagship-showcase.png" alt="Mochi Blob dynamic hero stage alongside the self-designing AST-sandboxed Agent Tool Forge" width="100%" />
</p>

## Inside the App

| **Mochi Hero Stage — Today Ledger & `No delay` Locks** | **3-Hour Range (`11 AM – 2 PM`) & Mid-Span Overlap** |
| :---: | :---: |
| ![Pakka Mochi Blob Hero Stage with live status bubble, Pick Top 3 cap, and No delay bill](docs/mochi-hero-stage.png) | ![Pakka Calendar tomorrow view showing Morning Subah, Afternoon Dopahar, 3-hour Shopping block overlapping Dentist checkup at 12:30 PM](docs/calendar-3h-overlap.png) |
| **Focus Room, Micro-Steps & Tab-Drift Guard** | **Energy Heatmap, Tool Forge v2 & `.ics` Calendar Sync** |
| ![Pakka Focus Room modal with Mochi countdown ring, micro-steps checklist, and Tab-Drift Guard](docs/focus-room.png) | ![Pakka Insights showing Tool Forge v2 auto-triggers, Energy and Promise Heatmap, External .ics Calendar Sync, and JSON Backup](docs/energy-heatmap-sync.png) |
| **Self-Designing Agent Tool Forge (`split_bill`, `pomodoro_split`)** | **Morning 3-Promise Cap (`Pick Top 3`)** |
| ![Pakka Insights Agent Tool Forge showing sandboxed split_bill Python code and usage count](docs/tool-forge-insights.png) | ![Pakka Morning 3-Promise Cap triage modal to pick top 3 promises](docs/morning-triage.png) |
| **Virtual IST Test Clock (`9:00 PM` Reminder + `Overdue`)** | **Mobile Mochi Experience (`390×844`)** |
| ![Pakka simulated IST test clock firing T-0 reminder with Overdue badges and 3-hour Shopping label](docs/simulated-clock-night.png) | ![Pakka mobile 390x844 view with Mochi Blob dynamic hero stage](docs/mobile-mochi.png) |
| **Activity & Privacy Filter (with 1-Tap `Keep` Rescue)** | **60-Second Circuit Breaker (`No delay` Protection)** |
| ![Pakka Activity and Privacy Filter showing ignored chat, dropped polite filler, Saved note badge, and Keep button](docs/privacy-filter.png) | ![60-second Voice Agent Circuit Breaker modal refusing deferral of a protected electricity bill](docs/circuit-breaker.png) |

<p align="center">
  <img src="docs/overlap-before-after.png" alt="Side-by-side comparison before and after tapping Auto-Resolve Overlap on the 10 AM IST clash" width="100%" />
</p>

<p align="center">
  <img src="docs/mobile-showcase.png" alt="Pakka mobile-first 390x844 interface showing Today ledger and Calendar 10 AM overlap side-by-side" width="92%" />
</p>

---

## Try It in 60 Seconds

1. Open **[pakka-indol.vercel.app](https://pakka-indol.vercel.app)** *(live API: [health](https://pakka-api-oz62.onrender.com/api/health) · [Swagger docs](https://pakka-api-oz62.onrender.com/docs))*. A first-time **How to Use** guide pops up with quick sample prompts (reopen anytime via **`?`** in the header). Every browser gets its own isolated private session.
2. Click **Load 1-Click Demo (Free)** (or **Demo** in the top right) for an instant, **zero-API-cost** sample day (chatter, polite filler, `No delay` bill, outbound deck, inbound rent receipt, 10 AM overlap, daily DSA habit, and chronotype history).
3. Tap **Start Now** on any task to open the **Focus Room** (Mochi countdown ring, `Break Down` micro-steps, and **Tab-Drift Guard**), or tap **Pact** to share a read-only accountability link.
4. Open **Calendar** → tap **Tmrw** to see the side-by-side **10:00 AM IST** overlap and click **Auto-Resolve Overlap**, or click any empty hour slot to quick-add with a proactive danger-slot warning.
5. Open **Insights** to explore the **Energy & Promise Heatmap**, **`.ics` Calendar Sync**, **Backup & Restore (JSON)**, **Tool Forge v2**, **9 PM Daily Debrief** (`Bulbul v3`), **10s Voice Clone** (`Content Studio`), **Cowork Managed Agent**, or **Prism vs. Token Factory** Speed Race.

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

### 4. 28-Case Live CoT Shadow Brain, Speak-Gate & Tool-Forge Eval (`evals/brain_eval_latest.json`)

Re-run offline summary anytime with `python evals/run_brain_eval.py --saved` (live script: [`evals/run_brain_eval.py`](evals/run_brain_eval.py)).

| Metric | Live Result |
| --- | :---: |
| **Ambient Speak-Gate Accuracy** (`speak` vs `silent_shadow`) | **27 / 28 (`96.4%`)** |
| **Passive Room False Interruptions** (family/friend/TV chatter) | **0 / 8 (`0.0%`)** |
| **Tool Routing Hit Rate** (commitments, completions, lookups, Tool Forge) | **18 / 19 (`94.7%`)** |
| **Multi-Hour Range Duration Accuracy** (`11–2` = `180m`, `4–6` = `120m`) | **2 / 2 (`100%`)** |
| **Self-Designing Tool Forge** (forged + ran `split_bill` & `emi_calc` in 1 turn) | **2 / 2 (`100%`)** |
| **AST Security Sandbox** (blocked `os`/`eval`/`open`/dunders vs pure math) | **12 / 12 attacks blocked · 4 / 4 safe allowed** |
| **Polite Hindi/Hinglish Compliance** (`आप` / `aap` honorifics) | **9 / 9 (`100%`)** |
| **End-to-End `Sarvam 105B` CoT Latency** | **`480 ms` median · `1,598 ms` p95** |

*Honest note:* On the 1 miss (`c1`: *"yaar kal 11 se 2 baje tak shopping jaungi"*), Pakka chose `silent_shadow` because of the casual `"yaar"` cue — yet **still scheduled** the full `180 min` Shopping block quietly in the background without interrupting.

### 5. Real `Bulbul v3` Audio Proof Clips ([`docs/audio/`](docs/audio/manifest.json))

| Clip | Language | Size | What It Demonstrates |
| --- | :---: | :---: | :--- |
| [`01-hindi-stressed-empathy.mp3`](docs/audio/01-hindi-stressed-empathy.mp3) | `hi-IN` | `88 KB` | Calm, polite Devanagari empathy for interview stress |
| [`02-hinglish-3h-range.mp3`](docs/audio/02-hinglish-3h-range.mp3) | `hi-IN` | `118 KB` | Polite Hinglish confirmation of 3-hour Shopping & Dentist clash |
| [`03-tamil-mirror-bill.mp3`](docs/audio/03-tamil-mirror-bill.mp3) | `ta-IN` | `89 KB` | Native Tamil mirrored bill reminder |
| [`04-telugu-mirror-bill.mp3`](docs/audio/04-telugu-mirror-bill.mp3) | `te-IN` | `74 KB` | Native Telugu mirrored bill reminder |
| [`05-no-delay-circuit-breaker.mp3`](docs/audio/05-no-delay-circuit-breaker.mp3) | `hi-IN` | `91 KB` | Respectful `No delay` pushback on electricity bill |
| [`06-excuses-mirror-debrief.mp3`](docs/audio/06-excuses-mirror-debrief.mp3) | `en-IN` | `111 KB` | 9 PM Excuses Mirror summary |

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

## Chain-of-Thought Evolution & Self-Designing Tool Forge

Early versions of Pakka relied on static keyword rules and regex triggers to spot promises, questions, or follow-ups — which broke whenever someone spoke naturally in messy Hindi, Hinglish, or regional speech. **Pakka now runs on a single unified `Sarvam 105B` Chain-of-Thought (CoT) Shadow Brain** ([`brain_agent.py`](backend/services/brain_agent.py)) that reasons over your entire day before acting:

| Evolution Step | Before (Static Rules) | Now (CoT Shadow Brain) |
| --- | --- | --- |
| **Understanding intent** | Required exact catch-phrases | Reasons over true meaning — even recovers heavy STT typos (*"Rangers Doon State"* → *Avengers Doomsday*, *"go out"* → *GoSome*) |
| **When to speak** | Binary wake-word check | Classifies **`social_scene`** (`talking_to_pakka`, `followup_reply`, `phone_call`, `family_chat`, `thinking_aloud`, `media_playback`, `quiet_solo`) and chooses **`speak`** (`conf >= 0.65`), **`whisper_ui_only`** (silent UI note), or **`silent_shadow`** (0 audio, quiet logging) |
| **Tone & politeness** | One fixed phrasing | Detects emotional `tone` (`stressed`, `urgent`, `tired`, `procrastinating`, `casual`, `reflective`) and always replies respectfully (`आप` / `aap`, `कीजिए` / `kijiye`) |
| **Language & script** | Mixed default replies | Mirrors exact spoken language & script (Devanagari Hindi, Roman Hinglish, English, or 10 Indian languages via `Mayura` + `Bulbul v3`) |
| **Duration & overlaps** | Fixed `60 min` blocks | Multi-hour ranges (`"11 से 2 बजे तक shopping"`) store **one** `180 min` block (`end_iso` + `duration_minutes`) with true **interval overlap** checks and `.ics`/GCal end times |
| **Multi-turn memory** | Forgot prior turn | Tracks 3-minute pending slots (`city`, `phone`, `time`, `clarification`), rolling room flow, completed tasks, notes, and both sides of recent turns in `build_day_context()` |
| **Voice check-offs** | Button tap only | Saying you finished one or more tasks checks them off directly in SQLite (`COMMITMENT_COMPLETED`) and updates your Promise Score |
| **Self-authored tools** | Fixed built-in actions | **AST-sandboxed Tool Forge** ([`tool_forge.py`](backend/services/tool_forge.py)) lets Pakka write, store, and reuse its own Python tools & `https://` launchers when a helper is missing |
| **Transparency** | Black-box output | Collapsible **`How Pakka reasoned`** panel + tone, language, room-scene, and `Silent note` pills on every card |

### Real Live CoT Trace (`sarvam-105b-conversations`, Warm Latency `322–588 ms`)

- **Stressed Hindi speech** (*"अरे यार बहुत stress हो रहा है, कल interview है Sarvam का"*, **`411 ms`**) → `tone=stressed`, `speak_decision=speak`, proactively invokes `lookup_schedule` + `prep_brief`, and responds calmly in Devanagari Hindi (*"जी… चिंता मत कीजिए, आप अच्छे से कर लेंगे।"*).
- **Multi-hour Hinglish range** (*"yaar kal 11 se 2 baje tak shopping jaungi"*, **`490 ms`**) → `tone=casual`, `add_commitment(Shopping, 11:00→14:00, 180m)`, replies politely in Roman Hinglish.
- **Passive family chatter** (*"arre yaar aaj lunch mein bahut mazaa aaya tha ghar pe"*, **`322 ms`**) → `tone=reflective`, `social_scene=family_chat`, **`speak_decision=silent_shadow`** (stays completely quiet — zero Bulbul interruption).

### Self-Designing Tool Forge (AST-Sandboxed)

When removing procrastination friction requires a small helper that doesn't exist yet (splitting a group bill, calculating EMI/GST/discounts, unit conversions, or custom 1-tap `https://` launchers), Pakka Brain can author and save its own reusable tool in the session-scoped `custom_tools` table via **`create_tool`**, **`run_custom_tool`**, and **`delete_custom_tool`** (REST API: `GET/POST /api/tools`, `POST /api/tools/{id}/run`, `DELETE /api/tools/{id}`).

- **Security boundary:** Every Python tool is **AST-validated** before saving or executing — `os`, `sys`, `subprocess`, `socket`, `open()`, `eval()`, `exec()`, `getattr()`, dunder traversal (`__class__`), and arbitrary imports are strictly blocked. Only pure math/logic stdlib modules (`math`, `datetime`, `re`, `json`, `statistics`, `decimal`, `fractions`) or `https://` URL templates are permitted.
- **Visible & inspectable:** Every forged tool appears under **Insights → Agent Tool Forge** with its run count, collapsible sandboxed code viewer, and delete control.

---

## Anti-Procrastination Game-Changers & Interactive Experience

- **Mochi Blob Dynamic Hero Stage:** A 60 fps spring-physics 2D companion (`MochiAvatar.tsx`) that reacts to listening, thinking, filler dropped, schedule clashes, `No delay` locks, verified proofs, and cozy night-time debriefs — with a fullscreen **Full Stage** toggle.
- **Focus Room & Tab-Drift Guard:** Single-task sprint modal with Mochi inside a `5m`/`15m`/`25m`/`50m` SVG countdown ring, `Break Down` micro-steps checklist, an `"I got distracted"` gentle reset, and automatic >20s tab-switch detection with chime + OS desktop notification.
- **Root-Cause Procrastination Diagnosis:** Four one-tap Circuit Breaker blockers (*Too big*, *Low energy*, *Perfectionism*, *Waiting on someone*) with `Mayura`-translated WhatsApp draft nudges.
- **Recurring Habits, Streaks & Shareable Pacts:** `daily`/`weekdays`/`weekly`/`monthly` auto-spawning commitments with streak counters and unchecked micro-step carryover, plus public read-only `/?pact=<code>` pages and downloadable PNG accountability cards.
- **Chronotype Energy Heatmap & Proactive Warnings:** `Morning`/`Afternoon`/`Evening`/`Night` `peak`/`steady`/`danger` win rates inside **Insights**, plus a proactive move-to-peak-slot suggestion when scheduling into a danger window.
- **External `.ics` Calendar Sync, Tool Forge v2, PWA & JSON Backup:** Pure-Python RFC 5545 `.ics` feed sync with bidirectional collision checks, event-triggered Tool Forge hooks (`on_defer`, `on_complete`, `on_morning`) with read-only day context `ctx`, installable PWA + desktop reminder chimes, full inline CRUD with 7s Undo, `POST /api/webhook/quick-capture`, and portable JSON Export/Import.
- **7 Habit-Breaking Tools** ([`game_changers.py`](backend/services/game_changers.py)): Private **Promise Score** & Bilateral Trust Memory, **Excuses Mirror** (categorized deferral patterns in the 9 PM debrief), **Proof-to-Unlock** (`Document AI` + `Sarvam Prism` verification), **Morning 3-Promise Cap** triage (`Pick Top 3`), **One-Tap Voice Note MP3** (`Mayura` + `Bulbul v3`), **Live Free-Gap Matcher**, and **Loop in a Friend / 5-Min Body-Doubling** check-ins.
- **Virtual IST Test Clock & `Clear All`:** Shift simulated time inside Pakka (`+15 min`, `+1 hr`, `5:45 PM T-15`, `9:00 PM Debrief`, `Tmrw 9:45 AM`) with a live amber banner across Header, Calendar's moving red line, `Overdue` badges, and Mochi's night mode — then snap back with **Sync Real Time**.
- **Voice Latency & Action Optimization:** 300-second search cache (`0 ms` repeats), `1.8s` RSS cap (skips slow web fetches on instant deep-link lookups), `model`-pinned `Sarvam 105B` CoT in a single turn, concise `<= 135 char` Bulbul speech trimming (cuts TTS wait ~2×), and proactive browser audio unlocking so spoken replies play reliably without silence.

---

## Architecture

```mermaid
flowchart LR
  U([You · Mic / Text / PDF]) --> W[Pakka Web UI · Mochi Stage<br/>Echo-safe VAD · 1.5s RAM buffer · Audio unlock]
  W --> API[FastAPI Backend<br/>Session-isolated · 0B audio saved · Credit Guard]
  API --> IN[Saaras v4 Auto · Dictate · Document AI]
  IN --> BRAIN[Sarvam 105B CoT Shadow Brain<br/>Tone · Social Scene · Full-Day Context]
  BRAIN --> GATE{{Ambient Speak Gate<br/>speak >= 0.65 · whisper_ui_only · silent_shadow}}
  GATE --> PRISM[Sarvam Prism<br/>74 ms median Sincerity & Deferral Gates]
  PRISM --> DET{{Deterministic Python<br/>Indian time slots · True interval overlaps<br/>No-delay lock · Translation number check}}
  DET --> FORGE[Self-Designing Tool Forge<br/>AST-sandboxed Python · URL templates]
  DET --> COWORK[Cowork Agent & MCP<br/>First-mile drafts · Safe UPI intent]
  DET --> VOICE[Bulbul v3 · Content Studio<br/>Polite MP3 replies · 9 PM debrief]
  W <-->|60s Circuit Breaker| SAMVAAD[Voice Agents · Samvaad<br/>WS /ws/voice-agent]
  PRISM -.->|Speed Race| TF[Token Factory<br/>Qwen · Gemma · DeepSeek]
```

- **Modular FastAPI layout:** Domain routers live cleanly under [`backend/routers/`](backend/routers/) (`execution.py`, `tools.py`, `contacts.py`, `game_changers.py`) mounted from `backend/main.py`.
- **Plain code enforces all rules:** Dates, Indian time-of-day slots (`subah` `09:00`, `dopahar` `14:00`, `shaam` `18:00`, `raat`/`dinner` `21:00`, explicit clock always wins), multi-hour ranges & true interval overlap detection, `No delay` protection, subject-match merge guards, translation number checks, AST tool sandboxing, and TTS sanitization run strictly in Python.
- **Privacy & safety by default:** 0 bytes of audio written to disk; per-browser `localStorage` session isolation (`X-Pakka-Session`); per-IP rate limiting (`20/min`) and daily cap (`200/day`); no auto-send or auto-pay.

---

## Also Included

- **Action Prep & Interview Briefs:** Direct requests (*"Prepare an interview prep doc for Razorpay"* or Hinglish *"मुझे analysis group के associate role का job interview में help कर दो prepare करने के लिए"*) run cached **live web research** (Google News RSS `en-IN`, `1.8s` timeout) and generate a downloadable `.md` brief with real source links.
- **Read-Only Email Auto-Schedule:** Scans Gmail IMAP (or built-in sample inbox), drops promotional newsletters, and schedules real bills & deadlines.
- **Automatic Saved Notes:** Important non-schedule facts (Wi-Fi passwords, preferences, references) save quietly (deduplicated) under **Saved Notes**.
- **Calendar Time-of-Day Categories & Quick Actions:** `Morning · Subah`, `Afternoon · Dopahar`, `Evening · Shaam`, and `Night · Raat` buckets above the hourly overlap grid, plus 1-tap `tel:` / WhatsApp staging for saved contacts (Indian family alias groups like `Mamma`/`Mumma`/`मम्मी`) and live India-first deep links (`BookMyShow`, `District`, `Google Flights`, `IRCTC`, `Google Maps`, `Zomato`, `Swiggy`, `Amazon`, `Flipkart`).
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
python -m unittest discover -s tests -v         # 202 offline unit & API tests
python evals/run_eval.py --saved                 # Re-score 42-case Prism eval + 5-lang audio (0 credits)
python evals/run_brain_eval.py --saved           # Re-score 28-case CoT/Speak-Gate/Sandbox eval (0 credits)
python scripts/audit_score.py                    # Local Sarvam-powered rubric self-audit
python cowork/pakka_agent.py "Pay BESCOM bill Rs 2450 by tomorrow 6 PM IST"
```

Every push to `main` runs **GitHub Actions CI** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)): secret-leak scan, Python unit/API tests, TypeScript `tsc --noEmit`, and production Vite build.

---

## Known Limits & Honest Disclosures

- **Render free tier cold starts & ephemeral SQLite:** The live API sleeps after 15 minutes of inactivity (~30–50s wake-up) and SQLite resets on redeploy (each browser gets its own isolated session while running). Use **Insights → Backup & Restore (JSON)** anytime to preserve your tasks, contacts, rules, and forged tools across redeploys.
- **Text eval vs. real noisy rooms:** The 42-case eval is text-based, and the 5-language audio round-trip used clean `Bulbul v3` speech rather than noisy multi-speaker room microphones.
- **No silent auto-execution:** Pakka cannot pay UPI bills, send WhatsApp/emails, or read banks directly — it stages safe links for manual approval.
- **Live voice agent (`Samvaad`):** `WS /ws/voice-agent/{id}` works out of the box with `sarvam-105b-conversations` + `Bulbul v3`; dedicated hosted Samvaad requires optional workspace env IDs.
- **Demo content:** Sample day entries, inbox emails, and names (`Rohan`, `Priya`, `BESCOM Account #4419`) are fictional.

---

## Documentation

[Cowork Setup (MCP + Managed Agent)](cowork/README.md) · [Cowork `SKILL.md`](cowork/SKILL.md) · [OpenAPI 3.1](cowork/openapi.json) · [Samvaad Voice Agent](voice-agent/README.md)

<p align="center">Built solo by <b>Siddharth Sahay</b> for the Sarvam AI Year-End Hackathon (Dec 25–30, 2026)</p>
