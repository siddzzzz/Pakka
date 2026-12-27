from __future__ import annotations

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import SessionLocal, current_session_id, init_db
from backend.main import app
from backend.services.brain_agent import execute_brain_plan
from backend.services.conversation_memory import clear_session_memory
from backend.services.tool_forge import execute_custom_tool, upsert_custom_tool, validate_sandbox_code


class TestToolForgeAndAwareness(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db()

    def setUp(self) -> None:
        self.sid = "forge_test_session_01"
        clear_session_memory(self.sid)
        self.client = TestClient(app)
        self.hdr = {"X-Pakka-Session": self.sid}
        self.client.post("/api/session/reset", headers=self.hdr)

    def tearDown(self) -> None:
        clear_session_memory(self.sid)
        self.client.post("/api/session/reset", headers=self.hdr)

    def test_sandbox_blocks_dangerous_code(self) -> None:
        for bad in (
            "import os\ndef run(args): return os.listdir('.')",
            "def run(args): return open('secret.txt').read()",
            "def run(args): return eval('1+1')",
            "def run(args): return ().__class__.__mro__",
            "def helper(x): return x",  # missing run()
        ):
            with self.subTest(bad=bad):
                ok, _msg = validate_sandbox_code(bad)
                self.assertFalse(ok)

    def test_tool_forge_api_create_run_delete(self) -> None:
        code = (
            "def run(args):\n"
            "    total = float(args.get('total', 0))\n"
            "    tip = float(args.get('tip_pct', 0))\n"
            "    people = max(1, int(args.get('people', 1)))\n"
            "    grand = round(total * (1 + tip / 100.0), 2)\n"
            "    return {'grand_total': grand, 'per_person': round(grand / people, 2)}\n"
        )
        created = self.client.post(
            "/api/tools",
            headers=self.hdr,
            json={
                "name": "split_bill",
                "description": "Split a restaurant bill with optional tip",
                "tool_kind": "python_sandbox",
                "parameters": {"total": "number", "tip_pct": "number", "people": "int"},
                "code": code,
            },
        )
        self.assertEqual(created.status_code, 200)
        tid = created.json()["id"]

        run = self.client.post(
            f"/api/tools/{tid}/run",
            headers=self.hdr,
            json={"args": {"total": 2000, "tip_pct": 10, "people": 4}},
        )
        self.assertEqual(run.status_code, 200)
        self.assertEqual(run.json()["result"], {"grand_total": 2200.0, "per_person": 550.0})

        listed = self.client.get("/api/tools", headers=self.hdr).json()["tools"]
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["usage_count"], 1)

        # Reject unsafe code via API too
        unsafe = self.client.post(
            "/api/tools",
            headers=self.hdr,
            json={
                "name": "evil_tool",
                "description": "nope",
                "code": "import subprocess\ndef run(args): return 1",
            },
        )
        self.assertEqual(unsafe.status_code, 400)

        self.assertEqual(self.client.delete(f"/api/tools/{tid}", headers=self.hdr).status_code, 200)

    def test_brain_forges_and_executes_tool_in_one_turn(self) -> None:
        plan = {
            "thought": "User wants EMI calculation; Pakka does not have an EMI tool yet so forge one and run it.",
            "tone": "neutral",
            "social_scene": "talking_to_pakka",
            "speak_decision": "speak",
            "speak_confidence": 0.96,
            "addressed": True,
            "should_speak": True,
            "tool_calls": [
                {
                    "tool": "create_tool",
                    "args": {
                        "name": "emi_calc",
                        "description": "Calculate monthly loan EMI in INR",
                        "tool_kind": "python_sandbox",
                        "parameters": {"principal": "number", "annual_rate": "number", "months": "int"},
                        "code": (
                            "def run(args):\n"
                            "    p = float(args['principal'])\n"
                            "    r = float(args['annual_rate']) / 1200.0\n"
                            "    n = int(args['months'])\n"
                            "    emi = p * r * ((1 + r) ** n) / (((1 + r) ** n) - 1)\n"
                            "    return {'monthly_emi_inr': round(emi, 2)}\n"
                        ),
                        "run_args": {"principal": 100000, "annual_rate": 12, "months": 12},
                    },
                }
            ],
            "reply": "",
            "pending_slot": None,
        }
        tok = current_session_id.set(self.sid)
        db = SessionLocal()
        try:
            with patch("backend.services.brain_agent.synthesize_speech", return_value={"audio_base64": "EMI", "format": "mp3"}):
                out = execute_brain_plan(db, plan, "Calculate EMI for 1 lakh at 12% for 12 months", "utt_emi", "en-IN")
        finally:
            db.close()
            current_session_id.reset(tok)

        self.assertIn("create_tool:emi_calc", out["tools_executed"])
        self.assertIn("run_custom_tool:emi_calc", out["tools_executed"])
        self.assertIn("8884.88", out["assistant_reply"]["answer"])

    def test_ambient_social_gate_whisper_vs_silent_vs_speak(self) -> None:
        tok = current_session_id.set(self.sid)
        db = SessionLocal()
        try:
            # 1. Whisper UI only -> visible in UI, ZERO Bulbul audio!
            whisper_plan = {
                "thought": "Not 100% sure user wants an audio interruption while on a call, whisper silently.",
                "tone": "neutral",
                "social_scene": "phone_call",
                "speak_decision": "whisper_ui_only",
                "speak_confidence": 0.45,
                "addressed": True,
                "should_speak": False,
                "tool_calls": [],
                "reply": "Note: Aapka 6 PM meeting se overlap hai.",
                "pending_slot": None,
            }
            with patch("backend.services.brain_agent.synthesize_speech") as mock_tts:
                out_w = execute_brain_plan(db, whisper_plan, "haan 6 baje call karta hoon", "utt_w", "hi-IN")
                mock_tts.assert_not_called()
            self.assertIsNotNone(out_w["assistant_reply"])
            self.assertIsNone(out_w["assistant_reply"]["audio_base64"])
            self.assertEqual(out_w["assistant_reply"]["speak_decision"], "whisper_ui_only")
            self.assertEqual(out_w["assistant_reply"]["social_scene"], "phone_call")

            # 2. Silent shadow -> NO UI popup, NO audio!
            silent_plan = {
                "thought": "Family banter, stay completely silent.",
                "tone": "casual",
                "social_scene": "family_chat",
                "speak_decision": "silent_shadow",
                "speak_confidence": 0.1,
                "addressed": False,
                "should_speak": False,
                "tool_calls": [],
                "reply": "",
                "pending_slot": None,
            }
            with patch("backend.services.brain_agent.synthesize_speech") as mock_tts2:
                out_s = execute_brain_plan(db, silent_plan, "chai peene chalen?", "utt_s", "hi-IN")
                mock_tts2.assert_not_called()
            self.assertIsNone(out_s["assistant_reply"])
            self.assertEqual(out_s["speak_decision"], "silent_shadow")
        finally:
            db.close()
            current_session_id.reset(tok)

    def test_url_template_custom_tool(self) -> None:
        tok = current_session_id.set(self.sid)
        db = SessionLocal()
        try:
            row, err = upsert_custom_tool(
                db=db,
                name="imdb_lookup",
                description="Search movie ratings on IMDb",
                tool_kind="url_template",
                parameters={"movie": "string"},
                url_template="https://www.imdb.com/find/?q={movie}",
            )
            self.assertIsNone(err)
            res = execute_custom_tool(db, row.id, {"movie": "Avengers Doomsday"})
            self.assertTrue(res["ok"])
            self.assertIn("imdb.com/find/?q=Avengers+Doomsday", res["result"]["url"])
        finally:
            db.close()
            current_session_id.reset(tok)


if __name__ == "__main__":
    unittest.main()
