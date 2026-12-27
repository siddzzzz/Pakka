"""Capture additional real Pakka screenshots and clean Pillow composites for docs/."""

from __future__ import annotations

import pathlib
import subprocess
import sys
import time
import urllib.request

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
API_PORT = 8765
WEB_PORT = 5199
WEB_URL = f"http://127.0.0.1:{WEB_PORT}"


def _wait_url(url: str, timeout: float = 25.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return True
        except OSError:
            time.sleep(0.4)
    return False


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
    ]
    for path in candidates:
        if pathlib.Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _compose_mobile_showcase() -> None:
    p_left = DOCS / "mobile-today.png"
    p_right = DOCS / "mobile-calendar.png"
    if not (p_left.exists() and p_right.exists()):
        return
    w, h = 1280, 920
    bg = Image.new("RGB", (w, h), "#FAF9F6")
    draw = ImageDraw.Draw(bg)
    f_title = _font(30, bold=True)
    f_sub = _font(18, bold=False)

    draw.text((64, 34), "Mobile-First Ambient UI (390 × 844)", fill="#18181B", font=f_title)
    draw.text((64, 74), "Built for quick one-handed check-ins, overlap spotting, and 1-tap actions on your phone", fill="#71717A", font=f_sub)

    for idx, (path, label, x_center) in enumerate(
        [(p_left, "Today — Ledger & No-Delay Locks", 410), (p_right, "Calendar — Side-by-Side 10 AM Clash", 870)]
    ):
        shot = Image.open(path).convert("RGB")
        target_h = 720
        ratio = target_h / shot.height
        target_w = int(shot.width * ratio)
        shot = shot.resize((target_w, target_h), Image.Resampling.LANCZOS)

        # Phone bezel frame
        pad = 12
        bx0 = x_center - target_w // 2 - pad
        by0 = 126
        bx1 = bx0 + target_w + pad * 2
        by1 = by0 + target_h + pad * 2
        draw.rounded_rectangle([bx0, by0, bx1, by1], radius=32, fill="#18181B", outline="#27272A", width=2)
        bg.paste(shot, (bx0 + pad, by0 + pad))
        draw.text((x_center - target_w // 2, by1 + 14), label, fill="#52525B", font=_font(16, bold=True))

    bg.save(DOCS / "mobile-showcase.png", optimize=True)


def _compose_before_after_calendar() -> None:
    p_before = DOCS / "calendar-overlap.png"
    p_after = DOCS / "calendar-resolved.png"
    if not (p_before.exists() and p_after.exists()):
        return
    w, h = 1440, 740
    bg = Image.new("RGB", (w, h), "#FAF9F6")
    draw = ImageDraw.Draw(bg)
    draw.text((48, 28), "One-Tap Conflict Resolution — Before vs. After", fill="#18181B", font=_font(28, bold=True))
    draw.text((48, 66), "Two distinct 10 AM promises stay side-by-side until you tap Auto-Resolve Overlap (drafts reschedule message automatically)", fill="#71717A", font=_font(16))

    for x, path, badge, color in [
        (48, p_before, "BEFORE — 10:00 AM Overlap Detected", "#EF4444"),
        (740, p_after, "AFTER — Auto-Resolved to Next Open Slot", "#10B981"),
    ]:
        img = Image.open(path).convert("RGB")
        tw = 652
        th = int(img.height * (tw / img.width))
        if th > 560:
            th = 560
            tw = int(img.width * (th / img.height))
        img = img.resize((tw, th), Image.Resampling.LANCZOS)
        draw.rounded_rectangle([x, 114, x + 390, 146], radius=14, fill=color)
        draw.text((x + 14, 120), badge, fill="#FFFFFF", font=_font(15, bold=True))
        draw.rounded_rectangle([x - 2, 158, x + tw + 2, 158 + th + 2], radius=14, outline="#E5E1D8", width=2)
        bg.paste(img, (x, 160))

    bg.save(DOCS / "overlap-before-after.png", optimize=True)


def _capture() -> None:
    DOCS.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()

        # Desktop context
        ctx = browser.new_context(viewport={"width": 1280, "height": 840}, device_scale_factor=1.5)
        page = ctx.new_page()
        page.goto(WEB_URL, wait_until="networkidle")
        page.wait_for_timeout(800)

        # Load zero-credit instant demo
        demo_btn = page.get_by_role("button", name="Demo")
        if demo_btn.count() > 0:
            demo_btn.first.click()
            page.wait_for_timeout(1200)

        # 1. Expanded commitment card showing WhatsApp / GCal / .ics / Translate / Defer
        bill_row = page.get_by_text("electricity bill", exact=False)
        if bill_row.count() > 0:
            bill_row.first.click()
            page.wait_for_timeout(600)
        page.screenshot(path=str(DOCS / "card-expanded.png"), full_page=False)

        # 2. Protected No-Delay Circuit Breaker modal (click Defer on protected electricity bill)
        defer_btn = page.get_by_role("button", name="Defer")
        if defer_btn.count() > 0:
            defer_btn.first.click()
            try:
                page.get_by_text("Starting a quick 60-second focus nudge...", exact=False).wait_for(state="hidden", timeout=8000)
            except PlaywrightTimeoutError:
                page.wait_for_timeout(1500)
            page.wait_for_timeout(400)
            page.screenshot(path=str(DOCS / "circuit-breaker.png"), full_page=False)
            close_btn = page.locator("button[aria-label='Close'], button:has-text('Close'), button:has-text('Cancel')")
            if close_btn.count() > 0:
                close_btn.first.click()
                page.wait_for_timeout(400)
            else:
                page.keyboard.press("Escape")
                page.wait_for_timeout(400)

        # 3. Calendar BEFORE + AFTER Auto-Resolve (wait for real resolution to complete)
        page.goto(WEB_URL, wait_until="networkidle")
        page.wait_for_timeout(600)
        cal_tab = page.get_by_role("button", name="Calendar")
        if cal_tab.count() > 0:
            cal_tab.first.click()
            page.wait_for_timeout(700)
        tmrw_btn = page.get_by_role("button", name="Tmrw")
        if tmrw_btn.count() > 0:
            tmrw_btn.first.click()
            page.wait_for_timeout(700)
        resolve_btn = page.get_by_role("button", name="Auto-Resolve", exact=False)
        if resolve_btn.count() > 0:
            resolve_btn.first.click()
            try:
                page.get_by_text("Resolving", exact=False).wait_for(state="hidden", timeout=15000)
            except PlaywrightTimeoutError:
                page.wait_for_timeout(4000)
            page.wait_for_timeout(1000)
        page.screenshot(path=str(DOCS / "calendar-resolved.png"), full_page=False)

        # 4. Insights — Sarvam Stack & Race closeup
        stack_tab = page.get_by_role("button", name="Insights")
        if stack_tab.count() > 0:
            stack_tab.first.click()
            page.wait_for_timeout(900)
        page.evaluate("window.scrollTo(0, 420)")
        page.wait_for_timeout(400)
        page.screenshot(path=str(DOCS / "sarvam-stack-detail.png"), full_page=False)
        ctx.close()

        # 5 & 6. Mobile (iPhone 14 size: 390 x 844) — wait for transient toast to clear
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True)
        mpage = mctx.new_page()
        mpage.goto(WEB_URL, wait_until="networkidle")
        mpage.wait_for_timeout(700)
        mdemo = mpage.get_by_role("button", name="Demo")
        if mdemo.count() > 0:
            mdemo.first.click()
            mpage.wait_for_timeout(4500)
        mpage.screenshot(path=str(DOCS / "mobile-today.png"), full_page=False)

        mcal = mpage.get_by_role("button", name="Calendar")
        if mcal.count() > 0:
            mcal.first.click()
            mpage.wait_for_timeout(600)
        mtmrw = mpage.get_by_role("button", name="Tmrw")
        if mtmrw.count() > 0:
            mtmrw.first.click()
            mpage.wait_for_timeout(800)
        mpage.screenshot(path=str(DOCS / "mobile-calendar.png"), full_page=False)
        mctx.close()
        browser.close()


def main() -> None:
    procs: list[subprocess.Popen[bytes]] = []
    try:
        if not _wait_url(f"http://127.0.0.1:{API_PORT}/api/health", 1.5):
            procs.append(
                subprocess.Popen(
                    [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(API_PORT)],
                    cwd=str(ROOT),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )
            if not _wait_url(f"http://127.0.0.1:{API_PORT}/api/health", 20.0):
                raise RuntimeError("Backend did not start on :8765")

        if not _wait_url(WEB_URL, 1.5):
            procs.append(
                subprocess.Popen(
                    ["npm.cmd", "run", "dev", "--", "--host", "127.0.0.1", "--port", str(WEB_PORT)],
                    cwd=str(ROOT / "frontend"),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )
            if not _wait_url(WEB_URL, 25.0):
                raise RuntimeError("Frontend did not start on :5199")

        _capture()
        _compose_mobile_showcase()
        _compose_before_after_calendar()
        print("Extra visuals generated in docs/.")
    finally:
        for proc in procs:
            try:
                proc.terminate()
                proc.wait(timeout=4)
            except (subprocess.SubprocessError, OSError):
                try:
                    proc.kill()
                except OSError:
                    pass


if __name__ == "__main__":
    main()
