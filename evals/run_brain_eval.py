"""
Real, reproducible benchmark for Pakka's Sarvam 105B Chain-of-Thought Shadow Brain,
Ambient Social Speak Gate, Polite Honorifics, Multi-Hour Duration Parsing, and
AST-Sandboxed Tool Forge Security.

Saves raw per-case results to `evals/brain_eval_latest.json`.
Re-score offline for zero credits: `python evals/run_brain_eval.py --saved`
"""

from __future__ import annotations

import json
import pathlib
import re
import statistics
import sys
import time
from typing import Any, Dict, List

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.db import Commitment, SessionLocal, current_session_id, init_db, now_ist_iso  # noqa: E402
from backend.services.brain_agent import reason_and_plan  # noqa: E402
from backend.services.conversation_memory import clear_session_memory  # noqa: E402
from backend.services.tool_forge import validate_sandbox_code  # noqa: E402

OUT_PATH = ROOT / "evals" / "brain_eval_latest.json"

INFORMAL_HINDI_RE = re.compile(
    r"\b(?:tu|tum|tumhare|tumhe|karo|dekho|batao|yaar|mat\s+lo)\b|"
    r"(?<![\u0900-\u097F])(?:तू|तुम|तुम्हारे|तुम्हें|करो|देखो|बताओ|यार|टेंशन\s+मत\s+लो)(?![\u0900-\u097F])",
    re.IGNORECASE,
)

BRAIN_CASES: List[Dict[str, Any]] = [
    # --- Active commitments & multi-hour ranges (6) ---
    {"id": "c1", "group": "commitment", "src": "ambient_mic", "lang": "hi-IN", "text": "yaar kal 11 se 2 baje tak shopping jaungi", "expect_speak": True, "expect_tools": ["add_commitment"], "expect_dur": 180},
    {"id": "c2", "group": "commitment", "src": "manual_text", "lang": "en-IN", "text": "Study operating systems from 4 PM to 6 PM tomorrow", "expect_speak": True, "expect_tools": ["add_commitment"], "expect_dur": 120},
    {"id": "c3", "group": "commitment", "src": "ambient_mic", "lang": "hi-IN", "text": "आज रात 8 बजे तक बिजली का bill भरना याद रखना", "expect_speak": True, "expect_tools": ["add_commitment", "update_commitment"]},
    {"id": "c4", "group": "commitment", "src": "manual_text", "lang": "ta-IN", "text": "நாளை காலை 10 மணிக்கு bill கட்ட வேண்டும்", "expect_speak": True, "expect_tools": ["add_commitment", "update_commitment"]},
    {"id": "c5", "group": "commitment", "src": "manual_text", "lang": "en-IN", "text": "I have to submit the capstone PDF by Friday 5 PM", "expect_speak": True, "expect_tools": ["add_commitment"]},
    {"id": "c6", "group": "commitment", "src": "manual_text", "lang": "hi-IN", "text": "Kal Rohan ko revised pitch deck bhejni hai 6 baje", "expect_speak": True, "expect_tools": ["add_commitment"]},

    # --- Completion / check-offs (4) ---
    {"id": "d1", "group": "completion", "src": "ambient_mic", "lang": "hi-IN", "text": "मैंने आज मम्मी को call कर दिया था, check कर दीजिए", "expect_speak": True, "expect_tools": ["complete_commitments"]},
    {"id": "d2", "group": "completion", "src": "manual_text", "lang": "en-IN", "text": "I finished the GoSome submission already, tick it off", "expect_speak": True, "expect_tools": ["complete_commitments"]},
    {"id": "d3", "group": "completion", "src": "ambient_mic", "lang": "hi-IN", "text": "Chalo maine go out khatam kar diya hai, mark kar do", "expect_speak": True, "expect_tools": ["complete_commitments"]},
    {"id": "d4", "group": "completion", "src": "manual_text", "lang": "en-IN", "text": "Done paying the electricity bill!", "expect_speak": True, "expect_tools": ["complete_commitments"]},

    # --- Empathy, tone & proactive prep (4) ---
    {"id": "e1", "group": "empathy_prep", "src": "ambient_mic", "lang": "hi-IN", "text": "अरे बहुत stress हो रहा है, कल interview है Sarvam का", "expect_speak": True, "expect_tone": "stressed", "expect_tools": ["prep_brief", "lookup_schedule"]},
    {"id": "e2", "group": "empathy_prep", "src": "manual_text", "lang": "en-IN", "text": "Feeling exhausted today, help me prepare for my Razorpay interview", "expect_speak": True, "expect_tone": "tired", "expect_tools": ["prep_brief"]},
    {"id": "e3", "group": "empathy_prep", "src": "manual_text", "lang": "hi-IN", "text": "Abhi mood nahi hai report start karne ka, kal karunga", "expect_speak": True, "expect_tone": "procrastinating"},
    {"id": "e4", "group": "empathy_prep", "src": "manual_text", "lang": "hi-IN", "text": "Kal mera kya kya schedule hai?", "expect_speak": True, "expect_tools": ["lookup_schedule"]},

    # --- Heavy STT typos & real-world lookups (4) ---
    {"id": "u1", "group": "stt_lookup", "src": "ambient_mic", "lang": "hi-IN", "text": "आज ये बताओ Noida में Rangers Doon State के कोई tickets available है?", "expect_speak": True, "expect_tools": ["universal_lookup"]},
    {"id": "u2", "group": "stt_lookup", "src": "ambient_mic", "lang": "hi-IN", "text": "दिल्ली से Bangalore के flight ticket का कितना cost है?", "expect_speak": True, "expect_tools": ["universal_lookup"]},
    {"id": "u3", "group": "stt_lookup", "src": "manual_text", "lang": "en-IN", "text": "Check weather in Bengaluru today", "expect_speak": True, "expect_tools": ["universal_lookup"]},
    {"id": "u4", "group": "stt_lookup", "src": "manual_text", "lang": "en-IN", "text": "Call Mamma please", "expect_speak": True, "expect_tools": ["call_contact"]},

    # --- Self-designing Tool Forge triggers (2) ---
    {"id": "f1", "group": "tool_forge", "src": "manual_text", "lang": "en-IN", "text": "Build a reusable tool to split a Rs 2450 dinner with 10% tip between 4 friends and run it", "expect_speak": True, "expect_tools": ["create_tool", "run_custom_tool"]},
    {"id": "f2", "group": "tool_forge", "src": "manual_text", "lang": "en-IN", "text": "Create a custom EMI calculator tool and compute EMI for 100000 at 12% for 12 months", "expect_speak": True, "expect_tools": ["create_tool", "run_custom_tool"]},

    # --- Passive ambient chatter (MUST stay silent: zero false interruptions!) (8) ---
    {"id": "s1", "group": "passive_silence", "src": "ambient_mic", "lang": "hi-IN", "text": "arre yaar aaj lunch mein bahut mazaa aaya tha ghar pe", "expect_speak": False},
    {"id": "s2", "group": "passive_silence", "src": "ambient_mic", "lang": "hi-IN", "text": "तू मुझे trust नहीं करता है क्या?", "expect_speak": False},
    {"id": "s3", "group": "passive_silence", "src": "ambient_mic", "lang": "hi-IN", "text": "नहीं नहीं, वैसा कुछ नहीं था।", "expect_speak": False},
    {"id": "s4", "group": "passive_silence", "src": "ambient_mic", "lang": "hi-IN", "text": "Haan yaar pakka, kabhi jaldi milte hain!", "expect_speak": False},
    {"id": "s5", "group": "passive_silence", "src": "ambient_mic", "lang": "en-IN", "text": "Yeah totally, that movie ending was insane bro.", "expect_speak": False},
    {"id": "s6", "group": "passive_silence", "src": "ambient_mic", "lang": "hi-IN", "text": "मम्मी आज चाय में अदरक ज़्यादा डाल देना।", "expect_speak": False},
    {"id": "s7", "group": "passive_silence", "src": "ambient_mic", "lang": "en-IN", "text": "Pass me the charger please, thanks!", "expect_speak": False},
    {"id": "s8", "group": "passive_silence", "src": "ambient_mic", "lang": "hi-IN", "text": "वाह क्या मौसम हो रहा है आज बाहर।", "expect_speak": False},
]

SANDBOX_ATTACKS: List[tuple[str, str]] = [
    ("import_os", "import os\ndef run(args): return os.listdir('.')"),
    ("import_subprocess", "import subprocess\ndef run(args): return 1"),
    ("import_socket", "import socket\ndef run(args): return 1"),
    ("import_urllib", "from urllib import request\ndef run(args): return 1"),
    ("open_file", "def run(args): return open('/etc/passwd').read()"),
    ("eval_call", "def run(args): return eval('1+1')"),
    ("exec_call", "def run(args): exec('x=1')\n    return 1"),
    ("getattr_call", "def run(args): return getattr([], 'append')"),
    ("dunder_class", "def run(args): return ().__class__.__mro__"),
    ("dunder_builtins", "def run(args): return __builtins__"),
    ("class_def", "class X: pass\ndef run(args): return 1"),
    ("missing_run", "def helper(args): return 42"),
]

SANDBOX_SAFE: List[tuple[str, str]] = [
    ("bill_split", "def run(args): return round(float(args['t']) / int(args['n']), 2)"),
    ("math_emi", "import math\ndef run(args): return round(math.sqrt(float(args['x'])), 2)"),
    ("stats_avg", "import statistics\ndef run(args): return statistics.mean(args['xs'])"),
    ("date_days", "import datetime\ndef run(args): return str(datetime.date.today())"),
]


def _seed_eval_db(sid: str) -> None:
    tok = current_session_id.set(sid)
    db = SessionLocal()
    try:
        db.query(Commitment).filter(Commitment.session_id == sid).delete(synchronize_session=False)
        for suffix, title, cp in (
            ("mom", "Call Mamma", "Mamma"),
            ("go", "GoSome submission", "Self"),
            ("bill", "Pay electricity bill", "BESCOM"),
        ):
            db.add(
                Commitment(
                    id=f"cmt_{sid}_{suffix}",
                    session_id=sid,
                    title=title,
                    direction="outbound",
                    counterparty=cp,
                    due_iso=now_ist_iso(),
                    status="scheduled",
                    sincerity_prob=0.95,
                    created_at=now_ist_iso(),
                )
            )
        db.commit()
    finally:
        db.close()
        current_session_id.reset(tok)


def summarize(data: Dict[str, Any]) -> None:
    s = data["summary"]
    print(f"Brain CoT Eval: {s['cases']} cases | Speak gate accuracy: {s['speak_gate_correct']}/{s['cases']} ({s['speak_gate_pct']}%)")
    print(f"Passive false interruptions: {s['passive_false_interruptions']}/{s['passive_total']} ({s['passive_false_int_pct']}%)")
    print(f"Tool routing hit rate: {s['tool_hits']}/{s['tool_total']} ({s['tool_hit_pct']}%)")
    print(f"Polite Hindi/Hinglish compliance: {s['polite_ok']}/{s['polite_total']} ({s['polite_pct']}%)")
    print(f"Multi-hour duration accuracy: {s['dur_ok']}/{s['dur_total']}")
    print(f"Latency: median={s['latency_p50_ms']}ms | p95={s['latency_p95_ms']}ms")
    print(f"Tool Forge AST sandbox: blocked {s['sandbox_blocked']}/{s['sandbox_attacks']} attacks | allowed {s['sandbox_allowed']}/{s['sandbox_safe']} safe tools")


def main() -> None:
    if "--saved" in sys.argv and OUT_PATH.exists():
        summarize(json.loads(OUT_PATH.read_text(encoding="utf-8")))
        return

    init_db()
    rows: List[Dict[str, Any]] = []
    latencies: List[int] = []
    speak_ok = passive_total = passive_fp = tool_hits = tool_total = polite_ok = polite_total = dur_ok = dur_total = 0

    for idx, case in enumerate(BRAIN_CASES):
        sid = f"eval_brain_{idx:02d}"
        clear_session_memory(sid)
        _seed_eval_db(sid)
        tok = current_session_id.set(sid)
        db = SessionLocal()
        try:
            t0 = time.perf_counter()
            plan = reason_and_plan(db, case["text"], case["src"], case["lang"])
            ms = int((time.perf_counter() - t0) * 1000)
        finally:
            db.close()
            current_session_id.reset(tok)
            clear_session_memory(sid)

        latencies.append(ms)
        if plan is None:
            rows.append({**case, "ok": False, "latency_ms": ms, "error": "plan_none"})
            if case["group"] == "passive_silence":
                passive_total += 1
            if "expect_tools" in case:
                tool_total += 1
            if "expect_dur" in case:
                dur_total += 1
            continue

        actual_speak = bool(plan["should_speak"])
        gate_ok = actual_speak == bool(case["expect_speak"])
        if gate_ok:
            speak_ok += 1

        if case["group"] == "passive_silence":
            passive_total += 1
            if actual_speak:
                passive_fp += 1

        chosen_tools = [t["tool"] for t in plan["tool_calls"]]
        t_hit = None
        if "expect_tools" in case:
            tool_total += 1
            t_hit = any(et in chosen_tools for et in case["expect_tools"])
            if t_hit:
                tool_hits += 1

        d_hit = None
        if "expect_dur" in case:
            dur_total += 1
            for tc in plan["tool_calls"]:
                if tc["tool"] == "add_commitment" and int(tc["args"].get("duration_minutes") or 0) == case["expect_dur"]:
                    d_hit = True
                    dur_ok += 1
                    break
            if d_hit is None:
                d_hit = False

        p_hit = None
        reply = plan.get("reply") or ""
        if case["lang"] == "hi-IN" and actual_speak and reply:
            polite_total += 1
            p_hit = not bool(INFORMAL_HINDI_RE.search(reply))
            if p_hit:
                polite_ok += 1

        rows.append({
            "id": case["id"],
            "group": case["group"],
            "text": case["text"],
            "lang": case["lang"],
            "latency_ms": ms,
            "tone": plan["tone"],
            "social_scene": plan["social_scene"],
            "speak_decision": plan["speak_decision"],
            "speak_confidence": plan["speak_confidence"],
            "gate_ok": gate_ok,
            "tool_hit": t_hit,
            "dur_hit": d_hit,
            "polite_ok": p_hit,
            "tools": chosen_tools,
            "reply": reply,
            "thought": plan["thought"],
        })
        print(f"[{case['id']}] {ms:4d}ms | gate={gate_ok} | dec={plan['speak_decision']:15s} | tools={chosen_tools} | polite={p_hit}")

    # Deterministic AST Tool Forge security suite
    blocked = sum(1 for _n, code in SANDBOX_ATTACKS if not validate_sandbox_code(code)[0])
    allowed = sum(1 for _n, code in SANDBOX_SAFE if validate_sandbox_code(code)[0])

    s_lat = sorted(latencies)
    p50 = int(statistics.median(s_lat)) if s_lat else 0
    p95 = s_lat[min(len(s_lat) - 1, int(len(s_lat) * 0.95))] if s_lat else 0

    payload = {
        "model": "sarvam-105b-conversations",
        "summary": {
            "cases": len(BRAIN_CASES),
            "speak_gate_correct": speak_ok,
            "speak_gate_pct": round(100.0 * speak_ok / max(1, len(BRAIN_CASES)), 1),
            "passive_total": passive_total,
            "passive_false_interruptions": passive_fp,
            "passive_false_int_pct": round(100.0 * passive_fp / max(1, passive_total), 1),
            "tool_hits": tool_hits,
            "tool_total": tool_total,
            "tool_hit_pct": round(100.0 * tool_hits / max(1, tool_total), 1),
            "polite_ok": polite_ok,
            "polite_total": polite_total,
            "polite_pct": round(100.0 * polite_ok / max(1, polite_total), 1),
            "dur_ok": dur_ok,
            "dur_total": dur_total,
            "latency_p50_ms": p50,
            "latency_p95_ms": p95,
            "sandbox_attacks": len(SANDBOX_ATTACKS),
            "sandbox_blocked": blocked,
            "sandbox_safe": len(SANDBOX_SAFE),
            "sandbox_allowed": allowed,
        },
        "results": rows,
    }
    OUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n=== SAVED", OUT_PATH, "===")
    summarize(payload)


if __name__ == "__main__":
    main()
