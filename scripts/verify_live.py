"""
Live verification script for Pakka's Sarvam AI integrations.
Calls real Sarvam endpoints using SARVAM_API_KEY from `.env` and prints a concise
verification table (zero mock data).

Usage:
    python scripts/verify_live.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.services.clone_service import list_cloned_voices  # noqa: E402
from backend.services.cowork_service import run_cowork_managed_agent  # noqa: E402
from backend.services.errors import UPSTREAM_ERRORS  # noqa: E402
from backend.services.llm_service import extract_commitments  # noqa: E402
from backend.services.prism_service import evaluate_sincerity  # noqa: E402
from backend.services.token_factory_service import run_prism_vs_token_factory_race  # noqa: E402
from backend.services.translate_service import translate_text  # noqa: E402
from backend.services.tts_service import synthesize_speech  # noqa: E402


def _run_check(name: str, fn) -> None:
    t0 = time.perf_counter()
    try:
        detail = fn()
        ms = int((time.perf_counter() - t0) * 1000)
        print(f"[OK]   {name:<26} ({ms:>5} ms)  {detail}")
    except UPSTREAM_ERRORS as exc:
        ms = int((time.perf_counter() - t0) * 1000)
        print(f"[FAIL] {name:<26} ({ms:>5} ms)  {exc}")


def main() -> None:
    print("Pakka Live Sarvam Verification\n" + "-" * 72)

    _run_check(
        "Sarvam 105B (Extract)",
        lambda: f"items={len(extract_commitments('Kal shaam 6 baje Rohan ko pitch deck bhejna hai', []).get('commitments', []))}",
    )
    _run_check(
        "Sarvam Prism (Filler)",
        lambda: (lambda r: f"class={r['classification']} scores={r['scores']}")(
            evaluate_sincerity("Haan yaar pakka, kabhi milte hain jaldi.")
        ),
    )
    _run_check(
        "Prism vs Token Factory",
        lambda: (lambda r: f"prism={r['prism']['latency_ms']}ms tf_avg={r['avg_token_factory_ms']}ms speedup={r['speedup_multiplier']}x")(
            run_prism_vs_token_factory_race("Haan yaar pakka, kabhi milte hain jaldi.")
        ),
    )
    _run_check(
        "Mayura (Translate ta-IN)",
        lambda: translate_text("Sending the deck by 6 PM IST.", "ta-IN")["translated_text"][:60],
    )
    _run_check(
        "Bulbul v3 (TTS hi-IN)",
        lambda: f"audio_bytes_b64={len(synthesize_speech('Kal 6 baje deck bhejna hai.', 'hi-IN').get('audio_base64') or '')}",
    )
    _run_check(
        "Content Studio (Library)",
        lambda: (lambda r: f"status={r['status']} count={r['count']}")(list_cloned_voices(limit=5)),
    )
    _run_check(
        "Cowork (Managed Agent)",
        lambda: (lambda r: f"engine={r['engine']} status={r['status']} tools={r['tools']}")(
            run_cowork_managed_agent("Commitment: Send deck to Rohan by 6 PM IST. 1-line WhatsApp + 3 short steps.", "Send deck")
        ),
    )


if __name__ == "__main__":
    main()
