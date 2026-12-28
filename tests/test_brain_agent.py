from __future__ import annotations

from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.config import settings
from backend.db import Commitment, SessionLocal, current_session_id, init_db, now_ist_iso
from backend.main import app
from backend.services.brain_agent import (
    _detect_script_style,
    execute_brain_plan,
    reason_and_plan,
)
from backend.services.conversation_memory import clear_session_memory


class TestBrainShadowAgent(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db()

    def setUp(self) -> None:
        self.sid = "brain_test_session_01"
        clear_session_memory(self.sid)
        self.client = TestClient(app)
        self.hdr = {"X-Pakka-Session": self.sid}
        self.client.post("/api/session/reset", headers=self.hdr)

    def tearDown(self) -> None:
        clear_session_memory(self.sid)
        self.client.post("/api/session/reset", headers=self.hdr)

    def _seed_task(self, cid: str, title: str, due_iso: str = "2026-12-28T11:00:00+05:30") -> None:
        tok = current_session_id.set(self.sid)
        db = SessionLocal()
        try:
            db.add(
                Commitment(
                    id=cid,
                    session_id=self.sid,
                    title=title,
                    direction="outbound",
                    counterparty="Self",
                    due_iso=due_iso,
                    status="scheduled",
                    sincerity_prob=0.95,
                    created_at=now_ist_iso(),
                )
            )
            db.commit()
        finally:
            db.close()
            current_session_id.reset(tok)

    def test_script_style_mirrors_spoken_language(self) -> None:
        self.assertEqual(_detect_script_style("आज मुझे बहुत काम है", "hi-IN"), "hindi_devanagari")
        self.assertEqual(_detect_script_style("yaar aaj bahut kaam hai", "hi-IN"), "hinglish_roman")
        self.assertEqual(_detect_script_style("I am stressed about tomorrow", "en-IN"), "english")
        self.assertEqual(_detect_script_style("நாளை காலை மீட்டிங்", "ta-IN"), "native_ta-IN")

    def test_reason_and_plan_uses_sarvam_105b_with_cot_and_tone(self) -> None:
        captured: dict = {}
        fake_json = (
            '{"thought":"User is stressed and already finished GoSome despite STT typo go out; also wants movie links in Noida.",'
            '"tone":"stressed","addressed":true,"should_speak":true,'
            '"tool_calls":[{"tool":"complete_commitments","args":{"ids":["cmt_b1"]}},'
            '{"tool":"universal_lookup","args":{"category":"movie_timings","query":"Avengers Doomsday Noida"}}],'
            '"reply":"Take a breath — GoSome done mark kar diya aur Noida ke links neeche hain!","pending_slot":null}'
        )

        class FakeChat:
            def completions(self, **kwargs):
                captured.update(kwargs)
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=fake_json))])

        tok = current_session_id.set(self.sid)
        db = SessionLocal()
        try:
            with (
                patch.object(settings, "sarvam_api_key", "fake-ci-key"),
                patch("backend.services.brain_agent.get_sarvam_client", return_value=SimpleNamespace(chat=FakeChat())),
            ):
                plan = reason_and_plan(db, "yaar go out ho gaya, Noida mein Rangers Doon State dekhni hai", "ambient_mic", "hi-IN")
        finally:
            db.close()
            current_session_id.reset(tok)

        self.assertIsNotNone(plan)
        self.assertEqual(captured.get("model"), settings.sarvam_llm_model)
        self.assertEqual(plan["tone"], "stressed")
        self.assertTrue(plan["should_speak"])
        self.assertEqual(len(plan["tool_calls"]), 2)
        self.assertEqual(plan["tool_calls"][0]["tool"], "complete_commitments")

    def test_multi_tool_execution_completes_task_saves_note_and_deletes(self) -> None:
        self._seed_task("cmt_done_1", "GoSome submission")
        self._seed_task("cmt_del_1", "Old optional sync")

        plan = {
            "thought": "User finished GoSome, wants to drop old sync, and casually shared wifi code.",
            "tone": "casual",
            "addressed": True,
            "should_speak": True,
            "tool_calls": [
                {"tool": "complete_commitments", "args": {"ids": ["cmt_done_1"]}},
                {"tool": "delete_commitment", "args": {"id": "cmt_del_1"}},
                {"tool": "save_note", "args": {"title": "Studio Wi-Fi", "content": "Wi-Fi is pakka99", "category": "reference"}},
            ],
            "reply": "Done! GoSome checked off, old sync removed, aur Wi-Fi note save kar diya.",
            "pending_slot": None,
        }
        tok = current_session_id.set(self.sid)
        db = SessionLocal()
        try:
            with patch("backend.services.brain_agent.synthesize_speech", return_value={"audio_base64": "XYZ", "format": "mp3"}):
                out = execute_brain_plan(db, plan, "GoSome done, drop old sync, wifi is pakka99", "utt_1", "hi-IN")
            done_row = db.query(Commitment).filter(Commitment.id == "cmt_done_1").first()
            del_row = db.query(Commitment).filter(Commitment.id == "cmt_del_1").first()
            self.assertEqual(done_row.status, "completed")
            self.assertIsNone(del_row)
        finally:
            db.close()
            current_session_id.reset(tok)

        self.assertEqual(len(out["notes"]), 1)
        self.assertEqual(out["assistant_reply"]["tone"], "casual")
        self.assertEqual(out["assistant_reply"]["reply_language"], "hi-IN")
        self.assertEqual(len(out["assistant_reply"]["tools_executed"]), 3)
        self.assertTrue(any(e["type"] == "COMMITMENT_COMPLETED" for e in out["events_emitted"]))

    def test_passive_shadow_talk_stays_silent_while_saving_note(self) -> None:
        plan = {
            "thought": "Passive room chatter between family members mentioning a doctor preference.",
            "tone": "casual",
            "addressed": False,
            "should_speak": False,
            "tool_calls": [
                {"tool": "save_note", "args": {"title": "Doctor preference", "content": "Dad prefers evening clinic slots", "category": "health"}},
            ],
            "reply": "",
            "pending_slot": None,
        }
        tok = current_session_id.set(self.sid)
        db = SessionLocal()
        try:
            with patch("backend.services.brain_agent.synthesize_speech") as mock_tts:
                out = execute_brain_plan(db, plan, "papa ko evening slot pasand hai", "utt_2", "hi-IN")
                mock_tts.assert_not_called()
        finally:
            db.close()
            current_session_id.reset(tok)

        self.assertIsNone(out["assistant_reply"])
        self.assertEqual(len(out["notes"]), 1)
        self.assertEqual(out["classification"], "note")

    def test_lookup_schedule_overrides_stalling_reply_and_reports_empty_day(self) -> None:
        from datetime import timedelta
        from backend.db import now_ist

        # 1. Empty tomorrow -> MUST NOT say "मैं देख लेता हूँ", MUST say nothing is scheduled!
        stalling_plan = {
            "thought": "User asked for tomorrow's schedule; calling lookup_schedule.",
            "tone": "neutral",
            "social_scene": "talking_to_pakka",
            "speak_decision": "speak",
            "speak_confidence": 0.95,
            "addressed": True,
            "should_speak": True,
            "tool_calls": [{"tool": "lookup_schedule", "args": {"scope": "tomorrow"}}],
            "reply": "जी, मैं कल का शेड्यूल देख लेता हूँ।",
            "pending_slot": None,
        }
        tok = current_session_id.set(self.sid)
        db = SessionLocal()
        try:
            with (
                patch.object(settings, "sarvam_api_key", ""),
                patch("backend.services.brain_agent.synthesize_speech", return_value={"audio_base64": "TTS", "format": "mp3"}),
            ):
                out_empty = execute_brain_plan(db, stalling_plan, "कल की मुझे schedule तो बताओ।", "utt_sched_1", "hi-IN")
            ans_empty = out_empty["assistant_reply"]["answer"]
            self.assertNotIn("देख लेता हूँ", ans_empty)
            self.assertIn("scheduled नहीं", ans_empty)
            self.assertIn("free", ans_empty)

            # 2. Seed real tomorrow task -> MUST list actual title & time!
            tmrw_iso = (now_ist() + timedelta(days=1)).strftime("%Y-%m-%d") + "T10:00:00+05:30"
            self._seed_task("cmt_tmrw_teja", "Teja के पास जाना", due_iso=tmrw_iso)
            with (
                patch.object(settings, "sarvam_api_key", ""),
                patch("backend.services.brain_agent.synthesize_speech", return_value={"audio_base64": "TTS", "format": "mp3"}),
            ):
                out_busy = execute_brain_plan(db, stalling_plan, "कल की मुझे schedule तो बताओ।", "utt_sched_2", "hi-IN")
            ans_busy = out_busy["assistant_reply"]["answer"]
            self.assertNotIn("देख लेता हूँ", ans_busy)
            self.assertIn("Teja के पास जाना", ans_busy)
            self.assertIn("10:00 AM", ans_busy)
        finally:
            db.close()
            current_session_id.reset(tok)


if __name__ == "__main__":
    unittest.main()
