from __future__ import annotations

import io
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.db import Commitment, init_db
from backend.main import app
from backend.services.game_changers import (
    _classify_excuse,
    _time_bucket,
    evaluate_proof_match,
)


class TestGameChangersOffline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db()

    def setUp(self) -> None:
        self.client = TestClient(app)
        self.hdr = {"X-Pakka-Session": "gc_test_session_01"}
        self.client.post("/api/session/reset", headers=self.hdr)

    def tearDown(self) -> None:
        self.client.post("/api/session/reset", headers=self.hdr)

    def test_excuse_classifier_and_time_buckets(self) -> None:
        self.assertEqual(_classify_excuse("mood nahi hai aaj")[0], "mood_fatigue")
        self.assertEqual(_classify_excuse("kal dekhunga bhai")[0], "tomorrow_kick")
        self.assertEqual(_classify_excuse("traffic bahut tha")[0], "external_busy")
        self.assertEqual(_classify_excuse("not perfect yet")[0], "perfectionism")
        self.assertEqual(_classify_excuse("random")[0], "vague_delay")

        self.assertEqual(_time_bucket("2026-12-27T09:00:00+05:30"), "morning")
        self.assertEqual(_time_bucket("2026-12-27T14:00:00+05:30"), "afternoon")
        self.assertEqual(_time_bucket("2026-12-27T18:00:00+05:30"), "evening")
        self.assertEqual(_time_bucket("2026-12-27T21:30:00+05:30"), "night")
        self.assertEqual(_time_bucket(None), "anytime")

    def test_trust_memory_and_excuses_mirror_populated_by_instant_demo(self) -> None:
        self.client.post("/api/demo/instant", headers=self.hdr, json={"reset_first": True})
        trust = self.client.get("/api/trust-memory", headers=self.hdr)
        self.assertEqual(trust.status_code, 200)
        tb = trust.json()
        self.assertIn("self_promise_score", tb)
        names = {p["counterparty"] for p in tb["counterparties"]}
        self.assertIn("Rohan", names)
        self.assertIn("Mom", names)

        mirror = self.client.get("/api/excuses-mirror", headers=self.hdr)
        self.assertEqual(mirror.status_code, 200)
        mb = mirror.json()
        self.assertGreaterEqual(mb["total_excuses"], 2)
        self.assertTrue(mb["patterns"])

    def test_defer_records_reason_into_excuses_mirror(self) -> None:
        self.client.post("/api/demo/instant", headers=self.hdr, json={"reset_first": True})
        ledger = self.client.get("/api/ledger", headers=self.hdr).json()
        unprotected = next(c for c in ledger["outbound"] if "screenshots" in c["title"].lower())
        fake_risk = {
            "procrastination_loop": 0.42,
            "legitimate_reschedule": 0.58,
            "trigger_circuit_breaker": False,
            "engine": "mock-prism",
        }
        with patch("backend.main.evaluate_deferral_risk", return_value=fake_risk):
            r = self.client.post(
                f"/api/commitments/{unprotected['id']}/defer",
                headers=self.hdr,
                json={"reason": "traffic mein stuck tha"},
            )
        self.assertEqual(r.status_code, 200)
        mirror = self.client.get("/api/excuses-mirror", headers=self.hdr).json()
        reasons = [x["reason"] for x in mirror["recent"]]
        self.assertIn("traffic mein stuck tha", reasons)

    def test_morning_three_promise_cap_triage_keeps_top_three_and_moves_rest(self) -> None:
        self.client.post("/api/demo/instant", headers=self.hdr, json={"reset_first": True})
        tr = self.client.get("/api/triage/morning?cap=3", headers=self.hdr).json()
        self.assertTrue(tr["needs_triage"])
        self.assertGreater(tr["today_count"], 3)

        keep = tr["suggested_keep_ids"][:3]
        applied = self.client.post(
            "/api/triage/apply",
            headers=self.hdr,
            json={"keep_ids": keep, "overflow_mode": "parking_lot"},
        ).json()
        self.assertEqual(applied["kept_count"], 3)
        self.assertGreaterEqual(applied["moved_count"], 1)

        after = self.client.get("/api/triage/morning?cap=3", headers=self.hdr).json()
        self.assertFalse(after["needs_triage"])

    def test_if_then_trigger_crud_and_fire(self) -> None:
        created = self.client.post(
            "/api/triggers",
            headers=self.hdr,
            json={"trigger_phrase": "Salary aate hi", "trigger_type": "salary", "action_text": "Pay rent"},
        )
        self.assertEqual(created.status_code, 200)
        rid = created.json()["id"]

        listed = self.client.get("/api/triggers", headers=self.hdr).json()["rules"]
        self.assertTrue(any(r["id"] == rid for r in listed))

        fired = self.client.post(f"/api/triggers/{rid}/fire", headers=self.hdr).json()
        self.assertTrue(fired["fired"])
        self.assertIn("wa.me", fired["whatsapp_url"])

        deleted = self.client.delete(f"/api/triggers/{rid}", headers=self.hdr)
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.delete(f"/api/triggers/{rid}", headers=self.hdr).status_code, 404)

    def test_gaps_now_returns_valid_structure(self) -> None:
        self.client.post("/api/demo/instant", headers=self.hdr, json={"reset_first": True})
        res = self.client.get("/api/gaps/now", headers=self.hdr)
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertIn("in_gap_now", body)
        self.assertIn("free_minutes", body)

    def test_accountability_ping_saves_friend_and_returns_wa_link(self) -> None:
        self.client.post("/api/demo/instant", headers=self.hdr, json={"reset_first": True})
        cid = self.client.get("/api/ledger", headers=self.hdr).json()["outbound"][0]["id"]
        with patch("backend.services.game_changers.translate_text", return_value={"translated_text": "Kabir bhai check karna"}):
            res = self.client.post(
                f"/api/commitments/{cid}/accountability-ping",
                headers=self.hdr,
                json={"friend_name": "Kabir", "language_code": "hi-IN"},
            )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["friend_name"], "Kabir")
        self.assertTrue(body["whatsapp_url"].startswith("https://wa.me/?text="))
        self.assertEqual(body["commitment"]["accountability_friend"], "Kabir")

    def test_voice_note_followup_returns_mp3_and_filename(self) -> None:
        self.client.post("/api/demo/instant", headers=self.hdr, json={"reset_first": True})
        cid = self.client.get("/api/ledger", headers=self.hdr).json()["inbound"][0]["id"]
        with patch(
            "backend.services.game_changers.translate_text",
            return_value={"translated_text": "பில் ரசீது அனுப்பவும்", "integrity_ok": True, "warnings": []},
        ), patch(
            "backend.services.game_changers.synthesize_speech",
            return_value={"audio_base64": "AAAA", "format": "mp3"},
        ):
            res = self.client.post(
                f"/api/commitments/{cid}/voice-note",
                headers=self.hdr,
                json={"target_language_code": "ta-IN"},
            )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["audio_base64"], "AAAA")
        self.assertTrue(body["filename"].endswith(".mp3"))

    def test_proof_verify_completes_commitment_when_prism_matches(self) -> None:
        self.client.post("/api/demo/instant", headers=self.hdr, json={"reset_first": True})
        cid = self.client.get("/api/ledger", headers=self.hdr).json()["outbound"][0]["id"]
        with patch(
            "backend.services.game_changers.parse_document_bytes",
            return_value={"text": "BESCOM Payment Successful Rs 2,450 UTR 991234"},
        ), patch(
            "backend.services.game_changers.evaluate_proof_match",
            return_value={"verified": True, "confidence": 0.93, "verdict": "valid_proof", "summary": "Verified BESCOM receipt"},
        ):
            res = self.client.post(
                f"/api/commitments/{cid}/verify-proof",
                headers=self.hdr,
                files={"file": ("receipt.png", io.BytesIO(b"fake-png"), "image/png")},
                data={"language_code": "en-IN"},
            )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["verified"])
        self.assertEqual(body["commitment"]["status"], "completed")
        self.assertTrue(body["commitment"]["proof_verified"])

    def test_evaluate_proof_match_handles_empty_text_and_prism_response(self) -> None:
        empty = evaluate_proof_match("Pay bill", "BESCOM", "")
        self.assertFalse(empty["verified"])

        fake_client = SimpleNamespace(
            decisions=SimpleNamespace(
                create=lambda **_kw: SimpleNamespace(
                    answers={
                        "proof_match": SimpleNamespace(
                            probabilities={"valid_proof": 0.89, "partial_or_unclear": 0.08, "unrelated": 0.03}
                        )
                    }
                )
            )
        )
        with patch("backend.services.game_changers.get_sarvam_client", return_value=fake_client), patch(
            "backend.services.game_changers.log_telemetry"
        ):
            ok = evaluate_proof_match("Pay BESCOM bill", "BESCOM", "Payment Success Rs 2450")
        self.assertTrue(ok["verified"])
        self.assertEqual(ok["verdict"], "valid_proof")

    def test_body_double_checkin_endpoint_returns_audio_and_reply(self) -> None:
        self.client.post("/api/demo/instant", headers=self.hdr, json={"reset_first": True})
        cid = self.client.get("/api/ledger", headers=self.hdr).json()["outbound"][0]["id"]
        with patch(
            "backend.routers.game_changers.body_double_checkin",
            return_value={"reply_text": "Keep going!", "elapsed_seconds": 120, "audio_base64": "BBBB", "audio_format": "mp3"},
        ):
            res = self.client.post(
                f"/api/body-double/{cid}/checkin",
                headers=self.hdr,
                json={"elapsed_seconds": 120, "progress_note": "opened UPI app", "language_code": "hi-IN"},
            )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["reply_text"], "Keep going!")


if __name__ == "__main__":
    unittest.main()
