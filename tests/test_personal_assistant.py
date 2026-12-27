from __future__ import annotations

import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import init_db
from backend.main import app
from backend.services.assistant_actions import (
    _build_universal_deep_links,
    detect_direct_command,
    find_contact,
    is_schedule_question,
    upsert_contact,
)
from backend.services.conversation_memory import clear_session_memory, get_pending_slot
from backend.services.stt_service import _extract_transcript


class TestPersonalAssistantFixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._prev_brain = os.environ.get("PAKKA_DISABLE_BRAIN")
        os.environ["PAKKA_DISABLE_BRAIN"] = "1"
        init_db()

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._prev_brain is None:
            os.environ.pop("PAKKA_DISABLE_BRAIN", None)
        else:
            os.environ["PAKKA_DISABLE_BRAIN"] = cls._prev_brain

    def setUp(self) -> None:
        self.client = TestClient(app)
        self.hdr = {"X-Pakka-Session": "pa_test_session_01"}
        clear_session_memory("pa_test_session_01")
        self.client.post("/api/session/reset", headers=self.hdr)

    def tearDown(self) -> None:
        clear_session_memory("pa_test_session_01")
        self.client.post("/api/session/reset", headers=self.hdr)

    def test_stt_extract_transcript_never_leaks_request_id_repr(self) -> None:
        empty_obj = SimpleNamespace(transcript="", request_id="20261227_abc")
        self.assertEqual(_extract_transcript(empty_obj), "")
        self.assertEqual(_extract_transcript("request_id='20261227_abc' transcript=''"), "")
        self.assertEqual(_extract_transcript(SimpleNamespace(transcript="Call Mamma")), "Call Mamma")

    def test_real_user_hindi_questions_all_route_to_schedule_qa(self) -> None:
        for q in (
            "अरे शाम को क्या काम है मेरा यार?",
            "Next मेरा क्या काम है?",
            "Next कौन सा काम है मेरा?",
            "calendar में क्या है मेरा next काम?",
            "What is upcoming?",
            "mera next kaam kya hai",
            "shaam ko kya kaam hai",
        ):
            with self.subTest(q=q):
                self.assertTrue(is_schedule_question(q), f"Missed schedule question: {q}")

    def test_direct_command_call_mamma_vs_future_promise(self) -> None:
        c1 = detect_direct_command("Call Mamma.")
        self.assertIsNotNone(c1)
        self.assertEqual(c1["intent"], "call")

        c2 = detect_direct_command("call mamam")
        self.assertEqual(c2["intent"], "call")

        c3 = detect_direct_command("मम्मी को कॉल करो")
        self.assertEqual(c3["intent"], "call")

        # Future-tense promise MUST NOT trigger an immediate dial!
        self.assertIsNone(detect_direct_command("Call करूँगा मम्मी को।"))
        self.assertIsNone(detect_direct_command("Kal shaam 6 baje Rohan ko call karunga"))

    def test_direct_command_message_note_and_search(self) -> None:
        msg = detect_direct_command("WhatsApp Rohan I will be 10 min late")
        self.assertEqual(msg["intent"], "message")
        self.assertEqual(msg["target"].lower(), "rohan")

        note = detect_direct_command("Note down gate code is 4419")
        self.assertEqual(note["intent"], "save_note")
        self.assertIn("4419", note["content"])

        srch = detect_direct_command("Search passport renewal documents")
        self.assertEqual(srch["intent"], "search")

    def test_contacts_alias_matching_and_call_action_flow(self) -> None:
        # 1. Before saving contact -> returns missing_contact prompt
        with patch("backend.services.assistant_actions.synthesize_speech", return_value={"audio_base64": None, "format": "mp3"}):
            r1 = self.client.post("/api/ingest-text", headers=self.hdr, json={"text": "Call Mamma."}).json()
        self.assertEqual(r1["assistant_reply"]["intent"], "call")
        self.assertIsNotNone(r1["assistant_reply"]["missing_contact"])

        # 2. Save Mamma once via API
        saved = self.client.post(
            "/api/contacts",
            headers=self.hdr,
            json={"name": "Mamma", "phone": "+919876543210", "relation": "family"},
        )
        self.assertEqual(saved.status_code, 200)
        cid = saved.json()["id"]

        # 3. Ask using alternate spelling "call mumma" or "call mamam" -> resolves exact tel: link!
        with patch("backend.services.assistant_actions.synthesize_speech", return_value={"audio_base64": None, "format": "mp3"}):
            for phrase in ("call mumma", "call mamam", "मम्मी को कॉल करो"):
                r2 = self.client.post("/api/ingest-text", headers=self.hdr, json={"text": phrase}).json()
                acts = r2["assistant_reply"]["actions"]
                self.assertTrue(any(a["type"] == "call" and a["url"] == "tel:+919876543210" for a in acts), phrase)
                self.assertTrue(any(a["type"] == "whatsapp" and "919876543210" in a["url"] for a in acts), phrase)

        # 4. Delete contact cleanly
        self.assertEqual(self.client.delete(f"/api/contacts/{cid}", headers=self.hdr).status_code, 200)

    def test_empty_request_id_text_is_ignored_cleanly(self) -> None:
        r = self.client.post(
            "/api/ingest-text",
            headers=self.hdr,
            json={"text": "request_id='20261227_xyz' transcript=''"},
        ).json()
        self.assertTrue(r.get("ignored"))
        self.assertIsNone(r.get("utterance"))

    def test_save_note_command_deduplicates_repeat_notes(self) -> None:
        with patch("backend.services.assistant_actions.synthesize_speech", return_value={"audio_base64": None, "format": "mp3"}):
            for _ in range(3):
                self.client.post("/api/ingest-text", headers=self.hdr, json={"text": "Note down gate code is 4419"})
        notes = self.client.get("/api/notes", headers=self.hdr).json()["notes"]
        self.assertEqual(len(notes), 1)

    def test_universal_agent_detects_real_world_queries_without_hijacking_promises(self) -> None:
        cases = [
            ("Find movie timings for Pushpa 2", "movie_timings"),
            ("Interstellar ke show timings batao", "movie_timings"),
            ("Tell me where to watch Avengers Doomsday.", "movie_timings"),
            ("where to watch Avengers Doomsday", "movie_timings"),
            ("आज Avengers Doomsday का कौन सा show है available?", "movie_timings"),
            ("आज Avengers Day का कौन सा show है available?", "movie_timings"),
            ("weather in Bangalore", "weather"),
            ("next train from Delhi to Mumbai", "trains"),
            ("best laptop under 50000", "shopping"),
            ("restaurants near Indiranagar", "nearby_places"),
            ("latest IPL score today", "sports"),
            ("how to renew passport online", "universal_agent"),
        ]
        for phrase, expected_cat in cases:
            with self.subTest(phrase=phrase):
                cmd = detect_direct_command(phrase)
                self.assertIsNotNone(cmd, f"Missed universal command: {phrase}")
                self.assertEqual(cmd["intent"], "universal")
                self.assertEqual(cmd["category"], expected_cat)

        # Future promises & interview prep doc requests must NOT be hijacked!
        for non_universal in (
            "Tomorrow at 6 PM watch movie with Rohan",
            "Kal shaam 6 baje train pakadni hai",
            "Kal 7 baje dinner karunga",
            "Prepare an interview prep doc for my Razorpay Backend Intern interview",
        ):
            with self.subTest(non_universal=non_universal):
                self.assertIsNone(detect_direct_command(non_universal), f"Should NOT hijack: {non_universal}")

    def test_universal_deep_links_india_first(self) -> None:
        movie_links = _build_universal_deep_links("Find movie timings for Pushpa 2 today", "movie_timings")
        urls = [lk["url"] for lk in movie_links]
        self.assertTrue(any("bookmyshow.com" in u for u in urls))
        self.assertTrue(any("showtimes" in u and "google.com" in u for u in urls))

        train_links = _build_universal_deep_links("next train from Delhi to Mumbai", "trains")
        self.assertTrue(any("irctc.co.in" in lk["url"] for lk in train_links))

        shop_links = _build_universal_deep_links("best laptop under 50000", "shopping")
        self.assertTrue(any("amazon.in" in lk["url"] for lk in shop_links))
        self.assertTrue(any("flipkart.com" in lk["url"] for lk in shop_links))

    def test_universal_agent_end_to_end_grounded_reply(self) -> None:
        fake_hits = [
            {
                "label": "Interstellar re-release returns to IMAX cinemas in India",
                "url": "https://example.com/interstellar-imax",
                "snippet": "IMAX screenings open across major Indian metros this weekend.",
            }
        ]
        with (
            patch("backend.services.assistant_actions._search_web_snippets", return_value=fake_hits),
            patch(
                "backend.services.assistant_actions._synthesize_universal_answer",
                return_value={
                    "answer": "Interstellar is back in select IMAX cinemas — tap BookMyShow or Google Showtimes below for live timings!",
                    "tips": ["Check BookMyShow for exact seat availability.", "Filter by IMAX / 2D format."],
                },
            ),
            patch("backend.services.assistant_actions.synthesize_speech", return_value={"audio_base64": None, "format": "mp3"}),
        ):
            res = self.client.post(
                "/api/ingest-text",
                headers=self.hdr,
                json={"text": "Find movie timings for Interstellar today"},
            ).json()

        reply = res["assistant_reply"]
        self.assertEqual(reply["intent"], "universal")
        self.assertEqual(reply["research_pack"]["category"], "movie_timings")
        self.assertEqual(reply["research_pack"]["web_sources_count"], 1)
        self.assertTrue(any("bookmyshow.com" in a["url"] for a in reply["actions"]))
        self.assertTrue(any("example.com/interstellar-imax" in a["url"] for a in reply["actions"]))
        self.assertEqual(res["commitments"], [])

    def test_smooth_followup_phone_and_city_conversation(self) -> None:
        # 1. "Call Mamma" (no phone yet) -> sets phone slot -> next turn "9876543210" saves & dials immediately!
        with patch("backend.services.assistant_actions.synthesize_speech", return_value={"audio_base64": "AAA", "format": "mp3"}):
            r1 = self.client.post("/api/ingest-text", headers=self.hdr, json={"text": "Call Mamma"}).json()
            self.assertIsNotNone(r1["assistant_reply"]["missing_contact"])
            self.assertIsNotNone(get_pending_slot("pa_test_session_01"))
            self.assertEqual(get_pending_slot("pa_test_session_01")["slot_type"], "phone")

            r2 = self.client.post("/api/ingest-text", headers=self.hdr, json={"text": "9876543210"}).json()
            self.assertEqual(r2["assistant_reply"]["intent"], "call")
            self.assertTrue(any(a["type"] == "call" and "9876543210" in a["url"] for a in r2["assistant_reply"]["actions"]))
            self.assertIsNone(get_pending_slot("pa_test_session_01"))

        # 2. Movie timings without city -> sets city slot -> next turn "Bangalore" narrows down immediately!
        with (
            patch("backend.services.assistant_actions._search_web_snippets", return_value=[]),
            patch(
                "backend.services.assistant_actions._synthesize_universal_answer",
                return_value={"answer": "Checking Avengers Doomsday showtimes.", "tips": ["Tap BookMyShow."]},
            ),
            patch("backend.services.assistant_actions.synthesize_speech", return_value={"audio_base64": "BBB", "format": "mp3"}),
        ):
            m1 = self.client.post(
                "/api/ingest-text",
                headers=self.hdr,
                json={"text": "Find movie timings for Avengers Doomsday"},
            ).json()
            self.assertIn("city", m1["assistant_reply"]["answer"].lower())
            self.assertEqual(get_pending_slot("pa_test_session_01")["slot_type"], "city")

            m2 = self.client.post("/api/ingest-text", headers=self.hdr, json={"text": "Bangalore"}).json()
            self.assertEqual(m2["assistant_reply"]["intent"], "universal")
            self.assertEqual(m2["assistant_reply"]["research_pack"]["category"], "movie_timings")
            self.assertIn("Bangalore", m2["assistant_reply"]["question"])
            self.assertIsNone(get_pending_slot("pa_test_session_01"))

        # 3. Verify passive chatter does NOT swallow a pending city slot!
        with (
            patch("backend.services.assistant_actions._search_web_snippets", return_value=[]),
            patch(
                "backend.services.assistant_actions._synthesize_universal_answer",
                return_value={"answer": "Checking weather.", "tips": ["Check link."]},
            ),
            patch("backend.services.assistant_actions.synthesize_speech", return_value={"audio_base64": "CCC", "format": "mp3"}),
        ):
            self.client.post("/api/ingest-text", headers=self.hdr, json={"text": "weather forecast today"})
            self.assertEqual(get_pending_slot("pa_test_session_01")["slot_type"], "city")
            # Long sibling chatter should NOT be treated as a city
            with (
                patch("backend.services.pipeline.extract_commitments", return_value={"conversation_type": "chatter", "items": [], "notes": []}),
                patch("backend.services.pipeline.evaluate_sincerity", return_value={"classification": "filler", "status": "filler_dropped", "scores": {"hard": 0.02, "soft": 0.08, "filler": 0.90}, "sincerity_prob": 0.02}),
            ):
                self.client.post(
                    "/api/ingest-text",
                    headers=self.hdr,
                    json={"text": "arre yaar aaj lunch mein bahut mazaa aaya tha ghar pe"},
                )
            self.assertIsNotNone(get_pending_slot("pa_test_session_01"))

    def test_real_conversation_flights_tickets_and_mark_done(self) -> None:
        # 1. Hindi/Hinglish flight cost MUST hit Universal Agent (flights), never schedule QA!
        for q in (
            "दिल्ली से Bangalore के flight ticket का कितना cost है?",
            "Delhi to Bangalore flight ticket cost",
            "आज ये बताओ Noida में Rangers Doon State के कोई tickets available है?",
        ):
            with self.subTest(q=q):
                cmd = detect_direct_command(q)
                self.assertIsNotNone(cmd, f"Missed command: {q}")
                self.assertEqual(cmd["intent"], "universal")

        self.assertEqual(
            detect_direct_command("दिल्ली से Bangalore के flight ticket का कितना cost है?")["category"],
            "flights",
        )
        self.assertFalse(is_schedule_question("दिल्ली से Bangalore के flight ticket का कितना cost है?"))
        self.assertTrue(is_schedule_question("मुझे अब क्या करना है? Next plan क्या काम है आज?"))

        # 2. Completion detection ("I've done X" / Hindi "खत्म कर दिया") vs future promise
        for done_phrase in (
            "I finished calling Mamma",
            "I've done my resume update",
            "चलो मैंने आज go out ख़त्म कर दिया था और mother to returning भी ख़त्म कर दिया था तो उसको check कर लो।",
            "तो आज मैंने अपना schedule में मम्मी को call कर दिया था 12:30 बजे, तो ये सब check कर दो कि मैंने कर दिया है।",
        ):
            with self.subTest(done_phrase=done_phrase):
                cmd = detect_direct_command(done_phrase)
                self.assertIsNotNone(cmd, f"Missed mark_done: {done_phrase}")
                self.assertEqual(cmd["intent"], "mark_done")

        self.assertIsNone(detect_direct_command("Kal main assignment complete karunga"))

        # 3. End-to-end DB completion: seed 2 open commitments, say Hindi completion -> both marked completed!
        from backend.db import Commitment, SessionLocal, current_session_id, now_ist_iso
        tok = current_session_id.set("pa_test_session_01")
        db = SessionLocal()
        try:
            db.add(
                Commitment(
                    id="cmt_done_test_1",
                    session_id="pa_test_session_01",
                    title="Call Mamma",
                    direction="outbound",
                    counterparty="Mamma",
                    due_iso=now_ist_iso(),
                    status="scheduled",
                    sincerity_prob=0.95,
                    created_at=now_ist_iso(),
                )
            )
            db.add(
                Commitment(
                    id="cmt_done_test_2",
                    session_id="pa_test_session_01",
                    title="Pay landlord rent",
                    direction="outbound",
                    counterparty="Landlord",
                    due_iso=now_ist_iso(),
                    status="scheduled",
                    sincerity_prob=0.92,
                    created_at=now_ist_iso(),
                )
            )
            db.commit()
        finally:
            db.close()
            current_session_id.reset(tok)

        with patch("backend.services.assistant_actions.synthesize_speech", return_value={"audio_base64": None, "format": "mp3"}):
            res = self.client.post(
                "/api/ingest-text",
                headers=self.hdr,
                json={"text": "मैंने आज मम्मी को call कर दिया था, check कर दो।"},
            ).json()

        self.assertEqual(res["assistant_reply"]["intent"], "mark_done")
        done_ids = [c["id"] for c in res["assistant_reply"]["completed_commitments"]]
        self.assertIn("cmt_done_test_1", done_ids)
        self.assertNotIn("cmt_done_test_2", done_ids)
        self.assertTrue(any(e["type"] == "COMMITMENT_COMPLETED" for e in res["events_emitted"]))

    def test_universal_llm_passes_required_model_kwarg(self) -> None:
        from types import SimpleNamespace
        from backend.config import settings
        from backend.services.assistant_actions import _synthesize_universal_answer

        captured: dict = {}

        class FakeChat:
            def completions(self, **kwargs):
                captured.update(kwargs)
                return SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content='{"answer":"Tap Google Flights below.","tips":["Compare fares."]}'))]
                )

        fake_client = SimpleNamespace(chat=FakeChat())
        with (
            patch.object(settings, "sarvam_api_key", "fake-ci-key"),
            patch("backend.services.assistant_actions.get_sarvam_client", return_value=fake_client),
        ):
            out = _synthesize_universal_answer("Delhi to Bangalore flight cost", "flights", [], "hi-IN", "")

        self.assertEqual(captured.get("model"), settings.sarvam_llm_model)
        self.assertEqual(out["answer"], "Tap Google Flights below.")

    def test_time_range_duration_and_same_title_collapse(self) -> None:
        from backend.services.pipeline import _collapse_same_title_range_items, _detect_collision, resolve_time_range

        # 1. Hindi & English range parsing ("11 to 2" -> 11:00 to 14:00, 180 min)
        s1, e1, d1 = resolve_time_range(
            "अच्छा हाँ, कल याद रखना मुझे 11 बजे निकलना है अपनी shopping के लिए। 11 से 2 बजे तक मैं वहीं पे रहूँगी।",
            "2026-12-27T19:00:00+05:30",
            "2026-12-28T11:00:00+05:30",
        )
        self.assertEqual(s1, "2026-12-28T11:00:00+05:30")
        self.assertEqual(e1, "2026-12-28T14:00:00+05:30")
        self.assertEqual(d1, 180)

        s2, e2, d2 = resolve_time_range("I will remain in shopping from 11 to 2", "2026-12-27T19:00:00+05:30", None)
        self.assertEqual(s2, "2026-12-27T11:00:00+05:30")
        self.assertEqual(e2, "2026-12-27T14:00:00+05:30")
        self.assertEqual(d2, 180)

        # 2. Collapse LLM-split duplicate Shopping cards (11:00 + 14:00) into ONE 3-hour block!
        split = [
            {"title": "Shopping", "due_iso": "2026-12-28T11:00:00+05:30", "quote": "11 baje shopping"},
            {"title": "Shopping", "due_iso": "2026-12-28T14:00:00+05:30", "quote": "2 baje tak"},
        ]
        collapsed = _collapse_same_title_range_items(split, "11 से 2 बजे तक shopping")
        self.assertEqual(len(collapsed), 1)
        self.assertEqual(collapsed[0]["due_iso"], "2026-12-28T11:00:00+05:30")
        self.assertEqual(collapsed[0]["end_iso"], "2026-12-28T14:00:00+05:30")
        self.assertEqual(collapsed[0]["duration_minutes"], 180)

        # 3. True interval overlap: 12:30 PM Dentist MUST collide with 11 AM–2 PM Shopping!
        from backend.db import Commitment, SessionLocal, current_session_id, now_ist_iso
        tok = current_session_id.set("pa_test_session_01")
        db = SessionLocal()
        try:
            db.add(
                Commitment(
                    id="cmt_shop_3h",
                    session_id="pa_test_session_01",
                    title="Shopping",
                    direction="outbound",
                    due_iso="2026-12-28T11:00:00+05:30",
                    end_iso="2026-12-28T14:00:00+05:30",
                    duration_minutes=180,
                    status="scheduled",
                    sincerity_prob=0.95,
                    created_at=now_ist_iso(),
                )
            )
            db.commit()
            self.assertEqual(_detect_collision(db, "2026-12-28T12:30:00+05:30", duration_minutes=60), "cmt_shop_3h")
            self.assertIsNone(_detect_collision(db, "2026-12-28T14:30:00+05:30", duration_minutes=60))
        finally:
            db.close()
            current_session_id.reset(tok)


if __name__ == "__main__":
    unittest.main()
