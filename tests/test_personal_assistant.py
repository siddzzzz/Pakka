from __future__ import annotations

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
        init_db()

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
            self.client.post(
                "/api/ingest-text",
                headers=self.hdr,
                json={"text": "arre yaar aaj lunch mein bahut mazaa aaya tha ghar pe"},
            )
            self.assertIsNotNone(get_pending_slot("pa_test_session_01"))


if __name__ == "__main__":
    unittest.main()
