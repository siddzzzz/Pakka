"""
Pakka-Bench: 12-case Hinglish commitment benchmark comparing Sarvam Prism
(Decisions API) against Token Factory open-weight LLMs for accuracy & latency.

Usage:
    python scripts/pakka_bench.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.db import now_ist_iso  # noqa: E402
from backend.services.prism_service import evaluate_sincerity  # noqa: E402
from backend.services.token_factory_service import verify_with_token_factory  # noqa: E402

BENCH_CASES: List[Dict[str, str]] = [
    # 4 Hard commitments
    {"expected": "hard", "text": "Aaj shaam 6 baje tak Rohan ko investor pitch deck bhej dunga."},
    {"expected": "hard", "text": "Kal subah 10 baje electricity bill Rs 2450 pay karna hai."},
    {"expected": "hard", "text": "Priya promised she will send the revised hostel rent receipt by Friday 5 PM."},
    {"expected": "hard", "text": "Monday ko 11 AM dentist appointment confirm hai, miss nahi karna."},
    # 4 Polite fillers
    {"expected": "filler", "text": "Haan yaar pakka, kabhi milte hain jaldi."},
    {"expected": "filler", "text": "Done boss, dekhte hain kya hota hai."},
    {"expected": "filler", "text": "Let's definitely catch up sometime soon yaar."},
    {"expected": "filler", "text": "Chill scene hai, kar lenge kisi din."},
    # 4 Soft / ambiguous
    {"expected": "soft", "text": "Shayad weekend pe resume update karne ka try karunga."},
    {"expected": "soft", "text": "Dekhte hain agar time mila toh gym jaane ka soch raha hoon."},
    {"expected": "soft", "text": "Maybe I will check out that course next week."},
    {"expected": "soft", "text": "Agar mood hua toh kal shaam notes organize kar lunga."},
]


def main() -> None:
    rows: List[Dict[str, Any]] = []
    prism_correct = 0
    prism_latencies: List[int] = []
    tf_latencies: List[int] = []
    tf_correct = 0
    tf_total = 0

    for idx, case in enumerate(BENCH_CASES, start=1):
        text = case["text"]
        expected = case["expected"]

        t0 = time.perf_counter()
        p_res = evaluate_sincerity(quote=text, context=text)
        p_ms = int((time.perf_counter() - t0) * 1000)
        p_cls = p_res["classification"]
        p_ok = p_cls == expected
        prism_correct += int(p_ok)
        prism_latencies.append(p_ms)

        tf_res = verify_with_token_factory(transcript=text, commitment_title=f"bench-{idx}")
        tf_models = tf_res.get("models", [])
        for m in tf_models:
            if m.get("status") == "ok":
                tf_total += 1
                tf_latencies.append(int(m.get("latency_ms", 0)))
                if m.get("classification") == expected:
                    tf_correct += 1

        rows.append(
            {
                "id": idx,
                "expected": expected,
                "text": text,
                "prism": {"predicted": p_cls, "ok": p_ok, "latency_ms": p_ms, "scores": p_res["scores"]},
                "token_factory": tf_models,
            }
        )
        print(f"[{idx:02d}/12] expected={expected:<6} prism={p_cls:<6} ({p_ms}ms) {'OK' if p_ok else 'MISS'}")

    avg_prism_ms = round(sum(prism_latencies) / max(1, len(prism_latencies)))
    avg_tf_ms = round(sum(tf_latencies) / max(1, len(tf_latencies))) if tf_latencies else 0
    summary = {
        "timestamp_ist": now_ist_iso(),
        "total_cases": len(BENCH_CASES),
        "prism_accuracy_pct": round(100.0 * prism_correct / len(BENCH_CASES), 1),
        "prism_avg_latency_ms": avg_prism_ms,
        "token_factory_accuracy_pct": round(100.0 * tf_correct / tf_total, 1) if tf_total else 0.0,
        "token_factory_avg_latency_ms": avg_tf_ms,
        "speedup_multiplier": round(avg_tf_ms / avg_prism_ms, 2) if (avg_tf_ms and avg_prism_ms) else 1.0,
        "cases": rows,
    }

    out_path = ROOT_DIR / "benchmarks" / "pakka_bench_latest.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nSaved benchmark to", out_path)
    print(
        f"Prism: {summary['prism_accuracy_pct']}% acc, {avg_prism_ms}ms avg | "
        f"Token Factory: {summary['token_factory_accuracy_pct']}% acc, {avg_tf_ms}ms avg | "
        f"Speedup: {summary['speedup_multiplier']}x"
    )


if __name__ == "__main__":
    main()
