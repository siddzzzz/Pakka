from __future__ import annotations

import json
from types import SimpleNamespace
import unittest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config import PRISM_THRESHOLDS, SARVAM_PRODUCTS_CATALOG, SUPPORTED_LANGUAGES
from backend.db import Base, Commitment, Note, current_session_id, init_db, reset_session_data
from backend.main import app
from backend.services.action_agent_service import (
    _build_mailto_link,
    _build_upi_link,
    _default_portals,
    _detect_amount_inr,
    _parse_json_safely,
)
from backend.services.assistant_service import find_free_slots
from backend.services.cowork_service import (
    build_calendar_and_wa_links,
    build_pakka_cowork_spec,
    create_safe_upi_intent,
    format_first_mile_calendar_pack,
)
from backend.services.demo_service import load_instant_demo
from backend.services.email_service import SAMPLE_EMAILS, _is_promotional_email
from backend.services.limits import check_and_record_paid_call, get_usage_snapshot, reset_limits_for_tests
from backend.services.mcp_service import MCP_TOOLS, handle_mcp_request
from backend.services.pipeline import (
    _detect_collision,
    _titles_share_subject,
    detect_indic_language,
    is_addressed_to_pakka,
    is_prep_request,
    is_protected_commitment,
    resolve_indian_time_slot,
)
from backend.services.prism_service import _extract_choice_probs
from backend.services.translate_service import verify_translation_integrity
from backend.services.tts_service import sanitize_text_for_tts
from backend.services.voice_agent_service import (
    BrowserWebSocketAudioInterface,
    build_samvaad_config,
    get_voice_agent_tool_schemas,
)


def _make_memory_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return engine, sessionmaker(bind=engine)()


class TestPakkaProtectionAndFilters(unittest.TestCase):
    def test_protected_commitments_english_and_hindi(self) -> None:
        for title in (
            "Attend physics tuition at 5 PM",
            "Submit final year capstone report",
            "कल ट्यूशन जाना है",
            "Pay electricity bill",
            "Doctor appointment at clinic",
            "Razorpay backend interview",
            "Board Delhi flight",
        ):
            self.assertTrue(is_protected_commitment(title), f"Expected protected: {title}")

    def test_unprotected_commitments_can_reschedule(self) -> None:
        for title in (
            "Organize old photos folder",
            "Watch match highlight reel",
            "Try new cafe with friends",
        ):
            self.assertFalse(is_protected_commitment(title), f"Expected unprotected: {title}")

    def test_is_prep_request_detects_direct_asks(self) -> None:
        self.assertTrue(is_prep_request("Prepare an interview prep doc for Razorpay"))
        self.assertTrue(is_prep_request("Help me with my passport renewal guide"))
        self.assertTrue(is_prep_request("इंटरव्यू की तैयारी के लिए नोट्स बना दो"))
        self.assertFalse(is_prep_request("Kal shaam 6 baje Rohan ko call karna hai"))
        self.assertFalse(is_prep_request("Haan yaar pakka milte hain"))

    def test_promotional_email_filter(self) -> None:
        self.assertTrue(
            _is_promotional_email(
                "Flat 40% off Winter Jackets — Weekend Sale!",
                "Use code WINTER40 today. Click to unsubscribe.",
            )
        )
        self.assertTrue(_is_promotional_email("Flash Sale", "Limited time offer — shop now!"))
        self.assertFalse(
            _is_promotional_email(
                "Electricity Bill Due — Rs 2,450",
                "Your bill for Account #4419 is due Dec 28 at 6 PM IST.",
            )
        )
        self.assertEqual(len(SAMPLE_EMAILS), 3)


class TestPakkaDeterministicHelpers(unittest.TestCase):
    def test_detect_amount_inr_formats(self) -> None:
        self.assertEqual(_detect_amount_inr("Pay Rs 2,450 to BESCOM"), 2450.0)
        self.assertEqual(_detect_amount_inr("Rent ₹12500.50 due Friday"), 12500.5)
        self.assertEqual(_detect_amount_inr("Send 500 rupees to Rohan"), 500.0)
        self.assertEqual(_detect_amount_inr("INR 1,20,000 tuition fee"), 120000.0)
        self.assertIsNone(_detect_amount_inr("Send pitch deck to Rohan at 6 PM"))

    def test_build_upi_link_never_autopays(self) -> None:
        url = _build_upi_link("BESCOM", 2450.0, "Electricity bill")
        self.assertTrue(url.startswith("upi://pay?"))
        self.assertIn("am=2450.00", url)
        self.assertIn("cu=INR", url)
        self.assertIn("pn=BESCOM", url)

    def test_build_mailto_link(self) -> None:
        url = _build_mailto_link("Pitch deck", "Hi Rohan, sending shortly.")
        self.assertTrue(url.startswith("mailto:?"))
        self.assertIn("subject=Pitch+deck", url)

    def test_default_portals_indian_services(self) -> None:
        self.assertTrue(any("bharatbillpay" in l["url"] for l in _default_portals("Pay BESCOM electricity bill")))
        self.assertTrue(any("passportindia" in l["url"] for l in _default_portals("Renew passport")))
        self.assertTrue(any("irctc" in l["url"] for l in _default_portals("Book train ticket")))
        self.assertTrue(any("incometax" in l["url"] for l in _default_portals("File ITR tax")))

    def test_parse_json_safely_strips_markdown_fences(self) -> None:
        parsed = _parse_json_safely('```json\n{"category": "work", "amount_inr": 500}\n```')
        self.assertEqual(parsed["category"], "work")
        self.assertEqual(parsed["amount_inr"], 500)
        self.assertEqual(_parse_json_safely("not json at all"), {})

    def test_build_calendar_and_wa_links_outbound_and_inbound(self) -> None:
        out_links = build_calendar_and_wa_links(
            title="Send pitch deck",
            counterparty="Rohan",
            direction="outbound",
            due_iso="2026-12-27T18:00:00+05:30",
            draft_text="Hi Rohan, sending the pitch deck shortly.\n\n1. Open deck.",
        )
        self.assertTrue(out_links["gcal_url"].startswith("https://calendar.google.com/calendar/render?"))
        self.assertTrue(out_links["whatsapp_url"].startswith("https://wa.me/?text="))
        self.assertIn("[PAKKA] Send pitch deck", out_links["ics_payload"])
        self.assertIn("BEGIN:VCALENDAR", out_links["ics_payload"])

        in_links = build_calendar_and_wa_links(
            title="Rent receipt",
            counterparty="Priya",
            direction="inbound",
            due_iso="2026-12-27T10:00:00+05:30",
            draft_text="Hi Priya, gentle reminder for the receipt.",
        )
        self.assertIn("[FOLLOW-UP: Priya] Rent receipt", in_links["ics_payload"])

    def test_prism_probability_normalization(self) -> None:
        probs = _extract_choice_probs(
            {"probabilities": {"hard_commitment": 8.0, "soft_maybe": 1.0, "polite_filler": 1.0}},
            ["hard_commitment", "soft_maybe", "polite_filler"],
        )
        self.assertAlmostEqual(sum(probs.values()), 1.0, places=3)
        self.assertEqual(probs["hard_commitment"], 0.8)

    def test_prism_choice_fallback(self) -> None:
        probs = _extract_choice_probs(
            SimpleNamespace(choice="polite_filler"),
            ["hard_commitment", "soft_maybe", "polite_filler"],
        )
        self.assertGreater(probs["polite_filler"], 0.8)


class TestPakkaScheduleAndCollisions(unittest.TestCase):
    def test_detect_collision_within_45_minutes(self) -> None:
        engine, db = _make_memory_db()
        try:
            c = Commitment(
                id="cmt_1",
                title="Electricity bill",
                direction="outbound",
                due_iso="2026-12-27T10:00:00+05:30",
                status="scheduled",
                sincerity_prob=0.95,
                created_at="2026-12-26T10:00:00+05:30",
            )
            db.add(c)
            db.commit()

            self.assertEqual(_detect_collision(db, "2026-12-27T10:30:00+05:30"), "cmt_1")
            self.assertIsNone(_detect_collision(db, "2026-12-27T12:00:00+05:30"))
            self.assertIsNone(_detect_collision(db, "2026-12-27T10:00:00+05:30", exclude_id="cmt_1"))
        finally:
            db.close()
            engine.dispose()

    def test_find_free_slots_returns_structured_ist_slots(self) -> None:
        engine, db = _make_memory_db()
        try:
            slots = find_free_slots(db, "2026-12-27")
            self.assertGreater(len(slots), 0)
            first = slots[0]
            self.assertIn("start_iso", first)
            self.assertIn("+05:30", first["start_iso"])
        finally:
            db.close()
            engine.dispose()


class TestSarvamSDKIntegrations(unittest.TestCase):
    def test_catalog_covers_all_11_products_and_10_indian_languages(self) -> None:
        self.assertEqual(len(SARVAM_PRODUCTS_CATALOG), 11)
        indian_langs = [l for l in SUPPORTED_LANGUAGES if l["code"] != "en-IN"]
        self.assertGreaterEqual(len(indian_langs), 10)
        self.assertEqual(PRISM_THRESHOLDS["hard"], 0.80)
        self.assertEqual(PRISM_THRESHOLDS["soft"], 0.40)

    def test_cowork_spec_and_tools(self) -> None:
        spec = build_pakka_cowork_spec()
        self.assertEqual(spec.name, "pakka-first-mile-agent")
        self.assertEqual(len(spec.tools or []), 2)
        tool_names = [getattr(t, "name", None) or getattr(t, "__name__", "") for t in (spec.tools or [])]
        self.assertIn("format_first_mile_calendar_pack", tool_names)
        self.assertIn("create_safe_upi_intent", tool_names)
        self.assertIsNotNone(spec.limits)
        self.assertEqual(spec.limits.max_turns, 3)

        # Invoke underlying function tool callables directly
        cal_fn = getattr(format_first_mile_calendar_pack, "fn", format_first_mile_calendar_pack)
        upi_fn = getattr(create_safe_upi_intent, "fn", create_safe_upi_intent)
        if callable(cal_fn):
            cal_out = json.loads(cal_fn(title="Send deck", counterparty="Rohan"))
            self.assertTrue(cal_out["ics_ready"])
        if callable(upi_fn):
            upi_out = json.loads(upi_fn(payee_name="BESCOM", amount_inr=2450))
            self.assertFalse(upi_out["auto_pay"])
            self.assertIn("upi://pay?", upi_out["upi_link"])

    def test_voice_agent_tools_and_samvaad_config(self) -> None:
        schemas = get_voice_agent_tool_schemas()
        names = [s["name"] for s in schemas]
        self.assertEqual(
            names,
            ["lock_commitment_draft", "check_free_ist_slots", "reschedule_commitment"],
        )
        for s in schemas:
            self.assertTrue(s["class"].endswith("Tool"))
            self.assertGreater(len(s["description"]), 10)

        meta = build_samvaad_config()
        self.assertEqual(meta["sdk"], "sarvam-conv-ai-sdk")
        self.assertEqual(len(meta["tools"]), 3)

        async def _noop(_payload):
            return None

        audio_if = BrowserWebSocketAudioInterface(send_json=_noop)
        self.assertFalse(audio_if.active)


class TestMCPProtocol(unittest.TestCase):
    def test_mcp_initialize_and_tools_list(self) -> None:
        engine, db = _make_memory_db()
        try:
            init_res = handle_mcp_request(db, {"jsonrpc": "2.0", "id": 1, "method": "initialize"})
            self.assertEqual(init_res["result"]["serverInfo"]["name"], "pakka-mcp")

            list_res = handle_mcp_request(db, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
            tools = list_res["result"]["tools"]
            self.assertEqual(len(tools), len(MCP_TOOLS))
            self.assertEqual([t["name"] for t in tools], ["check_commitment", "find_free_ist_slots", "create_safe_upi_intent"])
        finally:
            db.close()
            engine.dispose()

    def test_mcp_check_commitment_and_upi_tool_calls(self) -> None:
        engine, db = _make_memory_db()
        try:
            res = handle_mcp_request(
                db,
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "check_commitment",
                        "arguments": {
                            "title": "Pay BESCOM electricity bill Rs 2450",
                            "counterparty": "BESCOM",
                            "due_iso": "2026-12-28T18:00:00+05:30",
                        },
                    },
                },
            )
            self.assertFalse(res["result"]["isError"])
            sc = res["result"]["structuredContent"]
            self.assertTrue(sc["protected_no_delay"])
            self.assertEqual(sc["amount_inr"], 2450.0)
            self.assertTrue(sc["upi_link"].startswith("upi://pay?"))
            self.assertFalse(sc["auto_pay"])
            self.assertFalse(sc["auto_send"])

            upi_res = handle_mcp_request(
                db,
                {
                    "jsonrpc": "2.0",
                    "id": 4,
                    "method": "tools/call",
                    "params": {
                        "name": "create_safe_upi_intent",
                        "arguments": {"payee_name": "BESCOM", "amount_inr": 1500, "note": "Bill"},
                    },
                },
            )
            self.assertFalse(upi_res["result"]["isError"])
            self.assertIn("am=1500.00", upi_res["result"]["structuredContent"]["upi_link"])
        finally:
            db.close()
            engine.dispose()

    def test_mcp_unknown_method_returns_jsonrpc_error(self) -> None:
        engine, db = _make_memory_db()
        try:
            res = handle_mcp_request(db, {"jsonrpc": "2.0", "id": 9, "method": "nope/unknown"})
            self.assertIn("error", res)
            self.assertEqual(res["error"]["code"], -32601)
        finally:
            db.close()
            engine.dispose()


class TestFastAPIOfflineRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db()
        cls.client = TestClient(app)

    def test_health_endpoint(self) -> None:
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["total_products"], 11)

    def test_languages_endpoint(self) -> None:
        r = self.client.get("/api/languages")
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(len(r.json()["languages"]), 11)

    def test_email_status_endpoint(self) -> None:
        r = self.client.get("/api/email/status")
        self.assertEqual(r.status_code, 200)
        self.assertIn("configured", r.json())

    def test_notes_endpoint(self) -> None:
        r = self.client.get("/api/notes")
        self.assertEqual(r.status_code, 200)
        self.assertIn("notes", r.json())

    def test_mcp_http_endpoint(self) -> None:
        r = self.client.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()["result"]["tools"]), 3)


class TestBrowserSessionIsolation(unittest.TestCase):
    def test_orm_queries_and_reset_are_isolated_per_session(self) -> None:
        engine, db = _make_memory_db()
        try:
            tok_a = current_session_id.set("pk_browser_alpha_001")
            try:
                db.add(
                    Commitment(
                        id="c_alpha",
                        title="Alpha secret task",
                        direction="outbound",
                        due_iso="2026-12-27T10:00:00+05:30",
                        status="scheduled",
                        sincerity_prob=0.9,
                        created_at="2026-12-26T10:00:00+05:30",
                    )
                )
                db.add(Note(id="n_alpha", title="Alpha note", content="only alpha", created_at="2026-12-26T10:00:00+05:30"))
                db.commit()
                self.assertEqual(db.query(Commitment).count(), 1)
                self.assertEqual(db.query(Note).count(), 1)
            finally:
                current_session_id.reset(tok_a)

            tok_b = current_session_id.set("pk_browser_bravo_002")
            try:
                # Browser B must see zero rows from Browser A and zero collisions
                self.assertEqual(db.query(Commitment).count(), 0)
                self.assertEqual(db.query(Note).count(), 0)
                self.assertIsNone(_detect_collision(db, "2026-12-27T10:00:00+05:30"))

                db.add(
                    Commitment(
                        id="c_bravo",
                        title="Bravo task",
                        direction="outbound",
                        due_iso="2026-12-27T10:00:00+05:30",
                        status="scheduled",
                        sincerity_prob=0.9,
                        created_at="2026-12-26T10:00:00+05:30",
                    )
                )
                db.commit()
                self.assertEqual(db.query(Commitment).count(), 1)
                self.assertEqual(db.query(Commitment).first().id, "c_bravo")

                # Resetting Browser B must leave Browser A intact
                reset_session_data(db, "pk_browser_bravo_002")
                self.assertEqual(db.query(Commitment).count(), 0)
            finally:
                current_session_id.reset(tok_b)

            tok_a2 = current_session_id.set("pk_browser_alpha_001")
            try:
                self.assertEqual(db.query(Commitment).count(), 1)
                self.assertEqual(db.query(Commitment).first().id, "c_alpha")
            finally:
                current_session_id.reset(tok_a2)
        finally:
            db.close()
            engine.dispose()

    def test_http_session_header_echo_and_info(self) -> None:
        init_db()
        client = TestClient(app)
        sid = "pk_http_test_session_123"
        r = client.get("/api/session/info", headers={"X-Pakka-Session": sid})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("X-Pakka-Session"), sid)
        self.assertEqual(r.json()["session_id"], sid)
        self.assertEqual(r.json()["commitments"], 0)


class TestSecurityAndOutputGuardrails(unittest.TestCase):
    def test_tts_sanitizer_strips_markdown_html_and_urls(self) -> None:
        raw = "## Your **appointment** is <b>confirmed</b> at https://example.com/map for ₹2,450"
        cleaned = sanitize_text_for_tts(raw)
        self.assertNotIn("##", cleaned)
        self.assertNotIn("**", cleaned)
        self.assertNotIn("<b>", cleaned)
        self.assertNotIn("https://", cleaned)
        self.assertIn("rupees 2,450", cleaned)
        self.assertIn("the link", cleaned)

    def test_translation_integrity_detects_dropped_numbers(self) -> None:
        ok = verify_translation_integrity(
            "Pay Rs 2,450 before 6:00 PM today.",
            "இன்று மாலை 6:00 மணிக்குள் ரூ. 2,450 செலுத்தவும்.",
        )
        self.assertTrue(ok["integrity_ok"])
        self.assertEqual(ok["missing_numbers"], [])

        ok_indic = verify_translation_integrity(
            "Pay 2450 by 6 PM",
            "शाम ६ बजे तक २४५० का भुगतान करें",
        )
        self.assertTrue(ok_indic["integrity_ok"])

        bad = verify_translation_integrity(
            "Pay Rs 2,450 before 6:00 PM today.",
            "இன்று மாலைக்குள் செலுத்தவும்.",
        )
        self.assertFalse(bad["integrity_ok"])
        self.assertIn("2450", bad["missing_numbers"])

    def test_rate_limiter_and_daily_usage_snapshot(self) -> None:
        from types import SimpleNamespace
        from fastapi import HTTPException

        reset_limits_for_tests()
        fake_req = SimpleNamespace(headers={}, client=SimpleNamespace(host="127.0.0.1"))
        used, limit = check_and_record_paid_call(fake_req, units=1)
        self.assertEqual(used, 1)
        self.assertGreater(limit, 0)
        snap = get_usage_snapshot(fake_req)
        self.assertEqual(snap["daily_used"], 1)
        self.assertEqual(snap["per_min_used"], 1)

        with self.assertRaises(HTTPException) as ctx:
            check_and_record_paid_call(fake_req, units=limit + 5)
        self.assertEqual(ctx.exception.status_code, 429)
        reset_limits_for_tests()

    def test_instant_demo_and_utterance_rescue_are_zero_cost_and_isolated(self) -> None:
        init_db()
        client = TestClient(app)
        sid = "pk_instant_demo_test_99"
        r = client.post("/api/demo/instant", headers={"X-Pakka-Session": sid}, json={"live": False, "reset_first": True})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["api_calls_used"], 0)
        self.assertGreaterEqual(len(body["commitments"]), 3)

        # Verify ledger sees the collision pair and rescue works on the polite filler
        led = client.get("/api/ledger", headers={"X-Pakka-Session": sid}).json()
        self.assertGreaterEqual(led["collision_count"], 1)
        filler = next((u for u in led["recent_utterances"] if u["classification"] == "filler"), None)
        self.assertIsNotNone(filler)

        rescue = client.post(f"/api/utterances/{filler['id']}/rescue", headers={"X-Pakka-Session": sid})
        self.assertEqual(rescue.status_code, 200)
        self.assertTrue(rescue.json()["rescued"])

        # Clean up test session rows
        client.post("/api/session/reset", headers={"X-Pakka-Session": sid})

    def test_instant_demo_helper_links_notes_to_utterance(self) -> None:
        engine, db = _make_memory_db()
        try:
            tok = current_session_id.set("pk_demo_note_check_12")
            try:
                res = load_instant_demo(db, reset_first=True)
                self.assertEqual(res["api_calls_used"], 0)
                note = db.query(Note).first()
                self.assertIsNotNone(note)
                self.assertIsNotNone(note.utterance_id)
            finally:
                current_session_id.reset(tok)
        finally:
            db.close()
            engine.dispose()

    def test_usage_endpoint_returns_budget_metadata(self) -> None:
        client = TestClient(app)
        r = client.get("/api/usage")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn("daily_used", body)
        self.assertIn("daily_limit", body)
        self.assertIn("per_min_limit", body)

    def test_indian_time_of_day_slots_and_explicit_clock(self) -> None:
        now = "2026-12-26T10:00:00+05:30"
        self.assertEqual(resolve_indian_time_slot("Raat ko kar dunga", now), "2026-12-26T21:00:00+05:30")
        self.assertEqual(resolve_indian_time_slot("Kal shaam ko bhej dunga", now), "2026-12-27T18:00:00+05:30")
        self.assertEqual(resolve_indian_time_slot("Parso subah gym", now), "2026-12-28T09:00:00+05:30")
        self.assertEqual(resolve_indian_time_slot("Dopahar ko call karunga", now), "2026-12-26T14:00:00+05:30")
        # Explicit clock time overrides generic dinner/night slot
        self.assertEqual(resolve_indian_time_slot("Let's have dinner at 7 pm", now), "2026-12-26T19:00:00+05:30")
        self.assertEqual(resolve_indian_time_slot("Shaam 7 baje dinner karte hain", now), "2026-12-26T19:00:00+05:30")
        # Upgrade midnight placeholder when night/evening cue is present
        self.assertEqual(
            resolve_indian_time_slot("Raat ko submit kar dunga", now, "2026-12-27T00:00:00+05:30"),
            "2026-12-27T21:00:00+05:30",
        )
        # Preserve an already-specific non-midnight time
        self.assertEqual(
            resolve_indian_time_slot("Raat ko", now, "2026-12-27T16:30:00+05:30"),
            "2026-12-27T16:30:00+05:30",
        )

    def test_addressed_to_pakka_ignores_casual_filler_and_family_chat(self) -> None:
        self.assertTrue(is_addressed_to_pakka("Hey Pakka, what is free tomorrow?", source_type="ambient_mic"))
        self.assertTrue(is_addressed_to_pakka("Pakka, prepare my interview brief", source_type="ambient_mic"))
        self.assertTrue(is_addressed_to_pakka("हे पक्का, कल क्या है?", source_type="ambient_mic"))
        self.assertTrue(is_addressed_to_pakka("Anything typed directly", source_type="manual_text"))
        # Must NOT trigger on casual Hinglish 'pakka' filler or sister/family chat!
        self.assertFalse(is_addressed_to_pakka("Haan yaar pakka, kabhi milte hain jaldi.", source_type="ambient_mic"))
        self.assertFalse(is_addressed_to_pakka("Let's have dinner at 7 with everyone.", source_type="ambient_mic"))
        self.assertFalse(is_addressed_to_pakka("Kal report submit karna hai.", source_type="ambient_mic"))

    def test_long_multi_person_sentence_numbering_and_clause_time_isolation(self) -> None:
        from backend.services.llm_service import _format_numbered_sentences

        blob = (
            "Today traffic near Silk Board was awful and mom called about groceries. "
            "Wait, tomorrow morning 10 AM we have to pay the electricity bill. "
            "Also did you watch the last over of the match? That catch was unreal. "
            "Chalo let's have dinner at 7 pm with didi after that."
        )
        numbered = _format_numbered_sentences(blob)
        self.assertIn("[1]", numbered)
        self.assertIn("[2]", numbered)
        self.assertIn("[4]", numbered)
        self.assertIn("10 AM", numbered)
        self.assertIn("7 pm", numbered)

        # Ensure quote-only fallback isolates dinner's 7 PM from the bill's 10 AM
        now = "2026-12-26T15:00:00+05:30"
        self.assertEqual(resolve_indian_time_slot("let's have dinner at 7 pm with didi", now, None), "2026-12-26T19:00:00+05:30")
        self.assertEqual(resolve_indian_time_slot("tomorrow morning 10 AM pay electricity bill", now, None), "2026-12-27T10:00:00+05:30")

    def test_detect_indic_language_scripts(self) -> None:
        self.assertEqual(detect_indic_language("நாளை காலை 10 மணிக்கு பில் கட்டணும்", "en-IN"), "ta-IN")
        self.assertEqual(detect_indic_language("రేపు రాత్రి 7 గంటలకు డిన్నర్", "en-IN"), "te-IN")
        self.assertEqual(detect_indic_language("कल शाम 6 बजे डेक भेजना है", "en-IN"), "hi-IN")
        self.assertEqual(detect_indic_language("उद्या सकाळी १० वाजता मीटिंग आहे", "mr-IN"), "mr-IN")
        self.assertEqual(detect_indic_language("কাল সকাল ১০টায় মিটিং আছে", "en-IN"), "bn-IN")
        self.assertEqual(detect_indic_language("ನಾಳೆ ಬೆಳಗ್ಗೆ 10 ಗಂಟೆಗೆ ಭೇಟಿ", "en-IN"), "kn-IN")
        self.assertEqual(detect_indic_language("Send the pitch deck at 6 PM", "en-IN"), "en-IN")

    def test_titles_share_subject_blocks_merging_clashing_tasks(self) -> None:
        # Two distinct tasks at the same time must NOT merge/overwrite each other
        self.assertFalse(_titles_share_subject("Dentist appointment at 10 AM", "Pay electricity bill at 10 AM"))
        self.assertFalse(_titles_share_subject("Call mom at 7 PM", "Dinner with sister at 7 PM"))
        # Same task revised to a new time SHOULD merge/reschedule
        self.assertTrue(_titles_share_subject("Dinner with sister at 7 PM", "Move dinner to 8:30 PM"))
        self.assertTrue(_titles_share_subject("Send investor pitch deck to Rohan", "Investor pitch deck"))

    def test_devanagari_hinglish_direct_interview_help_request(self) -> None:
        from backend.services.action_agent_service import _clean_search_query

        q = "मुझे analysis group के associate role का job interview में help कर दो prepare करने के लिए।"
        self.assertTrue(is_prep_request(q))
        self.assertTrue(is_addressed_to_pakka(q, source_type="ambient_mic"))
        self.assertEqual(_clean_search_query(q, is_interview=True), "analysis group interview")


if __name__ == "__main__":
    unittest.main()
