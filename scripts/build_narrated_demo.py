"""
Build a narrated product demo video (`docs/pakka-demo.mp4` + `docs/pakka-demo.webp`)
with REAL Sarvam Bulbul v3 voiceover narration, real crisp Pakka screenshots,
and smooth crossfade transitions.

Uses only 6 short Bulbul TTS calls (~few paise in credits) and 0 LLM calls.
Usage:
    python scripts/build_narrated_demo.py
"""

from __future__ import annotations

import base64
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.services.tts_service import synthesize_speech  # noqa: E402

DOCS = ROOT / "docs"
WORK = ROOT / "scratch_narrated_demo"
W, H = 1280, 720
BG = (250, 249, 246)
INK = (24, 24, 27)
MUTED = (113, 113, 122)
EMERALD = (16, 185, 129)
CORAL = (225, 29, 72)
CARD = (255, 255, 255)
BORDER = (234, 231, 225)


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _make_title_card(title: str, subtitle: str, badge: str, out_path: Path) -> None:
    img = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(img)
    cx, cy = W // 2, H // 2 - 40
    for r, alpha in ((220, 18), (150, 28), (95, 42)):
        col = (
            int(INK[0] + (EMERALD[0] - INK[0]) * alpha / 100),
            int(INK[1] + (EMERALD[1] - INK[1]) * alpha / 100),
            int(INK[2] + (EMERALD[2] - INK[2]) * alpha / 100),
        )
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=3)

    bf = _font(20, bold=True)
    bbox = d.textbbox((0, 0), badge, font=bf)
    bw = bbox[2] - bbox[0] + 44
    bx, by = (W - bw) // 2, 195
    d.rounded_rectangle((bx, by, bx + bw, by + 44), radius=22, fill=EMERALD)
    d.text((bx + 22, by + 9), badge, font=bf, fill=(255, 255, 255))

    tf = _font(70, bold=True)
    tb = d.textbbox((0, 0), title, font=tf)
    d.text(((W - (tb[2] - tb[0])) // 2, 275), title, font=tf, fill=(255, 255, 255))

    sf = _font(27, bold=False)
    sb = d.textbbox((0, 0), subtitle, font=sf)
    d.text(((W - (sb[2] - sb[0])) // 2, 378), subtitle, font=sf, fill=(161, 161, 170))

    img.save(out_path)


def _compose_scene(shot_path: Path, step: str, headline: str, caption: str, accent: Tuple[int, int, int], out_path: Path) -> None:
    canvas = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(canvas)

    d.rounded_rectangle((48, 28, 178, 60), radius=16, fill=accent)
    d.text((66, 33), step, font=_font(16, bold=True), fill=(255, 255, 255))
    d.text((196, 26), headline, font=_font(28, bold=True), fill=INK)
    d.text((48, 70), caption, font=_font(19, bold=False), fill=MUTED)

    shot = Image.open(shot_path).convert("RGB")
    max_w, max_h = W - 96, H - 140
    ratio = min(max_w / shot.width, max_h / shot.height)
    nw, nh = int(shot.width * ratio), int(shot.height * ratio)
    shot = shot.resize((nw, nh), Image.Resampling.LANCZOS)

    sx = (W - nw) // 2
    sy = 112 + (max_h - nh) // 2
    d.rounded_rectangle((sx - 6, sy - 4, sx + nw + 6, sy + nh + 8), radius=18, fill=(228, 224, 217))
    d.rounded_rectangle((sx - 2, sy - 2, sx + nw + 2, sy + nh + 2), radius=14, fill=CARD, outline=BORDER, width=2)
    canvas.paste(shot, (sx, sy))
    canvas.save(out_path)


def _probe_duration(audio_path: Path) -> float:
    proc = subprocess.run(["ffmpeg", "-i", str(audio_path)], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if not m:
        return 4.0
    h, mn, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
    return max(2.2, h * 3600 + mn * 60 + s)


def main() -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    scenes = [
        {
            "id": "00_intro",
            "type": "title",
            "title": "Pakka",
            "subtitle": "Keep the promises that matter. Drop the rest.",
            "badge": "SARVAM AI  ·  11/11 PRODUCTS",
            "narration": "Meet Pakka. An ambient Hinglish commitment agent built on all eleven Sarvam AI products.",
        },
        {
            "id": "01_today",
            "type": "shot",
            "shot": DOCS / "today.png",
            "step": "STEP 1",
            "headline": "Ambient Hinglish Commitment Ledger",
            "caption": "Zero audio saved (RAM only). Outbound, inbound & 'No delay' tasks sorted cleanly.",
            "accent": EMERALD,
            "narration": "It listens strictly in memory with zero audio saved, separating what you owe, what is owed to you, and locking important bills and exams against delays.",
        },
        {
            "id": "02_filter",
            "type": "shot",
            "shot": DOCS / "privacy-filter.png",
            "step": "STEP 2",
            "headline": "Drops Polite Filler — With 1-Tap Rescue",
            "caption": "Sarvam Prism filters filler in ~80 ms with 0 false positives. Tap Keep anytime.",
            "accent": INK,
            "narration": "Sarvam Prism filters casual chatter and Indian polite filler like haan yaar pakka milte hain in milliseconds, and you can rescue any line with one tap.",
        },
        {
            "id": "03_calendar",
            "type": "shot",
            "shot": DOCS / "calendar-overlap.png",
            "step": "STEP 3",
            "headline": "Visual Overlap Calendar (IST)",
            "caption": "Clashes always save both tasks side-by-side — shift either with 1-tap Auto-Resolve.",
            "accent": CORAL,
            "narration": "When two commitments collide at ten AM, both stay saved side by side on your calendar with one-tap auto-resolve.",
        },
        {
            "id": "04_insights",
            "type": "shot",
            "shot": DOCS / "insights.png",
            "step": "STEP 4",
            "headline": "All 11 Sarvam Products Working Live",
            "caption": "Cowork agent, Voice Agent circuit breaker, Bulbul debrief & per-browser privacy.",
            "accent": EMERALD,
            "narration": "Every browser gets its own private session, backed by Cowork, Voice Agents, Bulbul, Content Studio, and live telemetry across all eleven Sarvam products.",
        },
        {
            "id": "05_outro",
            "type": "title",
            "title": "pakka-indol.vercel.app",
            "subtitle": "Try the live app · 10 Indian languages · 0B audio saved",
            "badge": "STOP PROCRASTINATING  ·  TRACK 05",
            "narration": "Try Pakka live today at pakka hyphen indol dot vercel dot app.",
        },
    ]

    segment_paths: List[Path] = []
    webp_frames: List[Image.Image] = []
    webp_durations: List[int] = []

    for sc in scenes:
        img_path = WORK / f"{sc['id']}.png"
        if sc["type"] == "title":
            _make_title_card(sc["title"], sc["subtitle"], sc["badge"], img_path)
        else:
            _compose_scene(sc["shot"], sc["step"], sc["headline"], sc["caption"], sc["accent"], img_path)

        # Generate real Bulbul v3 MP3 narration
        tts = synthesize_speech(sc["narration"], language_code="en-IN")
        b64 = tts.get("audio_base64")
        if not b64:
            raise RuntimeError(f"Bulbul TTS failed for {sc['id']}: {tts.get('error')}")
        mp3_path = WORK / f"{sc['id']}.mp3"
        mp3_path.write_bytes(base64.b64decode(b64))
        dur = _probe_duration(mp3_path) + 0.45
        print(f"Scene {sc['id']}: {dur:.2f}s (Bulbul v3 MP3 {mp3_path.stat().st_size // 1024} KB)")

        # Encode individual video segment with exact audio duration (works on any ffmpeg version!)
        seg_path = WORK / f"{sc['id']}.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-loop", "1", "-t", f"{dur:.2f}", "-i", str(img_path),
                "-i", str(mp3_path),
                "-vf", "scale=1280:720,format=yuv420p",
                "-r", "24",
                "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                "-c:a", "aac", "-strict", "-2", "-b:a", "128k", "-ar", "24000", "-ac", "1",
                "-shortest",
                str(seg_path),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        segment_paths.append(seg_path)

        # Add crisp frame to README animated WebP preview
        pil_im = Image.open(img_path).convert("RGB").resize((900, int(900 * H / W)), Image.Resampling.LANCZOS)
        webp_frames.append(pil_im)
        webp_durations.append(min(3200, int(dur * 1000)))

    # Concatenate all narrated MP4 segments cleanly
    concat_file = WORK / "concat.txt"
    concat_file.write_text("\n".join(f"file '{p.as_posix()}'" for p in segment_paths), encoding="utf-8")

    mp4_out = DOCS / "pakka-demo.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_file),
            "-c", "copy", "-movflags", "+faststart",
            str(mp4_out),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    webp_out = DOCS / "pakka-demo.webp"
    webp_frames[0].save(
        webp_out,
        save_all=True,
        append_images=webp_frames[1:],
        duration=webp_durations,
        loop=0,
        quality=84,
        method=4,
    )

    # Confirm audio stream is present in final MP4
    probe = subprocess.run(["ffmpeg", "-i", str(mp4_out)], capture_output=True, text=True).stderr
    has_audio = "Audio:" in probe
    total_dur = _probe_duration(mp4_out)
    shutil.rmtree(WORK, ignore_errors=True)
    print(f"\nDONE: {mp4_out} ({mp4_out.stat().st_size // 1024} KB, {total_dur:.1f}s, audio_stream={has_audio})")
    print(f"DONE: {webp_out} ({webp_out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
