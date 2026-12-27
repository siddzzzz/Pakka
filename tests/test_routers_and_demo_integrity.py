from __future__ import annotations

import json
import pathlib
import unittest

from fastapi.testclient import TestClient

from backend.db import init_db
from backend.main import app

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestRoutersAndDemoIntegrity(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db()

    def setUp(self) -> None:
        self.sid = "router_demo_test_01"
        self.client = TestClient(app)
        self.hdr = {"X-Pakka-Session": self.sid}
        self.client.post("/api/session/reset", headers=self.hdr)

    def tearDown(self) -> None:
        self.client.post("/api/session/reset", headers=self.hdr)

    def test_instant_demo_seeds_3h_range_collision_and_forged_tools(self) -> None:
        r = self.client.post("/api/demo/instant", headers=self.hdr, json={"reset_first": True})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["api_calls_used"], 0)

        ledger = self.client.get("/api/ledger", headers=self.hdr).json()
        outbound = ledger["outbound"]
        shopping = [c for c in outbound if "Shopping" in c["title"]]
        dentist = [c for c in outbound if "Dentist" in c["title"]]
        self.assertEqual(len(shopping), 1)
        self.assertEqual(shopping[0]["duration_minutes"], 180)
        self.assertTrue(shopping[0]["end_iso"].endswith("T14:00:00+05:30"))
        self.assertEqual(len(dentist), 1)
        self.assertEqual(shopping[0]["collision_with_id"], dentist[0]["id"])
        self.assertEqual(dentist[0]["collision_with_id"], shopping[0]["id"])

        # Awareness metadata persisted on demo utterances
        utts = ledger["recent_utterances"]
        self.assertTrue(any(u.get("speak_decision") == "silent_shadow" for u in utts))
        self.assertTrue(any(u.get("speak_decision") == "whisper_ui_only" for u in utts))
        self.assertTrue(any(u.get("thought") for u in utts))

        # Pre-forged sandbox tools exist and run cleanly!
        tools = self.client.get("/api/tools", headers=self.hdr).json()["tools"]
        names = {t["name"] for t in tools}
        self.assertIn("split_bill", names)
        self.assertIn("pomodoro_split", names)

        split_id = next(t["id"] for t in tools if t["name"] == "split_bill")
        run_res = self.client.post(
            f"/api/tools/{split_id}/run",
            headers=self.hdr,
            json={"args": {"total": 2400, "tip_pct": 10, "people": 4}},
        )
        self.assertEqual(run_res.status_code, 200)
        self.assertEqual(run_res.json()["result"]["per_person"], 660.0)

    def test_audio_proofs_manifest_and_files_exist(self) -> None:
        manifest_path = ROOT / "docs" / "audio" / "manifest.json"
        if not manifest_path.exists():
            self.skipTest("Audio proofs not generated yet")
        meta = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(meta), 6)
        for item in meta:
            fpath = ROOT / "docs" / "audio" / item["file"]
            self.assertTrue(fpath.exists(), item["file"])
            self.assertGreater(fpath.stat().st_size, 5000, item["file"])


if __name__ == "__main__":
    unittest.main()
