"""
Standalone CLI runner for Pakka's Sarvam Cowork Managed Agent.

Usage:
    python cowork/pakka_agent.py "Pay BESCOM electricity bill Rs 2450 by tomorrow 6 PM"
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.services.cowork_service import run_cowork_managed_agent  # noqa: E402


def main() -> None:
    prompt = (
        " ".join(sys.argv[1:]).strip()
        or "Commitment: Send investor pitch deck to Rohan by today 6 PM IST. Draft a ready-to-send WhatsApp line and a 3-step micro-checklist."
    )
    result = run_cowork_managed_agent(prompt=prompt, title=prompt[:60])
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
