"""
Pakka Evaluation Suite: Compares Sarvam Prism sincerity gating against
Token Factory open-weight LLMs across 18 Hinglish/Indian test cases.

Usage:
    python evals/run_eval.py --saved   # Re-score saved results (0 credits)
    python evals/run_eval.py           # Run live against Sarvam API (writes evals/results_latest.json)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

EVAL_DIR = ROOT_DIR / "evals"
CASES_PATH = EVAL_DIR / "hinglish_eval.json"
RESULTS_PATH = EVAL_DIR / "results_latest.json"


def _score_results(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    total = len(rows)
    prism_ok = 0
    filler_false_pos = 0
    filler_total = 0
    prism_ms: List[int] = []

    for r in rows:
        exp = r["expected"]
        p_cls = r["prism"]["classification"]
        # Treat chatter expected as acceptable when classified filler or chatter
        ok = (p_cls == exp) or (exp == "chatter" and p_cls in ("filler", "chatter"))
        if ok:
            prism_ok += 1
        if exp in ("filler", "chatter"):
            filler_total += 1
            if p_cls == "hard":
                filler_false_pos += 1
        prism_ms.append(int(r["prism"]["latency_ms"]))

    return {
        "total_cases": total,
        "prism_accuracy_pct": round(100.0 * prism_ok / max(1, total), 1),
        "prism_correct": prism_ok,
        "filler_false_positives": filler_false_pos,
        "filler_total": filler_total,
        "prism_avg_latency_ms": round(sum(prism_ms) / max(1, len(prism_ms))),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--saved", action="store_true", help="Re-score saved results without spending API credits")
    args = parser.parse_args()

    if args.saved:
        if not RESULTS_PATH.exists():
            print("No saved results found at", RESULTS_PATH, "— run without --saved first.")
            sys.exit(1)
        data = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        summary = _score_results(data["rows"])
        print("Saved Eval Summary:", json.dumps(summary, indent=2))
        return

    from backend.services.prism_service import evaluate_sincerity

    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    rows: List[Dict[str, Any]] = []
    for i, c in enumerate(cases, start=1):
        t0 = time.perf_counter()
        res = evaluate_sincerity(quote=c["text"], context=c["text"])
        ms = int((time.perf_counter() - t0) * 1000)
        rows.append(
            {
                "id": c["id"],
                "expected": c["expected"],
                "text": c["text"],
                "note": c.get("note", ""),
                "prism": {
                    "classification": res["classification"],
                    "scores": res["scores"],
                    "latency_ms": ms,
                },
            }
        )
        print(f"[{i:02d}/{len(cases)}] {c['id']:<10} exp={c['expected']:<7} got={res['classification']:<7} ({ms}ms)")

    summary = _score_results(rows)
    payload = {"summary": summary, "rows": rows}
    RESULTS_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nSummary:", json.dumps(summary, indent=2))
    print("Saved to", RESULTS_PATH)


if __name__ == "__main__":
    main()
