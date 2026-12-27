"""Capture fresh flagship screenshots of Pakka (Mochi, CoT Reasoning, Tool Forge, 3h Overlap, Test Clock, Pick Top 3)."""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import time
import urllib.request

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
WEB_URL = "http://127.0.0.1:5199"
API_HEALTH = "http://127.0.0.1:8765/api/health"


def _check_alive(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


def _font(size: int, bold: bool = False):
    for p in (
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
    ):
        if pathlib.Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _compose_mochi_cot_strip() -> None:
    p1 = DOCS / "mochi-hero-stage.png"
    p2 = DOCS / "tool-forge-insights.png"
    if not (p1.exists() and p2.exists()):
        return
    im1 = Image.open(p1).convert("RGB")
    im2 = Image.open(p2).convert("RGB")
    h = 720
    w1 = int(im1.width * (h / im1.height))
    w2 = int(im2.width * (h / im2.height))
    im1 = im1.resize((w1, h), Image.Resampling.LANCZOS)
    im2 = im2.resize((w2, h), Image.Resampling.LANCZOS)
    pad = 28
    top_h = 56
    canvas = Image.new("RGB", (w1 + w2 + pad * 3, h + top_h + pad), (250, 249, 246))
    draw = ImageDraw.Draw(canvas)
    f_title = _font(22, bold=True)
    draw.text((pad, 16), "Mochi Blob Dynamic Stage  +  Self-Designing Agent Tool Forge", fill=(24, 24, 27), font=f_title)
    canvas.paste(im1, (pad, top_h))
    canvas.paste(im2, (pad * 2 + w1, top_h))
    out = DOCS / "flagship-showcase.png"
    canvas.save(out, optimize=True)
    print(f"SAVED {out.name} ({out.stat().st_size:,} bytes)")


def _wait_url(url: str, timeout: float = 25.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _check_alive(url):
            return True
        time.sleep(0.4)
    return False


def main() -> None:
    procs = []
    temp_db = str(ROOT / "docs" / "_tmp_capture.db")
    try:
        if not _check_alive(API_HEALTH):
            env = dict(os.environ)
            env["PAKKA_DB_PATH"] = temp_db
            procs.append(
                subprocess.Popen(
                    [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8765"],
                    cwd=str(ROOT),
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )
            if not _wait_url(API_HEALTH, 25):
                raise SystemExit("Backend failed to start on :8765")
        if not _check_alive(WEB_URL):
            npm_bin = "npm.cmd" if sys.platform == "win32" else "npm"
            procs.append(
                subprocess.Popen(
                    [npm_bin, "run", "dev", "--", "--host", "127.0.0.1", "--port", "5199", "--strictPort"],
                    cwd=str(ROOT / "frontend"),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )
            if not _wait_url(WEB_URL, 25):
                raise SystemExit("Frontend failed to start on :5199")

        _run_captures()
    finally:
        for p in procs:
            try:
                p.terminate()
                p.wait(timeout=5)
            except Exception:
                pass
        for suffix in ("", "-wal", "-shm"):
            fp = pathlib.Path(temp_db + suffix)
            if fp.exists():
                try:
                    fp.unlink()
                except OSError:
                    pass


def _run_captures() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1120, "height": 900}, device_scale_factor=2)
        page = ctx.new_page()
        page.goto(WEB_URL, wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(700)

        # Load rich instant demo (0 API credits)
        page.get_by_role("button", name="Demo", exact=True).click()
        page.wait_for_timeout(1200)

        # Dismiss quick tour banner if shown
        got_it = page.get_by_role("button", name="Got it")
        if got_it.count():
            got_it.first.click()
            page.wait_for_timeout(250)

        # 1. Mochi Hero Stage (Today tab)
        page.screenshot(path=str(DOCS / "mochi-hero-stage.png"), full_page=False)
        print("SAVED mochi-hero-stage.png")

        # 2. Morning Triage "Pick Top 3" modal
        triage_btn = page.get_by_role("button", name="Pick Top 3")
        if triage_btn.count():
            triage_btn.first.click()
            page.wait_for_timeout(500)
            page.screenshot(path=str(DOCS / "morning-triage.png"), full_page=False)
            print("SAVED morning-triage.png")
            modal_close = page.locator("div.fixed.inset-0.z-50 button").first
            if modal_close.count():
                modal_close.click()
            page.wait_for_timeout(400)

        # 3. Calendar Tomorrow showing 3-hour Shopping (11 AM - 2 PM) overlapping Dentist (12:30 PM) + 10 AM overlap
        page.get_by_role("button", name="Calendar").first.click()
        page.wait_for_timeout(600)
        tmrw = page.get_by_role("button", name="Tmrw")
        if tmrw.count():
            tmrw.first.click()
            page.wait_for_timeout(600)
        page.screenshot(path=str(DOCS / "calendar-3h-overlap.png"), full_page=False)
        print("SAVED calendar-3h-overlap.png")

        # 4. Insights — Promise Score, Excuses Mirror, Agent Tool Forge (expand split_bill code!)
        page.get_by_role("button", name="Insights").first.click()
        page.wait_for_timeout(800)
        forge_heading = page.get_by_text("Agent Tool Forge")
        if forge_heading.count():
            forge_heading.first.scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            view_code = page.get_by_text("View sandboxed code")
            if view_code.count():
                view_code.first.click()
                page.wait_for_timeout(250)
        page.screenshot(path=str(DOCS / "tool-forge-insights.png"), full_page=False)
        print("SAVED tool-forge-insights.png")

        # 5. Simulated Test Clock (9:00 PM Debrief Night Mode on Today tab!)
        page.get_by_role("button", name="Today").first.click()
        page.wait_for_timeout(400)
        clock_btn = page.get_by_role("button", name="Clock")
        if clock_btn.count():
            clock_btn.first.click()
            page.wait_for_timeout(250)
            debrief_preset = page.get_by_role("button", name="9:00 PM Debrief")
            if debrief_preset.count():
                debrief_preset.first.click()
                page.wait_for_timeout(800)
                page.keyboard.press("Escape")
                close_x = page.locator("div.shadow-2xl button").first
                if close_x.count():
                    close_x.click()
                page.wait_for_timeout(400)
        page.screenshot(path=str(DOCS / "simulated-clock-night.png"), full_page=False)
        print("SAVED simulated-clock-night.png")

        # Sync clock back to real time cleanly
        sync_btn = page.get_by_role("button", name="Sync Real Time")
        if sync_btn.count():
            sync_btn.first.click()
            page.wait_for_timeout(300)

        # 6. Mobile Mochi hero view (390x844)
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
        mpage = mctx.new_page()
        mpage.goto(WEB_URL, wait_until="networkidle", timeout=30000)
        mpage.wait_for_timeout(600)
        mpage.get_by_role("button", name="Demo", exact=True).click()
        mpage.wait_for_timeout(900)
        mgot = mpage.get_by_role("button", name="Got it")
        if mgot.count():
            mgot.first.click()
            mpage.wait_for_timeout(250)
        mpage.screenshot(path=str(DOCS / "mobile-mochi.png"), full_page=False)
        print("SAVED mobile-mochi.png")
        mctx.close()
        ctx.close()
        browser.close()

    _compose_mochi_cot_strip()


if __name__ == "__main__":
    main()
