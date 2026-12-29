"""
Build an animated, character-driven narrated demo video starring Mochi
(`docs/pakka-demo.mp4` + `docs/pakka-demo.webp`).

Features:
- Real Sarvam Bulbul v3 voiceover spoken by Mochi in first person
- Exact real-time lip-sync envelope extracted from each MP3 via ffmpeg PCM RMS
- Authentic Mochi liquid-clay spring-physics SVG engine showing ALL 9 emotions:
  idle, listen, talk, filler, clash, nodelay, proof, debrief, muted
- Real Pakka app screenshots with smooth animated motion, callouts, and transitions
- Crisp 1280x720 H.264 MP4 (+faststart) & lightweight looping WebP preview

Usage:
    python scripts/build_mochi_demo.py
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

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.services.tts_service import synthesize_speech  # noqa: E402

DOCS = ROOT / "docs"
WORK = ROOT / "scratch_mochi_demo"
W, H = 1280, 720
FPS = 24


SCENES: List[Dict[str, Any]] = [
    {
        "id": "01_intro",
        "tag": "MEET MOCHI",
        "title": "Scheduling is easy. Finishing is hard.",
        "subtitle": "Pakka · Anti-Procrastination Execution System · 11/11 Sarvam AI Products",
        "mood": "talk",
        "mood_label": "TALK · INTRO",
        "accent": "#10B981",
        "bg": "#0F172A",
        "dark": True,
        "shot": None,
        "narration": "Hey! I'm Mochi, your companion inside Pakka! Most apps just let you schedule tasks and snooze them forever. I help you actually finish what you start!",
        "caption": "Hey! I’m Mochi inside Pakka — scheduling is easy, actually finishing is the hard part.",
    },
    {
        "id": "02_listen",
        "tag": "01 · LISTEN IN RAM",
        "title": "Speak naturally. Zero bytes saved.",
        "subtitle": "Saaras v4 Auto-Detect across 10 Indian languages + English",
        "mood": "listen",
        "mood_label": "LISTEN · SONAR",
        "accent": "#10B981",
        "bg": "#ECFDF5",
        "dark": False,
        "shot": "workspace-2col-desktop.png",
        "narration": "Talk to me in Hindi, Hinglish, or ten Indian languages! I listen quietly in memory with zero bytes of audio ever saved to disk.",
        "caption": "10 Indian languages + English · RAM-only listening · 0 bytes saved.",
        "badge_float": "0B Audio Saved · Live 2-Col Workspace",
    },
    {
        "id": "03_filler",
        "tag": "02 · DROP FILLER",
        "title": "Casual polite filler stays off your day.",
        "subtitle": "Sarvam Prism · 74 ms median · 0/20 false positives · 1-tap Keep rescue",
        "mood": "filler",
        "mood_label": "FILLER · TOSSED",
        "accent": "#52525B",
        "bg": "#F4F4F5",
        "dark": False,
        "shot": "privacy-filter.png",
        "narration": "When someone says haan yaar, kal pakka milte hain, I toss that polite filler away in seventy-four milliseconds, and you can rescue any line in one tap.",
        "caption": "Sarvam Prism filters polite filler in 74 ms — with 1-tap Keep rescue.",
        "badge_float": "74 ms Median · 0/20 False Positives",
    },
    {
        "id": "04_clash",
        "tag": "03 · SPOT CLASHES",
        "title": "Multi-hour ranges & overlap alerts.",
        "subtitle": "Both tasks stay saved side-by-side · 1-tap Auto-Resolve Overlap",
        "mood": "clash",
        "mood_label": "CLASH · ALERT",
        "accent": "#D97706",
        "bg": "#FFFBEB",
        "dark": False,
        "shot": "calendar-3h-overlap.png",
        "shot_alt": "calendar-resolved.png",
        "narration": "If your three-hour shopping trip collides with a dentist visit, I catch the overlap immediately and move it cleanly with one tap.",
        "caption": "True interval overlap check · 11 AM–2 PM Shopping vs. Dentist · Auto-Resolve.",
        "badge_float": "True Interval Overlap · 1-Tap Resolve",
    },
    {
        "id": "05_nodelay",
        "tag": "04 · NO EXCUSES",
        "title": "Critical tasks refuse repeat snoozing.",
        "subtitle": "Unified 3-way reschedule guard · 60-second Samvaad Voice Agent reset",
        "mood": "nodelay",
        "mood_label": "NO-DELAY · FIRM",
        "accent": "#E11D48",
        "bg": "#FFF1F2",
        "dark": False,
        "shot": "circuit-breaker.png",
        "narration": "Try to snooze your electricity bill, exam, or interview? Nope! My no-delay lock kicks in across voice, calendar, and defer with a sixty-second reset.",
        "caption": "No-delay lock enforced across voice, Calendar & Defer · 60s Voice Agent reset.",
        "badge_float": "Unified 3-Way Reschedule Guard",
    },
    {
        "id": "06_focus",
        "tag": "05 · ACTUALLY FINISH",
        "title": "Focus Room, micro-steps & Tab-Drift Guard.",
        "subtitle": "Break big tasks down · 5–50m sprint ring · Gentle refocus after 20s away",
        "mood": "proof",
        "mood_label": "PROOF · WIN!",
        "accent": "#059669",
        "bg": "#ECFDF5",
        "dark": False,
        "shot": "focus-room.png",
        "narration": "I break scary tasks into tiny steps, sprint with you inside the Focus Room, nudge you if you drift tabs, and celebrate every promise you keep!",
        "caption": "Break Down micro-steps · Focus Room timer · Tab-Drift Guard · Streak wins!",
        "badge_float": "Focus Room + Tab-Drift Guard",
    },
    {
        "id": "07_insights",
        "tag": "06 · ALL 9 MOODS & TOOLS",
        "title": "Energy Heatmap, Tool Forge & 9 PM Debrief.",
        "subtitle": "8 Bulbul v3 voices · Shareable Pacts · .ics Sync · Silent during family chat",
        "mood": "debrief",
        "mood_label": "DEBRIEF · NIGHT",
        "accent": "#6366F1",
        "bg": "#EEF2FF",
        "dark": False,
        "shot": "insights-3tab.png",
        "shot_alt": "energy-heatmap-sync.png",
        "show_mood_strip": True,
        "narration": "At night I bring your Energy Heatmap, self-designed tools, eight voices, and a calm debrief — and stay completely muted when you need quiet.",
        "caption": "3-Tab Insights · Tool Forge v2 · .ics Sync · 8 Voices + Preview · 96.4% Speak Gate.",
        "badge_float": "11/11 Sarvam Products Live",
    },
    {
        "id": "08_outro",
        "tag": "TRY PAKKA LIVE",
        "title": "pakka-indol.vercel.app",
        "subtitle": "1-Click Free Demo · 203 Passing Tests · 10 Indian Languages · 0B Saved",
        "mood": "idle",
        "mood_label": "IDLE · READY",
        "accent": "#10B981",
        "bg": "#0F172A",
        "dark": True,
        "shot": None,
        "show_mood_strip": True,
        "narration": "Try me live in one click at pakka hyphen indol dot vercel dot app. Let's stop procrastinating and actually finish what matters!",
        "caption": "pakka-indol.vercel.app · Stop Procrastinating · Built Solo on Sarvam AI",
    },
]


def _probe_duration(audio_path: Path) -> float:
    proc = subprocess.run(["ffmpeg", "-i", str(audio_path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if not m:
        return 4.0
    return max(2.2, int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)))


def _extract_envelope(mp3_path: Path, fps: int = 24) -> List[float]:
    """Decode MP3 to 16kHz mono s16le PCM and compute normalized RMS amplitude per video frame for real lip-sync."""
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
    rms_list: List[float] = []
    for i in range(0, len(samples), step):
        chunk = samples[i : i + step]
        if not chunk:
            break
        msq = sum(s * s for s in chunk) / len(chunk)
        rms_list.append(math.sqrt(msq))
    peak = max(rms_list) if rms_list else 1.0
    if peak <= 1.0:
        peak = 1.0
    return [round(min(1.0, (v / peak) ** 0.72), 3) for v in rms_list]


def _image_to_data_uri(path: Path) -> str:
    data = path.read_bytes()
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def _generate_audio_and_timings() -> List[Dict[str, Any]]:
    WORK.mkdir(parents=True, exist_ok=True)
    enriched: List[Dict[str, Any]] = []
    cursor = 0.0
    for sc in SCENES:
        mp3_path = WORK / f"{sc['id']}.mp3"
        if not mp3_path.exists():
            tts = synthesize_speech(sc["narration"], language_code="en-IN", speaker="shubh")
            b64 = tts.get("audio_base64")
            if not b64:
                raise RuntimeError(f"Bulbul TTS failed for {sc['id']}: {tts.get('error')}")
            mp3_path.write_bytes(base64.b64decode(b64))
        dur = _probe_duration(mp3_path)
        env = _extract_envelope(mp3_path, fps=FPS)
        pad = 0.35
        total_scene_dur = dur + pad
        print(f"AUDIO {sc['id']}: {dur:.2f}s (+{pad:.2f}s pad) | {mp3_path.stat().st_size // 1024} KB | env_frames={len(env)}")
        entry = {
            **sc,
            "audio_path": str(mp3_path),
            "audio_dur": round(dur, 3),
            "duration": round(total_scene_dur, 3),
            "start": round(cursor, 3),
            "end": round(cursor + total_scene_dur, 3),
            "env": env,
            "shot_uri": _image_to_data_uri(DOCS / sc["shot"]) if sc.get("shot") else None,
            "shot_alt_uri": _image_to_data_uri(DOCS / sc["shot_alt"]) if sc.get("shot_alt") else None,
        }
        cursor += total_scene_dur
        enriched.append(entry)
    return enriched


def _build_stage_html(timeline: List[Dict[str, Any]], total_dur: float) -> Path:
    slim = json.dumps(timeline, ensure_ascii=False)
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Pakka — Mochi Animated Demo</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: {W}px; height: {H}px; overflow: hidden;
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    background: #0F172A;
    color: #18181B;
  }}
  #stage {{
    position: relative; width: {W}px; height: {H}px; overflow: hidden;
    transition: background 0.55s ease;
  }}
  .orb {{
    position: absolute; border-radius: 9999px; filter: blur(64px);
    pointer-events: none; transition: background 0.55s ease, opacity 0.55s ease;
  }}
  .topbar {{
    position: absolute; top: 22px; left: 40px; right: 40px;
    display: flex; align-items: center; justify-content: space-between;
    z-index: 20;
  }}
  .brand {{
    display: flex; align-items: center; gap: 10px;
    font-weight: 800; font-size: 18px; letter-spacing: -0.02em;
  }}
  .brand-mark {{
    width: 32px; height: 32px; border-radius: 10px;
    display: flex; align-items: center; justify-content: center;
    font-size: 16px; font-weight: 900;
  }}
  .tag-pill {{
    padding: 6px 14px; border-radius: 999px;
    font-size: 12px; font-weight: 800; letter-spacing: 0.08em;
    color: #fff; text-transform: uppercase;
    box-shadow: 0 6px 18px rgba(0,0,0,0.12);
  }}
  .content {{
    position: absolute; inset: 74px 40px 88px 40px;
    display: flex; align-items: center; justify-content: space-between;
    gap: 28px; z-index: 10;
  }}
  .content.centered {{
    flex-direction: column; justify-content: center; text-align: center; gap: 14px;
  }}
  .mochi-col {{
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    width: 330px; flex-shrink: 0;
  }}
  .content.centered .mochi-col {{ width: auto; }}
  .mood-badge {{
    display: inline-flex; align-items: center; gap: 7px;
    padding: 5px 12px; border-radius: 999px;
    font-size: 11px; font-weight: 800; letter-spacing: 0.09em;
    text-transform: uppercase; margin-bottom: 10px;
    backdrop-filter: blur(8px);
    box-shadow: 0 4px 14px rgba(0,0,0,0.08);
  }}
  .mood-dot {{ width: 8px; height: 8px; border-radius: 999px; }}
  .right-col {{
    flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 14px;
  }}
  .headline {{
    font-size: 36px; font-weight: 900; letter-spacing: -0.03em; line-height: 1.08;
  }}
  .content.centered .headline {{ font-size: 56px; max-width: 960px; }}
  .subhead {{
    font-size: 17px; font-weight: 500; line-height: 1.4; opacity: 0.8;
  }}
  .content.centered .subhead {{ font-size: 21px; max-width: 820px; }}
  .frame-wrap {{
    position: relative; width: 100%; height: 392px;
    border-radius: 22px; overflow: hidden;
    background: #fff; border: 2px solid rgba(24,24,27,0.08);
    box-shadow: 0 22px 54px rgba(15,23,42,0.14);
  }}
  .frame-img {{
    position: absolute; inset: 0; width: 100%; height: 100%;
    object-fit: cover; object-position: top center;
    will-change: transform, opacity;
    transition: opacity 0.45s ease;
  }}
  .float-badge {{
    position: absolute; right: 14px; bottom: 14px;
    padding: 7px 14px; border-radius: 999px;
    background: rgba(24,24,27,0.9); color: #fff;
    font-size: 12px; font-weight: 700;
    box-shadow: 0 10px 26px rgba(0,0,0,0.25);
  }}
  .mood-strip {{
    display: flex; flex-wrap: wrap; align-items: center; justify-content: center;
    gap: 8px; margin-top: 6px;
  }}
  .mini-mood {{
    display: inline-flex; align-items: center; gap: 5px;
    padding: 4px 10px; border-radius: 999px;
    font-size: 11px; font-weight: 700;
    background: rgba(255,255,255,0.88); color: #18181B;
    border: 1px solid rgba(24,24,27,0.08);
  }}
  .mini-mood.active {{
    transform: scale(1.1); background: #18181B; color: #fff;
    box-shadow: 0 6px 14px rgba(0,0,0,0.18);
  }}
  .mini-dot {{ width: 8px; height: 8px; border-radius: 999px; }}
  .sarvam-row {{
    display: flex; flex-wrap: wrap; justify-content: center; gap: 7px; margin-top: 8px;
  }}
  .sarvam-chip {{
    padding: 5px 11px; border-radius: 999px;
    font-size: 11px; font-weight: 700;
    background: rgba(255,255,255,0.12); color: #E2E8F0;
    border: 1px solid rgba(255,255,255,0.18);
  }}
  .caption-bar {{
    position: absolute; left: 48px; right: 48px; bottom: 26px;
    display: flex; align-items: center; justify-content: center;
    z-index: 25;
  }}
  .caption-pill {{
    max-width: 1020px; text-align: center;
    padding: 10px 22px; border-radius: 999px;
    font-size: 17px; font-weight: 600;
    backdrop-filter: blur(12px);
    box-shadow: 0 10px 28px rgba(0,0,0,0.18);
  }}
  .progress-track {{
    position: absolute; left: 0; right: 0; bottom: 0; height: 5px;
    background: rgba(148,163,184,0.22); z-index: 30;
  }}
  .progress-fill {{
    height: 100%; width: 0%;
    background: linear-gradient(90deg, #10B981, #38BDF8, #6366F1);
  }}
</style>
</head>
<body>
<div id="stage">
  <div id="orb1" class="orb" style="width:460px;height:460px;left:-100px;top:120px;opacity:0.42;"></div>
  <div id="orb2" class="orb" style="width:420px;height:420px;right:-90px;bottom:-60px;opacity:0.35;"></div>

  <div class="topbar">
    <div id="brand" class="brand">
      <div id="brandMark" class="brand-mark">P</div>
      <span>Pakka <span style="opacity:0.55;font-weight:600;">· with Mochi</span></span>
    </div>
    <div id="tagPill" class="tag-pill">MEET MOCHI</div>
  </div>

  <div id="content" class="content centered">
    <div class="mochi-col">
      <div id="moodBadge" class="mood-badge"><span id="moodDot" class="mood-dot"></span><span id="moodLabel">TALK</span></div>
      <svg id="mochiSvg" viewBox="0 0 200 200" width="290" height="290" style="overflow:visible;">
        <defs>
          <radialGradient id="mochiG" cx="36%" cy="28%" r="72%">
            <stop id="stop0" offset="0%" stop-color="#FFFBEB" />
            <stop id="stop1" offset="58%" stop-color="#FDE68A" />
            <stop id="stop2" offset="100%" stop-color="#F59E0B" />
          </radialGradient>
          <filter id="mochiS" x="-35%" y="-35%" width="170%" height="170%">
            <feDropShadow dx="0" dy="12" stdDeviation="9" flood-color="#0F172A" flood-opacity="0.22" />
          </filter>
        </defs>
        <circle id="ring1" cx="100" cy="100" r="64" fill="none" stroke="#10B981" stroke-width="3" opacity="0" />
        <circle id="ring2" cx="100" cy="100" r="64" fill="none" stroke="#10B981" stroke-width="2" opacity="0" />
        <ellipse id="shadow" cx="100" cy="172" rx="54" ry="8" fill="#18181B" opacity="0.14" />
        <path id="blob" fill="url(#mochiG)" filter="url(#mochiS)" />
        <ellipse id="gloss" cx="78" cy="62" rx="22" ry="10" transform="rotate(-20 78 62)" fill="#FFFFFF" opacity="0.62" />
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

    <div class="right-col">
      <div id="headline" class="headline"></div>
      <div id="subhead" class="subhead"></div>
      <div id="frameWrap" class="frame-wrap" style="display:none;">
        <img id="frameImgA" class="frame-img" alt="" />
        <img id="frameImgB" class="frame-img" alt="" style="opacity:0;" />
        <div id="floatBadge" class="float-badge"></div>
      </div>
      <div id="moodStrip" class="mood-strip" style="display:none;"></div>
      <div id="sarvamRow" class="sarvam-row" style="display:none;">
        <span class="sarvam-chip">Dictate</span>
        <span class="sarvam-chip">Saaras v4</span>
        <span class="sarvam-chip">Sarvam 105B</span>
        <span class="sarvam-chip">Sarvam Prism</span>
        <span class="sarvam-chip">Cowork</span>
        <span class="sarvam-chip">Voice Agents</span>
        <span class="sarvam-chip">Document AI</span>
        <span class="sarvam-chip">Mayura</span>
        <span class="sarvam-chip">Bulbul v3</span>
        <span class="sarvam-chip">Content Studio</span>
        <span class="sarvam-chip">Token Factory</span>
      </div>
    </div>
  </div>

  <div class="caption-bar">
    <div id="captionPill" class="caption-pill"></div>
  </div>
  <div class="progress-track"><div id="progressFill" class="progress-fill"></div></div>
</div>

<script>
const TIMELINE = {slim};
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
const ALL_MOODS = ['idle','listen','talk','filler','clash','nodelay','proof','debrief','muted'];

const el = (id) => document.getElementById(id);
const moodStrip = el('moodStrip');
moodStrip.innerHTML = ALL_MOODS.map(m =>
  `<span class="mini-mood" data-mood="${{m}}"><span class="mini-dot" style="background:${{PALETTES[m][2]}}"></span>${{m}}</span>`
).join('');

let curSceneId = null;

window.renderAtTime = function(t) {{
  const clamped = Math.max(0, Math.min(TOTAL_DUR, t));
  let sc = TIMELINE[TIMELINE.length - 1];
  for (const s of TIMELINE) {{
    if (clamped >= s.start && clamped < s.end) {{ sc = s; break; }}
  }}
  const localT = Math.max(0, clamped - sc.start);
  const progress = Math.min(1, localT / Math.max(0.01, sc.duration));

  // Audio RMS lip-sync envelope
  const envIdx = Math.min(sc.env.length - 1, Math.floor(localT * FPS));
  const amp = localT < sc.audio_dur ? (sc.env[envIdx] || 0) : 0;

  // Dynamic mood choreography inside specific scenes
  let m = sc.mood;
  if (sc.id === '01_intro' && localT < 0.85) m = 'idle';
  if (sc.id === '07_insights') {{
    if (localT > sc.duration * 0.68) m = 'muted';
    else m = 'debrief';
  }}
  if (sc.id === '08_outro') {{
    m = localT < sc.duration * 0.55 ? 'proof' : 'idle';
  }}

  if (curSceneId !== sc.id) {{
    curSceneId = sc.id;
    el('stage').style.background = sc.bg;
    el('orb1').style.background = sc.accent;
    el('orb2').style.background = PALETTES[sc.mood][2];
    el('brand').style.color = sc.dark ? '#F8FAFC' : '#18181B';
    el('brandMark').style.background = sc.dark ? '#10B981' : '#18181B';
    el('brandMark').style.color = '#fff';
    el('tagPill').textContent = sc.tag;
    el('tagPill').style.background = sc.accent;
    el('headline').textContent = sc.title;
    el('headline').style.color = sc.dark ? '#FFFFFF' : '#18181B';
    el('subhead').textContent = sc.subtitle;
    el('subhead').style.color = sc.dark ? '#CBD5E1' : '#52525B';
    el('captionPill').textContent = sc.caption;
    el('captionPill').style.background = sc.dark ? 'rgba(255,255,255,0.12)' : 'rgba(24,24,27,0.88)';
    el('captionPill').style.color = '#FFFFFF';
    el('captionPill').style.border = sc.dark ? '1px solid rgba(255,255,255,0.2)' : 'none';

    const content = el('content');
    const svg = el('mochiSvg');
    if (sc.shot_uri) {{
      content.className = 'content';
      svg.setAttribute('width', '285');
      svg.setAttribute('height', '285');
      el('frameWrap').style.display = 'block';
      el('frameImgA').src = sc.shot_uri;
      el('frameImgA').style.opacity = '1';
      if (sc.shot_alt_uri) {{
        el('frameImgB').src = sc.shot_alt_uri;
        el('frameImgB').style.opacity = '0';
      }} else {{
        el('frameImgB').removeAttribute('src');
        el('frameImgB').style.opacity = '0';
      }}
      el('floatBadge').textContent = sc.badge_float || '';
      el('floatBadge').style.display = sc.badge_float ? 'block' : 'none';
      el('sarvamRow').style.display = 'none';
    }} else {{
      content.className = 'content centered';
      svg.setAttribute('width', '265');
      svg.setAttribute('height', '265');
      el('frameWrap').style.display = 'none';
      el('sarvamRow').style.display = sc.id === '08_outro' ? 'flex' : 'none';
    }}
    moodStrip.style.display = sc.show_mood_strip ? 'flex' : 'none';
  }}

  // Smooth alternate-screenshot crossfade (e.g. clash -> resolved, insights -> heatmap)
  if (sc.shot_alt_uri) {{
    const swap = progress > 0.52 ? 1 : 0;
    el('frameImgB').style.opacity = swap ? '1' : '0';
    el('frameImgA').style.opacity = swap ? '0' : '1';
  }}

  // Ken Burns smooth motion on real app screenshot
  if (sc.shot_uri) {{
    const kbScale = 1.0 + Math.sin(progress * Math.PI) * 0.035;
    const kbY = -progress * 8;
    const tf = `scale(${{kbScale.toFixed(3)}}) translateY(${{kbY.toFixed(1)}}px)`;
    el('frameImgA').style.transform = tf;
    el('frameImgB').style.transform = tf;
  }}

  // Floating ambient orbs
  el('orb1').style.transform = `translate(${{(Math.sin(t*0.7)*22).toFixed(1)}}px, ${{(Math.cos(t*0.5)*18).toFixed(1)}}px)`;
  el('orb2').style.transform = `translate(${{(Math.cos(t*0.6)*24).toFixed(1)}}px, ${{(Math.sin(t*0.8)*16).toFixed(1)}}px)`;

  // Mood badge + mini strip highlight
  const pal = PALETTES[m];
  el('moodBadge').style.background = sc.dark ? 'rgba(255,255,255,0.14)' : 'rgba(255,255,255,0.92)';
  el('moodBadge').style.color = sc.dark ? '#F8FAFC' : '#18181B';
  el('moodDot').style.background = pal[2];
  el('moodLabel').textContent = m === sc.mood ? sc.mood_label : m.toUpperCase();
  for (const node of moodStrip.querySelectorAll('.mini-mood')) {{
    node.classList.toggle('active', node.getAttribute('data-mood') === m);
  }}

  // Palette morph
  el('stop0').setAttribute('stop-color', pal[0]);
  el('stop1').setAttribute('stop-color', pal[1]);
  el('stop2').setAttribute('stop-color', pal[2]);

  // Organic Mochi physics + real audio-driven bounce/lip-sync!
  const breath = Math.sin(t * 2.5);
  const by = m === 'proof'
    ? -Math.abs(Math.sin(t * 6.2)) * 12
    : m === 'nodelay'
      ? Math.sin(t * 22) * 2
      : -amp * 7 + breath * 3.5;
  const sx = 1 + breath * 0.02 + amp * 0.055;
  const sy = 1 - breath * 0.02 + (m === 'proof' ? 0.04 : 0) - amp * 0.03;
  const rot = m === 'nodelay' ? Math.sin(t * 28) * 6 : m === 'filler' ? -6 : m === 'listen' ? -4 : Math.sin(t * 2.1) * 3.5;

  const cx = 100, cy = 100 + by, baseR = 64;
  const blobAmp = m === 'nodelay' ? 5.6 : 2.8 + amp * 3.2;
  const spd = m === 'nodelay' ? 19 : 3.4 + amp * 6;
  const pts = [];
  for (let i = 0; i < 16; i++) {{
    const a = (i / 16) * Math.PI * 2;
    const r = baseR + Math.sin(a * 3 + t * spd) * blobAmp + Math.cos(a * 2 - t * 2.0) * 2.2;
    pts.push([cx + Math.cos(a) * r * sx, cy + Math.sin(a) * r * sy * 0.92]);
  }}
  let d = '';
  for (let i = 0; i < pts.length; i++) {{
    const p0 = pts[i], p1 = pts[(i + 1) % pts.length];
    const mx = (p0[0] + p1[0]) / 2, my = (p0[1] + p1[1]) / 2;
    if (i === 0) {{
      const prev = pts[pts.length - 1];
      d += `M ${{((prev[0]+p0[0])/2).toFixed(1)}} ${{((prev[1]+p0[1])/2).toFixed(1)}} `;
    }}
    d += `Q ${{p0[0].toFixed(1)}} ${{p0[1].toFixed(1)}} ${{mx.toFixed(1)}} ${{my.toFixed(1)}} `;
  }}
  el('blob').setAttribute('d', d + 'Z');
  el('shadow').setAttribute('rx', (54 + by * 0.8).toFixed(1));
  el('gloss').setAttribute('transform', `translate(0, ${{(by * 0.9).toFixed(1)}}) rotate(-20 78 62)`);

  const lx = m === 'filler' ? -0.75 : m === 'clash' ? Math.sin(t * 5.2) * 0.8 : Math.sin(t * 1.1) * 0.25;
  const ly = m === 'listen' ? -0.18 : m === 'debrief' ? 0.14 : 0;
  el('face').setAttribute('transform', `translate(${{(lx*8).toFixed(1)}}, ${{(ly*5+by).toFixed(1)}}) rotate(${{rot.toFixed(2)}} 100 100)`);

  // Natural blinking every ~2.7s
  const blinkMod = t % 2.7;
  const blinkScale = blinkMod < 0.14 ? Math.max(0.1, Math.abs(Math.cos((blinkMod / 0.14) * Math.PI))) : 1;
  const eh = (m === 'clash' ? 1.22 : m === 'filler' ? 0.52 : (m === 'muted' || m === 'debrief') ? 0.62 : 1.0) * blinkScale;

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

  const blushOp = m === 'proof' ? '0.62' : m === 'nodelay' ? '0.48' : '0.32';
  el('cheekL').setAttribute('opacity', blushOp);
  el('cheekR').setAttribute('opacity', blushOp);

  // Real audio-driven lip-sync mouth!
  const mo = amp > 0.14 ? Math.min(1.0, amp * 1.15) : (m === 'clash' ? 0.36 : 0);
  const mc = m === 'proof' ? 1.4 : (m === 'idle' || m === 'debrief') ? 0.85 : m === 'listen' ? 0.35 : m === 'filler' ? -0.25 : m === 'clash' ? -0.5 : m === 'nodelay' ? -0.85 : 0.15;
  if (mo > 0.14) {{
    const hh = 5 + mo * 12;
    el('mouth').setAttribute('d', `M88 120 Q100 ${{(120 - hh*0.35).toFixed(1)}} 112 120 Q100 ${{(120 + hh*1.4).toFixed(1)}} 88 120 Z`);
    el('mouth').setAttribute('fill', '#9F1239');
  }} else {{
    el('mouth').setAttribute('d', `M86 ${{(121 - mc*2.5).toFixed(1)}} Q100 ${{(121 + mc*13).toFixed(1)}} 114 ${{(121 - mc*2.5).toFixed(1)}}`);
    el('mouth').setAttribute('fill', 'none');
  }}

  // Listening sonar rings
  if (m === 'listen') {{
    const p1 = (t * 0.8) % 1, p2 = (t * 0.8 + 0.5) % 1;
    el('ring1').setAttribute('r', (62 + p1 * 38).toFixed(1));
    el('ring1').setAttribute('opacity', ((1 - p1) * 0.6).toFixed(2));
    el('ring2').setAttribute('r', (62 + p2 * 38).toFixed(1));
    el('ring2').setAttribute('opacity', ((1 - p2) * 0.45).toFixed(2));
  }} else {{
    el('ring1').setAttribute('opacity', '0');
    el('ring2').setAttribute('opacity', '0');
  }}

  // Expressive animated micro-props
  const ex = el('extra');
  if (m === 'clash') {{
    const j = Math.sin(t * 7.5) * 4.5;
    ex.innerHTML = `<g transform="translate(158,${{46+j}}) rotate(${{j*2}})"><circle r="14" fill="#18181B"/><text y="6" text-anchor="middle" font-size="18" font-weight="900" fill="#FACC15">!</text></g>`;
  }} else if (m === 'nodelay') {{
    const p = (t * 1.8) % 1;
    ex.innerHTML = `<g opacity="${{(1-p).toFixed(2)}}"><circle cx="28" cy="${{72-p*20}}" r="${{6+p*5}}" fill="#FDA4AF"/><circle cx="172" cy="${{72-p*20}}" r="${{6+p*5}}" fill="#FDA4AF"/></g>`;
  }} else if (m === 'proof') {{
    const s = Math.sin(t * 6.5) * 2.5;
    let conf = '';
    for (let i = 0; i < 6; i++) {{
      const a = (i / 6) * Math.PI * 2 + t * 1.2;
      const rr = 78 + Math.sin(t * 4 + i) * 10;
      const col = ['#10B981','#FACC15','#38BDF8','#FB7185','#6366F1','#34D399'][i];
      conf += `<circle cx="${{(100+Math.cos(a)*rr).toFixed(1)}}" cy="${{(96+Math.sin(a)*rr*0.75).toFixed(1)}}" r="3.5" fill="${{col}}" opacity="0.85"/>`;
    }}
    ex.innerHTML = `${{conf}}<g transform="translate(158,${{44+s}})"><circle r="13" fill="#10B981"/><path d="M-5 0 L-1 4 L6 -4" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></g>`;
  }} else if (m === 'debrief') {{
    ex.innerHTML = `<g transform="translate(158,44)"><circle r="13" fill="#6366F1"/><circle cx="5" cy="-3" r="10.5" fill="#EEF2FF"/></g>`;
  }} else if (m === 'filler') {{
    const p = (t * 0.9) % 1;
    ex.innerHTML = `<g transform="translate(${{146+p*32}},${{72-Math.sin(p*Math.PI)*28}}) rotate(${{p*180}})" opacity="${{(1-p).toFixed(2)}}"><rect x="-10" y="-7" width="20" height="14" rx="3" fill="#FEF08A" stroke="#71717A" stroke-width="1.5"/></g>`;
  }} else if (m === 'muted') {{
    ex.innerHTML = `<g transform="translate(156,48)"><circle r="12" fill="#78716C"/><path d="M-4 -4 L4 4 M4 -4 L-4 4" stroke="#fff" stroke-width="2.5" stroke-linecap="round"/></g>`;
  }} else {{
    ex.innerHTML = '';
  }}

  el('progressFill').style.width = `${{((clamped / TOTAL_DUR) * 100).toFixed(2)}}%`;
}};

window.renderAtTime(0);
</script>
</body>
</html>
"""
    out = WORK / "stage.html"
    out.write_text(html, encoding="utf-8")
    return out


def _build_master_audio(timeline: List[Dict[str, Any]], out_wav: Path) -> None:
    """Concatenate each real Bulbul v3 MP3 padded cleanly to exact scene duration."""
    seg_wavs: List[Path] = []
    for sc in timeline:
        seg = WORK / f"{sc['id']}.wav"
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", sc["audio_path"],
                "-af", "apad",
                "-t", f"{sc['duration']:.3f}",
                "-ar", "24000", "-ac", "1",
                str(seg),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        seg_wavs.append(seg)
    concat_txt = WORK / "audio_concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_wavs), encoding="utf-8")
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-c:a", "pcm_s16le",
            str(out_wav),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def _render_frames_and_mux(stage_html: Path, master_wav: Path, total_dur: float) -> None:
    frames_dir = WORK / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    total_frames = int(math.ceil(total_dur * FPS))
    print(f"RENDERING {total_frames} deterministic frames at {FPS} fps ({total_dur:.2f}s)...")
    t0 = time.perf_counter()

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.goto(stage_html.as_uri(), wait_until="load")
        page.wait_for_timeout(200)
        for i in range(total_frames):
            ts = i / FPS
            page.evaluate(f"window.renderAtTime({ts:.4f})")
            page.screenshot(path=str(frames_dir / f"f_{i:05d}.jpg"), type="jpeg", quality=88)
            if (i + 1) % 240 == 0 or (i + 1) == total_frames:
                print(f"  frame {i + 1}/{total_frames} ({time.perf_counter() - t0:.1f}s elapsed)")
        browser.close()

    mp4_out = DOCS / "pakka-demo.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-framerate", str(FPS),
            "-i", str(frames_dir / "f_%05d.jpg"),
            "-i", str(master_wav),
            "-c:v", "libx264", "-preset", "medium", "-crf", "22",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-strict", "-2", "-b:a", "128k", "-ar", "24000", "-ac", "1",
            "-movflags", "+faststart",
            "-shortest",
            str(mp4_out),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    # Lightweight animated WebP preview (1 representative frame per scene for README auto-play!)
    webp_frames: List[Image.Image] = []
    webp_durs: List[int] = []
    cursor = 0.0
    for sc in SCENES:
        # Grab midpoint of scene from rendered frames
        pass
    # Actually pick every 20th frame at 640px wide? Better: 1 crisp frame per second (lightweight, silky)
    step_s = max(1, total_frames // 24)
    for i in range(0, total_frames, step_s):
        im = Image.open(frames_dir / f"f_{i:05d}.jpg").convert("RGB").resize((720, 405), Image.Resampling.LANCZOS)
        webp_frames.append(im)
        webp_durs.append(int((step_s / FPS) * 1000))
    webp_out = DOCS / "pakka-demo.webp"
    webp_frames[0].save(
        webp_out,
        save_all=True,
        append_images=webp_frames[1:],
        duration=webp_durs,
        loop=0,
        quality=76,
        method=4,
    )

    probe = subprocess.run(["ffmpeg", "-i", str(mp4_out)], capture_output=True, text=True).stderr
    has_audio = "Audio:" in probe
    dur = _probe_duration(mp4_out)
    print(f"\nDONE MP4:  {mp4_out} ({mp4_out.stat().st_size // 1024} KB, {dur:.1f}s, audio={has_audio})")
    print(f"DONE WEBP: {webp_out} ({webp_out.stat().st_size // 1024} KB, {len(webp_frames)} frames)")


def main() -> None:
    timeline = _generate_audio_and_timings()
    total_dur = timeline[-1]["end"]
    stage_html = _build_stage_html(timeline, total_dur)
    master_wav = WORK / "master.wav"
    _build_master_audio(timeline, master_wav)
    _render_frames_and_mux(stage_html, master_wav, total_dur)
    shutil.rmtree(WORK, ignore_errors=True)


if __name__ == "__main__":
    main()
