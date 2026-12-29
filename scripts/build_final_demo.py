"""
Build the 2:10–2:25 Final Submission Demo Video (`docs/pakka-final-demo.mp4`)
starring a lively, upbeat, roaming Mochi actually performing real tasks on screen:
scheduling, filler dropping, overlap resolution, reschedule guard (asking first!),
Sarvam AI interview research prep doc, Focus Room sprint, Tool Forge v2,
Energy Heatmap, Shareable Pacts, 10 Indian languages, real UI tour, and all 11 Sarvam products.

Uses ONLY energetic, crisp, friendly `bulbul:v4-flash` personas (`pace 1.12–1.20`,
zero slow/whispery narration!) and exact PCM RMS lip-sync.
Leaves `docs/pakka-demo.mp4` and `docs/pakka-mochi-showcase.mp4` untouched.

Usage:
    python scripts/build_final_demo.py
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
WORK = ROOT / "scratch_final_demo"
W, H = 1280, 720
FPS = 24


ACTS: List[Dict[str, Any]] = [
    {
        "id": "01_problem",
        "mood": "talk",
        "nav": "Today",
        "speaker": "shubh_enhi_ads",
        "language_code": "hi-IN",
        "temperature": 0.86,
        "pitch": 0.08,
        "pace": 1.18,
        "loudness": 1.14,
        "text": "Namaste! Main hoon मोची — पक्का ke andar! Schedule banana aasaan hai, par kaam पूरा karna? That's the real fight! Chaliye dekhte hain kaise!",
        "caption": "Namaste! I’m Mochi in Pakka — scheduling is easy, actually finishing is the hard part!",
    },
    {
        "id": "02_schedule",
        "mood": "listen",
        "nav": "Today",
        "speaker": "shubh_enhi_companion",
        "language_code": "hi-IN",
        "temperature": 0.84,
        "pitch": 0.06,
        "pace": 1.16,
        "loudness": 1.12,
        "text": "Apna poora din bas bol dijiye — Hindi, Hinglish, ya das Indian languages mein! Kal gyarah se do baje shopping, aur shaam cheh baje Rohan ka pitch deck — zero audio saved!",
        "caption": "Speak in Hindi, Hinglish, or 10 Indian languages — 11 AM–2 PM Shopping + 6 PM Pitch Deck (0B saved).",
    },
    {
        "id": "03_filler",
        "mood": "filler",
        "nav": "Today",
        "speaker": "shubh_enhi_ads",
        "language_code": "hi-IN",
        "temperature": 0.90,
        "pitch": 0.12,
        "pace": 1.20,
        "loudness": 1.15,
        "text": "Arey! 'Haan yaar, kal पक्का milte hain!' — yeh sirf polite filler hai! Sarvam Prism isey seventy-four milliseconds mein drop karta hai, aur chaho toh ek tap mein Keep bhi kar sakte ho!",
        "caption": "Polite filler swatted in 74 ms (0/20 false positives) — with 1-tap Keep rescue anytime.",
    },
    {
        "id": "04_overlap",
        "mood": "clash",
        "nav": "Calendar",
        "speaker": "shubh_enhi_ads",
        "language_code": "hi-IN",
        "temperature": 0.88,
        "pitch": 0.10,
        "pace": 1.18,
        "loudness": 1.16,
        "text": "Heads up! Shopping aur dentist barah tees par crash kar rahe hain! Main dono save rakhta hoon, aapse poochhta hoon, chaar baje shift karta hoon, aur WhatsApp draft bhi ready!",
        "caption": "True overlap spotted — both stay saved, asks you first, shifts to 4 PM & drafts WhatsApp!",
    },
    {
        "id": "05_guard",
        "mood": "nodelay",
        "nav": "Today",
        "speaker": "shubh_hi_recovery",
        "language_code": "hi-IN",
        "temperature": 0.85,
        "pitch": -0.04,
        "pace": 1.14,
        "loudness": 1.18,
        "text": "Ek zaroori baat — agar AI aapka har kaam khud kar de, toh insaan aur lazy ho jaata hai! Isliye पक्का mein hai Smart Blocker! Normal task ek baar poochh kar shift hota hai, par बिजली का bill ya interview? बिलकुल नहीं! Yahan aapko khud pehle sixty seconds mein shuru karna padega!",
        "caption": "Smart Anti-Laziness Blocker: AI won’t do it all — after triggers, YOU take the first step (60s Reset)!",
    },
    {
        "id": "06_research",
        "mood": "talk",
        "nav": "Today",
        "speaker": "shubh_enhi_ads",
        "language_code": "hi-IN",
        "temperature": 0.86,
        "pitch": 0.08,
        "pace": 1.16,
        "loudness": 1.14,
        "text": "Sarvam AI job interview ke liye prep chahiye? Bas boliye! Live web research, core topics, aur mock questions ke saath ek downloadable prep doc — ek click mein ready!",
        "caption": "Live web research → downloadable Sarvam AI Interview Prep Doc (.md) generated in 1 click!",
    },
    {
        "id": "07_focus",
        "mood": "proof",
        "nav": "Today",
        "speaker": "shubh_en_sports",
        "language_code": "en-IN",
        "temperature": 0.90,
        "pitch": 0.14,
        "pace": 1.18,
        "loudness": 1.18,
        "text": "Big scary task? Tap Break Down for tiny micro-steps, jump into the Focus Room with me, and stay locked in! Drift to another tab for twenty seconds and I gently chime you back — then boom, confetti and streak unlocked!",
        "caption": "Break Down → Focus Room ring + Tab-Drift Guard (20s chime) → Streak & confetti win!",
    },
    {
        "id": "08_uitour",
        "mood": "idle",
        "nav": "Today",
        "speaker": "shubh_en_narration",
        "language_code": "en-IN",
        "temperature": 0.82,
        "pitch": 0.05,
        "pace": 1.15,
        "loudness": 1.10,
        "text": "Here's the real Pakka workspace: wide two-column desktop layout with Mochi beside your tasks, your spoken transcript right in the panel, a Pick Top Three cap, quick filters, and a clean first-time onboarding guide!",
        "caption": "Real 2-column workspace: You-said transcripts, Pick Top 3 cap, quick filters & onboarding guide.",
        "shots": ["workspace-2col-desktop.png", "how-to-use-modal.png", "insights-3tab.png"],
    },
    {
        "id": "09_forge",
        "mood": "talk",
        "nav": "Insights",
        "speaker": "shubh_enhi_ads",
        "language_code": "hi-IN",
        "temperature": 0.86,
        "pitch": 0.08,
        "pace": 1.16,
        "loudness": 1.14,
        "text": "Koi helper missing hai? Main AST-sandbox ke andar apna safe Python tool khud bana leta hoon! Dinner split kijiye tip ke saath — result six seventy-three rupees, aur twelve out of twelve dangerous attacks blocked!",
        "caption": "AST-Sandboxed Tool Forge v2: auto-writes & tests safe Python tools (12/12 attacks blocked).",
    },
    {
        "id": "10_heatmap",
        "mood": "debrief",
        "nav": "Insights",
        "speaker": "shubh_en_narration",
        "language_code": "en-IN",
        "temperature": 0.83,
        "pitch": 0.04,
        "pace": 1.14,
        "loudness": 1.10,
        "text": "Your Energy Heatmap learns when you crush tasks versus when you snooze — warning you before booking tough work at night! Plus dot-I-C-S calendar sync, shareable Pact links, JSON backups, and a calm nine PM debrief!",
        "caption": "Energy Heatmap warnings · .ics sync · Shareable Pacts · JSON backup · 9 PM debrief.",
        "shots": ["energy-heatmap-sync.png"],
    },
    {
        "id": "11_languages",
        "mood": "listen",
        "nav": "Insights",
        "speaker": "shubh_enhi_companion",
        "language_code": "hi-IN",
        "temperature": 0.86,
        "pitch": 0.08,
        "pace": 1.16,
        "loudness": 1.14,
        "text": "Das Indian languages plus English — Saaras auto-detect, Mayura translation with number checks, aath Bulbul voices with Preview, aur family chat mein ninety-six percent silent speak gate!",
        "caption": "10 Indian languages + English · 8 Bulbul voices + Preview · 96.4% ambient speak gate.",
    },
    {
        "id": "12_outro",
        "mood": "proof",
        "nav": "Today",
        "speaker": "shubh_enhi_ads",
        "language_code": "hi-IN",
        "temperature": 0.88,
        "pitch": 0.10,
        "pace": 1.16,
        "loudness": 1.16,
        "text": "Two hundred and four passing tests, all eleven Sarvam AI products live, aur one-click free demo! Visit pakka hyphen indol dot vercel dot app — aur chaliye, jo वादा किया है, उसे पूरा करते हैं!",
        "caption": "pakka-indol.vercel.app · 11/11 Sarvam AI Products · 204 Passing Tests · 1-Click Free Demo!",
    },
]


def _probe_duration(path: Path) -> float:
    proc = subprocess.run(["ffmpeg", "-i", str(path)], capture_output=True, text=True)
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
    rms = [
        math.sqrt(sum(s * s for s in samples[i : i + step]) / max(1, len(samples[i : i + step])))
        for i in range(0, len(samples), step)
    ]
    peak = max(rms) if rms else 1.0
    return [round(min(1.0, (v / max(peak, 1.0)) ** 0.72), 3) for v in rms]


def _data_uri(name: str) -> str:
    return "data:image/png;base64," + base64.b64encode((DOCS / name).read_bytes()).decode("ascii")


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
                raise RuntimeError(f"No audio returned for {act['id']}")
            mp3_path.write_bytes(base64.b64decode(audios[0]))
        dur = _probe_duration(mp3_path)
        pad = 0.35
        env = _extract_envelope(mp3_path, fps=FPS)
        print(f"ACT {act['id']} [{act['speaker']} pace={act['pace']} p={act['pitch']:+.2f}] -> {dur:.2f}s ({mp3_path.stat().st_size // 1024} KB)")
        timeline.append(
            {
                **act,
                "audio_path": str(mp3_path),
                "audio_dur": round(dur, 3),
                "duration": round(dur + pad, 3),
                "start": round(cursor, 3),
                "end": round(cursor + dur + pad, 3),
                "env": env,
                "shot_uris": [_data_uri(s) for s in (act.get("shots") or [])],
            }
        )
        cursor += dur + pad
    print(f"TOTAL AUDIO TIMELINE: {cursor:.2f}s ({cursor / 60:.2f} min)")
    return timeline


def _build_master_audio(timeline: List[Dict[str, Any]], out_wav: Path) -> None:
    wavs: List[Path] = []
    for act in timeline:
        w = WORK / f"{act['id']}.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-i", act["audio_path"], "-af", "apad", "-t", f"{act['duration']:.3f}", "-ar", "24000", "-ac", "1", str(w)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        wavs.append(w)
    txt = WORK / "concat.txt"
    txt.write_text("\n".join(f"file '{w.as_posix()}'" for w in wavs), encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(txt), "-c:a", "pcm_s16le", str(out_wav)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def _build_html(timeline: List[Dict[str, Any]], total_dur: float) -> Path:
    data = json.dumps(timeline, ensure_ascii=False)
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Pakka Final Demo (2m+)</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{ width: {W}px; height: {H}px; overflow: hidden; font-family: 'Segoe UI', system-ui, sans-serif; background: #FAF9F6; color: #18181B; }}
  #world {{ position: relative; width: {W}px; height: {H}px; overflow: hidden; background: #FAF9F6; }}
  .bg-grid {{ position: absolute; inset: 0; background-image: radial-gradient(rgba(24,24,27,0.045) 1px, transparent 1px); background-size: 28px 28px; pointer-events: none; }}
  .app-bar {{
    position: absolute; top: 16px; left: 26px; right: 26px; height: 50px;
    border-radius: 999px; background: rgba(255,255,255,0.94); border: 1px solid #EAE7E1;
    box-shadow: 0 8px 24px rgba(0,0,0,0.05); display: flex; align-items: center; justify-content: space-between;
    padding: 0 18px; z-index: 20;
  }}
  .brand {{ display: flex; align-items: center; gap: 10px; font-weight: 800; font-size: 16px; }}
  .brand-p {{ width: 29px; height: 29px; border-radius: 9px; background: #18181B; color: #fff; display: flex; align-items: center; justify-content: center; font-weight: 900; }}
  .nav-pills {{ display: flex; gap: 6px; }}
  .nav-pill {{ padding: 6px 14px; border-radius: 999px; font-size: 12px; font-weight: 700; color: #71717A; }}
  .nav-pill.on {{ background: #18181B; color: #fff; }}
  .scene-chip {{ font-size: 11px; font-weight: 800; color: #047857; background: #ECFDF5; border: 1px solid #A7F3D0; padding: 5px 12px; border-radius: 999px; }}
  .card {{
    position: absolute; border-radius: 22px; background: #fff; border: 1.5px solid #EAE7E1;
    box-shadow: 0 18px 46px rgba(24,24,27,0.09); padding: 18px 20px; z-index: 8; will-change: transform, opacity; opacity: 0;
  }}
  .pill {{ display: inline-flex; align-items: center; gap: 5px; padding: 4px 10px; border-radius: 999px; font-size: 11px; font-weight: 700; }}
  .code-box {{ background: #18181B; color: #A7F3D0; font-family: Consolas, monospace; font-size: 12px; line-height: 1.45; border-radius: 14px; padding: 12px 14px; }}
  .btn-primary {{ display: inline-flex; align-items: center; gap: 6px; padding: 8px 16px; border-radius: 999px; background: #18181B; color: #fff; font-size: 12px; font-weight: 700; }}
  .btn-defer {{ display: inline-flex; align-items: center; gap: 5px; padding: 8px 16px; border-radius: 999px; font-size: 13px; font-weight: 700; border: 1.5px solid #FECDD3; background: #FFF1F2; color: #BE123C; }}
  .step-row {{ width: 100%; display: flex; align-items: center; gap: 8px; padding: 7px 11px; border-radius: 10px; background: #F0FDF4; font-size: 12.5px; font-weight: 600; color: #065F46; margin-top: 6px; }}
  .lang-grid {{ display: flex; flex-wrap: wrap; gap: 9px; justify-content: center; }}
  .lang-pill {{ padding: 8px 16px; border-radius: 999px; background: #fff; border: 1.5px solid #EAE7E1; font-size: 14px; font-weight: 700; color: #18181B; box-shadow: 0 4px 12px rgba(0,0,0,0.04); }}
  .lang-pill.lit {{ background: #10B981; border-color: #059669; color: #fff; transform: scale(1.06); }}
  #trashBin {{
    position: absolute; left: 1090px; top: 440px; width: 98px; height: 98px; border-radius: 24px;
    background: #18181B; color: #fff; display: flex; flex-direction: column; align-items: center; justify-content: center;
    font-size: 11px; font-weight: 800; gap: 4px; z-index: 9; opacity: 0; box-shadow: 0 14px 30px rgba(0,0,0,0.22);
  }}
  #uiBrowser {{
    position: absolute; left: 86px; top: 96px; width: 850px; height: 500px; border-radius: 20px;
    background: #fff; border: 2px solid #E4E4E7; overflow: hidden; opacity: 0; z-index: 8;
    box-shadow: 0 26px 70px rgba(15,23,42,0.18);
  }}
  #uiBrowser img {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; object-position: top center; transition: opacity 0.35s ease; }}
  #mochiWrap {{ position: absolute; z-index: 35; width: 210px; height: 210px; margin-left: -105px; margin-top: -105px; will-change: transform; pointer-events: none; }}
  #mochiTag {{
    position: absolute; left: 50%; top: -20px; transform: translateX(-50%); white-space: nowrap;
    padding: 4px 10px; border-radius: 999px; background: #18181B; color: #fff; font-size: 10px;
    font-weight: 800; letter-spacing: 0.08em; text-transform: uppercase; box-shadow: 0 6px 14px rgba(0,0,0,0.18);
  }}
  #speechBubble {{
    position: absolute; left: 50%; top: -64px; transform: translateX(-50%); white-space: nowrap;
    background: #fff; color: #18181B; border: 1.5px solid #EAE7E1; padding: 7px 14px; border-radius: 16px;
    font-size: 13px; font-weight: 700; box-shadow: 0 10px 26px rgba(0,0,0,0.12); opacity: 0;
  }}
  #cursor {{ position: absolute; z-index: 50; width: 26px; height: 26px; pointer-events: none; opacity: 0; filter: drop-shadow(0 4px 8px rgba(0,0,0,0.28)); }}
  #confetti {{ position: absolute; inset: 0; pointer-events: none; z-index: 42; }}
  .caption-wrap {{ position: absolute; left: 36px; right: 36px; bottom: 22px; display: flex; justify-content: center; z-index: 60; }}
  #caption {{ max-width: 1080px; padding: 10px 22px; border-radius: 999px; background: rgba(24,24,27,0.92); color: #fff; font-size: 16.5px; font-weight: 600; text-align: center; box-shadow: 0 12px 30px rgba(0,0,0,0.22); }}
  .prog {{ position: absolute; left: 0; right: 0; bottom: 0; height: 5px; background: rgba(24,24,27,0.08); z-index: 65; }}
  #progFill {{ height: 100%; width: 0%; background: linear-gradient(90deg, #10B981, #38BDF8, #6366F1); }}
</style>
</head>
<body>
<div id="world">
  <div class="bg-grid"></div>

  <div class="app-bar">
    <div class="brand"><div class="brand-p">P</div><span>Pakka <span style="opacity:0.5;font-weight:600;">· with Mochi</span></span></div>
    <div class="nav-pills">
      <div id="navToday" class="nav-pill on">Today</div>
      <div id="navCal" class="nav-pill">Calendar</div>
      <div id="navIns" class="nav-pill">Insights</div>
    </div>
    <div id="sceneChip" class="scene-chip">ACT 1 / 12</div>
  </div>

  <!-- ACT 1: Problem Banner -->
  <div id="probWrap" style="position:absolute;left:0;right:0;top:115px;text-align:center;opacity:0;z-index:10;">
    <div style="font-size:48px;font-weight:900;letter-spacing:-0.03em;color:#18181B;">Scheduling is easy. Finishing is hard.</div>
    <div style="font-size:20px;color:#71717A;margin-top:8px;">Stop snoozing the promises that actually matter.</div>
    <div style="margin-top:26px;display:flex;justify-content:center;gap:14px;">
      <span id="snooze1" class="pill" style="background:#FEE2E2;color:#991B1B;font-size:15px;padding:10px 18px;">“Kal karunga…” (5× snoozed)</span>
      <span id="snooze2" class="pill" style="background:#FEF3C7;color:#92400E;font-size:15px;padding:10px 18px;">“Mood nahi hai…”</span>
      <span id="snooze3" class="pill" style="background:#F4F4F5;color:#52525B;font-size:15px;padding:10px 18px;">“Haan yaar pakka!”</span>
    </div>
  </div>

  <!-- ACT 2: Live Voice Scheduling -->
  <div id="schedCard" class="card" style="left:86px;top:155px;width:540px;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;">
      <span class="pill" style="background:#ECFDF5;color:#047857;">● Listening in RAM · Saaras v4 Auto</span>
      <span style="font-size:11px;font-weight:700;color:#71717A;">0B saved</span>
    </div>
    <div id="typedLine" style="font-size:19px;font-weight:800;min-height:56px;"></div>
    <div id="parsed1" style="margin-top:12px;padding:12px 14px;border-radius:14px;background:#DBEAFE;border:1.5px solid #60A5FA;opacity:0;">
      <div style="font-size:11px;font-weight:800;color:#1D4ED8;">11:00 AM – 2:00 PM (3h single block)</div>
      <div style="font-size:16px;font-weight:800;color:#1E3A8A;">Shopping (Indiranagar)</div>
    </div>
    <div id="parsed2" style="margin-top:8px;padding:12px 14px;border-radius:14px;background:#DCFCE7;border:1.5px solid #34D399;opacity:0;">
      <div style="font-size:11px;font-weight:800;color:#047857;">6:00 PM · Outbound · Draft Ready</div>
      <div style="font-size:16px;font-weight:800;color:#065F46;">Send pitch deck to Rohan</div>
    </div>
  </div>

  <!-- ACT 3: Filler Card + Trash -->
  <div id="fillerCard" class="card" style="left:410px;top:230px;width:410px;background:#FEF9C3;border-color:#FDE047;">
    <div style="font-size:11px;font-weight:800;color:#854D0E;text-transform:uppercase;">Heard in chat</div>
    <div style="font-size:21px;font-weight:800;margin-top:6px;">“Haan yaar, kal pakka milte hain!”</div>
    <div style="margin-top:10px;display:flex;gap:8px;align-items:center;">
      <span class="pill" style="background:#18181B;color:#fff;">Polite Filler · 93%</span>
      <span class="pill" style="background:#fff;color:#047857;border:1px solid #A7F3D0;">+ Keep Rescue</span>
    </div>
  </div>
  <div id="trashBin"><div style="font-size:28px;">🗑️</div><div>FILTERED</div></div>

  <!-- ACT 4: Overlap Calendar -->
  <div id="calCard" class="card" style="left:120px;top:118px;width:1020px;height:465px;background:#FFFDF7;">
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
      <div style="font-size:18px;font-weight:900;">Tomorrow · True Interval Overlap Calendar (IST)</div>
      <span id="clashBadge" class="pill" style="background:#FEF3C7;color:#92400E;">⚠ Clash Detected</span>
    </div>
    <div style="position:relative;height:365px;border-top:1px solid #EAE7E1;">
      <div style="position:absolute;top:16px;left:0;font-size:12px;font-weight:700;color:#A1A1AA;">11:00 AM</div>
      <div style="position:absolute;top:116px;left:0;font-size:12px;font-weight:700;color:#A1A1AA;">12:30 PM</div>
      <div style="position:absolute;top:226px;left:0;font-size:12px;font-weight:700;color:#A1A1AA;">4:00 PM</div>
      <div style="position:absolute;left:95px;top:24px;width:390px;height:185px;border-radius:16px;background:#DBEAFE;border:2px solid #60A5FA;padding:14px;">
        <div style="font-size:11px;font-weight:800;color:#1D4ED8;">11:00 AM – 2:00 PM (3h)</div>
        <div style="font-size:20px;font-weight:900;color:#1E3A8A;margin-top:4px;">Shopping (Indiranagar)</div>
      </div>
      <div id="dentistBox" style="position:absolute;left:305px;top:118px;width:365px;height:86px;border-radius:16px;background:#FEE2E2;border:2px solid #F43F5E;padding:12px;">
        <div id="dentistLabel" style="font-size:11px;font-weight:800;color:#BE123C;">12:30 PM · CLASH!</div>
        <div style="font-size:19px;font-weight:900;color:#881337;margin-top:3px;">Dentist checkup</div>
      </div>
      <div id="waNote" style="position:absolute;left:95px;top:312px;right:16px;padding:10px 14px;border-radius:12px;background:#ECFDF5;border:1px solid #A7F3D0;font-size:13px;font-weight:700;color:#065F46;opacity:0;">
        💬 Auto-drafted WhatsApp note: “Hi Dr. Nair, could we please shift my checkup from 12:30 PM to 4:00 PM tomorrow?”
      </div>
    </div>
  </div>

  <!-- ACT 5: Smart Anti-Laziness Blocker + Unified 3-Way Reschedule Guard -->
  <div id="guardWrap" class="card" style="left:110px;top:128px;width:720px;border-color:#FECDD3;">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <span class="pill" style="background:#18181B;color:#fff;">🧠 Smart Anti-Laziness Blocker</span>
      <span class="pill" style="background:#FFF1F2;color:#BE123C;">Voice · Calendar · Defer</span>
    </div>
    <div style="margin-top:10px;padding:9px 12px;border-radius:12px;background:#FFFBEB;border:1px solid #FDE68A;font-size:12.5px;font-weight:700;color:#92400E;">
      Doing every task for you causes more procrastination — after triggers, Pakka forces YOU to start!
    </div>
    <div id="normalRow" style="margin-top:14px;padding:12px 14px;border-radius:14px;background:#FAF9F6;border:1px solid #EAE7E1;display:flex;justify-content:space-between;align-items:center;">
      <div>
        <div style="font-size:15px;font-weight:800;">Clean study desk <span style="color:#D97706;font-size:12px;">(moved 1× — asked why)</span></div>
        <div style="font-size:12px;color:#71717A;">Normal task: 1 honest reschedule allowed · 2nd delay triggers 60s Reset</div>
      </div>
      <span class="pill" style="background:#FEF3C7;color:#92400E;">Asked First</span>
    </div>
    <div style="margin-top:12px;padding:16px;border-radius:16px;background:#FFF1F2;border:1.5px solid #FECDD3;">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <div style="font-size:22px;font-weight:900;">Pay electricity bill (₹2,450)</div>
        <span class="pill" style="background:#18181B;color:#fff;">No Delay</span>
      </div>
      <div style="margin-top:12px;display:flex;gap:12px;align-items:center;">
        <div id="deferBtn" class="btn-defer">↺ Defer to later</div>
        <span id="blockedPill" class="pill" style="background:#E11D48;color:#fff;font-size:12px;padding:7px 14px;opacity:0;">⚡ BLOCKED → 60s Voice Reset!</span>
      </div>
    </div>
  </div>

  <!-- ACT 6: Sarvam AI Job Interview Research Prep Doc -->
  <div id="resCard" class="card" style="left:90px;top:125px;width:720px;border-color:#A7F3D0;">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <span class="pill" style="background:#ECFDF5;color:#047857;">🔎 Live Research &amp; Action Prep</span>
      <span id="dlBtn" class="btn-primary" style="background:#059669;opacity:0;">⬇ Download .md Brief</span>
    </div>
    <div style="font-size:20px;font-weight:900;margin-top:10px;">“Prepare an interview prep doc for Sarvam AI ML Intern”</div>
    <div id="resSources" style="display:flex;gap:8px;margin-top:10px;opacity:0;">
      <span class="pill" style="background:#F0F9FF;color:#0369A1;">Google News RSS (en-IN)</span>
      <span class="pill" style="background:#F0F9FF;color:#0369A1;">Sarvam 105B Synthesis</span>
      <span class="pill" style="background:#F0F9FF;color:#0369A1;">300s Search Cache</span>
    </div>
    <div id="resDoc" style="margin-top:12px;padding:14px;border-radius:14px;background:#FAF9F6;border:1px solid #EAE7E1;font-size:13px;line-height:1.55;opacity:0;">
      <div style="font-weight:900;color:#18181B;margin-bottom:4px;">📄 sarvam-ai-ml-intern-prep.md</div>
      <div>✓ <b>Indic Speech &amp; LLM Focus:</b> Saaras ASR, Bulbul TTS, Mayura translation</div>
      <div>✓ <b>System Design Prompts:</b> Low-latency streaming voice pipelines &amp; code-mixing</div>
      <div>✓ <b>5 Tailored Practice Questions:</b> Quantization, WER evaluation, Devanagari norm</div>
      <div>✓ <b>48-Hour Prep Checklist:</b> Review SDK, test demo, prepare 2 project stories</div>
    </div>
  </div>

  <!-- ACT 7: Focus Room -->
  <div id="focusCard" class="card" style="left:445px;top:114px;width:390px;height:445px;border-color:#A7F3D0;display:flex;flex-direction:column;align-items:center;">
    <div class="pill" style="background:#ECFDF5;color:#047857;margin-bottom:6px;">Focus Room · Drift Guard On (20s)</div>
    <div style="font-size:19px;font-weight:900;margin-bottom:6px;">30-min DSA practice</div>
    <div id="fTimer" style="font-size:26px;font-weight:900;color:#059669;margin-top:164px;">25:00</div>
    <div class="step-row"><span id="fc1">○</span> Open LeetCode problem</div>
    <div class="step-row"><span id="fc2">○</span> Write brute-force approach</div>
    <div class="step-row"><span id="fc3">○</span> Optimize &amp; submit ✓</div>
  </div>

  <!-- ACT 8 & 10: Real UI Screenshots inside sleek floating browser -->
  <div id="uiBrowser">
    <img id="uiImg0" alt="" />
    <img id="uiImg1" alt="" style="opacity:0;" />
    <img id="uiImg2" alt="" style="opacity:0;" />
  </div>

  <!-- ACT 9: Tool Forge v2 -->
  <div id="forgeCard" class="card" style="left:90px;top:135px;width:720px;">
    <div style="display:flex;justify-content:space-between;align-items:center;">
      <span class="pill" style="background:#EEF2FF;color:#4338CA;">🔧 Self-Designing Tool Forge v2</span>
      <span class="pill" style="background:#DCFCE7;color:#047857;">AST Sandbox · 12/12 Attacks Blocked</span>
    </div>
    <div style="font-size:20px;font-weight:900;margin-top:10px;">“Split a ₹2,450 dinner with 10% tip between 4 friends”</div>
    <div class="code-box" style="margin-top:12px;">
def run(args, ctx):<br/>
&nbsp;&nbsp;total = float(args["total"]) * (1 + float(args.get("tip_pct", 0))/100)<br/>
&nbsp;&nbsp;return {{"per_person": round(total / int(args["people"]), 2)}}
    </div>
    <div id="forgeResult" style="margin-top:12px;display:flex;gap:10px;align-items:center;opacity:0;">
      <span class="btn-primary" style="background:#059669;">▶ Run Test</span>
      <span class="pill" style="background:#ECFDF5;color:#065F46;font-size:14px;padding:7px 14px;">{{ "per_person": ₹673.75 }}</span>
      <span class="pill" style="background:#EEF2FF;color:#4338CA;">auto: on_defer</span>
    </div>
  </div>

  <!-- ACT 11: 10 Indian Languages + 8 Voices -->
  <div id="langWrap" style="position:absolute;left:90px;right:330px;top:155px;opacity:0;z-index:10;text-align:center;">
    <div style="font-size:34px;font-weight:900;margin-bottom:16px;">10 Indian Languages + English</div>
    <div class="lang-grid" id="langGrid"></div>
    <div style="margin-top:26px;display:inline-flex;gap:10px;align-items:center;background:#fff;border:1.5px solid #EAE7E1;border-radius:999px;padding:10px 20px;box-shadow:0 10px 24px rgba(0,0,0,0.06);">
      <span style="font-weight:800;">8 Bulbul v3 Voices</span>
      <span class="pill" style="background:#ECFDF5;color:#047857;">▶ Preview</span>
      <span class="pill" style="background:#F0F9FF;color:#0369A1;">96.4% Speak Gate</span>
    </div>
  </div>

  <!-- ACT 12: Outro -->
  <div id="outroWrap" style="position:absolute;left:0;right:0;top:350px;text-align:center;opacity:0;z-index:15;">
    <div style="font-size:52px;font-weight:900;letter-spacing:-0.03em;">pakka-indol.vercel.app</div>
    <div style="font-size:19px;font-weight:600;color:#52525B;margin-top:6px;">All 11 Sarvam AI Products · 204 Passing Tests · 95.2% Prism · 96.4% Speak Gate</div>
    <div style="margin-top:16px;display:flex;justify-content:center;gap:7px;flex-wrap:wrap;padding:0 90px;">
      <span class="pill" style="background:#18181B;color:#fff;">Dictate</span>
      <span class="pill" style="background:#18181B;color:#fff;">Saaras v4</span>
      <span class="pill" style="background:#18181B;color:#fff;">Sarvam 105B</span>
      <span class="pill" style="background:#18181B;color:#fff;">Sarvam Prism</span>
      <span class="pill" style="background:#18181B;color:#fff;">Cowork</span>
      <span class="pill" style="background:#18181B;color:#fff;">Voice Agents</span>
      <span class="pill" style="background:#18181B;color:#fff;">Document AI</span>
      <span class="pill" style="background:#18181B;color:#fff;">Mayura</span>
      <span class="pill" style="background:#18181B;color:#fff;">Bulbul v3 / v4-flash</span>
      <span class="pill" style="background:#18181B;color:#fff;">Content Studio</span>
      <span class="pill" style="background:#18181B;color:#fff;">Token Factory</span>
    </div>
  </div>

  <div id="confetti"></div>

  <!-- Roaming Mochi -->
  <div id="mochiWrap">
    <div id="speechBubble"></div>
    <div id="mochiTag">MOCHI</div>
    <svg id="mochiSvg" viewBox="0 0 200 200" width="210" height="210" style="overflow:visible;">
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
        <g id="eyeL"><ellipse cx="76" cy="94" rx="8.5" ry="11" fill="#18181B" /><circle id="pupL" cx="78" cy="90" r="3" fill="#FFFFFF" /></g>
        <g id="eyeR"><ellipse cx="124" cy="94" rx="8.5" ry="11" fill="#18181B" /><circle id="pupR" cx="126" cy="90" r="3" fill="#FFFFFF" /></g>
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

  <svg id="cursor" viewBox="0 0 28 28"><path d="M4 3 L23 12 L14 15 L11 24 Z" fill="#18181B" stroke="#fff" stroke-width="2" stroke-linejoin="round" /></svg>
  <div class="caption-wrap"><div id="caption"></div></div>
  <div class="prog"><div id="progFill"></div></div>
</div>

<script>
const ACTS = {data};
const TOTAL_DUR = {total_dur:.3f};
const FPS = {FPS};
const LANGS = ['हिन्दी','বাংলা','தமிழ்','తెలుగు','ಕನ್ನಡ','മലയാളം','मराठी','ગુજરાતી','ਪੰਜਾਬੀ','ଓଡ଼ିଆ','English'];
const PALETTES = {{
  idle: ['#FFFBEB','#FDE68A','#F59E0B'],
  listen: ['#ECFDF5','#6EE7B7','#10B981'],
  talk: ['#F0F9FF','#7DD3FC','#0EA5E9'],
  filler: ['#F4F4F5','#D4D4D8','#71717A'],
  clash: ['#FFFBEB','#FCD34D','#F59E0B'],
  nodelay: ['#FFF1F2','#FDA4AF','#E11D48'],
  proof: ['#ECFDF5','#34D399','#059669'],
  debrief: ['#EEF2FF','#A5B4FC','#6366F1'],
}};
const el = (id) => document.getElementById(id);
const easeOut = (x) => 1 - Math.pow(1 - Math.max(0, Math.min(1, x)), 3);
const lerp = (a, b, t) => a + (b - a) * Math.max(0, Math.min(1, t));

el('langGrid').innerHTML = LANGS.map((l, i) => `<span class="lang-pill" data-i="${{i}}">${{l}}</span>`).join('');

let lastActId = null;

window.renderAtTime = function(t) {{
  const c = Math.max(0, Math.min(TOTAL_DUR, t));
  let idx = ACTS.length - 1;
  for (let i = 0; i < ACTS.length; i++) {{
    if (c >= ACTS[i].start && c < ACTS[i].end) {{ idx = i; break; }}
  }}
  const act = ACTS[idx];
  const lt = Math.max(0, c - act.start);
  const p = Math.min(1, lt / Math.max(0.01, act.duration));
  const envIdx = Math.min(act.env.length - 1, Math.floor(lt * FPS));
  const amp = lt < act.audio_dur ? (act.env[envIdx] || 0) : 0;

  // Hide all panels first
  for (const id of ['probWrap','schedCard','fillerCard','trashBin','calCard','guardWrap','resCard','focusCard','uiBrowser','forgeCard','langWrap','outroWrap','cursor','speechBubble','blockedPill','parsed1','parsed2','waNote','resSources','resDoc','dlBtn','forgeResult']) {{
    el(id).style.opacity = '0';
  }}
  el('confetti').innerHTML = '';

  el('navToday').classList.toggle('on', act.nav === 'Today');
  el('navCal').classList.toggle('on', act.nav === 'Calendar');
  el('navIns').classList.toggle('on', act.nav === 'Insights');
  el('sceneChip').textContent = `ACT ${{idx + 1}} / ${{ACTS.length}}`;
  el('caption').textContent = act.caption;
  el('progFill').style.width = `${{((c / TOTAL_DUR) * 100).toFixed(2)}}%`;

  if (lastActId !== act.id) {{
    lastActId = act.id;
    if (act.shot_uris && act.shot_uris.length) {{
      el('uiImg0').src = act.shot_uris[0] || '';
      el('uiImg1').src = act.shot_uris[1] || act.shot_uris[0] || '';
      el('uiImg2').src = act.shot_uris[2] || act.shot_uris[0] || '';
    }}
  }}

  let mx = 960, my = 330, ms = 1.05, m = act.mood, tag = 'MOCHI', rotX = 0;

  if (act.id === '01_problem') {{
    el('probWrap').style.opacity = '1';
    mx = 640;
    my = lerp(700, 445, easeOut(lt / 0.65));
    ms = 1.25;
    tag = 'MEET MOCHI';
    const sweep = Math.max(0, (p - 0.55) / 0.45);
    el('snooze1').style.transform = `translateY(${{(-sweep * 14).toFixed(1)}}px) rotate(${{(-sweep * 5).toFixed(1)}}deg)`;
    el('snooze2').style.transform = `translateY(${{(sweep * 8).toFixed(1)}}px)`;
    el('snooze3').style.transform = `translateX(${{(sweep * 18).toFixed(1)}}px) rotate(${{(sweep * 6).toFixed(1)}}deg)`;
  }} else if (act.id === '02_schedule') {{
    el('schedCard').style.opacity = '1';
    mx = 900; my = 325; ms = 1.15; tag = 'LISTENING · RAM';
    const line = '“Kal 11 se 2 baje tak shopping, aur 6 baje Rohan ko pitch deck”';
    el('typedLine').textContent = line.slice(0, Math.floor(line.length * Math.min(1, p * 1.9)));
    if (p > 0.42) el('parsed1').style.opacity = '1';
    if (p > 0.68) el('parsed2').style.opacity = '1';
  }} else if (act.id === '03_filler') {{
    el('fillerCard').style.opacity = '1';
    el('trashBin').style.opacity = '1';
    const hit = 0.44;
    if (p < hit) {{
      mx = lerp(890, 290, easeOut(p / hit));
      my = 305;
      el('fillerCard').style.transform = 'rotate(-2deg)';
      tag = 'POLITE FILLER?';
    }} else {{
      const fly = easeOut(Math.min(1, (p - hit) / 0.4));
      mx = 370; my = 300; rotX = Math.sin(fly * Math.PI) * 16;
      el('fillerCard').style.transform = `translate(${{(fly*690).toFixed(1)}}px, ${{(fly*180 - Math.sin(fly*Math.PI)*160).toFixed(1)}}px) rotate(${{(fly*380).toFixed(1)}}deg) scale(${{(1-fly*0.72).toFixed(2)}})`;
      el('fillerCard').style.opacity = `${{(1-fly*0.88).toFixed(2)}}`;
      tag = 'SWATTED · 74 MS!';
    }}
  }} else if (act.id === '04_overlap') {{
    el('calCard').style.opacity = '1';
    const ds = 0.42;
    if (p < ds) {{
      mx = 885; my = 290;
      el('dentistBox').style.left = '305px'; el('dentistBox').style.top = '118px';
      el('dentistBox').style.background = '#FEE2E2'; el('dentistBox').style.borderColor = '#F43F5E';
      el('dentistLabel').textContent = '12:30 PM · CLASH!'; el('dentistLabel').style.color = '#BE123C';
      el('clashBadge').textContent = '⚠ Clash Detected'; el('clashBadge').style.background = '#FEF3C7'; el('clashBadge').style.color = '#92400E';
      tag = 'WHOA · OVERLAP!';
    }} else {{
      const d = easeOut(Math.min(1, (p - ds) / 0.3));
      const bx = lerp(305, 95, d), by = lerp(118, 224, d);
      el('dentistBox').style.left = `${{bx.toFixed(1)}}px`; el('dentistBox').style.top = `${{by.toFixed(1)}}px`;
      mx = bx + 425; my = by + 135;
      if (d > 0.85) {{
        el('dentistBox').style.background = '#DCFCE7'; el('dentistBox').style.borderColor = '#10B981';
        el('dentistLabel').textContent = '4:00 PM · CLEAR ✓'; el('dentistLabel').style.color = '#047857';
        el('clashBadge').textContent = '✓ Auto-Resolved'; el('clashBadge').style.background = '#DCFCE7'; el('clashBadge').style.color = '#047857';
        el('waNote').style.opacity = '1';
        m = 'proof'; tag = 'MOVED & DRAFTED!';
      }} else {{ tag = 'SHIFTING CLEAN…'; }}
    }}
    ms = 0.88;
  }} else if (act.id === '05_guard') {{
    el('guardWrap').style.opacity = '1';
    el('cursor').style.opacity = '1';
    const bt = 0.45;
    if (p < bt) {{
      mx = 995; my = 315;
      el('cursor').style.transform = `translate(${{lerp(90, 220, p/bt).toFixed(1)}}px, ${{lerp(490, 385, p/bt).toFixed(1)}}px)`;
      tag = 'CHECKS FIRST';
    }} else {{
      mx = 995 + Math.sin(t * 28) * 6; my = 345;
      el('cursor').style.transform = `translate(${{lerp(220, 75, Math.min(1, (p-bt)/0.2)).toFixed(1)}}px, ${{lerp(385, 520, Math.min(1, (p-bt)/0.2)).toFixed(1)}}px)`;
      el('blockedPill').style.opacity = '1';
      el('speechBubble').style.opacity = '1';
      el('speechBubble').textContent = '“NOPE — 60s Reset first!”';
      tag = 'NO-DELAY LOCK!';
    }}
    ms = 1.05;
  }} else if (act.id === '06_research') {{
    el('resCard').style.opacity = '1';
    mx = 995; my = 320; ms = 1.08; tag = 'RESEARCHING…';
    if (p > 0.22) el('resSources').style.opacity = '1';
    if (p > 0.45) {{ el('resDoc').style.opacity = '1'; tag = 'BRIEF READY!'; }}
    if (p > 0.72) {{ el('dlBtn').style.opacity = '1'; m = 'proof'; tag = 'DOWNLOAD .MD!'; }}
  }} else if (act.id === '07_focus') {{
    el('focusCard').style.opacity = '1';
    mx = 640; my = 286 - (p > 0.65 ? Math.abs(Math.sin((p - 0.65) * 18)) * 16 : 0);
    ms = 0.60; tag = 'FOCUS ROOM';
    const secs = Math.max(0, 25 - Math.floor(p * 25));
    el('fTimer').textContent = p > 0.72 ? 'DONE! ✓' : `00:${{String(secs).padStart(2,'0')}}`;
    el('fc1').textContent = p > 0.20 ? '✅' : '○';
    el('fc2').textContent = p > 0.42 ? '✅' : '○';
    el('fc3').textContent = p > 0.68 ? '✅' : '○';
    if (p > 0.65) {{
      tag = 'STREAK +1!';
      let ch = '';
      for (let i = 0; i < 24; i++) {{
        const a = (i / 24) * Math.PI * 2, dist = (p - 0.65) * 650 * (0.55 + (i % 4) * 0.16);
        const col = ['#10B981','#FACC15','#38BDF8','#FB7185','#6366F1'][i % 5];
        ch += `<div style="position:absolute;left:${{(640+Math.cos(a)*dist).toFixed(1)}}px;top:${{(290+Math.sin(a)*dist*0.65).toFixed(1)}}px;width:11px;height:11px;border-radius:3px;background:${{col}};transform:rotate(${{(i*33+t*200).toFixed(0)}}deg);opacity:${{Math.max(0,1-(p-0.65)*2.1).toFixed(2)}};"></div>`;
      }}
      el('confetti').innerHTML = ch;
    }}
  }} else if (act.id === '08_uitour') {{
    el('uiBrowser').style.opacity = '1';
    el('uiImg0').style.opacity = p < 0.36 ? '1' : '0';
    el('uiImg1').style.opacity = p >= 0.36 && p < 0.68 ? '1' : '0';
    el('uiImg2').style.opacity = p >= 0.68 ? '1' : '0';
    mx = 1090; my = 320 + Math.sin(t * 2.2) * 18; ms = 1.02;
    tag = p < 0.36 ? '2-COL WORKSPACE' : p < 0.68 ? 'ONBOARDING GUIDE' : '3-TAB INSIGHTS';
  }} else if (act.id === '09_forge') {{
    el('forgeCard').style.opacity = '1';
    mx = 995; my = 315; ms = 1.08; tag = 'TOOL FORGE V2';
    if (p > 0.45) {{ el('forgeResult').style.opacity = '1'; m = 'proof'; tag = 'TEST PASSED!'; }}
  }} else if (act.id === '10_heatmap') {{
    el('uiBrowser').style.opacity = '1';
    el('uiImg0').style.opacity = '1'; el('uiImg1').style.opacity = '0'; el('uiImg2').style.opacity = '0';
    mx = 1090; my = 315; ms = 1.02; tag = 'HEATMAP & PACTS';
  }} else if (act.id === '11_languages') {{
    el('langWrap').style.opacity = '1';
    mx = 1070; my = 330; ms = 1.08; tag = '10+1 LANGUAGES';
    const litIdx = Math.floor(p * LANGS.length * 1.3) % LANGS.length;
    for (const pill of el('langGrid').querySelectorAll('.lang-pill')) {{
      pill.classList.toggle('lit', Number(pill.getAttribute('data-i')) <= litIdx);
    }}
  }} else if (act.id === '12_outro') {{
    el('outroWrap').style.opacity = '1';
    mx = 640; my = 215; ms = 1.05; tag = 'TRY IT LIVE!';
  }}

  el('mochiWrap').style.transform = `translate(${{mx.toFixed(1)}}px, ${{my.toFixed(1)}}px) scale(${{ms.toFixed(3)}}) rotate(${{rotX.toFixed(1)}}deg)`;
  el('mochiTag').textContent = tag;

  const pal = PALETTES[m] || PALETTES.talk;
  el('stop0').setAttribute('stop-color', pal[0]);
  el('stop1').setAttribute('stop-color', pal[1]);
  el('stop2').setAttribute('stop-color', pal[2]);

  const breath = Math.sin(t * 2.5);
  const by = m === 'proof' ? -Math.abs(Math.sin(t * 6.4)) * 9 : -amp * 7.5 + breath * 3;
  const sx = 1 + breath * 0.02 + amp * 0.06, sy = 1 - breath * 0.02 - amp * 0.035;
  const rot = m === 'nodelay' ? Math.sin(t * 28) * 6 : m === 'filler' ? -6 : m === 'listen' ? -4 : Math.sin(t * 2.2) * 3.5;

  const cx = 100, cy = 100 + by, baseR = 64;
  const bAmp = m === 'nodelay' ? 5.6 : 2.5 + amp * 3.4, spd = m === 'nodelay' ? 19 : 3.4 + amp * 6.5;
  const pts = [];
  for (let i = 0; i < 16; i++) {{
    const a = (i / 16) * Math.PI * 2;
    const r = baseR + Math.sin(a * 3 + t * spd) * bAmp + Math.cos(a * 2 - t * 2.0) * 2.1;
    pts.push([cx + Math.cos(a) * r * sx, cy + Math.sin(a) * r * sy * 0.92]);
  }}
  let d = '';
  for (let i = 0; i < pts.length; i++) {{
    const p0 = pts[i], p1 = pts[(i + 1) % pts.length];
    if (i === 0) {{ const prev = pts[pts.length - 1]; d += `M ${{((prev[0]+p0[0])/2).toFixed(1)}} ${{((prev[1]+p0[1])/2).toFixed(1)}} `; }}
    d += `Q ${{p0[0].toFixed(1)}} ${{p0[1].toFixed(1)}} ${{((p0[0]+p1[0])/2).toFixed(1)}} ${{((p0[1]+p1[1])/2).toFixed(1)}} `;
  }}
  el('blob').setAttribute('d', d + 'Z');
  el('shadow').setAttribute('rx', (54 + by * 0.8).toFixed(1));
  el('gloss').setAttribute('transform', `translate(0, ${{(by*0.9).toFixed(1)}}) rotate(-20 78 62)`);

  const lx = m === 'filler' ? -0.78 : m === 'clash' ? Math.sin(t * 5.6) * 0.8 : Math.sin(t * 1.1) * 0.25;
  el('face').setAttribute('transform', `translate(${{(lx*8).toFixed(1)}}, ${{by.toFixed(1)}}) rotate(${{rot.toFixed(2)}} 100 100)`);
  const bScale = (t % 2.6) < 0.13 ? 0.12 : 1;
  const eh = (m === 'clash' ? 1.22 : m === 'filler' ? 0.56 : 1) * bScale;
  el('happyEyes').style.opacity = m === 'proof' ? '1' : '0';
  el('eyeL').style.opacity = m === 'proof' ? '0' : '1';
  el('eyeR').style.opacity = m === 'proof' ? '0' : '1';
  el('eyeL').setAttribute('transform', `translate(76,94) scale(1,${{eh.toFixed(2)}}) translate(-76,-94)`);
  el('eyeR').setAttribute('transform', `translate(124,94) scale(1,${{eh.toFixed(2)}}) translate(-124,-94)`);

  const bl = m === 'listen' ? -7 : m === 'clash' ? -9 : m === 'nodelay' ? 5 : m === 'proof' ? -5 : 0;
  const br = m === 'filler' ? -8 : m === 'clash' ? -9 : m === 'nodelay' ? 5 : m === 'proof' ? -5 : 0;
  const slant = m === 'nodelay' ? 7 : 0;
  el('browL').setAttribute('d', `M64 ${{78+bl}} Q76 ${{72+bl}} 86 ${{78+bl+slant}}`);
  el('browR').setAttribute('d', `M114 ${{78+br+slant}} Q124 ${{72+br}} 136 ${{78+br}}`);

  const mo = amp > 0.13 ? Math.min(1.0, amp * 1.18) : (m === 'clash' ? 0.35 : 0);
  const mc = m === 'proof' ? 1.4 : (m === 'idle' || m === 'debrief') ? 0.85 : m === 'listen' ? 0.35 : m === 'filler' ? -0.25 : m === 'nodelay' ? -0.85 : 0.2;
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
    el('ring1').setAttribute('r', (62 + p1 * 38).toFixed(1)); el('ring1').setAttribute('opacity', ((1 - p1) * 0.6).toFixed(2));
    el('ring2').setAttribute('r', (62 + p2 * 38).toFixed(1)); el('ring2').setAttribute('opacity', ((1 - p2) * 0.4).toFixed(2));
  }} else {{ el('ring1').setAttribute('opacity', '0'); el('ring2').setAttribute('opacity', '0'); }}

  const ex = el('extra');
  if (m === 'clash') {{
    const j = Math.sin(t * 7.5) * 4;
    ex.innerHTML = `<g transform="translate(158,${{46+j}})"><circle r="14" fill="#18181B"/><text y="6" text-anchor="middle" font-size="18" font-weight="900" fill="#FACC15">!</text></g>`;
  }} else if (m === 'nodelay') {{
    const q = (t * 1.9) % 1;
    ex.innerHTML = `<g opacity="${{(1-q).toFixed(2)}}"><circle cx="26" cy="${{72-q*22}}" r="${{6+q*5}}" fill="#FDA4AF"/><circle cx="174" cy="${{72-q*22}}" r="${{6+q*5}}" fill="#FDA4AF"/></g>`;
  }} else if (m === 'proof') {{
    ex.innerHTML = `<g transform="translate(158,44)"><circle r="13" fill="#10B981"/><path d="M-5 0 L-1 4 L6 -4" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></g>`;
  }} else if (m === 'debrief') {{
    ex.innerHTML = `<g transform="translate(158,44)"><circle r="13" fill="#6366F1"/><circle cx="5" cy="-3" r="10.5" fill="#FAF9F6"/></g>`;
  }} else {{ ex.innerHTML = ''; }}
}};
window.renderAtTime(0);
</script>
</body>
</html>
"""
    out = WORK / "final_demo.html"
    out.write_text(html, encoding="utf-8")
    return out


def _render(stage_html: Path, master_wav: Path, total_dur: float) -> None:
    frames_dir = WORK / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    total_frames = int(math.ceil(total_dur * FPS))
    print(f"RENDERING {total_frames} frames ({total_dur:.2f}s = {total_dur/60:.2f} min) at {FPS} fps...")
    t0 = time.perf_counter()
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.goto(stage_html.as_uri(), wait_until="load")
        page.wait_for_timeout(150)
        for i in range(total_frames):
            page.evaluate(f"window.renderAtTime({(i / FPS):.4f})")
            page.screenshot(path=str(frames_dir / f"f_{i:05d}.jpg"), type="jpeg", quality=86)
            if (i + 1) % 360 == 0 or (i + 1) == total_frames:
                print(f"  frame {i + 1}/{total_frames} ({time.perf_counter() - t0:.1f}s)")
        b.close()

    mp4_out = DOCS / "pakka-final-demo.mp4"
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
    print(f"\nDONE FINAL DEMO: {mp4_out} ({mp4_out.stat().st_size // 1024} KB, {dur:.1f}s / {dur/60:.2f} min, audio={'Audio:' in probe})")


def main() -> None:
    timeline = _generate_audio()
    total_dur = timeline[-1]["end"]
    stage_html = _build_html(timeline, total_dur)
    master_wav = WORK / "master.wav"
    _build_master_audio(timeline, master_wav)
    _render(stage_html, master_wav, total_dur)
    shutil.rmtree(WORK, ignore_errors=True)


if __name__ == "__main__":
    main()
