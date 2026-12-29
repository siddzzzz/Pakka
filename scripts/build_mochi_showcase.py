"""
Build a lively, character-driven interactive app showcase video
(`docs/pakka-mochi-showcase.mp4`) — leaving `docs/pakka-demo.mp4` untouched.

What makes this showcase totally different from a slide deck:
- Full-screen living Pakka workspace UI (NO side-by-side slide layout!)
- Mochi physically hops, leaps, flies, squashes, stretches, swats away filler cards,
  drags overlapping events apart, body-blocks the Defer button, dives into the Focus Room,
  and curls up for a gentle night whisper!
- REAL emotional voice acting via Sarvam `bulbul:v4-flash` persona voices
  ALL within the `shubh_*` character family + tuned `temperature`, `pitch`, `pace`, `loudness`!
- Exact PCM RMS lip-sync driven directly by each real MP3 audio clip.

Usage:
    python scripts/build_mochi_showcase.py
"""

from __future__ import annotations

import base64
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import get_sarvam_client  # noqa: E402

DOCS = ROOT / "docs"
WORK = ROOT / "scratch_mochi_showcase"
W, H = 1280, 720
FPS = 24


ACTS: List[Dict[str, Any]] = [
    {
        "id": "01_wakeup",
        "mood": "talk",
        "speaker": "shubh_enhi_companion",
        "language_code": "hi-IN",
        "temperature": 0.94,
        "pitch": 0.14,
        "pace": 1.07,
        "loudness": 1.12,
        "text": "Hey!! Main hoon मोची — पक्का ke andar! Chaliye, aaj main dikhata hoon kaise procrastination ko रोकते hain!",
        "caption": "Hey!! I’m Mochi inside Pakka — let me show you how we stop procrastinating!",
    },
    {
        "id": "02_listen",
        "mood": "listen",
        "speaker": "shubh_enhi_companion",
        "language_code": "hi-IN",
        "temperature": 0.88,
        "pitch": 0.06,
        "pace": 1.04,
        "loudness": 1.05,
        "text": "Bas boliye — Hindi, Hinglish, ya das Indian languages mein! Main sirf memory mein sunta hoon... zero audio save!",
        "caption": "Just speak in Hindi, Hinglish, or 10 Indian languages — RAM only, 0B saved!",
    },
    {
        "id": "03_filler",
        "mood": "filler",
        "speaker": "shubh_enhi_ads",
        "language_code": "hi-IN",
        "temperature": 0.96,
        "pitch": 0.16,
        "pace": 1.12,
        "loudness": 1.16,
        "text": "Arey! 'Haan yaar, kal pakka milte hain!' — ha ha, yeh sirf polite filler hai! Ye gaya trash mein!",
        "caption": "“Haan yaar kal pakka milte hain!” — polite filler! Swatted off your calendar in 74 ms.",
    },
    {
        "id": "04_clash",
        "mood": "clash",
        "speaker": "shubh_en_sports",
        "language_code": "en-IN",
        "temperature": 0.96,
        "pitch": 0.20,
        "pace": 1.15,
        "loudness": 1.22,
        "text": "Whoa, hold on! Shopping and Dentist are crashing right into each other! Watch me slide it over — boom, fixed!",
        "caption": "Whoa! Shopping & Dentist clashed — watch me drag it to an open slot!",
    },
    {
        "id": "05_nodelay",
        "mood": "nodelay",
        "speaker": "shubh_en_recovery",
        "language_code": "hi-IN",
        "temperature": 0.92,
        "pitch": -0.16,
        "pace": 1.02,
        "loudness": 1.28,
        "text": "Bilkul nahi!! Bijli ka bill snooze karne ki koshish? Delay allowed nahi hai! Abhi sixty seconds mein shuru karte hain!",
        "caption": "NOPE! Trying to snooze the electricity bill? Delay blocked — 60s Reset!",
    },
    {
        "id": "06_focus",
        "mood": "proof",
        "speaker": "shubh_en_sports",
        "language_code": "en-IN",
        "temperature": 0.98,
        "pitch": 0.22,
        "pace": 1.14,
        "loudness": 1.28,
        "text": "YES!! Three tiny steps, Focus Room sprint, tab-drift guard — and we CRUSHED it! Promise kept!",
        "caption": "YES! 3 micro-steps, Focus Room sprint & Tab-Drift Guard — promise kept!",
    },
    {
        "id": "07_night",
        "mood": "debrief",
        "speaker": "shubh_en_narration_gentle",
        "language_code": "en-IN",
        "temperature": 0.84,
        "pitch": -0.06,
        "pace": 0.88,
        "loudness": 0.86,
        "text": "And when night rolls in... I bring your calm debrief, your energy heatmap, and stay completely quiet whenever you need peace.",
        "caption": "At night: calm debrief, Energy Heatmap, Tool Forge v2 — and total silence when needed.",
    },
    {
        "id": "08_outro",
        "mood": "idle",
        "speaker": "shubh_enhi_companion",
        "language_code": "hi-IN",
        "temperature": 0.95,
        "pitch": 0.14,
        "pace": 1.06,
        "loudness": 1.15,
        "text": "Toh aaj try kijiye pakka hyphen indol dot vercel dot app! Milte hain andar — मोची is waiting!",
        "caption": "Try Pakka live: pakka-indol.vercel.app · All 11 Sarvam AI products · 0B saved!",
    },
]


def _probe_duration(audio_path: Path) -> float:
    proc = subprocess.run(["ffmpeg", "-i", str(audio_path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if not m:
        return 4.0
    return max(2.2, int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)))


def _extract_envelope(mp3_path: Path, fps: int = 24) -> List[float]:
    sr = 16000
    proc = subprocess.run(
        ["ffmpeg", "-i", str(mp3_path), "-f", "s16le", "-ac", "1", "-ar", str(sr), "-"],
        capture_output=True,
    )
    pcm = proc.stdout
    if not pcm:
        return [0.0] * 10
    samples = struct.unpack(f"<{len(pcm) // 2}h", pcm[: (len(pcm) // 2) * 2])
    step = max(1, sr // fps)
    rms = [math.sqrt(sum(s * s for s in samples[i : i + step]) / max(1, len(samples[i : i + step]))) for i in range(0, len(samples), step)]
    peak = max(rms) if rms else 1.0
    return [round(min(1.0, (v / max(peak, 1.0)) ** 0.72), 3) for v in rms]


def _generate_audio() -> List[Dict[str, Any]]:
    WORK.mkdir(parents=True, exist_ok=True)
    client = get_sarvam_client()
    timeline: List[Dict[str, Any]] = []
    cursor = 0.0
    for act in ACTS:
        mp3_path = WORK / f"{act['id']}.mp3"
        if not mp3_path.exists():
            resp = client.text_to_speech.convert(
                text=act["text"],
                language_code=act["language_code"],
                speaker=act["speaker"],
                model="bulbul:v4-flash",
                output_audio_codec="mp3",
                temperature=act["temperature"],
                pitch=act["pitch"],
                pace=act["pace"],
                loudness=act["loudness"],
                enable_preprocessing=True,
            )
            audios = getattr(resp, "audios", None) or []
            if not audios:
                raise RuntimeError(f"No audio for {act['id']}")
            mp3_path.write_bytes(base64.b64decode(audios[0]))
        dur = _probe_duration(mp3_path)
        pad = 0.40
        env = _extract_envelope(mp3_path, fps=FPS)
        print(
            f"ACT {act['id']} [{act['speaker']} t={act['temperature']} p={act['pitch']:+.2f} pace={act['pace']}]"
            f" -> {dur:.2f}s ({mp3_path.stat().st_size // 1024} KB)"
        )
        timeline.append(
            {
                **act,
                "audio_path": str(mp3_path),
                "audio_dur": round(dur, 3),
                "duration": round(dur + pad, 3),
                "start": round(cursor, 3),
                "end": round(cursor + dur + pad, 3),
                "env": env,
            }
        )
        cursor += dur + pad
    return timeline


def _build_master_audio(timeline: List[Dict[str, Any]], out_wav: Path) -> None:
    wavs: List[Path] = []
    for act in timeline:
        w = WORK / f"{act['id']}.wav"
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", act["audio_path"],
                "-af", "apad", "-t", f"{act['duration']:.3f}",
                "-ar", "24000", "-ac", "1", str(w),
            ],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        wavs.append(w)
    txt = WORK / "concat.txt"
    txt.write_text("\n".join(f"file '{w.as_posix()}'" for w in wavs), encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(txt), "-c:a", "pcm_s16le", str(out_wav)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def _build_stage_html(timeline: List[Dict[str, Any]], total_dur: float) -> Path:
    data = json.dumps(timeline, ensure_ascii=False)
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Mochi Live App Showcase</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {W}px; height: {H}px; overflow: hidden;
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    background: #FAF9F6; color: #18181B;
  }}
  #world {{
    position: relative; width: {W}px; height: {H}px; overflow: hidden;
    background: #FAF9F6;
    transition: background 0.6s ease;
  }}
  /* Subtle warm grid */
  .bg-grid {{
    position: absolute; inset: 0;
    background-image: radial-gradient(rgba(24,24,27,0.045) 1px, transparent 1px);
    background-size: 28px 28px;
    pointer-events: none;
  }}
  /* Night overlay */
  #nightVeil {{
    position: absolute; inset: 0; pointer-events: none; z-index: 2;
    background: radial-gradient(circle at 75% 22%, rgba(99,102,241,0.34), rgba(15,23,42,0.88) 72%);
    opacity: 0;
  }}
  .star {{
    position: absolute; border-radius: 999px; background: #FFFBEB;
  }}
  /* Top mini app chrome */
  .app-bar {{
    position: absolute; top: 18px; left: 28px; right: 28px; height: 52px;
    border-radius: 999px; background: rgba(255,255,255,0.9);
    border: 1px solid #EAE7E1; box-shadow: 0 8px 24px rgba(0,0,0,0.05);
    display: flex; align-items: center; justify-content: space-between;
    padding: 0 18px; z-index: 10;
  }}
  .brand {{ display: flex; align-items: center; gap: 10px; font-weight: 800; font-size: 16px; }}
  .brand-p {{
    width: 30px; height: 30px; border-radius: 10px; background: #18181B; color: #fff;
    display: flex; align-items: center; justify-content: center; font-weight: 900;
  }}
  .nav-pills {{ display: flex; gap: 6px; }}
  .nav-pill {{
    padding: 6px 14px; border-radius: 999px; font-size: 12px; font-weight: 700; color: #71717A;
  }}
  .nav-pill.on {{ background: #18181B; color: #fff; }}
  .persona-chip {{
    font-size: 11px; font-weight: 700; color: #047857;
    background: #ECFDF5; border: 1px solid #A7F3D0; padding: 5px 12px; border-radius: 999px;
  }}

  /* Interactive UI cards inside the living world */
  .card {{
    position: absolute; border-radius: 22px; background: #FFFFFF;
    border: 1.5px solid #EAE7E1; box-shadow: 0 18px 44px rgba(24,24,27,0.09);
    padding: 18px 20px; z-index: 8; will-change: transform, opacity;
  }}
  .pill {{
    display: inline-flex; align-items: center; gap: 5px;
    padding: 4px 10px; border-radius: 999px; font-size: 11px; font-weight: 700;
  }}
  .btn-defer {{
    display: inline-flex; align-items: center; gap: 5px;
    padding: 8px 16px; border-radius: 999px; font-size: 13px; font-weight: 700;
    border: 1.5px solid #FECDD3; background: #FFF1F2; color: #BE123C;
  }}

  /* Simulated cursor */
  #cursor {{
    position: absolute; z-index: 50; width: 26px; height: 26px;
    pointer-events: none; opacity: 0; will-change: transform, opacity;
    filter: drop-shadow(0 4px 8px rgba(0,0,0,0.28));
  }}

  /* Floating trash bin */
  #trashBin {{
    position: absolute; left: 1090px; top: 470px; width: 96px; height: 96px;
    border-radius: 24px; background: #18181B; color: #fff;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    font-size: 11px; font-weight: 800; gap: 4px; z-index: 9; opacity: 0;
    box-shadow: 0 14px 30px rgba(0,0,0,0.25);
  }}

  /* Roaming Mochi character */
  #mochiWrap {{
    position: absolute; z-index: 35; width: 220px; height: 220px;
    margin-left: -110px; margin-top: -110px;
    will-change: transform; pointer-events: none;
  }}
  #mochiTag {{
    position: absolute; left: 50%; top: -18px; transform: translateX(-50%);
    white-space: nowrap; padding: 4px 10px; border-radius: 999px;
    background: #18181B; color: #fff; font-size: 10px; font-weight: 800;
    letter-spacing: 0.08em; text-transform: uppercase;
    box-shadow: 0 6px 14px rgba(0,0,0,0.18);
  }}
  #speechBubble {{
    position: absolute; left: 50%; top: -64px; transform: translateX(-50%);
    white-space: nowrap; max-width: 390px; overflow: hidden; text-overflow: ellipsis;
    background: #fff; color: #18181B; border: 1.5px solid #EAE7E1;
    padding: 7px 14px; border-radius: 16px; font-size: 13px; font-weight: 700;
    box-shadow: 0 10px 26px rgba(0,0,0,0.12); opacity: 0;
  }}

  /* Focus Room ring */
  #focusRing {{
    position: absolute; left: 455px; top: 120px; width: 370px; height: 425px;
    border-radius: 36px; background: rgba(255,255,255,0.96);
    border: 2px solid #A7F3D0; box-shadow: 0 28px 70px rgba(5,150,105,0.18);
    display: flex; flex-direction: column; align-items: center; justify-content: flex-start;
    padding: 20px; z-index: 12; opacity: 0;
  }}
  .step-row {{
    width: 100%; display: flex; align-items: center; gap: 8px;
    padding: 6px 10px; border-radius: 10px; background: #F0FDF4;
    font-size: 12px; font-weight: 600; color: #065F46; margin-top: 5px;
  }}

  /* Confetti layer */
  #confetti {{ position: absolute; inset: 0; pointer-events: none; z-index: 42; }}

  /* Clean bottom caption bar */
  .caption-wrap {{
    position: absolute; left: 40px; right: 40px; bottom: 24px;
    display: flex; justify-content: center; z-index: 60;
  }}
  #caption {{
    max-width: 1040px; padding: 10px 22px; border-radius: 999px;
    background: rgba(24,24,27,0.92); color: #fff;
    font-size: 17px; font-weight: 600; text-align: center;
    box-shadow: 0 12px 30px rgba(0,0,0,0.22);
  }}
  .prog {{ position: absolute; left: 0; right: 0; bottom: 0; height: 5px; background: rgba(24,24,27,0.08); z-index: 65; }}
  #progFill {{ height: 100%; width: 0%; background: linear-gradient(90deg, #10B981, #38BDF8, #6366F1); }}
</style>
</head>
<body>
<div id="world">
  <div class="bg-grid"></div>
  <div id="nightVeil">
    <div class="star" style="width:4px;height:4px;left:180px;top:140px;"></div>
    <div class="star" style="width:3px;height:3px;left:360px;top:95px;"></div>
    <div class="star" style="width:5px;height:5px;left:980px;top:150px;"></div>
    <div class="star" style="width:3px;height:3px;left:1120px;top:240px;"></div>
    <div class="star" style="width:4px;height:4px;left:840px;top:110px;"></div>
  </div>

  <!-- Top App Chrome -->
  <div class="app-bar">
    <div class="brand"><div class="brand-p">P</div><span>Pakka</span></div>
    <div class="nav-pills">
      <div id="navToday" class="nav-pill on">Today</div>
      <div id="navCal" class="nav-pill">Calendar</div>
      <div id="navIns" class="nav-pill">Insights</div>
    </div>
    <div id="personaChip" class="persona-chip">bulbul:v4-flash · shubh_enhi_companion</div>
  </div>

  <!-- ACT 2: Mic Dock + Live Transcript Card -->
  <div id="micCard" class="card" style="left:110px;top:210px;width:430px;opacity:0;">
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;">
      <span class="pill" style="background:#ECFDF5;color:#047857;">● Listening in RAM</span>
      <span style="font-size:11px;font-weight:700;color:#71717A;">0B saved</span>
    </div>
    <div id="typedText" style="font-size:20px;font-weight:800;color:#18181B;min-height:54px;"></div>
    <div style="display:flex;gap:6px;margin-top:12px;">
      <span class="pill" style="background:#FAF9F6;border:1px solid #EAE7E1;color:#52525B;">हिन्दी</span>
      <span class="pill" style="background:#FAF9F6;border:1px solid #EAE7E1;color:#52525B;">தமிழ்</span>
      <span class="pill" style="background:#FAF9F6;border:1px solid #EAE7E1;color:#52525B;">తెలుగు</span>
      <span class="pill" style="background:#FAF9F6;border:1px solid #EAE7E1;color:#52525B;">+7 more</span>
    </div>
  </div>

  <!-- ACT 3: Polite Filler Sticky Card (gets swatted into trash!) -->
  <div id="fillerCard" class="card" style="left:450px;top:230px;width:390px;background:#FEF9C3;border-color:#FDE047;opacity:0;">
    <div style="font-size:11px;font-weight:800;color:#854D0E;letter-spacing:0.06em;text-transform:uppercase;">Heard in chat</div>
    <div style="font-size:20px;font-weight:800;color:#18181B;margin-top:6px;">“Haan yaar, kal pakka milte hain!”</div>
    <div style="margin-top:10px;display:flex;gap:8px;align-items:center;">
      <span class="pill" style="background:#18181B;color:#fff;">Polite Filler · 93%</span>
      <span style="font-size:11px;font-weight:700;color:#854D0E;">Sarvam Prism · 74 ms</span>
    </div>
  </div>
  <div id="trashBin"><div style="font-size:26px;">🗑️</div><div>DROPPED</div></div>

  <!-- ACT 4: Overlapping Calendar Blocks -->
  <div id="calHeader" class="card" style="left:160px;top:120px;width:960px;height:440px;opacity:0;background:#FFFDF7;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
      <div style="font-size:18px;font-weight:900;">Tomorrow · Overlap Calendar (IST)</div>
      <span id="clashPill" class="pill" style="background:#FEF3C7;color:#92400E;">⚠ 1 Overlap Detected</span>
    </div>
    <div style="position:relative;height:340px;border-top:1px solid #EAE7E1;">
      <div style="position:absolute;top:14px;left:0;font-size:12px;font-weight:700;color:#A1A1AA;">11:00 AM</div>
      <div style="position:absolute;top:114px;left:0;font-size:12px;font-weight:700;color:#A1A1AA;">12:30 PM</div>
      <div style="position:absolute;top:224px;left:0;font-size:12px;font-weight:700;color:#A1A1AA;">4:00 PM</div>
      <div style="position:absolute;top:24px;left:85px;right:0;height:1px;background:#F0EDE8;"></div>
      <div style="position:absolute;top:124px;left:85px;right:0;height:1px;background:#F0EDE8;"></div>
      <div style="position:absolute;top:234px;left:85px;right:0;height:1px;background:#F0EDE8;"></div>
      <!-- Shopping 3h block -->
      <div style="position:absolute;left:95px;top:24px;width:380px;height:190px;border-radius:16px;background:#DBEAFE;border:2px solid #60A5FA;padding:14px;">
        <div style="font-size:11px;font-weight:800;color:#1D4ED8;">11:00 AM – 2:00 PM (3h)</div>
        <div style="font-size:20px;font-weight:900;color:#1E3A8A;margin-top:4px;">Shopping (Indiranagar)</div>
      </div>
      <!-- Dentist block (slides down to 4 PM!) -->
      <div id="dentistBlock" style="position:absolute;left:295px;top:124px;width:370px;height:86px;border-radius:16px;background:#FEE2E2;border:2px solid #F43F5E;padding:12px;box-shadow:0 12px 26px rgba(244,63,94,0.2);">
        <div id="dentistTime" style="font-size:11px;font-weight:800;color:#BE123C;">12:30 PM · CLASH!</div>
        <div style="font-size:19px;font-weight:900;color:#881337;margin-top:3px;">Dentist checkup</div>
      </div>
    </div>
  </div>

  <!-- ACT 5: Protected Bill Card (Mochi body-blocks Defer!) -->
  <div id="billCard" class="card" style="left:310px;top:200px;width:660px;opacity:0;border-color:#FECDD3;">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <span class="pill" style="background:#18181B;color:#fff;">🔒 No Delay Lock</span>
      <span style="font-size:12px;font-weight:700;color:#BE123C;">Protected Critical Task</span>
    </div>
    <div style="font-size:28px;font-weight:900;margin-top:12px;">Pay electricity bill (₹2,450)</div>
    <div style="font-size:14px;color:#71717A;margin-top:4px;">Tomorrow, 10:00 AM · BESCOM</div>
    <div style="margin-top:18px;display:flex;gap:12px;align-items:center;">
      <div id="deferBtn" class="btn-defer">↺ Defer to later</div>
      <span id="resetPill" class="pill" style="background:#E11D48;color:#fff;opacity:0;font-size:12px;padding:7px 14px;">⚡ BLOCKED → 60s Voice Reset!</span>
    </div>
  </div>

  <!-- ACT 6: Focus Room Sprint Ring -->
  <div id="focusRing">
    <div class="pill" style="background:#ECFDF5;color:#047857;margin-bottom:6px;">Focus Room · Drift Guard On</div>
    <div style="font-size:18px;font-weight:900;color:#18181B;margin-bottom:6px;">30-min DSA practice</div>
    <div id="timerText" style="font-size:26px;font-weight:900;color:#059669;margin-top:162px;">25:00</div>
    <div id="step1" class="step-row"><span id="s1c">○</span> Open LeetCode problem</div>
    <div id="step2" class="step-row"><span id="s2c">○</span> Write brute-force approach</div>
    <div id="step3" class="step-row"><span id="s3c">○</span> Optimize &amp; submit ✓</div>
  </div>

  <!-- ACT 7: Night Debrief / Heatmap Card -->
  <div id="nightCard" class="card" style="left:170px;top:170px;width:620px;opacity:0;background:rgba(30,41,59,0.92);border-color:rgba(129,140,248,0.45);color:#fff;">
    <div style="font-size:12px;font-weight:800;color:#A5B4FC;letter-spacing:0.08em;text-transform:uppercase;">9 PM Calm Debrief · Energy Heatmap</div>
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:14px;">
      <div style="padding:12px;border-radius:14px;background:rgba(16,185,129,0.22);border:1px solid rgba(52,211,153,0.4);">
        <div style="font-size:10px;font-weight:700;opacity:0.8;">MORNING</div><div style="font-size:22px;font-weight:900;">100%</div>
      </div>
      <div style="padding:12px;border-radius:14px;background:rgba(148,163,184,0.18);border:1px solid rgba(148,163,184,0.3);">
        <div style="font-size:10px;font-weight:700;opacity:0.8;">AFTERNOON</div><div style="font-size:22px;font-weight:900;">78%</div>
      </div>
      <div style="padding:12px;border-radius:14px;background:rgba(16,185,129,0.22);border:1px solid rgba(52,211,153,0.4);">
        <div style="font-size:10px;font-weight:700;opacity:0.8;">EVENING</div><div style="font-size:22px;font-weight:900;">91%</div>
      </div>
      <div style="padding:12px;border-radius:14px;background:rgba(244,63,94,0.24);border:1px solid rgba(251,113,133,0.45);">
        <div style="font-size:10px;font-weight:700;opacity:0.8;">NIGHT</div><div style="font-size:22px;font-weight:900;">18%</div>
      </div>
    </div>
    <div style="margin-top:14px;font-size:13px;color:#CBD5E1;">Tool Forge v2 · .ics Sync · Shareable Pacts · Silent during family chat</div>
  </div>

  <!-- ACT 8: Outro Hero Badge -->
  <div id="outroCard" style="position:absolute;left:0;right:0;top:375px;text-align:center;opacity:0;z-index:15;">
    <div style="font-size:52px;font-weight:900;letter-spacing:-0.03em;color:#18181B;">pakka-indol.vercel.app</div>
    <div style="font-size:19px;font-weight:600;color:#52525B;margin-top:8px;">Stop Procrastinating · 11/11 Sarvam AI Products · 10 Indian Languages · 0B Saved</div>
    <div style="margin-top:16px;display:flex;justify-content:center;gap:8px;flex-wrap:wrap;">
      <span class="pill" style="background:#18181B;color:#fff;padding:7px 14px;">1-Click Free Demo</span>
      <span class="pill" style="background:#ECFDF5;color:#047857;border:1px solid #A7F3D0;padding:7px 14px;">bulbul:v4-flash Expressive Voices</span>
      <span class="pill" style="background:#EEF2FF;color:#4338CA;border:1px solid #C7D2FE;padding:7px 14px;">203 Passing Tests</span>
    </div>
  </div>

  <!-- Confetti -->
  <div id="confetti"></div>

  <!-- Roaming Mochi Character -->
  <div id="mochiWrap">
    <div id="speechBubble"></div>
    <div id="mochiTag">MOCHI</div>
    <svg id="mochiSvg" viewBox="0 0 200 200" width="220" height="220" style="overflow:visible;">
      <defs>
        <radialGradient id="mochiG" cx="36%" cy="28%" r="72%">
          <stop id="stop0" offset="0%" stop-color="#FFFBEB" />
          <stop id="stop1" offset="58%" stop-color="#FDE68A" />
          <stop id="stop2" offset="100%" stop-color="#F59E0B" />
        </radialGradient>
        <filter id="mochiS" x="-35%" y="-35%" width="170%" height="170%">
          <feDropShadow dx="0" dy="12" stdDeviation="10" flood-color="#18181B" flood-opacity="0.22" />
        </filter>
      </defs>
      <circle id="ring1" cx="100" cy="100" r="64" fill="none" stroke="#10B981" stroke-width="3.5" opacity="0" />
      <circle id="ring2" cx="100" cy="100" r="64" fill="none" stroke="#10B981" stroke-width="2" opacity="0" />
      <ellipse id="shadow" cx="100" cy="172" rx="54" ry="8" fill="#18181B" opacity="0.14" />
      <path id="blob" fill="url(#mochiG)" filter="url(#mochiS)" />
      <ellipse id="gloss" cx="78" cy="62" rx="22" ry="10" transform="rotate(-20 78 62)" fill="#FFFFFF" opacity="0.64" />
      <g id="face">
        <ellipse id="cheekL" cx="64" cy="112" rx="11" ry="5.5" fill="#FB7185" opacity="0.34" />
        <ellipse id="cheekR" cx="136" cy="112" rx="11" ry="5.5" fill="#FB7185" opacity="0.34" />
        <g id="eyeL">
          <ellipse cx="76" cy="94" rx="8.5" ry="11" fill="#18181B" />
          <circle id="pupL" cx="78" cy="90" r="3" fill="#FFFFFF" />
        </g>
        <g id="eyeR">
          <ellipse cx="124" cy="94" rx="8.5" ry="11" fill="#18181B" />
          <circle id="pupR" cx="126" cy="90" r="3" fill="#FFFFFF" />
        </g>
        <g id="happyEyes" style="opacity:0;">
          <path d="M66 96 Q76 80 86 96" fill="none" stroke="#18181B" stroke-width="4.5" stroke-linecap="round" />
          <path d="M114 96 Q124 80 134 96" fill="none" stroke="#18181B" stroke-width="4.5" stroke-linecap="round" />
        </g>
        <path id="browL" fill="none" stroke="#18181B" stroke-width="3.6" stroke-linecap="round" />
        <path id="browR" fill="none" stroke="#18181B" stroke-width="3.6" stroke-linecap="round" />
        <path id="mouth" fill="none" stroke="#18181B" stroke-width="3.7" stroke-linecap="round" stroke-linejoin="round" />
      </g>
      <g id="extra"></g>
    </svg>
  </div>

  <!-- Fake cursor -->
  <svg id="cursor" viewBox="0 0 28 28">
    <path d="M4 3 L23 12 L14 15 L11 24 Z" fill="#18181B" stroke="#fff" stroke-width="2" stroke-linejoin="round" />
  </svg>

  <div class="caption-wrap"><div id="caption"></div></div>
  <div class="prog"><div id="progFill"></div></div>
</div>

<script>
const ACTS = {data};
const TOTAL_DUR = {total_dur:.3f};
const FPS = {FPS};

const PALETTES = {{
  idle: ['#FFFBEB', '#FDE68A', '#F59E0B'],
  listen: ['#ECFDF5', '#6EE7B7', '#10B981'],
  talk: ['#F0F9FF', '#7DD3FC', '#0EA5E9'],
  filler: ['#F4F4F5', '#D4D4D8', '#71717A'],
  clash: ['#FFFBEB', '#FCD34D', '#F59E0B'],
  nodelay: ['#FFF1F2', '#FDA4AF', '#E11D48'],
  proof: ['#ECFDF5', '#34D399', '#059669'],
  debrief: ['#EEF2FF', '#A5B4FC', '#6366F1'],
  muted: ['#F5F5F4', '#E7E5E4', '#A8A29E'],
}};

const el = (id) => document.getElementById(id);
const easeOut = (x) => 1 - Math.pow(1 - Math.max(0, Math.min(1, x)), 3);
const lerp = (a, b, t) => a + (b - a) * Math.max(0, Math.min(1, t));

window.renderAtTime = function(t) {{
  const clamped = Math.max(0, Math.min(TOTAL_DUR, t));
  let act = ACTS[ACTS.length - 1];
  for (const a of ACTS) {{
    if (clamped >= a.start && clamped < a.end) {{ act = a; break; }}
  }}
  const lt = Math.max(0, clamped - act.start);
  const p = Math.min(1, lt / Math.max(0.01, act.duration));

  // Audio RMS lip-sync envelope
  const envIdx = Math.min(act.env.length - 1, Math.floor(lt * FPS));
  const amp = lt < act.audio_dur ? (act.env[envIdx] || 0) : 0;

  // Reset dynamic scene element defaults
  el('micCard').style.opacity = '0';
  el('fillerCard').style.opacity = '0';
  el('trashBin').style.opacity = '0';
  el('calHeader').style.opacity = '0';
  el('billCard').style.opacity = '0';
  el('focusRing').style.opacity = '0';
  el('nightCard').style.opacity = '0';
  el('nightVeil').style.opacity = '0';
  el('outroCard').style.opacity = '0';
  el('cursor').style.opacity = '0';
  el('confetti').innerHTML = '';
  el('speechBubble').style.opacity = '0';
  el('resetPill').style.opacity = '0';

  el('navToday').classList.toggle('on', ['01_wakeup','02_listen','03_filler','05_nodelay','06_focus','08_outro'].includes(act.id));
  el('navCal').classList.toggle('on', act.id === '04_clash');
  el('navIns').classList.toggle('on', act.id === '07_night');
  el('personaChip').textContent = `bulbul:v4-flash · ${{act.speaker}}`;
  el('caption').textContent = act.caption;
  el('progFill').style.width = `${{((clamped / TOTAL_DUR) * 100).toFixed(2)}}%`;

  // Default Mochi position, scale, mood
  let mx = 640, my = 320, ms = 1.1, m = act.mood, tag = act.mood.toUpperCase(), rotExtra = 0;

  if (act.id === '01_wakeup') {{
    const jump = easeOut(lt / 0.85);
    mx = 640;
    my = lerp(820, 320, jump) - Math.sin(jump * Math.PI) * 90;
    ms = 1.38;
    m = lt < 0.7 ? 'idle' : 'talk';
    tag = 'MOCHI · SAYING HI';
    el('speechBubble').style.opacity = lt > 0.7 ? '1' : '0';
    el('speechBubble').textContent = '“Main hoon मोची — chalo shuru karte hain!”';
  }} else if (act.id === '02_listen') {{
    // Mochi hops to the right of the live transcript card
    const hop = easeOut(lt / 0.55);
    mx = lerp(640, 860, hop);
    my = lerp(320, 340, hop) - Math.sin(hop * Math.PI) * 75;
    ms = 1.2;
    el('micCard').style.opacity = '1';
    const full = '“Kal 11 se 2 baje tak shopping hai…”';
    const chars = Math.floor(full.length * Math.min(1, p * 1.45));
    el('typedText').textContent = full.slice(0, chars);
    tag = 'LISTENING · SONAR';
  }} else if (act.id === '03_filler') {{
    // Mochi dashes over and physically swats the polite filler card spinning into the trash bin!
    el('fillerCard').style.opacity = '1';
    el('trashBin').style.opacity = '1';
    const hitT = 0.42;
    if (p < hitT) {{
      const k = easeOut(p / hitT);
      mx = lerp(860, 330, k);
      my = lerp(340, 305, k) - Math.sin(k * Math.PI) * 55;
      el('fillerCard').style.transform = 'translate(0px,0px) rotate(-2deg)';
      tag = 'SIDE-EYE · FILLER!';
    }} else {{
      const fly = Math.min(1, (p - hitT) / 0.42);
      const easeF = easeOut(fly);
      mx = lerp(330, 420, easeF);
      my = 305 - Math.sin(fly * Math.PI) * 24;
      rotExtra = Math.sin(fly * Math.PI) * 20;
      const fx = easeF * 660;
      const fy = easeF * 210 - Math.sin(fly * Math.PI) * 180;
      el('fillerCard').style.transform = `translate(${{fx.toFixed(1)}}px, ${{fy.toFixed(1)}}px) rotate(${{(fly*420).toFixed(1)}}deg) scale(${{(1 - fly*0.72).toFixed(2)}})`;
      el('fillerCard').style.opacity = `${{(1 - fly*0.9).toFixed(2)}}`;
      el('trashBin').style.transform = fly > 0.7 ? 'scale(1.16)' : 'scale(1)';
      tag = 'SWATTED · 74 MS!';
    }}
    ms = 1.05;
  }} else if (act.id === '04_clash') {{
    el('calHeader').style.opacity = '1';
    const dragStart = 0.44;
    if (p < dragStart) {{
      const k = easeOut(p / dragStart);
      mx = lerp(420, 880, k);
      my = lerp(305, 290, k) - Math.sin(k * Math.PI) * 60;
      el('dentistBlock').style.top = '124px';
      el('dentistBlock').style.left = '295px';
      el('dentistBlock').style.background = '#FEE2E2';
      el('dentistBlock').style.borderColor = '#F43F5E';
      el('dentistTime').textContent = '12:30 PM · CLASH!';
      el('dentistTime').style.color = '#BE123C';
      el('clashPill').textContent = '⚠ 1 Overlap Detected';
      el('clashPill').style.background = '#FEF3C7';
      el('clashPill').style.color = '#92400E';
      tag = 'WHOA · OVERLAP!';
    }} else {{
      const d = easeOut(Math.min(1, (p - dragStart) / 0.36));
      const bx = lerp(295, 95, d), by = lerp(124, 236, d);
      el('dentistBlock').style.left = `${{bx.toFixed(1)}}px`;
      el('dentistBlock').style.top = `${{by.toFixed(1)}}px`;
      mx = bx + 420;
      my = by + 135;
      if (d > 0.85) {{
        el('dentistBlock').style.background = '#DCFCE7';
        el('dentistBlock').style.borderColor = '#10B981';
        el('dentistTime').textContent = '4:00 PM · CLEAR ✓';
        el('dentistTime').style.color = '#047857';
        el('clashPill').textContent = '✓ Auto-Resolved';
        el('clashPill').style.background = '#DCFCE7';
        el('clashPill').style.color = '#047857';
        m = 'proof';
        tag = 'AUTO-RESOLVED!';
      }} else {{
        tag = 'DRAGGING CLEAR…';
      }}
    }}
    ms = 0.92;
  }} else if (act.id === '05_nodelay') {{
    el('billCard').style.opacity = '1';
    el('cursor').style.opacity = '1';
    const blockT = 0.35;
    if (p < blockT) {{
      const k = easeOut(p / blockT);
      el('cursor').style.transform = `translate(${{lerp(90, 420, k).toFixed(1)}}px, ${{lerp(420, 355, k).toFixed(1)}}px)`;
      mx = lerp(880, 560, k);
      my = lerp(310, 360, k) - Math.sin(k * Math.PI) * 70;
      tag = 'BLOCKING DEFER!';
    }} else {{
      // Mochi shakes firmly right over the Defer button, kicking cursor away!
      const k = Math.min(1, (p - blockT) / 0.2);
      mx = 435 + Math.sin(t * 32) * 8;
      my = 345;
      el('cursor').style.transform = `translate(${{lerp(420, 140, k).toFixed(1)}}px, ${{lerp(355, 510, k).toFixed(1)}}px)`;
      el('resetPill').style.opacity = '1';
      el('speechBubble').style.opacity = '1';
      el('speechBubble').textContent = '“NOPE! Bill delay allowed nahi hai!”';
      tag = 'NO-DELAY LOCK!';
    }}
    ms = 1.05;
  }} else if (act.id === '06_focus') {{
    el('focusRing').style.opacity = '1';
    mx = 640;
    my = 292 - (p > 0.65 ? Math.abs(Math.sin((p - 0.65) * 18)) * 18 : 0);
    ms = 0.60;
    const secs = Math.max(0, 25 - Math.floor(p * 25));
    el('timerText').textContent = p > 0.72 ? 'DONE! ✓' : `00:${{String(secs).padStart(2,'0')}}`;
    el('s1c').textContent = p > 0.18 ? '✅' : '○';
    el('s2c').textContent = p > 0.42 ? '✅' : '○';
    el('s3c').textContent = p > 0.68 ? '✅' : '○';
    tag = 'PROMISE KEPT!';
    if (p > 0.65) {{
      let chtml = '';
      for (let i = 0; i < 24; i++) {{
        const ang = (i / 24) * Math.PI * 2;
        const dist = (p - 0.65) * 680 * (0.55 + (i % 4) * 0.18);
        const cxp = 640 + Math.cos(ang) * dist;
        const cyp = 300 + Math.sin(ang) * dist * 0.65 + (p - 0.65) * (p - 0.65) * 260;
        const col = ['#10B981','#FACC15','#38BDF8','#FB7185','#6366F1'][i % 5];
        chtml += `<div style="position:absolute;left:${{cxp.toFixed(1)}}px;top:${{cyp.toFixed(1)}}px;width:11px;height:11px;border-radius:3px;background:${{col}};transform:rotate(${{(i*37+t*220).toFixed(0)}}deg);opacity:${{Math.max(0, 1 - (p-0.65)*2.1).toFixed(2)}};"></div>`;
      }}
      el('confetti').innerHTML = chtml;
    }}
  }} else if (act.id === '07_night') {{
    el('nightVeil').style.opacity = '1';
    el('nightCard').style.opacity = '1';
    mx = 995;
    my = 340 + Math.sin(t * 1.4) * 8;
    ms = 1.15;
    if (p > 0.62) {{
      m = 'muted';
      tag = 'QUIET · MUTED';
      el('speechBubble').style.opacity = '1';
      el('speechBubble').textContent = '“Shhh… rest well.”';
    }} else {{
      m = 'debrief';
      tag = '9 PM · DEBRIEF';
    }}
  }} else if (act.id === '08_outro') {{
    el('outroCard').style.opacity = '1';
    const leap = easeOut(lt / 0.55);
    mx = lerp(995, 640, leap);
    my = lerp(340, 232, leap) - Math.sin(leap * Math.PI) * 70;
    ms = 1.15;
    m = p < 0.5 ? 'proof' : 'idle';
    tag = 'TRY ME LIVE!';
  }}

  el('mochiWrap').style.transform = `translate(${{mx.toFixed(1)}}px, ${{my.toFixed(1)}}px) scale(${{ms.toFixed(3)}}) rotate(${{rotExtra.toFixed(1)}}deg)`;
  el('mochiTag').textContent = tag;

  // Palette + liquid-clay blob + real audio lip-sync
  const pal = PALETTES[m];
  el('stop0').setAttribute('stop-color', pal[0]);
  el('stop1').setAttribute('stop-color', pal[1]);
  el('stop2').setAttribute('stop-color', pal[2]);

  const breath = Math.sin(t * 2.5);
  const by = m === 'proof' ? -Math.abs(Math.sin(t * 6.5)) * 10 : -amp * 8 + breath * 3;
  const sx = 1 + breath * 0.02 + amp * 0.06;
  const sy = 1 - breath * 0.02 - amp * 0.035;
  const rot = m === 'nodelay' ? Math.sin(t * 28) * 6.5 : m === 'filler' ? -7 : m === 'listen' ? -4 : Math.sin(t * 2.1) * 3.5;

  const cx = 100, cy = 100 + by, baseR = 64;
  const bAmp = m === 'nodelay' ? 5.8 : 2.6 + amp * 3.5;
  const spd = m === 'nodelay' ? 20 : 3.4 + amp * 7;
  const pts = [];
  for (let i = 0; i < 16; i++) {{
    const a = (i / 16) * Math.PI * 2;
    const r = baseR + Math.sin(a * 3 + t * spd) * bAmp + Math.cos(a * 2 - t * 2.0) * 2.2;
    pts.push([cx + Math.cos(a) * r * sx, cy + Math.sin(a) * r * sy * 0.92]);
  }}
  let d = '';
  for (let i = 0; i < pts.length; i++) {{
    const p0 = pts[i], p1 = pts[(i + 1) % pts.length];
    const mpx = (p0[0] + p1[0]) / 2, mpy = (p0[1] + p1[1]) / 2;
    if (i === 0) {{
      const prev = pts[pts.length - 1];
      d += `M ${{((prev[0]+p0[0])/2).toFixed(1)}} ${{((prev[1]+p0[1])/2).toFixed(1)}} `;
    }}
    d += `Q ${{p0[0].toFixed(1)}} ${{p0[1].toFixed(1)}} ${{mpx.toFixed(1)}} ${{mpy.toFixed(1)}} `;
  }}
  el('blob').setAttribute('d', d + 'Z');
  el('shadow').setAttribute('rx', (54 + by * 0.8).toFixed(1));
  el('gloss').setAttribute('transform', `translate(0, ${{(by*0.9).toFixed(1)}}) rotate(-20 78 62)`);

  const lx = m === 'filler' ? -0.78 : m === 'clash' ? Math.sin(t * 5.6) * 0.85 : Math.sin(t * 1.1) * 0.25;
  const ly = m === 'listen' ? -0.18 : m === 'debrief' ? 0.14 : 0;
  el('face').setAttribute('transform', `translate(${{(lx*8).toFixed(1)}}, ${{(ly*5+by).toFixed(1)}}) rotate(${{rot.toFixed(2)}} 100 100)`);

  const bMod = t % 2.6;
  const bScale = bMod < 0.13 ? Math.max(0.1, Math.abs(Math.cos((bMod / 0.13) * Math.PI))) : 1;
  const eh = (m === 'clash' ? 1.24 : m === 'filler' ? 0.54 : (m === 'muted' || m === 'debrief') ? 0.62 : 1) * bScale;
  const isHappy = m === 'proof';
  el('happyEyes').style.opacity = isHappy ? '1' : '0';
  el('eyeL').style.opacity = isHappy ? '0' : '1';
  el('eyeR').style.opacity = isHappy ? '0' : '1';
  el('eyeL').setAttribute('transform', `translate(76, 94) scale(1, ${{eh.toFixed(2)}}) translate(-76, -94)`);
  el('eyeR').setAttribute('transform', `translate(124, 94) scale(1, ${{eh.toFixed(2)}}) translate(-124, -94)`);
  el('pupL').setAttribute('cx', (76 + lx * 2.2).toFixed(1));
  el('pupR').setAttribute('cx', (124 + lx * 2.2).toFixed(1));

  const bl = m === 'listen' ? -7 : m === 'clash' ? -9 : m === 'nodelay' ? 5 : m === 'proof' ? -5 : m === 'filler' ? -2 : 0;
  const br = m === 'filler' ? -8 : m === 'clash' ? -9 : m === 'nodelay' ? 5 : m === 'proof' ? -5 : 0;
  const slant = m === 'nodelay' ? 7 : 0;
  el('browL').setAttribute('d', `M64 ${{78+bl}} Q76 ${{72+bl-(m==='nodelay'?3:0)}} 86 ${{78+bl+slant}}`);
  el('browR').setAttribute('d', `M114 ${{78+br+slant}} Q124 ${{72+br-(m==='nodelay'?3:0)}} 136 ${{78+br}}`);
  el('cheekL').setAttribute('opacity', m === 'proof' ? '0.62' : m === 'nodelay' ? '0.5' : '0.32');
  el('cheekR').setAttribute('opacity', m === 'proof' ? '0.62' : m === 'nodelay' ? '0.5' : '0.32');

  const mo = amp > 0.13 ? Math.min(1.0, amp * 1.18) : (m === 'clash' ? 0.36 : 0);
  const mc = m === 'proof' ? 1.4 : (m === 'idle' || m === 'debrief') ? 0.85 : m === 'listen' ? 0.35 : m === 'filler' ? -0.25 : m === 'clash' ? -0.5 : m === 'nodelay' ? -0.85 : 0.15;
  if (mo > 0.14) {{
    const hh = 5 + mo * 13;
    el('mouth').setAttribute('d', `M88 120 Q100 ${{(120 - hh*0.35).toFixed(1)}} 112 120 Q100 ${{(120 + hh*1.45).toFixed(1)}} 88 120 Z`);
    el('mouth').setAttribute('fill', '#9F1239');
  }} else {{
    el('mouth').setAttribute('d', `M86 ${{(121 - mc*2.5).toFixed(1)}} Q100 ${{(121 + mc*13).toFixed(1)}} 114 ${{(121 - mc*2.5).toFixed(1)}}`);
    el('mouth').setAttribute('fill', 'none');
  }}

  if (m === 'listen') {{
    const p1 = (t * 0.85) % 1, p2 = (t * 0.85 + 0.5) % 1;
    el('ring1').setAttribute('r', (62 + p1 * 38).toFixed(1));
    el('ring1').setAttribute('opacity', ((1 - p1) * 0.65).toFixed(2));
    el('ring2').setAttribute('r', (62 + p2 * 38).toFixed(1));
    el('ring2').setAttribute('opacity', ((1 - p2) * 0.45).toFixed(2));
  }} else {{
    el('ring1').setAttribute('opacity', '0');
    el('ring2').setAttribute('opacity', '0');
  }}

  const ex = el('extra');
  if (m === 'clash') {{
    const j = Math.sin(t * 7.5) * 4.5;
    ex.innerHTML = `<g transform="translate(158,${{46+j}}) rotate(${{j*2}})"><circle r="14" fill="#18181B"/><text y="6" text-anchor="middle" font-size="18" font-weight="900" fill="#FACC15">!</text></g>`;
  }} else if (m === 'nodelay') {{
    const q = (t * 1.9) % 1;
    ex.innerHTML = `<g opacity="${{(1-q).toFixed(2)}}"><circle cx="26" cy="${{72-q*22}}" r="${{6+q*5}}" fill="#FDA4AF"/><circle cx="174" cy="${{72-q*22}}" r="${{6+q*5}}" fill="#FDA4AF"/></g>`;
  }} else if (m === 'proof') {{
    const s = Math.sin(t * 6.5) * 2.5;
    ex.innerHTML = `<g transform="translate(158,${{44+s}})"><circle r="13" fill="#10B981"/><path d="M-5 0 L-1 4 L6 -4" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></g>`;
  }} else if (m === 'debrief') {{
    ex.innerHTML = `<g transform="translate(158,44)"><circle r="13" fill="#6366F1"/><circle cx="5" cy="-3" r="10.5" fill="#1E293B"/></g>`;
  }} else if (m === 'muted') {{
    ex.innerHTML = `<g transform="translate(156,48)"><circle r="12" fill="#78716C"/><path d="M-4 -4 L4 4 M4 -4 L-4 4" stroke="#fff" stroke-width="2.5" stroke-linecap="round"/></g>`;
  }} else {{
    ex.innerHTML = '';
  }}
}};

window.renderAtTime(0);
</script>
</body>
</html>
"""
    out = WORK / "showcase.html"
    out.write_text(html, encoding="utf-8")
    return out


def _render(stage_html: Path, master_wav: Path, total_dur: float) -> None:
    frames_dir = WORK / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    total_frames = int(math.ceil(total_dur * FPS))
    print(f"RENDERING {total_frames} roaming Mochi showcase frames at {FPS} fps ({total_dur:.2f}s)...")
    t0 = time.perf_counter()
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.goto(stage_html.as_uri(), wait_until="load")
        page.wait_for_timeout(150)
        for i in range(total_frames):
            page.evaluate(f"window.renderAtTime({(i / FPS):.4f})")
            page.screenshot(path=str(frames_dir / f"f_{i:05d}.jpg"), type="jpeg", quality=88)
            if (i + 1) % 240 == 0 or (i + 1) == total_frames:
                print(f"  frame {i + 1}/{total_frames} ({time.perf_counter() - t0:.1f}s)")
        b.close()

    mp4_out = DOCS / "pakka-mochi-showcase.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-framerate", str(FPS),
            "-i", str(frames_dir / "f_%05d.jpg"),
            "-i", str(master_wav),
            "-c:v", "libx264", "-preset", "medium", "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-strict", "-2", "-b:a", "128k", "-ar", "24000", "-ac", "1",
            "-movflags", "+faststart", "-shortest",
            str(mp4_out),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    dur = _probe_duration(mp4_out)
    probe = subprocess.run(["ffmpeg", "-i", str(mp4_out)], capture_output=True, text=True).stderr
    print(f"\nDONE SHOWCASE: {mp4_out} ({mp4_out.stat().st_size // 1024} KB, {dur:.1f}s, audio={'Audio:' in probe})")


def main() -> None:
    timeline = _generate_audio()
    total_dur = timeline[-1]["end"]
    stage_html = _build_stage_html(timeline, total_dur)
    master_wav = WORK / "master.wav"
    _build_master_audio(timeline, master_wav)
    _render(stage_html, master_wav, total_dur)
    shutil.rmtree(WORK, ignore_errors=True)


if __name__ == "__main__":
    main()
