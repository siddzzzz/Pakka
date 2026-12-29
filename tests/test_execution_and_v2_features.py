from __future__ import annotations

from datetime import timedelta
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.config import settings
from backend.db import init_db, now_ist
from backend.main import app
from backend.services.ics_sync import parse_ics_events
from backend.services.tool_forge import execute_custom_tool, upsert_custom_tool


class TestExecutionAndV2Features(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db()

    def setUp(self) -> None:
        self.sid = "exec_v2_test_session_01"
        self.client = TestClient(app)
        self.hdr = {"X-Pakka-Session": self.sid}
        self.client.post("/api/session/reset", headers=self.hdr)

    def tearDown(self) -> None:
        self.client.post("/api/session/reset", headers=self.hdr)

    def test_inline_crud_and_collision_updates(self) -> None:
        tmrw = (now_ist() + timedelta(days=1)).strftime("%Y-%m-%d")
        c1 = self.client.post(
            "/api/commitments",
            headers=self.hdr,
            json={"title": "Deep coding", "due_iso": f"{tmrw}T10:00:00+05:30", "duration_minutes": 120},
        ).json()["commitment"]
        self.assertEqual(c1["duration_minutes"], 120)
        self.assertTrue(c1["end_iso"].endswith("T12:00:00+05:30"))

        c2 = self.client.post(
            "/api/commitments",
            headers=self.hdr,
            json={"title": "Mentor call", "due_iso": f"{tmrw}T11:00:00+05:30", "duration_minutes": 30},
        ).json()["commitment"]
        self.assertEqual(c2["collision_with_id"], c1["id"])

        # Move Mentor call outside window -> collision clears!
        moved = self.client.patch(
            f"/api/commitments/{c2['id']}",
            headers=self.hdr,
            json={"due_iso": f"{tmrw}T14:00:00+05:30", "title": "Mentor call (moved)"},
        ).json()["commitment"]
        self.assertEqual(moved["title"], "Mentor call (moved)")
        self.assertIsNone(moved["collision_with_id"])

        # Delete returns snapshot for Undo
        deleted = self.client.delete(f"/api/commitments/{c1['id']}", headers=self.hdr).json()
        self.assertTrue(deleted["deleted"])
        self.assertEqual(deleted["snapshot"]["title"], "Deep coding")

    def test_decompose_and_subtask_toggle(self) -> None:
        c = self.client.post(
            "/api/commitments",
            headers=self.hdr,
            json={"title": "Prepare for Razorpay interview"},
        ).json()["commitment"]
        with patch.object(settings, "sarvam_api_key", ""):
            dec = self.client.post(f"/api/commitments/{c['id']}/decompose", headers=self.hdr, json={"language_code": "en-IN"}).json()
        self.assertGreaterEqual(len(dec["subtasks"]), 3)
        self.assertEqual(dec["progress_pct"], 0)

        step_id = dec["subtasks"][0]["id"]
        tog = self.client.patch(f"/api/commitments/{c['id']}/subtasks/{step_id}", headers=self.hdr).json()
        self.assertTrue(tog["subtasks"][0]["done"])
        self.assertGreater(tog["progress_pct"], 0)

    def test_all_four_procrastination_diagnoses(self) -> None:
        c = self.client.post(
            "/api/commitments",
            headers=self.hdr,
            json={"title": "Send pitch deck", "counterparty": "Rohan"},
        ).json()["commitment"]
        with patch.object(settings, "sarvam_api_key", ""):
            for blocker in ("too_big", "low_energy", "perfectionism", "waiting_on_other"):
                with self.subTest(blocker=blocker):
                    res = self.client.post(
                        f"/api/commitments/{c['id']}/diagnose",
                        headers=self.hdr,
                        json={"blocker": blocker, "language_code": "en-IN"},
                    ).json()
                    self.assertEqual(res["blocker"], blocker)
                    self.assertTrue(res["headline"])
                    if blocker == "too_big":
                        self.assertGreaterEqual(len(res["subtasks"]), 3)
                    elif blocker == "waiting_on_other":
                        self.assertIn("wa.me", res["whatsapp_url"])

    def test_recurring_habit_spawns_next_with_incremented_streak(self) -> None:
        tmrw = (now_ist() + timedelta(days=1)).strftime("%Y-%m-%d")
        c = self.client.post(
            "/api/commitments",
            headers=self.hdr,
            json={"title": "DSA daily", "due_iso": f"{tmrw}T09:00:00+05:30", "recurrence_rule": "daily"},
        ).json()["commitment"]
        done = self.client.post(f"/api/commitments/{c['id']}/complete", headers=self.hdr).json()
        self.assertEqual(done["status"], "completed")
        nxt = done.get("next_recurrence")
        self.assertIsNotNone(nxt)
        self.assertEqual(nxt["streak_count"], 1)
        self.assertEqual(nxt["recurrence_rule"], "daily")
        self.assertNotEqual(nxt["due_iso"][:10], c["due_iso"][:10])

    def test_chronotype_heatmap_and_procrastination_warning(self) -> None:
        # Load instant demo which seeds strong morning wins + 2 late-night deferrals!
        self.client.post("/api/demo/instant", headers=self.hdr, json={"reset_first": True})
        ch = self.client.get("/api/insights/chronotype", headers=self.hdr).json()
        self.assertEqual(ch["peak_bucket"], "morning")
        self.assertEqual(ch["danger_bucket"], "night")

        tmrw = (now_ist() + timedelta(days=1)).strftime("%Y-%m-%d")
        res = self.client.post(
            "/api/commitments",
            headers=self.hdr,
            json={"title": "Write report", "due_iso": f"{tmrw}T21:30:00+05:30"},
        ).json()
        warn = res.get("procrastination_warning")
        self.assertIsNotNone(warn)
        self.assertTrue(warn["warn"])
        self.assertEqual(warn["bucket"], "night")

    def test_ics_feed_parse_sync_dedup_and_collision(self) -> None:
        tmrw = (now_ist() + timedelta(days=1)).strftime("%Y%m%d")
        tmrw_iso = (now_ist() + timedelta(days=1)).strftime("%Y-%m-%d")
        self.client.post(
            "/api/commitments",
            headers=self.hdr,
            json={"title": "Focus block", "due_iso": f"{tmrw_iso}T10:00:00+05:30", "duration_minutes": 60},
        )
        ics = (
            "BEGIN:VCALENDAR\r\n"
            "BEGIN:VEVENT\r\n"
            "UID:evt-1@test\r\n"
            "SUMMARY:College Lecture\r\n"
            f"DTSTART:{tmrw}T103000\r\n"
            f"DTEND:{tmrw}T113000\r\n"
            "END:VEVENT\r\n"
            "END:VCALENDAR\r\n"
        )
        parsed = parse_ics_events(ics)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["duration_minutes"], 60)

        sync = self.client.post(
            "/api/calendar/feeds",
            headers=self.hdr,
            json={"name": "College", "ics_text": ics},
        ).json()
        self.assertEqual(sync["synced_count"], 1)
        self.assertEqual(sync["collisions_found"], 1)

        # Re-syncing same UID must dedup (no duplicate event!)
        fid = sync["feed"]["id"]
        self.client.post(f"/api/calendar/feeds/{fid}/sync", headers=self.hdr, json={"ics_text": ics})
        ledger = self.client.get("/api/ledger", headers=self.hdr).json()
        lectures = [x for x in ledger["inbound"] if x["title"] == "College Lecture"]
        self.assertEqual(len(lectures), 1)

    def test_bilateral_pact_public_view_never_leaks_private_data(self) -> None:
        self.client.post("/api/notes", headers=self.hdr)  # no-op check
        c = self.client.post(
            "/api/commitments",
            headers=self.hdr,
            json={"title": "Ship Pakka demo", "counterparty": "Judges"},
        ).json()["commitment"]
        pact = self.client.post(f"/api/commitments/{c['id']}/pact", headers=self.hdr, json={"base_url": "https://pakka-indol.vercel.app"}).json()
        code = pact["pact_code"]
        self.assertIn(f"?pact={code}", pact["share_url"])

        # Fetch from a COMPLETELY DIFFERENT session header (public view!)
        pub = self.client.get(f"/api/pacts/{code}", headers={"X-Pakka-Session": "other_browser_999"}).json()
        self.assertEqual(pub["title"], "Ship Pakka demo")
        self.assertNotIn("cowork_draft_text", pub)
        self.assertNotIn("notes", pub)

    def test_session_export_and_import_round_trip(self) -> None:
        self.client.post("/api/demo/instant", headers=self.hdr, json={"reset_first": True})
        bundle = self.client.get("/api/session/export", headers=self.hdr).json()
        self.assertGreaterEqual(len(bundle["commitments"]), 5)
        self.assertGreaterEqual(len(bundle["custom_tools"]), 3)

        self.client.post("/api/session/reset", headers=self.hdr)
        empty = self.client.get("/api/ledger", headers=self.hdr).json()
        self.assertEqual(len(empty["outbound"]), 0)

        imp = self.client.post("/api/session/import", headers=self.hdr, json={"bundle": bundle, "replace": True}).json()
        self.assertEqual(imp["imported"]["commitments"], len(bundle["commitments"]))
        self.assertEqual(imp["imported"]["custom_tools"], len(bundle["custom_tools"]))

    def test_tool_forge_v2_context_injection_and_on_defer_trigger(self) -> None:
        created = self.client.post(
            "/api/tools",
            headers=self.hdr,
            json={
                "name": "ctx_counter",
                "description": "Counts open tasks from safe read-only ctx",
                "tool_kind": "python_sandbox",
                "trigger_event": "on_defer",
                "code": (
                    "def run(args, ctx):\n"
                    "    return {'open_count': ctx.get('open_count', 0), 'reason': args.get('reason', '')}\n"
                ),
            },
        )
        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.json()["trigger_event"], "on_defer")

        c = self.client.post("/api/commitments", headers=self.hdr, json={"title": "Clean desk"}).json()["commitment"]
        run_res = self.client.post(f"/api/tools/{created.json()['id']}/run", headers=self.hdr, json={"args": {"reason": "manual"}}).json()
        self.assertEqual(run_res["result"]["open_count"], 1)

        fake_risk = {"procrastination_loop": 0.4, "legitimate_reschedule": 0.6, "trigger_circuit_breaker": False}
        with patch("backend.services.prism_service.evaluate_deferral_risk", return_value=fake_risk):
            def_res = self.client.post(
                f"/api/commitments/{c['id']}/defer",
                headers=self.hdr,
                json={"reason": "busy"},
            ).json()
        self.assertEqual(len(def_res["triggered_tools"]), 1)
        self.assertEqual(def_res["triggered_tools"][0]["result"]["reason"], "busy")

    def test_webhook_quick_capture(self) -> None:
        with (
            patch("backend.services.pipeline.extract_commitments", return_value={"conversation_type": "chatter", "items": [], "notes": []}),
            patch("backend.services.pipeline.evaluate_sincerity", return_value={"classification": "filler", "status": "filler_dropped", "scores": {"hard": 0.01, "soft": 0.05, "filler": 0.94}, "sincerity_prob": 0.01}),
            patch.object(settings, "sarvam_api_key", ""),
        ):
            r = self.client.post(
                "/api/webhook/quick-capture",
                json={"text": "haan yaar milte hain", "session_id": self.sid},
            )
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["ok"])


    def test_unified_reschedule_guard_across_calendar_defer_and_voice(self) -> None:
        from backend.db import Commitment, SessionLocal, current_session_id
        from backend.services.execution_engine import apply_reschedule_guard

        # 1. Non-protected task moved later via Calendar PATCH: 1st allowed, 2nd triggers circuit breaker
        c = self.client.post(
            "/api/commitments",
            headers=self.hdr,
            json={"title": "Clean study desk", "due_iso": "2026-12-28T10:00:00+05:30", "duration_minutes": 60},
        ).json()["commitment"]

        # Moving EARLIER does not count as a deferral
        earlier = self.client.patch(
            f"/api/commitments/{c['id']}",
            headers=self.hdr,
            json={"due_iso": "2026-12-28T09:00:00+05:30"},
        ).json()
        self.assertFalse(earlier.get("circuit_breaker_triggered"))
        self.assertEqual(earlier["commitment"]["deferral_count"], 0)

        # 1st move later: allowed, deferral_count increments to 1
        with patch(
            "backend.services.prism_service.evaluate_deferral_risk",
            return_value={"procrastination_loop": 0.35, "legitimate_reschedule": 0.65, "trigger_circuit_breaker": False},
        ):
            r1 = self.client.patch(
                f"/api/commitments/{c['id']}",
                headers=self.hdr,
                json={"due_iso": "2026-12-28T11:00:00+05:30"},
            ).json()
        self.assertFalse(r1.get("circuit_breaker_triggered"))
        self.assertEqual(r1["commitment"]["deferral_count"], 1)

        # 2nd move later: blocked with polite message, due_iso unchanged
        with patch(
            "backend.services.prism_service.evaluate_deferral_risk",
            return_value={"procrastination_loop": 0.85, "legitimate_reschedule": 0.15, "trigger_circuit_breaker": True},
        ):
            r2 = self.client.patch(
                f"/api/commitments/{c['id']}",
                headers=self.hdr,
                json={"due_iso": "2026-12-28T15:00:00+05:30"},
            ).json()
        self.assertTrue(r2["circuit_breaker_triggered"])
        self.assertEqual(r2["commitment"]["due_iso"], "2026-12-28T11:00:00+05:30")
        self.assertEqual(r2["commitment"]["status"], "circuit_broken")
        self.assertNotIn("yaar", (r2["message"] or "").lower())
        self.assertNotIn("karo", (r2["message"] or "").lower())

        # 2. Protected task blocked on 1st attempt by both guard helper (voice) and defer endpoint
        prot = self.client.post(
            "/api/commitments",
            headers=self.hdr,
            json={"title": "Pay electricity bill", "due_iso": "2026-12-28T18:00:00+05:30"},
        ).json()["commitment"]
        pr = self.client.patch(
            f"/api/commitments/{prot['id']}",
            headers=self.hdr,
            json={"due_iso": "2026-12-29T18:00:00+05:30"},
        ).json()
        self.assertTrue(pr["circuit_breaker_triggered"])
        self.assertTrue(pr["protected_blocked"])
        self.assertEqual(pr["commitment"]["due_iso"], "2026-12-28T18:00:00+05:30")
        self.assertNotIn("yaar", (pr["message"] or "").lower())

        token = current_session_id.set(self.sid)
        try:
            with SessionLocal() as db:
                row = db.query(Commitment).filter(Commitment.id == prot["id"]).first()
                g = apply_reschedule_guard(row, "2026-12-30T10:00:00+05:30", reason="kal karunga")
                self.assertFalse(g["allowed"])
                self.assertTrue(g["protected_blocked"])
        finally:
            current_session_id.reset(token)

    def test_tts_brand_pronunciation_and_voice_preference(self) -> None:
        from backend.services.tts_service import sanitize_text_for_tts

        hi = sanitize_text_for_tts("Hi from Pakka and Mochi! Bill ₹2,450", language_code="hi-IN")
        self.assertIn("पक्का", hi)
        self.assertIn("मोची", hi)
        self.assertIn("₹2,450", hi)
        en = sanitize_text_for_tts("Hi from Pakka and Mochi!", language_code="en-IN")
        self.assertIn("Pakka", en)
        self.assertIn("Mochi", en)

        get_r = self.client.get("/api/voice/preference", headers=self.hdr)
        self.assertEqual(get_r.status_code, 200)
        self.assertTrue(len(get_r.json()["voices"]) >= 4)

        post_r = self.client.post("/api/voice/preference", headers=self.hdr, json={"speaker": "priya"})
        self.assertEqual(post_r.status_code, 200)
        self.assertEqual(post_r.json()["speaker"], "priya")

        check_r = self.client.get("/api/voice/preference", headers=self.hdr)
        self.assertEqual(check_r.json()["speaker"], "priya")

        with patch(
            "backend.services.tts_service.synthesize_speech",
            return_value={"audio_base64": "YWJj", "format": "mp3", "engine": "bulbul:v3"},
        ) as mock_tts:
            p1 = self.client.post("/api/voice/preview", headers=self.hdr, json={"speaker": "neha", "language_code": "hi-IN"})
            self.assertEqual(p1.status_code, 200)
            self.assertFalse(p1.json()["cached"])
            self.assertEqual(p1.json()["audio_base64"], "YWJj")
            p2 = self.client.post("/api/voice/preview", headers=self.hdr, json={"speaker": "neha", "language_code": "hi-IN"})
            self.assertEqual(p2.status_code, 200)
            self.assertTrue(p2.json()["cached"])
            self.assertEqual(mock_tts.call_count, 1)

    def test_uptime_robot_get_and_head_ping_routes(self) -> None:
        for path in ("/", "/health", "/ping", "/api/health"):
            g = self.client.get(path)
            self.assertEqual(g.status_code, 200, f"GET {path} failed: {g.status_code}")
            h = self.client.head(path)
            self.assertEqual(h.status_code, 200, f"HEAD {path} failed: {h.status_code}")


if __name__ == "__main__":
    unittest.main()
