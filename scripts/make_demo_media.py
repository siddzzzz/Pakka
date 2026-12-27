"""
Capture real Pakka screenshots and render an animated product demo video
(`docs/pakka-demo.mp4` + `docs/pakka-demo.webp`) using Playwright, Pillow, and ffmpeg.

Zero paid Sarvam API credits are used — uses Pakka's free Instant Demo endpoint.
Usage:
    python scripts/make_demo_media.py
"""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SCRATCH = ROOT / "scratch_media"
API_PORT = 8765
WEB_PORT = 5199
WEB_URL = f"http://127.0.0.1:{WEB_PORT}"

W, H = 1280, 720
BG = (250, 249, 246)        # #FAF9F6
INK = (24, 24, 27)          # #18181B
MUTED = (113, 113, 122)     # #71717A
EMERALD = (16, 185, 129)    # #10B981
CORAL = (225, 29, 72)       # #E11D48
CARD = (255, 255, 255)
BORDER = (234, 231, 225)


def _port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _wait_port(port: int, timeout: float = 25.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        if _port_open(port):
            return True
        time.sleep(0.4)
    return False


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _make_title_card(title: str, subtitle: str, badge: str, out_path: Path, dark: bool = True) -> None:
    bg = INK if dark else BG
    fg = (255, 255, 255) if dark else INK
    sub_c = (161, 161, 170) if dark else MUTED

    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)

    # Subtle ambient listening rings
    cx, cy = W // 2, H // 2 - 40
    for r, alpha in ((220, 18), (150, 28), (95, 42)):
        col = (
            int(bg[0] + (EMERALD[0] - bg[0]) * alpha / 100),
            int(bg[1] + (EMERALD[1] - bg[1]) * alpha / 100),
            int(bg[2] + (EMERALD[2] - bg[2]) * alpha / 100),
        )
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=col, width=3)

    # Badge pill
    bf = _font(20, bold=True)
    bbox = d.textbbox((0, 0), badge, font=bf)
    bw = bbox[2] - bbox[0] + 44
    bh = 44
    bx, by = (W - bw) // 2, 195
    d.rounded_rectangle((bx, by, bx + bw, by + bh), radius=22, fill=EMERALD)
    d.text((bx + 22, by + 9), badge, font=bf, fill=(255, 255, 255))

    # Main title
    tf = _font(72, bold=True)
    tb = d.textbbox((0, 0), title, font=tf)
    d.text(((W - (tb[2] - tb[0])) // 2, 275), title, font=tf, fill=fg)

    # Subtitle
    sf = _font(28, bold=False)
    sb = d.textbbox((0, 0), subtitle, font=sf)
    d.text(((W - (sb[2] - sb[0])) // 2, 378), subtitle, font=sf, fill=sub_c)

    img.save(out_path)


def _compose_scene(shot_path: Path, step_label: str, headline: str, caption: str, accent: Tuple[int, int, int], out_path: Path) -> None:
    canvas = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(canvas)

    # Top left header band
    d.rounded_rectangle((48, 28, 178, 60), radius=16, fill=accent)
    d.text((66, 33), step_label, font=_font(16, bold=True), fill=(255, 255, 255))
    d.text((196, 26), headline, font=_font(28, bold=True), fill=INK)
    d.text((48, 70), caption, font=_font(19, bold=False), fill=MUTED)

    # Framed browser screenshot
    shot = Image.open(shot_path).convert("RGB")
    max_w, max_h = W - 96, H - 140
    ratio = min(max_w / shot.width, max_h / shot.height)
    nw, nh = int(shot.width * ratio), int(shot.height * ratio)
    shot = shot.resize((nw, nh), Image.Resampling.LANCZOS)

    sx = (W - nw) // 2
    sy = 112 + (max_h - nh) // 2

    # Soft shadow + rounded white frame
    d.rounded_rectangle((sx - 6, sy - 4, sx + nw + 6, sy + nh + 8), radius=18, fill=(228, 224, 217))
    d.rounded_rectangle((sx - 2, sy - 2, sx + nw + 2, sy + nh + 2), radius=14, fill=CARD, outline=BORDER, width=2)
    canvas.paste(shot, (sx, sy))

    canvas.save(out_path)


def _capture_screenshots() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        # Desktop screenshots (clean 1280x720)
        ctx = browser.new_context(viewport={"width": 1280, "height": 760}, device_scale_factor=2)
        page = ctx.new_page()
        page.goto(WEB_URL, wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(800)

        # Load free Instant Demo and let toast fade so screenshots are spotless
        demo_btn = page.get_by_role("button", name="Demo")
        if demo_btn.is_visible():
            demo_btn.click()
            page.wait_for_timeout(4600)

        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(250)
        page.screenshot(path=str(DOCS / "today.png"), full_page=False)

        # Expand Activity & Privacy Filter and scroll so ignored chat + filler + Keep button show clearly
        filter_btn = page.locator("button", has_text="Handled").first
        if filter_btn.count() > 0:
            filter_btn.click()
            page.wait_for_timeout(400)
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(350)
        page.screenshot(path=str(DOCS / "privacy-filter.png"), full_page=False)

        # Calendar tab showing side-by-side 10:00 AM IST overlap
        page.evaluate("window.scrollTo(0, 0)")
        page.get_by_role("button", name="Calendar").first.click()
        page.wait_for_timeout(900)
        tmrw_btn = page.locator("button", has_text="Tmrw").first
        if tmrw_btn.count() > 0:
            tmrw_btn.click()
            page.wait_for_timeout(700)
        page.screenshot(path=str(DOCS / "calendar-overlap.png"), full_page=False)

        # Insights tab scrolled to center Prism vs Token Factory + Under the Hood 11/11
        page.get_by_role("button", name="Insights").first.click()
        page.wait_for_timeout(900)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight - 780)")
        page.wait_for_timeout(500)
        page.screenshot(path=str(DOCS / "insights.png"), full_page=False)
        ctx.close()

        # Mobile screenshot (390x844)
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        mpage = mctx.new_page()
        mpage.goto(WEB_URL, wait_until="networkidle", timeout=30000)
        mpage.wait_for_timeout(700)
        mdemo = mpage.get_by_role("button", name="Demo")
        if mdemo.is_visible():
            mdemo.click()
            mpage.wait_for_timeout(4600)
        mpage.screenshot(path=str(DOCS / "mobile-today.png"), full_page=False)
        mctx.close()
        browser.close()


def _build_video() -> None:
    SCRATCH.mkdir(parents=True, exist_ok=True)
    slides: List[Path] = []

    s0 = SCRATCH / "00_intro.png"
    _make_title_card(
        "Pakka",
        "Keep the promises that matter. Drop the rest.",
        "SARVAM AI  ·  11/11 PRODUCTS",
        s0,
        dark=True,
    )
    slides.append(s0)

    specs = [
        (
            "01_today.png",
            DOCS / "today.png",
            "STEP 1",
            "Ambient Hinglish Commitment Ledger",
            "Zero audio saved (RAM only). Outbound, inbound & 'No delay' tasks sorted automatically.",
            EMERALD,
        ),
        (
            "02_filter.png",
            DOCS / "privacy-filter.png",
            "STEP 2",
            "Filters Polite Filler — With 1-Tap Rescue",
            "94.4% Prism eval accuracy · 0/8 false positives · tap Keep to recover anything.",
            INK,
        ),
        (
            "03_calendar.png",
            DOCS / "calendar-overlap.png",
            "STEP 3",
            "Visual Overlap Calendar (IST)",
            "Double-booked at 10 AM? Shown side-by-side with spoken Bulbul alert & 1-tap Auto-Resolve.",
            CORAL,
        ),
        (
            "04_insights.png",
            DOCS / "insights.png",
            "STEP 4",
            "Prism vs. Token Factory Speed Race",
            "123 ms dedicated Decisions API vs 1,224 ms LLM avg (~9.95x faster) + live Cowork agent.",
            EMERALD,
        ),
    ]
    for fname, shot, step, head, cap, accent in specs:
        out = SCRATCH / fname
        _compose_scene(shot, step, head, cap, accent, out)
        slides.append(out)

    s5 = SCRATCH / "05_outro.png"
    _make_title_card(
        "pakka-indol.vercel.app",
        "10 Indian languages · 0B audio saved · 33 passing tests",
        "STOP PROCRASTINATING  ·  TRACK 05",
        s5,
        dark=True,
    )
    slides.append(s5)

    # Render smooth crossfade frames in Pillow (works with every ffmpeg version)
    fps = 12
    hold_secs = [2.4, 3.2, 3.2, 3.4, 3.4, 2.6]
    fade_frames = 8
    images = [Image.open(sl).convert("RGB") for sl in slides]

    frames_dir = SCRATCH / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    webp_frames: List[Image.Image] = []
    webp_durations: List[int] = []
    idx = 0

    for i, img in enumerate(images):
        hold_count = max(1, int(hold_secs[i] * fps))
        for _ in range(hold_count):
            img.save(frames_dir / f"f_{idx:04d}.png")
            idx += 1
        # Keep 1 crisp hold frame per slide for compact README WebP
        webp_frames.append(img.resize((900, int(900 * H / W)), Image.Resampling.LANCZOS))
        webp_durations.append(int(hold_secs[i] * 1000))

        if i < len(images) - 1:
            nxt = images[i + 1]
            for f in range(1, fade_frames + 1):
                alpha = f / (fade_frames + 1)
                blended = Image.blend(img, nxt, alpha)
                blended.save(frames_dir / f"f_{idx:04d}.png")
                idx += 1
                if f in (2, 5, 7):
                    webp_frames.append(blended.resize((900, int(900 * H / W)), Image.Resampling.LANCZOS))
                    webp_durations.append(85)

    mp4_out = DOCS / "pakka-demo.mp4"
    cmd_mp4 = [
        "ffmpeg", "-y",
        "-framerate", str(fps),
        "-i", str(frames_dir / "f_%04d.png"),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(mp4_out),
    ]
    subprocess.run(cmd_mp4, check=True)

    # Save crisp animated WebP preview directly via Pillow
    webp_out = DOCS / "pakka-demo.webp"
    webp_frames[0].save(
        webp_out,
        save_all=True,
        append_images=webp_frames[1:],
        duration=webp_durations,
        loop=0,
        quality=82,
        method=4,
    )

    shutil.rmtree(SCRATCH, ignore_errors=True)
    print(f"Created {mp4_out} ({mp4_out.stat().st_size // 1024} KB)")
    print(f"Created {webp_out} ({webp_out.stat().st_size // 1024} KB)")


def main() -> None:
    started_procs: List[subprocess.Popen] = []
    try:
        if not _port_open(API_PORT):
            p_api = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(API_PORT)],
                cwd=str(ROOT),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            started_procs.append(p_api)
            if not _wait_port(API_PORT, 25):
                raise RuntimeError("Backend failed to start on :8765")

        if not _port_open(WEB_PORT):
            npm_cmd = "npm.cmd" if sys.platform == "win32" else "npm"
            p_web = subprocess.Popen(
                [npm_cmd, "run", "dev", "--", "--host", "127.0.0.1", "--port", str(WEB_PORT)],
                cwd=str(ROOT / "frontend"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            started_procs.append(p_web)
            if not _wait_port(WEB_PORT, 25):
                raise RuntimeError("Frontend failed to start on :5199")

        _capture_screenshots()
        _build_video()
    finally:
        for proc in started_procs:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except (subprocess.SubprocessError, OSError):
                try:
                    proc.kill()
                except OSError:
                    pass


if __name__ == "__main__":
    main()
