from __future__ import annotations

from types import SimpleNamespace
import os
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db import Base, Commitment, Note, UtteranceLog
from backend.services.pipeline import process_utterance


def _make_memory_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return engine, sessionmaker(bind=engine)()


def _fake_cowork(title, quote, direction, counterparty, due_iso, duration_minutes=60, **_kwargs):
    return {
        "cowork_draft_text": f"Draft: {title}",
        "gcal_url": "https://calendar.google.com/calendar/render?action=TEMPLATE",
        "whatsapp_url": "https://wa.me/?text=hi",
        "ics_payload": "BEGIN:VCALENDAR\r\nEND:VCALENDAR",
    }


def _gate(cls: str, hard: float, soft: float, filler: float):
    status = {"hard": "scheduled", "soft": "soft_maybe", "filler": "filler_dropped"}[cls]
    return {
        "classification": cls,
        "status": status,
        "scores": {"hard": hard, "soft": soft, "filler": filler},
        "sincerity_prob": hard,
    }


class TestPipelineEndToEndMocked(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_brain = os.environ.get("PAKKA_DISABLE_BRAIN")
        os.environ["PAKKA_DISABLE_BRAIN"] = "1"
        self.engine, self.db = _make_memory_db()

    def tearDown(self) -> None:
        if self._prev_brain is None:
            os.environ.pop("PAKKA_DISABLE_BRAIN", None)
        else:
            os.environ["PAKKA_DISABLE_BRAIN"] = self._prev_brain
        self.db.close()
        self.engine.dispose()

    def _run(self, transcript: str, extraction: dict, gate_res: dict, **kwargs):
        with patch("backend.services.pipeline.extract_commitments", return_value=extraction), patch(
            "backend.services.pipeline.evaluate_sincerity", return_value=gate_res
        ), patch("backend.services.pipeline.generate_first_mile_pack", side_effect=_fake_cowork), patch(
            "backend.services.pipeline.synthesize_speech", return_value={"audio_base64": "AAAA", "format": "mp3"}
        ), patch(
            "backend.services.pipeline.translate_text",
            side_effect=lambda txt, target_language_code: {"translated_text": f"[{target_language_code}] {txt}"},
        ):
            return process_utterance(self.db, transcript, **kwargs)

    def test_hard_outbound_commitment_schedules_with_cowork_pack(self) -> None:
        res = self._run(
            "Kal shaam 6 baje Rohan ko pitch deck bhej dunga",
            {
                "conversation_type": "commitment",
                "items": [
                    {
                        "title": "Send pitch deck to Rohan",
                        "quote": "Kal shaam 6 baje Rohan ko pitch deck bhej dunga",
                        "direction": "outbound",
                        "counterparty": "Rohan",
                        "due_iso": "2026-12-28T18:00:00+05:30",
                    }
                ],
                "notes": [],
            },
            _gate("hard", 0.94, 0.04, 0.02),
        )
        self.assertEqual(len(res["commitments"]), 1)
        cmt = res["commitments"][0]
        self.assertEqual(cmt["status"], "scheduled")
        self.assertEqual(cmt["direction"], "outbound")
        self.assertIn("Draft:", cmt["cowork_draft_text"])
        self.assertTrue(res["audio_purged"])
        self.assertEqual(res["bytes_saved"], 0)

    def test_hard_inbound_commitment_tracked_separately(self) -> None:
        res = self._run(
            "Priya promised to send the hostel receipt by 10 AM tomorrow",
            {
                "conversation_type": "commitment",
                "items": [
                    {
                        "title": "Hostel receipt from Priya",
                        "quote": "Priya promised to send the hostel receipt by 10 AM",
                        "direction": "inbound",
                        "counterparty": "Priya",
                        "due_iso": "2026-12-28T10:00:00+05:30",
                    }
                ],
                "notes": [],
            },
            _gate("hard", 0.91, 0.06, 0.03),
        )
        self.assertEqual(res["commitments"][0]["direction"], "inbound")
        self.assertEqual(res["commitments"][0]["counterparty"], "Priya")

    def test_soft_maybe_goes_to_confirm_inbox_without_cowork_spam(self) -> None:
        res = self._run(
            "Shayad weekend pe notes organize karunga",
            {
                "conversation_type": "commitment",
                "items": [{"title": "Organize notes", "quote": "Shayad weekend pe notes", "direction": "outbound"}],
                "notes": [],
            },
            _gate("soft", 0.55, 0.35, 0.10),
        )
        self.assertEqual(res["commitments"][0]["status"], "soft_maybe")
        self.assertIsNone(res["commitments"][0]["cowork_draft_text"])

    def test_polite_filler_never_enters_commitment_ledger(self) -> None:
        res = self._run(
            "Haan yaar pakka milte hain jaldi",
            {
                "conversation_type": "filler",
                "items": [{"title": "Meet soon", "quote": "Haan yaar pakka milte hain", "direction": "outbound"}],
                "notes": [],
            },
            _gate("filler", 0.04, 0.09, 0.87),
        )
        self.assertEqual(res["commitments"], [])
        self.assertEqual(res["utterance"]["classification"], "filler")
        self.assertEqual(self.db.query(Commitment).count(), 0)

    def test_casual_chatter_with_zero_items_logged_as_chatter(self) -> None:
        with patch("backend.services.pipeline.force_extract_commitments", return_value=[]):
            res = self._run(
                "Aaj traffic bahut zyada tha yaar",
                {"conversation_type": "chatter", "items": [], "notes": []},
                _gate("filler", 0.05, 0.10, 0.85),
            )
        self.assertEqual(res["commitments"], [])
        self.assertEqual(res["utterance"]["classification"], "chatter")

    def test_note_extraction_saves_and_links_utterance_id(self) -> None:
        res = self._run(
            "WiFi password is pakka2026 and gate code is 4419",
            {
                "conversation_type": "chatter",
                "items": [],
                "notes": [{"title": "Home WiFi", "content": "pakka2026 / gate 4419", "category": "personal"}],
            },
            _gate("filler", 0.0, 0.0, 1.0),
        )
        self.assertEqual(len(res["notes"]), 1)
        self.assertEqual(res["utterance"]["classification"], "note")
        note = self.db.query(Note).first()
        self.assertEqual(note.utterance_id, res["utterance"]["id"])

    def test_non_hindi_regional_text_triggers_mayura_translation(self) -> None:
        res = self._run(
            "நாளை காலை 10 மணிக்கு பில் கட்ட வேண்டும்",
            {
                "conversation_type": "commitment",
                "items": [
                    {
                        "title": "Pay bill",
                        "quote": "நாளை காலை 10 மணிக்கு பில் கட்ட வேண்டும்",
                        "direction": "outbound",
                        "due_iso": "2026-12-28T10:00:00+05:30",
                    }
                ],
                "notes": [],
            },
            _gate("hard", 0.92, 0.05, 0.03),
            detected_lang="en-IN",
        )
        cmt = res["commitments"][0]
        self.assertEqual(cmt["localized_lang"], "ta-IN")
        self.assertTrue(cmt["cowork_draft_localized"].startswith("[ta-IN]"))

    def test_collision_detected_deterministically_and_marks_both_cards(self) -> None:
        self._run(
            "Dentist at 10 AM tomorrow",
            {
                "conversation_type": "commitment",
                "items": [
                    {
                        "title": "Dentist appointment",
                        "quote": "Dentist at 10 AM",
                        "direction": "outbound",
                        "due_iso": "2026-12-28T10:00:00+05:30",
                    }
                ],
                "notes": [],
            },
            _gate("hard", 0.95, 0.03, 0.02),
        )
        res2 = self._run(
            "Electricity bill at 10:15 AM tomorrow",
            {
                "conversation_type": "commitment",
                "items": [
                    {
                        "title": "Pay electricity bill",
                        "quote": "Electricity bill at 10:15 AM",
                        "direction": "outbound",
                        "due_iso": "2026-12-28T10:15:00+05:30",
                    }
                ],
                "notes": [],
            },
            _gate("hard", 0.95, 0.03, 0.02),
            source_type="manual_text",
        )
        events = [e["type"] for e in res2["events_emitted"]]
        self.assertIn("COLLISION_DETECTED", events)
        rows = self.db.query(Commitment).all()
        self.assertEqual(len(rows), 2)
        self.assertIsNotNone(rows[0].collision_with_id)
        self.assertIsNotNone(rows[1].collision_with_id)

    def test_unaddressed_ambient_question_stays_silent(self) -> None:
        with patch("backend.services.pipeline.answer_schedule_question") as mock_qa, patch(
            "backend.services.pipeline.force_extract_commitments", return_value=[]
        ):
            res = self._run(
                "yaar kal mera din kaisa hai",
                {"conversation_type": "question", "items": [], "notes": [], "addressed_to_pakka": False},
                _gate("filler", 0.05, 0.15, 0.80),
                source_type="ambient_mic",
            )
            mock_qa.assert_not_called()
            self.assertIsNone(res["assistant_reply"])

    def test_addressed_question_invokes_assistant_reply(self) -> None:
        fake_reply = {"question": "Hey Pakka", "answer": "You are free at 4 PM", "audio_base64": None}
        with patch("backend.services.pipeline.answer_schedule_question", return_value=fake_reply) as mock_qa:
            res = self._run(
                "Hey Pakka, when am I free tomorrow?",
                {"conversation_type": "question", "items": [], "notes": [], "addressed_to_pakka": True},
                _gate("filler", 0.0, 0.0, 0.0),
                source_type="ambient_mic",
            )
            mock_qa.assert_called_once()
            self.assertEqual(res["assistant_reply"]["answer"], "You are free at 4 PM")

    def test_direct_devanagari_interview_prep_runs_research_agent(self) -> None:
        fake_pack = {"category": "interview_prep", "web_sources_count": 3, "summary": "ok", "checklist": [], "docs_needed": [], "links": []}
        with patch("backend.services.pipeline.research_and_prepare_task", return_value=fake_pack) as mock_res:
            res = self._run(
                "मुझे analysis group के associate role का job interview में help कर दो prepare करने के लिए।",
                {"conversation_type": "chatter", "items": [], "notes": []},
                _gate("soft", 0.5, 0.3, 0.2),
                source_type="ambient_mic",
            )
            mock_res.assert_called_once()
            self.assertEqual(res["assistant_reply"]["research_pack"]["web_sources_count"], 3)

    def test_reschedule_of_matching_task_moves_time_and_clears_old_collision(self) -> None:
        self._run(
            "Standup at 10 AM",
            {
                "conversation_type": "commitment",
                "items": [{"title": "Team standup", "quote": "Standup at 10 AM", "direction": "outbound", "due_iso": "2026-12-28T10:00:00+05:30"}],
                "notes": [],
            },
            _gate("hard", 0.92, 0.05, 0.03),
        )
        c1 = self.db.query(Commitment).first()
        with patch(
            "backend.services.pipeline.evaluate_deferral_risk",
            return_value={"procrastination_loop": 0.2, "legitimate_reschedule": 0.8, "trigger_circuit_breaker": False},
        ):
            res2 = self._run(
                "Move team standup to 3 PM",
                {
                    "conversation_type": "commitment",
                    "items": [
                        {
                            "title": "Team standup",
                            "quote": "Move team standup to 3 PM",
                            "direction": "outbound",
                            "matched_existing_id": c1.id,
                            "is_reschedule": True,
                            "due_iso": "2026-12-28T15:00:00+05:30",
                        }
                    ],
                    "notes": [],
                },
                _gate("hard", 0.92, 0.05, 0.03),
            )
        self.assertIn("RESCHEDULED", [e["type"] for e in res2["events_emitted"]])
        self.db.refresh(c1)
        self.assertEqual(c1.due_iso, "2026-12-28T15:00:00+05:30")

    def test_unrelated_matched_existing_id_is_blocked_from_overwriting(self) -> None:
        self._run(
            "Dentist visit at 10 AM",
            {
                "conversation_type": "commitment",
                "items": [{"title": "Dentist visit", "quote": "Dentist at 10 AM", "direction": "outbound", "due_iso": "2026-12-28T10:00:00+05:30"}],
                "notes": [],
            },
            _gate("hard", 0.95, 0.03, 0.02),
        )
        c1 = self.db.query(Commitment).first()
        self._run(
            "Electricity bill at 10 AM",
            {
                "conversation_type": "commitment",
                "items": [
                    {
                        "title": "Electricity bill",
                        "quote": "Electricity bill at 10 AM",
                        "direction": "outbound",
                        "matched_existing_id": c1.id,
                        "is_reschedule": True,
                        "due_iso": "2026-12-28T10:00:00+05:30",
                    }
                ],
                "notes": [],
            },
            _gate("hard", 0.95, 0.03, 0.02),
        )
        # Must NOT overwrite Dentist — creates a separate Electricity bill row instead
        self.assertEqual(self.db.query(Commitment).count(), 2)

    def test_utterance_log_always_sets_audio_purged_true(self) -> None:
        self._run(
            "Test phrase",
            {"conversation_type": "chatter", "items": [], "notes": []},
            _gate("filler", 0.1, 0.1, 0.8),
        )
        u = self.db.query(UtteranceLog).first()
        self.assertTrue(u.audio_purged)

    def test_multi_item_speech_keeps_each_items_own_time_isolated(self) -> None:
        res = self._run(
            "Subah 10 baje electricity bill bharna hai aur raat 7 baje sister ke saath dinner hai",
            {
                "conversation_type": "commitment",
                "items": [
                    {"title": "Electricity bill", "quote": "Subah 10 baje electricity bill bharna hai", "direction": "outbound"},
                    {"title": "Dinner with sister", "quote": "raat 7 baje sister ke saath dinner hai", "direction": "outbound"},
                ],
                "notes": [],
            },
            _gate("hard", 0.93, 0.05, 0.02),
        )
        by_title = {c["title"]: c["due_iso"] for c in res["commitments"]}
        self.assertTrue(by_title["Electricity bill"].endswith("T10:00:00+05:30"))
        self.assertTrue(by_title["Dinner with sister"].endswith("T19:00:00+05:30"))

    def test_prism_safety_net_recovers_missed_commitment_from_105b(self) -> None:
        recovered_items = [
            {"title": "Call Abhinav", "quote": "Abhinav ko call karna hai 4 PM", "direction": "outbound", "due_iso": "2026-12-28T16:00:00+05:30"}
        ]
        with patch("backend.services.pipeline.force_extract_commitments", return_value=recovered_items) as mock_rec:
            res = self._run(
                "Abhinav ko call karna hai 4 PM",
                {"conversation_type": "chatter", "items": [], "notes": []},
                _gate("hard", 0.88, 0.08, 0.04),
            )
        mock_rec.assert_called_once()
        self.assertEqual(len(res["commitments"]), 1)
        self.assertEqual(res["commitments"][0]["title"], "Call Abhinav")

    def test_force_extract_not_called_when_hard_score_low(self) -> None:
        with patch("backend.services.pipeline.force_extract_commitments") as mock_rec:
            self._run(
                "just chatting about cricket",
                {"conversation_type": "chatter", "items": [], "notes": []},
                _gate("filler", 0.12, 0.18, 0.70),
            )
        mock_rec.assert_not_called()

    def test_update_merge_promotes_soft_maybe_to_scheduled_with_cowork(self) -> None:
        self._run(
            "Rent bhejna hai",
            {
                "conversation_type": "commitment",
                "items": [{"title": "Send rent", "quote": "Rent bhejna hai", "direction": "outbound"}],
                "notes": [],
            },
            _gate("soft", 0.55, 0.35, 0.10),
        )
        c1 = self.db.query(Commitment).first()
        self.assertEqual(c1.status, "soft_maybe")
        self._run(
            "6 baje tak Rohan ko rent bhej dunga",
            {
                "conversation_type": "commitment",
                "items": [
                    {
                        "title": "Send rent to Rohan",
                        "quote": "6 baje tak Rohan ko rent bhej dunga",
                        "direction": "outbound",
                        "counterparty": "Rohan",
                        "matched_existing_id": c1.id,
                        "is_update": True,
                        "due_iso": "2026-12-28T18:00:00+05:30",
                    }
                ],
                "notes": [],
            },
            _gate("hard", 0.94, 0.04, 0.02),
        )
        self.db.refresh(c1)
        self.assertEqual(c1.status, "scheduled")
        self.assertEqual(c1.counterparty, "Rohan")
        self.assertIsNotNone(c1.cowork_draft_text)

    def test_reschedule_high_risk_loop_triggers_circuit_breaker(self) -> None:
        self._run(
            "Organize photos",
            {
                "conversation_type": "commitment",
                "items": [{"title": "Organize photos", "quote": "Organize photos", "direction": "outbound", "due_iso": "2026-12-28T18:00:00+05:30"}],
                "notes": [],
            },
            _gate("hard", 0.90, 0.06, 0.04),
        )
        c1 = self.db.query(Commitment).first()
        c1.deferral_count = 1
        self.db.commit()
        with patch(
            "backend.services.pipeline.evaluate_deferral_risk",
            return_value={"procrastination_loop": 0.92, "legitimate_reschedule": 0.08, "trigger_circuit_breaker": True},
        ):
            res2 = self._run(
                "kal kar lunga photos mood nahi hai",
                {
                    "conversation_type": "commitment",
                    "items": [
                        {
                            "title": "Organize photos",
                            "quote": "kal kar lunga photos mood nahi hai",
                            "direction": "outbound",
                            "matched_existing_id": c1.id,
                            "is_reschedule": True,
                        }
                    ],
                    "notes": [],
                },
                _gate("hard", 0.85, 0.10, 0.05),
            )
        self.assertIn("CIRCUIT_BREAKER_TRIGGERED", [e["type"] for e in res2["events_emitted"]])
        self.db.refresh(c1)
        self.assertEqual(c1.status, "circuit_broken")

    def test_unsolicited_clarification_ignored_on_ambient_mic(self) -> None:
        with patch("backend.services.pipeline.force_extract_commitments", return_value=[]):
            res = self._run(
                "kal dekhte hain kuch",
                {"conversation_type": "chatter", "items": [], "notes": [], "clarification_question": "Kab aur kaha?"},
                _gate("soft", 0.30, 0.40, 0.30),
                source_type="ambient_mic",
            )
        self.assertIsNone(res["assistant_reply"])

    def test_manual_text_clarification_returns_spoken_reply(self) -> None:
        with patch("backend.services.pipeline.force_extract_commitments", return_value=[]):
            res = self._run(
                "meet Rohan",
                {"conversation_type": "chatter", "items": [], "notes": [], "clarification_question": "What time tomorrow?"},
                _gate("soft", 0.30, 0.40, 0.30),
                source_type="manual_text",
            )
        self.assertEqual(res["assistant_reply"]["answer"], "What time tomorrow?")

    def test_recent_context_passed_only_when_recent(self) -> None:
        self._run(
            "Old message",
            {"conversation_type": "chatter", "items": [], "notes": []},
            _gate("filler", 0.0, 0.0, 1.0),
        )
        captured = {}

        def spy(text, now_iso, open_dicts, recent_context=""):
            captured["ctx"] = recent_context
            return {"conversation_type": "chatter", "items": [], "notes": []}

        with patch("backend.services.pipeline.extract_commitments", side_effect=spy), patch(
            "backend.services.pipeline.evaluate_sincerity", return_value=_gate("filler", 0.0, 0.0, 1.0)
        ), patch("backend.services.pipeline.force_extract_commitments", return_value=[]):
            process_utterance(self.db, "Follow up message", use_recent_context=True)
        self.assertIn("Old message", captured["ctx"])

    def test_use_recent_context_false_skips_prior_turns(self) -> None:
        self._run(
            "Should not leak",
            {"conversation_type": "chatter", "items": [], "notes": []},
            _gate("filler", 0.0, 0.0, 1.0),
        )
        captured = {}

        def spy(text, now_iso, open_dicts, recent_context=""):
            captured["ctx"] = recent_context
            return {"conversation_type": "chatter", "items": [], "notes": []}

        with patch("backend.services.pipeline.extract_commitments", side_effect=spy), patch(
            "backend.services.pipeline.evaluate_sincerity", return_value=_gate("filler", 0.0, 0.0, 1.0)
        ), patch("backend.services.pipeline.force_extract_commitments", return_value=[]):
            process_utterance(self.db, "Fresh email scan", use_recent_context=False)
        self.assertEqual(captured["ctx"], "")

    def test_collision_does_not_speak_aloud_when_unaddressed_ambient(self) -> None:
        self._run(
            "Class at 10 AM",
            {
                "conversation_type": "commitment",
                "items": [{"title": "Physics class", "quote": "Class at 10 AM", "direction": "outbound", "due_iso": "2026-12-28T10:00:00+05:30"}],
                "notes": [],
            },
            _gate("hard", 0.95, 0.03, 0.02),
        )
        res2 = self._run(
            "Bill at 10:15 AM",
            {
                "conversation_type": "commitment",
                "items": [{"title": "Gas bill", "quote": "Bill at 10:15 AM", "direction": "outbound", "due_iso": "2026-12-28T10:15:00+05:30"}],
                "notes": [],
            },
            _gate("hard", 0.95, 0.03, 0.02),
            source_type="ambient_mic",
        )
        col = [e for e in res2["events_emitted"] if e["type"] == "COLLISION_DETECTED"][0]
        self.assertIsNone(col["audio_base64"])

    def test_collision_speaks_aloud_when_manual_text(self) -> None:
        self._run(
            "Class at 10 AM",
            {
                "conversation_type": "commitment",
                "items": [{"title": "Physics class", "quote": "Class at 10 AM", "direction": "outbound", "due_iso": "2026-12-28T10:00:00+05:30"}],
                "notes": [],
            },
            _gate("hard", 0.95, 0.03, 0.02),
        )
        res2 = self._run(
            "Bill at 10:15 AM",
            {
                "conversation_type": "commitment",
                "items": [{"title": "Gas bill", "quote": "Bill at 10:15 AM", "direction": "outbound", "due_iso": "2026-12-28T10:15:00+05:30"}],
                "notes": [],
            },
            _gate("hard", 0.95, 0.03, 0.02),
            source_type="manual_text",
        )
        col = [e for e in res2["events_emitted"] if e["type"] == "COLLISION_DETECTED"][0]
        self.assertEqual(col["audio_base64"], "AAAA")

    def test_empty_transcript_handled_without_crash(self) -> None:
        with patch("backend.services.pipeline.force_extract_commitments", return_value=[]):
            res = self._run("   ", {"conversation_type": "chatter", "items": [], "notes": []}, _gate("filler", 0.0, 0.0, 1.0))
        self.assertEqual(res["commitments"], [])

    def test_invalid_direction_defaults_to_outbound(self) -> None:
        res = self._run(
            "Send report tomorrow",
            {
                "conversation_type": "commitment",
                "items": [{"title": "Send report", "quote": "Send report tomorrow", "direction": "sideways"}],
                "notes": [],
            },
            _gate("hard", 0.91, 0.05, 0.04),
        )
        self.assertEqual(res["commitments"][0]["direction"], "outbound")

    def test_document_ai_source_preserves_stt_engine_label(self) -> None:
        res = self._run(
            "Submit capstone report by Friday 5 PM",
            {
                "conversation_type": "commitment",
                "items": [{"title": "Submit capstone report", "quote": "Submit capstone report by Friday 5 PM", "direction": "outbound"}],
                "notes": [],
            },
            _gate("hard", 0.96, 0.02, 0.02),
            source_type="document_ai",
            stt_engine="document_ai",
        )
        self.assertEqual(res["utterance"]["stt_engine"], "document_ai")
        self.assertEqual(res["utterance"]["source_type"], "document_ai")


if __name__ == "__main__":
    unittest.main()
