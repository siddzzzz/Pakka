from __future__ import annotations

import json
from types import SimpleNamespace
import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config import settings
from backend.db import Base
from backend.services.action_agent_service import (
    _clean_html,
    _clean_search_query,
    _default_portals,
    _detect_amount_inr,
    _unwrap_ddg_url,
)
from backend.services.limits import check_and_record_paid_call, get_usage_snapshot, reset_limits_for_tests
from backend.services.mcp_service import handle_mcp_request
from backend.services.pipeline import _titles_share_subject, is_prep_request, is_protected_commitment
from backend.services.translate_service import verify_translation_integrity
from backend.services.tts_service import sanitize_text_for_tts


def _make_memory_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return engine, sessionmaker(bind=engine)()


def _fake_request(ip: str = "203.0.113.10"):
    return SimpleNamespace(headers={"x-forwarded-for": ip}, client=SimpleNamespace(host=ip))


class TestTTSSanitizer(unittest.TestCase):
    def test_strips_urls_markdown_html_and_excess_space(self) -> None:
        raw = "**Alert!** Visit https://example.com/pay <script>alert(1)</script> <b>now</b>  `code` #tag"
        clean = sanitize_text_for_tts(raw)
        self.assertNotIn("https://", clean)
        self.assertNotIn("<script", clean)
        self.assertNotIn("**", clean)
        self.assertNotIn("`", clean)
        self.assertIn("Alert!", clean)
        self.assertIn("now", clean)

    def test_empty_and_none_safe(self) -> None:
        self.assertEqual(sanitize_text_for_tts(""), "")
        self.assertEqual(sanitize_text_for_tts("   "), "")

    def test_caps_very_long_tts_input(self) -> None:
        clean = sanitize_text_for_tts("a " * 900)
        self.assertLessEqual(len(clean), 1400)
        self.assertIn("rupees 500", sanitize_text_for_tts("Pay ₹500 now"))
        self.assertIn("the link", sanitize_text_for_tts("Open https://example.com/pay"))


class TestTranslationIntegrityIndicDigits(unittest.TestCase):
    def test_passes_for_all_indic_digit_scripts(self) -> None:
        indic_samples = [
            ("Devanagari", "Pay Rs 2,450 at 6 PM", "₹२,४५० शाम ६ बजे दें"),
            ("Bengali", "Pay Rs 2450 at 6", "২৪৫০ টাকা ৬ টায় দিন"),
            ("Tamil", "Pay 2450 at 6", "௨௪௫௦ ரூபாய் ௬ மணிக்கு"),
            ("Telugu", "Pay 2450 at 6", "౨౪౫౦ రూపాయలు ౬ గంటలకు"),
            ("Kannada", "Pay 2450 at 6", "೨೪೫೦ ರೂಪಾಯಿ ೬ ಗಂಟೆಗೆ"),
            ("Malayalam", "Pay 2450 at 6", "൨൪൫൦ രൂപ ൬ മണിക്ക്"),
            ("Gujarati", "Pay 2450 at 6", "૨૪૫૦ રૂપિયા ૬ વાગ્યે"),
            ("Gurmukhi", "Pay 2450 at 6", "੨੪੫੦ ਰੁਪਏ ੬ ਵਜੇ"),
            ("Odia", "Pay 2450 at 6", "୨୪୫୦ ଟଙ୍କା ୬ ଟାରେ"),
        ]
        for label, src, dst in indic_samples:
            with self.subTest(script=label):
                res = verify_translation_integrity(src, dst)
                self.assertTrue(res["integrity_ok"], f"Failed for {label}: {res}")
                self.assertEqual(res["missing_numbers"], [])

    def test_detects_missing_amount_or_time(self) -> None:
        res = verify_translation_integrity("Send Rs 2,450 by 6 PM", "Pay soon please")
        self.assertFalse(res["integrity_ok"])
        self.assertIn("2450", res["missing_numbers"])
        self.assertIn("6", res["missing_numbers"])
        self.assertTrue(res["warnings"])

    def test_handles_comma_formatted_numbers_identically(self) -> None:
        res = verify_translation_integrity("Fee Rs 1,20,000", "शुल्क 120000 रुपये")
        self.assertTrue(res["integrity_ok"])


class TestSearchAndHTMLHelpers(unittest.TestCase):
    def test_clean_html_strips_tags_and_unescapes(self) -> None:
        self.assertEqual(_clean_html("<b>BESCOM &amp; Co</b>\n  <span>Bill</span>"), "BESCOM & Co Bill")
        self.assertEqual(_clean_html(""), "")

    def test_unwrap_ddg_url_variants(self) -> None:
        self.assertEqual(
            _unwrap_ddg_url("//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fprep&rut=abc"),
            "https://example.com/prep",
        )
        self.assertEqual(_unwrap_ddg_url("//example.com/x"), "https://example.com/x")
        self.assertEqual(_unwrap_ddg_url("https://direct.example/a"), "https://direct.example/a")

    def test_clean_search_query_interview_and_general(self) -> None:
        self.assertEqual(
            _clean_search_query("Prepare an interview prep doc for Razorpay backend engineer role", is_interview=True),
            "Razorpay interview",
        )
        self.assertEqual(
            _clean_search_query("Help me with interview questions", is_interview=True),
            "software interview",
        )
        q_gen = _clean_search_query("BESCOM electricity bill portal online", is_interview=False)
        self.assertIn("BESCOM", q_gen)
        self.assertIn("electricity", q_gen)

    def test_default_portals_cover_indian_workflows(self) -> None:
        cases = [
            ("BESCOM electricity bill", "bharatbillpay"),
            ("Passport renewal appointment", "passportindia"),
            ("IRCTC train ticket", "irctc"),
            ("Income tax ITR filing", "incometax"),
            ("Hostel rent payment", "npci.org.in"),
            ("Razorpay interview", "google.com/search"),
            ("Random errands", "google.com/search"),
        ]
        for text, expected_sub in cases:
            with self.subTest(text=text):
                urls = " ".join(p["url"] for p in _default_portals(text))
                self.assertIn(expected_sub, urls)

    def test_detect_amount_inr_rejects_zero_and_huge(self) -> None:
        self.assertIsNone(_detect_amount_inr("Pay Rs 0"))
        self.assertIsNone(_detect_amount_inr("Ref Rs 999999999"))
        self.assertEqual(_detect_amount_inr("₹99.50 snack"), 99.5)


class TestSubjectMatchingAndProtection(unittest.TestCase):
    def test_titles_share_subject_distinguishes_unrelated_clashing_tasks(self) -> None:
        self.assertFalse(_titles_share_subject("Dentist appointment at 10 AM", "Pay electricity bill at 10 AM"))
        self.assertFalse(_titles_share_subject("Call mom tonight", "Push GitHub PR tonight"))
        self.assertTrue(_titles_share_subject("Send pitch deck to Rohan", "Move Rohan pitch deck to 7 PM"))
        self.assertTrue(_titles_share_subject("Pay electricity bill", "Electricity bill overdue"))

    def test_protected_keywords_matrix(self) -> None:
        for title in ("Maths coaching", "Semester exam", "Clinical checkup", "Flight to BLR", "Tax filing", "परीक्षा की तैयारी"):
            self.assertTrue(is_protected_commitment(title), title)
        for title in ("Clean desktop icons", "Try filter coffee", "Browse books"):
            self.assertFalse(is_protected_commitment(title), title)

    def test_is_prep_request_negative_and_positive(self) -> None:
        self.assertTrue(is_prep_request("Make interview notes for Analysis Group"))
        self.assertTrue(is_prep_request("Tax filing guide bana do"))
        self.assertFalse(is_prep_request("Buy groceries tomorrow"))
        self.assertFalse(is_prep_request("Interview is at 3 PM"))


class TestCreditGuardRateLimiter(unittest.TestCase):
    def setUp(self) -> None:
        reset_limits_for_tests()
        self._orig_enabled = settings.pakka_enable_credit_guard
        self._orig_min = settings.pakka_rate_limit_per_min
        self._orig_day = settings.pakka_daily_paid_limit
        settings.pakka_enable_credit_guard = True
        settings.pakka_rate_limit_per_min = 3
        settings.pakka_daily_paid_limit = 5

    def tearDown(self) -> None:
        settings.pakka_enable_credit_guard = self._orig_enabled
        settings.pakka_rate_limit_per_min = self._orig_min
        settings.pakka_daily_paid_limit = self._orig_day
        reset_limits_for_tests()

    def test_per_minute_ip_limit_raises_429(self) -> None:
        req = _fake_request("198.51.100.1")
        for _ in range(3):
            check_and_record_paid_call(req, units=1)
        with self.assertRaises(HTTPException) as ctx:
            check_and_record_paid_call(req, units=1)
        self.assertEqual(ctx.exception.status_code, 429)

    def test_daily_global_cap_raises_429_across_ips(self) -> None:
        check_and_record_paid_call(_fake_request("198.51.100.1"), units=3)
        check_and_record_paid_call(_fake_request("198.51.100.2"), units=2)
        with self.assertRaises(HTTPException) as ctx:
            check_and_record_paid_call(_fake_request("198.51.100.3"), units=1)
        self.assertEqual(ctx.exception.status_code, 429)

    def test_usage_snapshot_tracks_remaining_accurately(self) -> None:
        req = _fake_request("198.51.100.7")
        check_and_record_paid_call(req, units=2)
        snap = get_usage_snapshot(req)
        self.assertEqual(snap["daily_used"], 2)
        self.assertEqual(snap["daily_remaining"], 3)
        self.assertEqual(snap["per_min_used"], 2)

    def test_guard_disabled_allows_calls(self) -> None:
        settings.pakka_enable_credit_guard = False
        used, limit = check_and_record_paid_call(_fake_request(), units=50)
        self.assertEqual(used, 0)
        self.assertEqual(limit, 5)


class TestMCPFullContract(unittest.TestCase):
    def setUp(self) -> None:
        self.engine, self.db = _make_memory_db()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_initialize_returns_protocol_and_server_info(self) -> None:
        res = handle_mcp_request(self.db, {"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(res["id"], 1)
        self.assertEqual(res["result"]["serverInfo"]["name"], "pakka-mcp")

    def test_tools_list_exposes_three_tools(self) -> None:
        res = handle_mcp_request(self.db, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in res["result"]["tools"]]
        self.assertEqual(names, ["check_commitment", "find_free_ist_slots", "create_safe_upi_intent"])

    def test_check_commitment_tool_sets_safety_flags(self) -> None:
        res = handle_mcp_request(
            self.db,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "check_commitment",
                    "arguments": {"title": "Pay electricity bill Rs 2,450", "counterparty": "BESCOM"},
                },
            },
        )
        self.assertFalse(res["result"]["isError"])
        data = res["result"]["structuredContent"]
        self.assertTrue(data["protected_no_delay"])
        self.assertEqual(data["amount_inr"], 2450.0)
        self.assertFalse(data["auto_pay"])
        self.assertFalse(data["auto_send"])
        self.assertTrue(data["upi_link"].startswith("upi://pay?"))

    def test_find_free_ist_slots_tool_returns_today_and_tomorrow(self) -> None:
        res = handle_mcp_request(
            self.db,
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "find_free_ist_slots", "arguments": {}}},
        )
        self.assertFalse(res["result"]["isError"])
        data = res["result"]["structuredContent"]
        self.assertIn("today_free", data)
        self.assertIn("tomorrow_free", data)

    def test_create_safe_upi_intent_validates_positive_amount(self) -> None:
        bad = handle_mcp_request(
            self.db,
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {"name": "create_safe_upi_intent", "arguments": {"payee_name": "X", "amount_inr": 0}},
            },
        )
        self.assertTrue(bad["result"]["isError"])

    def test_unknown_tool_and_empty_title_return_error_flag(self) -> None:
        unk = handle_mcp_request(
            self.db,
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "does_not_exist", "arguments": {}}},
        )
        self.assertTrue(unk["result"]["isError"])
        empty_t = handle_mcp_request(
            self.db,
            {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "check_commitment", "arguments": {"title": ""}}},
        )
        self.assertTrue(empty_t["result"]["isError"])

    def test_unknown_method_returns_jsonrpc_32601(self) -> None:
        res = handle_mcp_request(self.db, {"jsonrpc": "2.0", "id": 8, "method": "bogus/method"})
        self.assertEqual(res["error"]["code"], -32601)
        self.assertIn("Method not found", res["error"]["message"])


if __name__ == "__main__":
    unittest.main()
