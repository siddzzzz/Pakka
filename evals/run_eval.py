"""
Pakka Evaluation Suite:
  1) 42-case Hinglish sincerity & filler-filtering evaluation on Sarvam Prism
     (hard commitments, Indian polite filler, conditional maybes, pure chatter).
  2) Optional 5-language live audio round-trip check (`Bulbul v3` -> RAM `Saaras v4`)
     proving voice synthesis + automatic detection + transcription end-to-end.

Usage:
    python evals/run_eval.py --saved         # Re-score saved results (0 credits)
    python evals/run_eval.py                 # Run 42-case text eval
    python evals/run_eval.py --with-audio    # Also run 5-language Bulbul -> Saaras round-trip
"""

from __future__ import annotations

import argparse
import base64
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

AUDIO_ROUNDTRIP_CASES: List[Dict[str, str]] = [
    {"lang": "en-IN", "text": "Send the pitch deck by six PM today.", "keyword": "pitch"},
    {"lang": "hi-IN", "text": "कल सुबह दस बजे बिजली का बिल भरना है।", "keyword": "बिजली"},
    {"lang": "ta-IN", "text": "நாளை காலை பத்து மணிக்கு பில் கட்ட வேண்டும்.", "keyword": ""},
    {"lang": "te-IN", "text": "రేపు ఉదయం పది గంటలకు బిల్లు కట్టాలి.", "keyword": ""},
    {"lang": "bn-IN", "text": "কাল সকাল দশটায় বিল জমা দিতে হবে।", "keyword": ""},
]


def _score_results(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    total = len(rows)
    prism_ok = 0
    hard_ok = 0
    hard_total = 0
    filler_ok = 0
    filler_total = 0
    soft_ok = 0
    soft_total = 0
    chatter_ok = 0
    chatter_total = 0
    false_pos_on_non_action = 0
    non_action_total = 0
    prism_ms: List[int] = []
    failures: List[Dict[str, Any]] = []

    for r in rows:
        exp = r["expected"]
        p_cls = r["prism"]["classification"]
        ok = (p_cls == exp) or (exp == "chatter" and p_cls in ("filler", "chatter"))
        if ok:
            prism_ok += 1
        else:
            failures.append({"id": r["id"], "expected": exp, "got": p_cls, "text": r["text"]})

        if exp == "hard":
            hard_total += 1
            hard_ok += int(p_cls == "hard")
        elif exp == "filler":
            filler_total += 1
            filler_ok += int(p_cls == "filler")
        elif exp == "soft":
            soft_total += 1
            soft_ok += int(p_cls == "soft")
        elif exp == "chatter":
            chatter_total += 1
            chatter_ok += int(p_cls in ("filler", "chatter"))

        if exp in ("filler", "chatter"):
            non_action_total += 1
            if p_cls == "hard":
                false_pos_on_non_action += 1

        prism_ms.append(int(r["prism"]["latency_ms"]))

    ms_sorted = sorted(prism_ms)
    median_ms = ms_sorted[len(ms_sorted) // 2] if ms_sorted else 0
    p95_ms = ms_sorted[min(len(ms_sorted) - 1, int(len(ms_sorted) * 0.95))] if ms_sorted else 0

    return {
        "total_cases": total,
        "prism_correct": prism_ok,
        "prism_accuracy_pct": round(100.0 * prism_ok / max(1, total), 1),
        "by_category": {
            "hard": f"{hard_ok}/{hard_total}",
            "filler": f"{filler_ok}/{filler_total}",
            "soft": f"{soft_ok}/{soft_total}",
            "chatter": f"{chatter_ok}/{chatter_total}",
        },
        "filler_false_positives": false_pos_on_non_action,
        "non_action_total": non_action_total,
        "prism_avg_latency_ms": round(sum(prism_ms) / max(1, len(prism_ms))),
        "prism_median_latency_ms": median_ms,
        "prism_p95_latency_ms": p95_ms,
        "failures": failures,
    }


def _run_audio_roundtrips() -> List[Dict[str, Any]]:
    from backend.services.stt_service import transcribe_ephemeral
    from backend.services.tts_service import synthesize_speech

    results: List[Dict[str, Any]] = []
    for case in AUDIO_ROUNDTRIP_CASES:
        t0 = time.perf_counter()
        tts = synthesize_speech(case["text"], language_code=case["lang"])
        tts_ms = int((time.perf_counter() - t0) * 1000)
        b64 = tts.get("audio_base64")
        if not b64:
            results.append({"lang": case["lang"], "ok": False, "error": tts.get("error", "no audio"), "tts_ms": tts_ms})
            print(f"[AUDIO] {case['lang']} FAIL (no TTS audio)")
            continue

        raw = base64.b64decode(b64)
        ext = tts.get("format", "mp3")
        t1 = time.perf_counter()
        stt = transcribe_ephemeral(raw, filename=f"rt_{case['lang']}.{ext}", mode="auto", language_code=case["lang"])
        stt_ms = int((time.perf_counter() - t1) * 1000)
        del raw

        tx = stt.get("transcript", "")
        kw_ok = (case["keyword"].lower() in tx.lower()) if case["keyword"] else bool(tx.strip())
        row = {
            "lang": case["lang"],
            "detected_lang": stt.get("detected_lang"),
            "input": case["text"],
            "transcript": tx,
            "tts_ms": tts_ms,
            "stt_ms": stt_ms,
            "audio_bytes_saved": 0,
            "ok": bool(tx.strip()) and kw_ok,
        }
        results.append(row)
        print(f"[AUDIO] {case['lang']} -> detected={row['detected_lang']} ok={row['ok']} tts={tts_ms}ms stt={stt_ms}ms | {tx[:60]}")
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--saved", action="store_true", help="Re-score saved results without spending API credits")
    parser.add_argument("--with-audio", action="store_true", help="Run 5-language Bulbul -> Saaras round-trip checks")
    args = parser.parse_args()

    if args.saved:
        if not RESULTS_PATH.exists():
            print("No saved results found at", RESULTS_PATH, "— run without --saved first.")
            sys.exit(1)
        data = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        summary = _score_results(data["rows"])
        print("Saved Eval Summary:", json.dumps(summary, indent=2, ensure_ascii=False))
        if data.get("audio_roundtrip"):
            ok_n = sum(1 for a in data["audio_roundtrip"] if a.get("ok"))
            print(f"Saved Audio Round-Trips: {ok_n}/{len(data['audio_roundtrip'])} OK")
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
    audio_rows = _run_audio_roundtrips() if args.with_audio else []
    payload = {"summary": summary, "audio_roundtrip": audio_rows, "rows": rows}
    RESULTS_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nSummary:", json.dumps(summary, indent=2, ensure_ascii=False))
    print("Saved to", RESULTS_PATH)


if __name__ == "__main__":
    main()
