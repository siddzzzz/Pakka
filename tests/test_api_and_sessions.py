from __future__ import annotations

import unittest

from fastapi.testclient import TestClient

from backend.db import init_db
from backend.main import app


class TestMultiSessionAPIIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db()

    def setUp(self) -> None:
        self.client = TestClient(app)
        self.s1 = {"X-Pakka-Session": "pytest_sess_alpha_01"}
        self.s2 = {"X-Pakka-Session": "pytest_sess_beta_02"}
        self.s3 = {"X-Pakka-Session": "pytest_sess_gamma_03"}
        for hdr in (self.s1, self.s2, self.s3):
            self.client.post("/api/session/reset", headers=hdr)

    def tearDown(self) -> None:
        for hdr in (self.s1, self.s2, self.s3):
            self.client.post("/api/session/reset", headers=hdr)

    def test_three_sessions_stay_completely_isolated(self) -> None:
        r_demo = self.client.post("/api/demo/instant", headers=self.s1, json={"reset_first": True})
        self.assertEqual(r_demo.status_code, 200)

        l1 = self.client.get("/api/ledger", headers=self.s1).json()
        l2 = self.client.get("/api/ledger", headers=self.s2).json()
        l3 = self.client.get("/api/ledger", headers=self.s3).json()

        self.assertGreater(len(l1["outbound"]), 0)
        self.assertEqual(len(l2["outbound"]), 0)
        self.assertEqual(len(l3["outbound"]), 0)
        self.assertEqual(len(l2["inbound"]), 0)

        # Resetting s2 must never touch s1
        self.client.post("/api/session/reset", headers=self.s2)
        l1_after = self.client.get("/api/ledger", headers=self.s1).json()
        self.assertEqual(len(l1_after["outbound"]), len(l1["outbound"]))

    def test_demo_ledger_compacts_ics_and_serves_full_ics_on_demand(self) -> None:
        self.client.post("/api/demo/instant", headers=self.s1, json={"reset_first": True})
        ledger = self.client.get("/api/ledger", headers=self.s1).json()
        items = ledger["outbound"]
        self.assertGreater(len(items), 0)

        first = items[0]
        self.assertEqual(first["ics_payload"], "1")

        ics = self.client.get(f"/api/commitments/{first['id']}/ics", headers=self.s1)
        self.assertEqual(ics.status_code, 200)
        self.assertIn("BEGIN:VCALENDAR", ics.text)
        self.assertIn("END:VCALENDAR", ics.text)

    def test_confirm_and_complete_commitment_lifecycle(self) -> None:
        self.client.post("/api/demo/instant", headers=self.s1, json={"reset_first": True})
        ledger = self.client.get("/api/ledger", headers=self.s1).json()
        self.assertTrue(ledger["soft_maybe"], "Instant demo should seed at least one soft_maybe item")
        cid = ledger["soft_maybe"][0]["id"]

        conf = self.client.post(f"/api/commitments/{cid}/confirm", headers=self.s1)
        self.assertEqual(conf.status_code, 200)
        self.assertEqual(conf.json()["status"], "scheduled")

        comp = self.client.post(f"/api/commitments/{cid}/complete", headers=self.s1)
        self.assertEqual(comp.status_code, 200)
        self.assertEqual(comp.json()["status"], "completed")

    def test_protected_commitment_triggers_circuit_breaker_on_first_defer(self) -> None:
        self.client.post("/api/demo/instant", headers=self.s1, json={"reset_first": True})
        ledger = self.client.get("/api/ledger", headers=self.s1).json()
        protected_items = [
            c for c in ledger["outbound"]
            if any(k in c["title"].lower() for k in ("bill", "tuition", "exam", "interview", "submit", "doctor"))
        ]
        self.assertTrue(protected_items, "Instant demo should include at least one protected item")
        pid = protected_items[0]["id"]

        resp = self.client.post(f"/api/commitments/{pid}/defer", headers=self.s1, json={"reason": "kal dekhta hoon"})
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["protected_blocked"])
        self.assertTrue(body["circuit_breaker_triggered"])
        self.assertEqual(body["commitment"]["status"], "circuit_broken")

    def test_rescue_filtered_utterance_creates_soft_maybe_commitment(self) -> None:
        self.client.post("/api/demo/instant", headers=self.s1, json={"reset_first": True})
        ledger = self.client.get("/api/ledger", headers=self.s1).json()
        filtered = [u for u in ledger["recent_utterances"] if u["classification"] in ("filler", "chatter")]
        self.assertTrue(filtered, "Instant demo should include a filtered utterance")
        uid = filtered[0]["id"]

        r = self.client.post(f"/api/utterances/{uid}/rescue", headers=self.s1)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["rescued"])
        self.assertEqual(r.json()["commitment"]["status"], "soft_maybe")

    def test_notes_list_and_delete_lifecycle(self) -> None:
        self.client.post("/api/demo/instant", headers=self.s1, json={"reset_first": True})
        notes = self.client.get("/api/notes", headers=self.s1).json()["notes"]
        self.assertGreater(len(notes), 0)
        nid = notes[0]["id"]

        d = self.client.delete(f"/api/notes/{nid}", headers=self.s1)
        self.assertEqual(d.status_code, 200)
        self.assertTrue(d.json()["deleted"])

        d2 = self.client.delete(f"/api/notes/{nid}", headers=self.s1)
        self.assertEqual(d2.status_code, 404)

    def test_missing_resources_return_404(self) -> None:
        for path in (
            "/api/commitments/cmt_missing_000/confirm",
            "/api/commitments/cmt_missing_000/complete",
            "/api/commitments/cmt_missing_000/defer",
            "/api/utterances/utt_missing_000/rescue",
        ):
            r = self.client.post(path, headers=self.s1, json={})
            self.assertEqual(r.status_code, 404, path)
        self.assertEqual(self.client.get("/api/commitments/cmt_missing_000/ics", headers=self.s1).status_code, 404)

    def test_session_info_health_languages_usage_and_mcp_routes(self) -> None:
        self.assertEqual(self.client.get("/api/session/info", headers=self.s1).status_code, 200)
        health = self.client.get("/api/health").json()
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["total_products"], 11)

        langs = self.client.get("/api/languages").json()["languages"]
        self.assertGreaterEqual(len(langs), 10)

        usage = self.client.get("/api/usage").json()
        self.assertIn("daily_remaining", usage)
        self.assertIn("per_min_limit", usage)

        mcp = self.client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 9, "method": "tools/list"})
        self.assertEqual(mcp.status_code, 200)
        self.assertEqual(len(mcp.json()["result"]["tools"]), 3)


if __name__ == "__main__":
    unittest.main()
