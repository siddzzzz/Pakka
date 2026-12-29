<p align="center">
  <img src="docs/logo.svg" width="88" alt="Pakka logo — quiet ambient listening ring with a locked checkmark" />
</p>

<h1 align="center">Pakka</h1>

<p align="center"><b>Scheduling is easy. Actually finishing is the hard part.</b></p>

<p align="center">
  Most apps politely let you type a task, miss it, and hit <b>Snooze</b> until next month.<br/>
  <b>Pakka</b> is an ambient <b>anti-procrastination execution system</b> (with <b>Mochi</b>, your live voice companion)<br/>
  that captures real commitments from messy Hinglish &amp; regional speech, drops polite filler, locks deadlines that refuse excuses,<br/>
  and walks you from <i>&ldquo;kal karunga&rdquo;</i> to <b>done</b> — built solo on all <b>11 Sarvam AI products</b> for <b>Stop Procrastinating</b> (Resolution 05).
</p>

<p align="center">
  <a href="https://pakka-indol.vercel.app"><b>Open the live app →</b></a> ·
  <a href="docs/pakka-final-demo.mp4"><b>Watch the 2:16 final demo (Hinglish + Mochi)</b></a> ·
  <a href="#what-makes-pakka-different-ast-sandboxed-tool-forge">AST Sandbox</a> ·
  <a href="#why-pakka-is-not-an-ordinary-scheduler">Why not a scheduler?</a> ·
  <a href="#complete-feature-map">All features</a> ·
  <a href="#live-benchmarks-and-eval-results">Evals</a>
</p>

<p align="center">
  <a href="https://github.com/siddzzzz/Pakka/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/siddzzzz/Pakka/actions/workflows/ci.yml/badge.svg" /></a>
  <img alt="Live on Vercel" src="https://img.shields.io/badge/Live_Demo-pakka--indol.vercel.app-000000?logo=vercel&logoColor=white" />
  <img alt="Sarvam Products" src="https://img.shields.io/badge/Sarvam_AI-11%2F11_products-10B981" />
  <img alt="Indian Languages" src="https://img.shields.io/badge/Indian_Languages-10_%2B_English-18181B" />
  <img alt="Prism Eval" src="https://img.shields.io/badge/Prism_Eval-95.2%25_(0%2F20_false_pos)-10B981" />
  <img alt="Speak Gate Eval" src="https://img.shields.io/badge/Speak_Gate-96.4%25_(0%2F8_false_int)-10B981" />
  <img alt="Audio Privacy" src="https://img.shields.io/badge/Audio_Saved-0_bytes_(RAM_only)-18181B" />
  <img alt="Tests Passing" src="https://img.shields.io/badge/tests-204_passing-10B981" />
  <img alt="Tool Sandbox" src="https://img.shields.io/badge/AST_Sandbox-12%2F12_blocked-18181B" />
</p>

> **One promise:** Pakka removes the friction to *start* without making you passive — it refuses repeat snoozing on what matters, never auto-sends messages, never moves money, and stays silent during family conversations unless addressed directly.

<p align="center">
  <img src="docs/workspace-2col-desktop.png" alt="Pakka 2-column desktop workspace with sticky Mochi Hero Stage on the left and Promise Ledger with No delay locks and overlaps on the right" width="100%" />
</p>

<p align="center">
  <a href="docs/pakka-final-demo.mp4"><img src="docs/pakka-demo.webp" alt="Pakka narrated product walkthrough (click for 2:16 final demo MP4 with expressive Hinglish Mochi voiceover)" width="100%" /></a><br/>
  <sub>Click above for the <b><code>docs/pakka-final-demo.mp4</code></b> (<b>2:16</b>, Hinglish roaming Mochi + Smart Anti-Laziness Blocker + <b>Bulbul v4-flash</b>) · Also available: <a href="docs/pakka-mochi-showcase.mp4">65s Mochi showcase</a> &amp; <a href="docs/pakka-demo.mp4">65s narrated walkthrough</a>.</sub>
</p>

---

## What Makes Pakka Different: AST-Sandboxed Tool Forge

Most AI apps are **locked inside a fixed list of hardcoded tools** — the moment you ask for something slightly outside the template, they apologize or hallucinate. On the other extreme, letting an LLM run raw `exec()` on a server is a security nightmare.

**Pakka solves both.** When removing procrastination friction requires a small helper that doesn't exist yet (splitting a group dinner with tip, calculating EMI/GST/study timers, building custom `https://` launchers, or running a personal rule every time you defer a task), **Mochi writes, validates, saves, and executes its own reusable Python tool inside a strict AST Security Sandbox** ([`tool_forge.py`](backend/services/tool_forge.py)):

| Sandbox Layer | What It Guarantees | Live Eval Result |
| --- | --- | :---: |
| **AST Allowlist Validation** | Parses Python into an Abstract Syntax Tree *before* saving or running — rejects forbidden AST nodes, imports, and attributes statically | **`12 / 12` attack classes blocked** (`os`, `sys`, `subprocess`, `socket`, `open()`, `eval()`, `exec()`, `getattr()`, `__class__` dunder traversal) |
| **Pure Stdlib Only** | Permits only safe math/logic modules (`math`, `datetime`, `re`, `json`, `statistics`, `decimal`, `fractions`) or validated `https://` URL templates | **`4 / 4` safe helpers allowed & executed in 1 turn** |
| **Read-Only Day Context (`ctx`)** | 2-arg `def run(args, ctx):` receives safe read-only snapshots (`now_ist`, `today_tasks`, `overdue_count`, `completed_today`, `open_count`) — **never** write access to your DB or disk | Backwards-compatible with 1-arg `def run(args):` |
| **Lifecycle Event Hooks** | Forged tools can run automatically on `on_defer`, `on_complete`, or `on_morning` — not just manually | Seeded demo hook `daily_focus_plan` fires live on defer |
| **Full Human Transparency** | Every tool appears under **Insights → Tools & Sync → Agent Tool Forge** with its run count, collapsible Python source, **Copy**, interactive JSON **`Run Test`**, and **Delete** | Zero black-box code execution |

> **Why this matters for stopping procrastination:** every user's friction looks different. Instead of shipping a bloated app trying to guess 100 edge cases, Pakka **safely extends itself around your real blockers** — while keeping every line of AI-authored code sandboxed, readable, and under your control.

---

## Why Pakka Is Not an Ordinary Scheduler

Every calendar and to-do app fails at the **same** moment: **after** the task is on your list. You schedule *"finish report"*, *"pay bill"*, *"practice DSA"*, or *"prepare for interview"* — and then you don't do it. You hit **Snooze**, shift it to tomorrow, and pile up guilt until the app becomes noise you ignore.

Pakka attacks **every link in the procrastination chain**:

| Where Normal Schedulers Fail | How Pakka Breaks the Loop |
| --- | --- |
| Force tedious manual typing before you even commit | Listens quietly in **10 Indian languages + English** (RAM-only, 0B saved) and drops Indian polite filler (*"haan yaar pakka milte hain"*) via `Sarvam Prism` (`74 ms` median, `0/20` false positives) |
| Treat `"Pay electricity bill"` the same as `"maybe organize photos"` | **`No delay` locks** block delaying critical tasks (`tuition`, `exam`, `interview`, `doctor`, `bill`, `deadline`) on the **very first attempt** — across voice, Calendar, and Defer |
| Let you silently push a task back 5 times | **Unified 3-Way Reschedule Guard** enforces the same limit across **voice**, **Calendar shifts (`+30m`/`+1h`/`Tmrw`)**, and **Defer**: moving *earlier* is always free; repeated delays (`>= 2` with avoidance risk) trigger the **60-Second Voice Agent Circuit Breaker** |
| Show a giant intimidating task title with zero first step | **1-Tap `Break Down`** splits tasks into concrete micro-steps (`Sarvam 105B`) and launches the **Focus Room** with Mochi inside a sprint ring + **Tab-Drift Guard** |
| Leave you guessing *why* you keep avoiding a task | **4-Way Root-Cause Diagnosis** (*Too big*, *Low energy*, *Perfectionism*, *Waiting on someone* with `Mayura`-translated WhatsApp nudges) + **Excuses Mirror** inside your **9 PM Daily Debrief** |
| Let you schedule tough work in your worst energy hour | **Chronotype & Energy Heatmap** (`Morning`/`Afternoon`/`Evening`/`Night`) spots your `danger` windows and proactively warns you with a 1-tap **Move to Peak Slot** button |
| Break your flow when you're actually working | **Ambient Speak Gate** (`96.4%` accuracy, `0/8` passive false interruptions) keeps Mochi completely silent during family chatter, phone calls, or mumbling |

---

## Complete Feature Map

### 1. Stopping Procrastination (The Execution Loop)
- **Focus Room & Tab-Drift Guard:** Full-screen single-task sprint modal with Mochi inside a `5m`/`15m`/`25m`/`50m` SVG countdown ring, live micro-steps checklist, an **`"I got distracted"`** gentle refocus trigger, and automatic **>20s tab-switch detection** (gentle chime + OS desktop notification + welcome-back banner).
- **Task Decomposition (`Break Down`):** Splits any overwhelming commitment into small, concrete checkable micro-steps (`Sarvam 105B` with keyword-tailored offline fallback) and tracks live progress right on the task card.
- **Unified 3-Way Reschedule Guard:** One shared rule (`apply_reschedule_guard()`) governs **voice reschedules**, **Calendar quick-shifts**, and **Defer buttons** — protected tasks refuse delays immediately, regular tasks allow 1 reschedule and trigger the **60s Circuit Breaker** on repeat avoidance, and moving tasks *earlier* is always encouraged.
- **4-Way Root-Cause Diagnosis:** One-tap blockers inside the Circuit Breaker (*Too big*, *Low energy*, *Perfectionism*, *Waiting on someone*) give tailored counter-moves — including `Mayura`-translated WhatsApp drafts when blocked on someone else.
- **60-Second Voice Agent Circuit Breaker (`Samvaad`):** Live voice coaching (`AsyncSamvaadAgent` + `WS /ws/voice-agent/{id}`) that stops endless snoozing and locks your first 2 lines immediately.
- **Recurring Habits & Streak Counters:** `daily`, `weekdays`, `weekly`, and `monthly` commitments auto-spawn the next occurrence on completion, increment your **streak**, and carry unchecked micro-steps forward.
- **Morning 3-Promise Cap (`Pick Top 3`):** Integrated right into Mochi's **Day Glance strip** so you commit to 3 real wins instead of maintaining a guilty wishlist.
- **Excuses Mirror & 9 PM Daily Debrief (`Bulbul v3`):** Categorizes deferral excuses, summarizes kept vs. missed promises, flags unscheduled tomorrow items, and reads it aloud in your chosen Indian language (or your **10s cloned voice**).
- **Private Promise Score & Bilateral Trust Memory:** Tracks your own follow-through privately alongside per-person reliability (so you know who needs an earlier nudge buffer).
- **Shareable Accountability Pacts (`/?pact=<code>`):** Generate a public read-only pact link (never leaks private notes/schedules), send via WhatsApp, or download a PNG accountability card.
- **Proof-to-Unlock & If-Then Triggers:** Upload a receipt/screenshot (`Document AI` + `Sarvam Prism` check) to unlock completion, create context-based *If-Then* rules (*"Ghar pahunchte hi → Call Mummy"*), catch **Live Free-Gap** quick wins, and ping a friend for 5-minute body-doubling.

### 2. Capture, Awareness & Companion Experience
- **Mochi Companion Stage:** 60 fps spring-physics 2D companion (`MochiAvatar.tsx`) with mood-matched breathing halos, caret speech bubble, unified mic/mode pill dock, **Day Glance strip** (`Pick Top 3`, `due`, `done`, clickable `overlaps`, `notes`), and **Full Stage** toggle. Responds naturally to both **Mochi** and **Pakka**.
- **Visible `"You said"` / `"You typed"` Transcripts:** Every voice or text turn renders what you said alongside its outcome (`Added`, `Answered`, `Filler skipped`, `Chat skipped`, `Saved note`, `Rescheduled`) right inside Mochi's panel — plus clean **Recent Activity** cards with 1-tap `Keep` rescue.
- **10 Indian Languages + English (Zero-Config Auto-Detect):** `Saaras v4` (`language_code="unknown"`) + `Dictate` in RAM (**0 bytes written to disk**), `Mayura` translation with deterministic number integrity checks, and **8 selectable `Bulbul v3` voices** (`Shubh`, `Priya`, `Rahul`, `Neha`, `Pooja`, `Rohan`, `Kavya`, `Dev`) with a cached **`▶ Preview`** button.
- **Unified `Sarvam 105B` CoT Shadow Brain:** Reasons over full-day context, emotional `tone`, and `social_scene` (`talking_to_pakka`, `followup_reply`, `phone_call`, `family_chat`, `thinking_aloud`, `media_playback`, `quiet_solo`) to decide **`speak`**, **`whisper_ui_only`**, or **`silent_shadow`** — mirroring exact spoken script (Devanagari Hindi, Roman Hinglish, English, or regional scripts) politely (`आप`/`aap`, `कीजिए`/`kijiye`).
- **Multi-Hour Ranges & True Interval Overlap Calendar:** `"11 से 2 बजे तक shopping"` creates **one** `180 min` block with true interval overlap checks across `Morning · Subah`, `Afternoon · Dopahar`, `Evening · Shaam`, and `Night · Raat` buckets, click-to-quick-add with proactive `danger`-slot warnings, inline edit/delete + **7s Undo toast**, and 1-tap **Auto-Resolve Overlap**.
- **Voice Check-Offs & Direct Schedule Lookups:** Saying you finished a task checks it off immediately; asking *"Mera kal ka schedule kya hai?"* lists real tomorrow items (or clearly confirms the day is free) with zero stalling filler.
- **Self-Designing Tool Forge v2 (AST-Sandboxed):** Authors and reuses safe Python tools (`math`, `datetime`, `re`, `json`, `statistics`, `decimal`, `fractions`) and `https://` launchers — now with **event triggers** (`manual`, `on_defer`, `on_complete`, `on_morning`), read-only day context `ctx`, and interactive **Copy + Run Test** inside **Insights → Tools & Sync**.
- **External `.ics` Sync, Email Scan, Document AI & Backup:** Pure-Python RFC 5545 `.ics` feed import with bidirectional collision detection; read-only Gmail IMAP / Sample Inbox deadline scanning; PDF/image notice parsing; **Action Prep & Interview Briefs** with live cached web research (downloadable `.md`); saved contact aliases (`Mamma`/`Mumma`/`मम्मी`) for 1-tap `tel:`/WhatsApp staging; automatic deduplicated **Saved Notes**; `POST /api/webhook/quick-capture`; installable **PWA** + OS reminder chimes; and **Portable JSON Backup & Restore**.
- **3-Tab Insights & First-Time Guide:** Organized into **`Habits` · `Tools & Sync` · `Voice & AI`** with a crisp **How to Use** onboarding modal (reopen anytime via **`?`**), **Virtual IST Test Clock** (with `Clear All Session Data` tucked inside), and calm **`max-w-6xl` 2-column desktop** / zero-overflow **`390×844` mobile** layout.

---

## Inside the App

| **First-Time Onboarding Guide (Reopen Anytime via `?`)** | **3-Tab Insights (`Habits` · `Tools & Sync` · `Voice & AI`) + Voice Preview** |
| :---: | :---: |
| ![Pakka first-time How to Use modal with Mochi, 4 guide cards, sample prompts, and 1-Click Demo button](docs/how-to-use-modal.png) | ![Pakka Insights Voice and AI tab with Bulbul v3 8-voice selector, Preview button, Voice Clone, and Prism Speed Race](docs/insights-3tab.png) |
| **Focus Room, Micro-Steps & Tab-Drift Guard** | **Energy Heatmap, Tool Forge v2 & `.ics` Calendar Sync** |
| ![Pakka Focus Room modal with Mochi countdown ring, micro-steps checklist, and Tab-Drift Guard](docs/focus-room.png) | ![Pakka Insights showing Tool Forge v2 auto-triggers, Energy and Promise Heatmap, External .ics Calendar Sync, and JSON Backup](docs/energy-heatmap-sync.png) |
| **3-Hour Range (`11 AM – 2 PM`) & Mid-Span Overlap** | **Self-Designing Agent Tool Forge (`split_bill`, `pomodoro_split`)** |
| ![Pakka Calendar tomorrow view showing Morning Subah, Afternoon Dopahar, 3-hour Shopping block overlapping Dentist checkup at 12:30 PM](docs/calendar-3h-overlap.png) | ![Pakka Insights Agent Tool Forge showing sandboxed split_bill Python code and usage count](docs/tool-forge-insights.png) |
| **Virtual IST Test Clock (`9:00 PM` Reminder + `Overdue`)** | **60-Second Circuit Breaker (`No delay` Protection)** |
| ![Pakka simulated IST test clock firing T-0 reminder with Overdue badges and 3-hour Shopping label](docs/simulated-clock-night.png) | ![60-second Voice Agent Circuit Breaker modal refusing deferral of a protected electricity bill](docs/circuit-breaker.png) |

<p align="center">
  <img src="docs/overlap-before-after.png" alt="Side-by-side comparison before and after tapping Auto-Resolve Overlap on the 10 AM IST clash" width="100%" />
</p>

<p align="center">
  <img src="docs/mobile-showcase.png" alt="Pakka mobile-first 390x844 interface showing Today ledger and Calendar 10 AM overlap side-by-side" width="92%" />
</p>

---

## Try It in 60 Seconds

1. Open **[pakka-indol.vercel.app](https://pakka-indol.vercel.app)** *(live API: [health](https://pakka-api-oz62.onrender.com/api/health) · [Swagger docs](https://pakka-api-oz62.onrender.com/docs))*. A quick **How to Use** guide pops up with clickable sample prompts (reopen anytime via **`?`**). Every browser gets its own isolated private session.
2. Click **Load 1-Click Demo (Free)** for an instant, **zero-API-cost** sample day (chatter, polite filler, `No delay` bill, daily DSA habit with streak, outbound deck, inbound rent receipt, 10 AM overlap, chronotype history, and saved note).
3. Tap **Start Now** on any task to enter the **Focus Room** (Mochi countdown ring, `Break Down` micro-steps, and **Tab-Drift Guard**), or tap **Pact** to share a read-only accountability link.
4. Try pushing back a `No delay` bill (by **voice**, **Calendar**, or **Defer**) to see the unified **60s Circuit Breaker** refuse repeat procrastination.
5. Open **Calendar** → tap **Tmrw** to see the side-by-side **10:00 AM IST** overlap and click **Auto-Resolve Overlap**, or click any empty **Night** hour slot to see the proactive danger-slot warning.
6. Open **Insights** → explore **`Habits`** (Promise Score, Energy Heatmap, Excuses Mirror, If-Then), **`Tools & Sync`** (Tool Forge v2, Contacts, `.ics` Sync, Email Scan, JSON Backup), and **`Voice & AI`** (9 PM Debrief, 8-voice **`Bulbul v3` selector + `▶ Preview`**, Voice Clone, Cowork Agent, and **Prism vs. Token Factory** Speed Race).

---

## Live Benchmarks and Eval Results

### 1. Live Production Latency (`pakka-indol.vercel.app` & `pakka-api-oz62.onrender.com`)

| Endpoint | Status | Live Latency | Notes |
| --- | :---: | :---: | --- |
| `GET https://pakka-indol.vercel.app` | `200` | **`192 ms`** | Production Vercel edge |
| `GET /api/health` (warm) | `200` | **`123 ms`** | Render API (`226 ms` 1st ping) |
| `POST /api/demo/instant?reset=true` | `200` | **`299 ms`** | Full sample day (`0` AI calls) |
| `GET /api/ledger` / `/api/notes` / `/api/insights/chronotype` | `200` | **`116–132 ms`** | Isolated SQLite session |
| `POST /api/ingest-text` (`"Mera kal ka schedule kya hai?"`) | `200` | **`2.49 s`** | `105B` CoT + `lookup_schedule` + `Bulbul v3` MP3 (`133 KB`) |
| `POST /api/ingest-text` (`"Haan yaar pakka milte hain kabhi"`) | `200` | **`3.22 s`** | `105B` CoT + `Bulbul v3` MP3 (`99 KB`, `0` tasks added) |

### 2. 42-Case Hinglish Sincerity Eval (`Sarvam Prism`, [`evals/results_latest.json`](evals/results_latest.json))

| Category | Cases | Correct | False Positives (put on calendar) | Latency |
| --- | :---: | :---: | :---: | :---: |
| **Hard commitments** (incl. mid-chat, `raat`, family dinner) | 12 | **11 / 12** | — | `74–97 ms` |
| **Indian polite filler** (*"haan yaar pakka milte hain"*) | 12 | **12 / 12** | **0 / 12** | `63–82 ms` |
| **Soft / conditional maybes** | 10 | **10 / 10** | — | `63–77 ms` |
| **Pure casual chatter** | 8 | **7 / 8** | **0 / 8** | `63–73 ms` |
| **Overall** | **42** | **40 / 42 (`95.2%`)** | **0 / 20 (`0%`)** | **`74 ms` median · `91 ms` p95** |

### 3. 5-Language Live Audio Round-Trip (`Bulbul v3` → RAM `Saaras v4` Auto-Detect)

| Input Language | Auto-Detected | Bulbul TTS | Saaras STT | Transcript Returned |
| --- | :---: | :---: | :---: | :--- |
| English (`en-IN`) | `en-IN` | `515 ms` | `172 ms` | `Send the pitch deck by 6 p.m. today.` |
| Hindi (`hi-IN`) | `hi-IN` | `554 ms` | `151 ms` | `कल सुबह 10:00 बजे बिजली का bill भरना है।` |
| Tamil (`ta-IN`) | `ta-IN` | `595 ms` | `157 ms` | `நாளை காலை 10 மணிக்கு bill கட்ட வேண்டும்.` |
| Telugu (`te-IN`) | `te-IN` | `554 ms` | `163 ms` | `రేపు ఉదయం 10 గంటలకు bill కట్టాలి.` |
| Bengali (`bn-IN`) | `bn-IN` | `589 ms` | `153 ms` | `কাল সকাল 10-টায় bill জমা দিতে হবে।` |

**5 / 5 exact auto-language detections** in `151–172 ms` with **0 bytes of audio saved to disk**.

### 4. Speed Race: Sarvam Prism vs. Token Factory

On `"Haan yaar pakka, kabhi milte hain jaldi."` (`POST /api/benchmark/race`): **`sarvam-prism`** returned **`filler` (`92.9%`) in `123 ms`** vs. Token Factory LLM average **`1,224 ms`** (`qwen38-27b`: `2,141 ms`, `gemma4`: `363 ms`, `deepseekv4.1-flash-1214`: `1,169 ms` — all three hedged to `soft`). **Prism was `9.95×` faster and got the verdict right.**

### 5. 28-Case Live CoT Brain, Speak-Gate & Tool-Forge Eval ([`evals/brain_eval_latest.json`](evals/brain_eval_latest.json))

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

### 6. Real `Bulbul v3` Audio Proof & TTS Findings ([`docs/audio/`](docs/audio/manifest.json))

| Clip | Language | Size | What It Demonstrates |
| --- | :---: | :---: | :--- |
| [`01-hindi-stressed-empathy.mp3`](docs/audio/01-hindi-stressed-empathy.mp3) | `hi-IN` | `88 KB` | Calm, polite Devanagari empathy for interview stress |
| [`02-hinglish-3h-range.mp3`](docs/audio/02-hinglish-3h-range.mp3) | `hi-IN` | `118 KB` | Polite Hinglish confirmation of 3-hour Shopping & Dentist clash |
| [`03-tamil-mirror-bill.mp3`](docs/audio/03-tamil-mirror-bill.mp3) | `ta-IN` | `89 KB` | Native Tamil mirrored bill reminder |
| [`04-telugu-mirror-bill.mp3`](docs/audio/04-telugu-mirror-bill.mp3) | `te-IN` | `74 KB` | Native Telugu mirrored bill reminder |
| [`05-no-delay-circuit-breaker.mp3`](docs/audio/05-no-delay-circuit-breaker.mp3) | `hi-IN` | `91 KB` | Respectful `No delay` pushback on electricity bill |
| [`06-excuses-mirror-debrief.mp3`](docs/audio/06-excuses-mirror-debrief.mp3) | `en-IN` | `111 KB` | 9 PM Excuses Mirror summary |
| [`tts-feedback-roman-pakka.mp3`](docs/audio/tts-feedback-roman-pakka.mp3) | `hi-IN` | `104 KB` | Raw Roman `"Pakka"`/`"Mochi"`/`"₹2,450"` A/B test |
| [`tts-feedback-devanagari-pakka.mp3`](docs/audio/tts-feedback-devanagari-pakka.mp3) | `hi-IN` | `117 KB` | Transliterated `"पक्का"`/`"मोची"` A/B test — confirmed **`₹2,450` sounds more natural natively** than rewriting to `"rupees 2,450"`, so we removed that rewrite! |

---

## How Sarvam Is Used

Every core model, speech, translation, agent, and verification step runs on Sarvam AI's official SDKs (`sarvamai`, `sarvam-managed-agents`, `sarvam-conv-ai-sdk`, and Token Factory).

| # | Product | Role in the Execution Loop | Code |
| --- | --- | --- | --- |
| 1 | **Dictate** | Hinglish/English ambient speech-to-text (RAM-only) | [`stt_service.py`](backend/services/stt_service.py) |
| 2 | **Saaras v4** | Automatic 10-language detection (`language_code="unknown"`) & regional STT | [`stt_service.py`](backend/services/stt_service.py) |
| 3 | **Sarvam 105B** | CoT Shadow Brain, task decomposition, multi-person time anchoring & 9 PM debrief synthesis | [`brain_agent.py`](backend/services/brain_agent.py) · [`llm_service.py`](backend/services/llm_service.py) |
| 4 | **Sarvam Prism** | Dual calibrated gates: Sincerity (`0.80` / `0.40`) & Deferral Risk (`>= 0.65`) | [`prism_service.py`](backend/services/prism_service.py) |
| 5 | **Cowork** | Live Managed Agent (`pakka-first-mile-agent` with `@function_tool`) + MCP server (`POST /api/mcp`) | [`cowork_service.py`](backend/services/cowork_service.py) · [`mcp_service.py`](backend/services/mcp_service.py) |
| 6 | **Voice Agents** | 60s Circuit Breaker coaching (`AsyncSamvaadAgent` + 3 `SarvamTool`s + `WS /ws/voice-agent/{id}`) | [`voice_agent_service.py`](backend/services/voice_agent_service.py) |
| 7 | **Document AI** | PDF/image notice parsing & Proof-to-Unlock verification | [`doc_service.py`](backend/services/doc_service.py) |
| 8 | **Mayura / Translate** | Auto-translated drafts & blocker nudges across 10 Indian languages with number integrity checks | [`translate_service.py`](backend/services/translate_service.py) |
| 9 | **Bulbul v3** | Narrated demo, 9 PM debrief, 8 selectable voices + cached Preview, Devanagari `पक्का`/`मोची` normalization (MP3) | [`tts_service.py`](backend/services/tts_service.py) |
| 10 | **Content Studio** | 10s Future-You voice clone, voice library & RAM-only dubbing pipeline | [`clone_service.py`](backend/services/clone_service.py) |
| 11 | **Token Factory** | Multi-model cross-verification (`Qwen`, `Gemma`, `DeepSeek`) & live Speed Race | [`token_factory_service.py`](backend/services/token_factory_service.py) |

**10 Indian languages + English:** Hindi · Bengali · Tamil · Telugu · Kannada · Malayalam · Marathi · Gujarati · Punjabi · Odia · English.

---

## Chain-of-Thought Evolution & Self-Designing Tool Forge

Early versions of Pakka relied on static keyword rules and regex triggers. **Pakka now runs on a single unified `Sarvam 105B` Chain-of-Thought (CoT) Shadow Brain** ([`brain_agent.py`](backend/services/brain_agent.py)) that reasons over your entire day before acting:

| Evolution Step | Before (Static Rules) | Now (CoT Shadow Brain) |
| --- | --- | --- |
| **Understanding intent** | Required exact catch-phrases | Reasons over true meaning — even recovers heavy Hindi/Hinglish STT typos |
| **When to speak** | Binary wake-word check | Classifies **`social_scene`** and chooses **`speak`** (`conf >= 0.65`), **`whisper_ui_only`**, or **`silent_shadow`** |
| **Tone & politeness** | One fixed phrasing | Detects emotional `tone` (`stressed`, `urgent`, `tired`, `procrastinating`, `casual`, `reflective`) and replies politely (`आप`/`aap`, `कीजिए`/`kijiye`) |
| **Identity & script** | Mixed default replies | Consistently responds as **Mochi** (inside Pakka), mirroring exact spoken language & script |
| **Duration & overlaps** | Fixed `60 min` blocks | Multi-hour ranges (`"11 से 2 बजे तक shopping"`) store **one** `180 min` block with true **interval overlap** checks |
| **Reschedule discipline** | Separate rules per surface | **Unified 3-way reschedule guard** across voice, Calendar shifts, and Defer |
| **Self-authored tools** | Fixed built-in actions | **AST-sandboxed Tool Forge v2** ([`tool_forge.py`](backend/services/tool_forge.py)) authors, triggers (`on_defer`/`on_complete`/`on_morning`), and executes Python tools with read-only day context `ctx` |

- **Security boundary:** Every forged Python tool is **AST-validated** before saving or executing — `os`, `sys`, `subprocess`, `socket`, `open()`, `eval()`, `exec()`, `getattr()`, dunder traversal (`__class__`), and arbitrary imports are strictly blocked (`12/12` attacks blocked in eval). Only pure math/logic stdlib modules or `https://` URL templates are allowed.

---

## Architecture

```mermaid
flowchart LR
  U([You · Mic / Text / PDF]) --> W[Pakka Web UI · Mochi 2-Col Workspace<br/>Focus Room · Tab-Drift Guard · 0B Audio Saved]
  W --> API[FastAPI Backend<br/>Session-isolated · Credit Guard · PWA]
  API --> IN[Saaras v4 Auto · Dictate · Document AI]
  IN --> BRAIN[Sarvam 105B CoT Shadow Brain<br/>Mochi Identity · Tone · Social Scene]
  BRAIN --> GATE{{Ambient Speak Gate<br/>speak >= 0.65 · whisper_ui_only · silent_shadow}}
  GATE --> PRISM[Sarvam Prism<br/>74 ms median Sincerity & Deferral Gates]
  PRISM --> EXEC{{Execution Engine<br/>Unified Reschedule Guard · Micro-Steps<br/>Chronotype Heatmap · Recurring Streaks · Pacts}}
  EXEC --> FORGE[Tool Forge v2<br/>AST Sandbox · on_defer/on_complete Hooks]
  EXEC --> COWORK[Cowork Agent & MCP<br/>First-mile drafts · Safe UPI intent]
  EXEC --> VOICE[Bulbul v3 · Content Studio<br/>8 Voices + Preview · 9 PM Debrief]
  W <-->|60s Circuit Breaker| SAMVAAD[Voice Agents · Samvaad<br/>WS /ws/voice-agent]
  PRISM -.->|Speed Race| TF[Token Factory<br/>Qwen · Gemma · DeepSeek]
```

- **Modular FastAPI layout:** Domain routers live cleanly under [`backend/routers/`](backend/routers/) (`execution.py`, `tools.py`, `contacts.py`, `game_changers.py`) mounted from `backend/main.py`.
- **Plain code enforces all rules:** Dates, Indian time-of-day slots (`subah` `09:00`, `dopahar` `14:00`, `shaam` `18:00`, `raat`/`dinner` `21:00`), multi-hour ranges & true interval overlaps, `No delay` locks, unified 3-way reschedule limits, translation number checks, AST tool sandboxing, and TTS sanitization run strictly in Python.
- **Privacy & safety by default:** 0 bytes of audio written to disk; per-browser `localStorage` session isolation (`X-Pakka-Session`); per-IP rate limiting (`20/min`) and daily cap (`200/day`); no auto-send or auto-pay.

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
cd frontend && npm install && npm run dev -- --port 5199
# Open http://localhost:5199 (Swagger API docs: http://localhost:8765/docs)

# Verification commands
python -m unittest discover -s tests -v         # 204 offline unit & API tests
python evals/run_eval.py --saved                 # Re-score 42-case Prism eval + 5-lang audio (0 credits)
python evals/run_brain_eval.py --saved           # Re-score 28-case CoT/Speak-Gate/Sandbox eval (0 credits)
python scripts/audit_score.py                    # Local Sarvam-powered rubric self-audit
python cowork/pakka_agent.py "Pay BESCOM bill Rs 2450 by tomorrow 6 PM IST"
```

Every push to `main` runs **GitHub Actions CI** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)): secret-leak scan, Python unit/API tests, TypeScript `tsc --noEmit`, and production Vite build.

---

## Known Limits & Honest Disclosures

- **Render free tier cold starts & ephemeral SQLite:** The live API supports UptimeRobot keep-alive pings (`GET` and `HEAD` `200 OK` on `/`, `/health`, `/ping`, and `/api/health` with zero DB overhead on `HEAD`). SQLite resets on redeploy (each browser gets its own isolated session while running); use **Insights → Tools & Sync → Backup & Restore (JSON)** anytime to preserve your tasks, contacts, rules, and forged tools across redeploys.
- **Text eval vs. real noisy rooms:** The 42-case eval is text-based, and the 5-language audio round-trip used clean `Bulbul v3` speech rather than noisy multi-speaker room microphones.
- **No silent auto-execution:** Pakka cannot pay UPI bills, send WhatsApp/emails, or read banks directly — it stages safe links for manual approval.
- **Live voice agent (`Samvaad`):** `WS /ws/voice-agent/{id}` works out of the box with `sarvam-105b-conversations` + `Bulbul v3`; dedicated hosted Samvaad requires optional workspace env IDs.
- **Demo content:** Sample day entries, inbox emails, and names (`Rohan`, `Priya`, `BESCOM Account #4419`) are fictional.

---

## Documentation

[Cowork Setup (MCP + Managed Agent)](cowork/README.md) · [Cowork `SKILL.md`](cowork/SKILL.md) · [OpenAPI 3.1](cowork/openapi.json) · [Samvaad Voice Agent](voice-agent/README.md)

<p align="center">Built solo by <b>Siddharth Sahay</b> for the Sarvam AI Year-End Hackathon (Dec 25–30, 2026)</p>
