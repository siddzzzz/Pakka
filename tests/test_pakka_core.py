from __future__ import annotations

import unittest

from backend.services.action_agent_service import _build_upi_link, _detect_amount_inr
from backend.services.cowork_service import (
    build_calendar_and_wa_links,
    build_pakka_cowork_spec,
)
from backend.services.email_service import _is_promotional_email
from backend.services.pipeline import is_protected_commitment
from backend.services.voice_agent_service import get_voice_agent_tool_schemas


class TestPakkaCore(unittest.TestCase):
    def test_is_protected_commitment(self) -> None:
        self.assertTrue(is_protected_commitment("Attend physics tuition at 5 PM"))
        self.assertTrue(is_protected_commitment("Submit final year capstone report"))
        self.assertTrue(is_protected_commitment("कल ट्यूशन जाना है"))
        self.assertTrue(is_protected_commitment("Pay electricity bill"))
        self.assertFalse(is_protected_commitment("Organize old photos folder"))
        self.assertFalse(is_protected_commitment("Watch highlight reel"))

    def test_is_promotional_email(self) -> None:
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

    def test_detect_amount_inr(self) -> None:
        self.assertEqual(_detect_amount_inr("Pay Rs 2,450 to BESCOM"), 2450.0)
        self.assertEqual(_detect_amount_inr("Rent ₹12500.50 due Friday"), 12500.5)
        self.assertEqual(_detect_amount_inr("Send 500 rupees to Rohan"), 500.0)
        self.assertIsNone(_detect_amount_inr("Send pitch deck to Rohan at 6 PM"))

    def test_build_upi_link(self) -> None:
        url = _build_upi_link("BESCOM", 2450.0, "Electricity bill")
        self.assertTrue(url.startswith("upi://pay?"))
        self.assertIn("am=2450.00", url)
        self.assertIn("cu=INR", url)
        self.assertIn("pn=BESCOM", url)

    def test_build_calendar_and_wa_links(self) -> None:
        links = build_calendar_and_wa_links(
            title="Send pitch deck",
            counterparty="Rohan",
            direction="outbound",
            due_iso="2026-12-27T18:00:00+05:30",
            draft_text="Hi Rohan, sending the pitch deck shortly.\n\n1. Open deck.",
        )
        self.assertTrue(links["gcal_url"].startswith("https://calendar.google.com/calendar/render?"))
        self.assertTrue(links["whatsapp_url"].startswith("https://wa.me/?text="))
        self.assertIn("BEGIN:VCALENDAR", links["ics_payload"])
        self.assertIn("[PAKKA] Send pitch deck", links["ics_payload"])
        self.assertIn("END:VCALENDAR", links["ics_payload"])

    def test_build_pakka_cowork_spec(self) -> None:
        spec = build_pakka_cowork_spec()
        self.assertEqual(spec.name, "pakka-first-mile-agent")
        self.assertEqual(len(spec.tools or []), 2)
        tool_names = [getattr(t, "name", None) or getattr(t, "__name__", "") for t in (spec.tools or [])]
        self.assertIn("format_first_mile_calendar_pack", tool_names)
        self.assertIn("create_safe_upi_intent", tool_names)
        self.assertIsNotNone(spec.limits)
        self.assertEqual(spec.limits.max_turns, 3)

    def test_voice_agent_tool_schemas(self) -> None:
        schemas = get_voice_agent_tool_schemas()
        names = [s["name"] for s in schemas]
        self.assertEqual(
            names,
            ["lock_commitment_draft", "check_free_ist_slots", "reschedule_commitment"],
        )
        for s in schemas:
            self.assertTrue(s["class"].endswith("Tool"))
            self.assertTrue(len(s["description"]) > 10)


if __name__ == "__main__":
    unittest.main()
