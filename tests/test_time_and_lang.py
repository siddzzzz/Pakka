from __future__ import annotations

import unittest

from backend.services.llm_service import _format_numbered_sentences
from backend.services.pipeline import (
    _fmt_time_short,
    detect_indic_language,
    is_addressed_to_pakka,
    resolve_indian_time_slot,
)


NOW_IST = "2026-12-27T11:30:00+05:30"


class TestIndianTimeSlotResolution(unittest.TestCase):
    def test_aaj_morning_afternoon_evening_night_slots(self) -> None:
        cases = [
            ("aaj subah gym jana hai", "2026-12-27T09:00:00+05:30"),
            ("today morning call mom", "2026-12-27T09:00:00+05:30"),
            ("सुबह चाय के बाद पढ़ना है", "2026-12-27T09:00:00+05:30"),
            ("savere walk jana hai", "2026-12-27T09:00:00+05:30"),
            ("dopahar ko lunch meeting", "2026-12-27T14:00:00+05:30"),
            ("this afternoon finish report", "2026-12-27T14:00:00+05:30"),
            ("दोपहर में बैंक जाना है", "2026-12-27T14:00:00+05:30"),
            ("shaam ko pitch deck bhejna", "2026-12-27T18:00:00+05:30"),
            ("evening call Rohan", "2026-12-27T18:00:00+05:30"),
            ("शाम को किराना लाना है", "2026-12-27T18:00:00+05:30"),
            ("raat ko code push kar dunga", "2026-12-27T21:00:00+05:30"),
            ("tonight pack bag", "2026-12-27T21:00:00+05:30"),
            ("let's have dinner", "2026-12-27T21:00:00+05:30"),
            ("sone se pehle bill pay", "2026-12-27T21:00:00+05:30"),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(resolve_indian_time_slot(text, NOW_IST, None), expected)

    def test_kal_slots(self) -> None:
        cases = [
            ("kal subah dentist jana hai", "2026-12-28T09:00:00+05:30"),
            ("tomorrow afternoon lab viva", "2026-12-28T14:00:00+05:30"),
            ("kal shaam badminton", "2026-12-28T18:00:00+05:30"),
            ("कल रात को पढ़ाई करनी है", "2026-12-28T21:00:00+05:30"),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(resolve_indian_time_slot(text, NOW_IST, None), expected)

    def test_parso_slots(self) -> None:
        cases = [
            ("parso subah train pakadni hai", "2026-12-29T09:00:00+05:30"),
            ("day after tomorrow evening party", "2026-12-29T18:00:00+05:30"),
            ("परसों दोपहर को मीटिंग", "2026-12-29T14:00:00+05:30"),
            ("parso raat dinner plan", "2026-12-29T21:00:00+05:30"),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(resolve_indian_time_slot(text, NOW_IST, None), expected)

    def test_explicit_clock_times_override_slot_defaults(self) -> None:
        cases = [
            ("dinner at 7 pm", "2026-12-27T19:00:00+05:30"),
            ("shaam 7:30 baje milte hain", "2026-12-27T19:30:00+05:30"),
            ("raat 8 baje call karna", "2026-12-27T20:00:00+05:30"),
            ("kal subah 10 am standup", "2026-12-28T10:00:00+05:30"),
            ("midnight 12 am deploy", "2026-12-27T00:00:00+05:30"),
            ("12:15 pm lunch", "2026-12-27T12:15:00+05:30"),
            ("कल शाम 6 बजे", "2026-12-28T18:00:00+05:30"),
            ("dopahar 3 baje dentist", "2026-12-27T15:00:00+05:30"),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(resolve_indian_time_slot(text, NOW_IST, None), expected)

    def test_midnight_placeholder_is_upgraded_while_real_times_preserved(self) -> None:
        self.assertEqual(
            resolve_indian_time_slot("shaam ko call", NOW_IST, "2026-12-29T00:00:00+05:30"),
            "2026-12-29T18:00:00+05:30",
        )
        self.assertEqual(
            resolve_indian_time_slot("raat ko", NOW_IST, "2026-12-29T15:30:00+05:30"),
            "2026-12-29T15:30:00+05:30",
        )

    def test_invalid_iso_and_unmatched_phrase_stay_safe(self) -> None:
        self.assertEqual(resolve_indian_time_slot("kal shaam", "not-a-date", None), None)
        self.assertEqual(resolve_indian_time_slot("kal shaam", NOW_IST, "bad-iso"), "bad-iso")
        self.assertIsNone(resolve_indian_time_slot("general reminder with no slot", NOW_IST, None))

    def test_fmt_time_short_edge_cases(self) -> None:
        self.assertEqual(_fmt_time_short("2026-12-27T18:05:00+05:30"), "6:05 PM")
        self.assertEqual(_fmt_time_short("2026-12-27T09:00:00+05:30"), "9:00 AM")
        self.assertEqual(_fmt_time_short(None), "us time")
        self.assertEqual(_fmt_time_short("invalid"), "us time")


class TestIndicLanguageDetection(unittest.TestCase):
    def test_detects_all_supported_indic_scripts(self) -> None:
        samples = [
            ("நாளை காலை பில் கட்ட வேண்டும்", "ta-IN"),
            ("రేపు ఉదయం బిల్లు కట్టాలి", "te-IN"),
            ("ನಾಳೆ ಬೆಳಿಗ್ಗೆ ಬಿಲ್ ಕಟ್ಟಬೇಕು", "kn-IN"),
            ("നാളെ രാവിലെ ബിൽ അടക്കണം", "ml-IN"),
            ("কাল সকালে বিল জমা দিতে হবে", "bn-IN"),
            ("કાલે સવારે બિલ ભરવું છે", "gu-IN"),
            ("ਕੱਲ੍ਹ ਸਵੇਰੇ ਬਿੱਲ ਭਰਨਾ ਹੈ", "pa-IN"),
            ("ଆସନ୍ତାକାଲି ସକାଳେ ବିଲ୍ ଦେବାକୁ ହେବ", "od-IN"),
            ("कल सुबह बिजली का बिल भरना है", "hi-IN"),
        ]
        for text, expected in samples:
            with self.subTest(expected=expected):
                self.assertEqual(detect_indic_language(text), expected)

    def test_preserves_marathi_for_devanagari_when_caller_selected_mr(self) -> None:
        self.assertEqual(detect_indic_language("उद्या सकाळी बिल भरायचे आहे", default_lang="mr-IN"), "mr-IN")

    def test_latin_text_uses_default_lang_or_en_in(self) -> None:
        self.assertEqual(detect_indic_language("Pay electricity bill tomorrow"), "hi-IN")
        self.assertEqual(detect_indic_language("Pay electricity bill tomorrow", default_lang="en-IN"), "en-IN")
        self.assertEqual(detect_indic_language("Pay electricity bill tomorrow", default_lang=""), "en-IN")

    def test_mixed_script_picks_dominant_language(self) -> None:
        mixed = "Tomorrow সকাল বেলা বিল জমা দিতে হবে and send receipt"
        self.assertEqual(detect_indic_language(mixed), "bn-IN")


class TestSentenceNumbering(unittest.TestCase):
    def test_short_text_unchanged(self) -> None:
        short = "Kal shaam 6 baje pitch deck bhejna hai."
        self.assertEqual(_format_numbered_sentences(short), short)

    def test_long_punctuated_transcript_gets_numbered_lines(self) -> None:
        long_txt = (
            "Aaj office mein kaafi bheed thi aur traffic bhi bahut zyada tha. "
            "Waise kal subah 10 baje electricity bill bharna hai aur uska receipt save karna hai. "
            "Shaam 7 baje sister ke saath dinner plan bhi hai, bhool mat jaana."
        )
        numbered = _format_numbered_sentences(long_txt)
        self.assertIn("[1]", numbered)
        self.assertIn("[2]", numbered)
        self.assertIn("[3]", numbered)

    def test_long_unpunctuated_hinglish_splits_on_pivots(self) -> None:
        long_txt = (
            "yaar aaj match mast tha aur college assignment ka tension alag hai "
            "waise kal subah 10 baje Rohan ko slides bhejna hai bahut zaroori hai "
            "chalo raat 8 baje dinner karte hain aur sab discuss kar lete hain"
        )
        numbered = _format_numbered_sentences(long_txt)
        self.assertIn("[1]", numbered)
        self.assertIn("[2]", numbered)


class TestAddressedToPakka(unittest.TestCase):
    def test_wake_phrases_match(self) -> None:
        for text in (
            "Hey Pakka, kal mera schedule kya hai?",
            "ok pakka, free slots batao",
            "Suno Pakka, set reminder",
            "Pakka, what is due today?",
            "हे पक्का, कल क्या फ्री है?",
            "सुनो पक्का, नोट लिख लो",
        ):
            with self.subTest(text=text):
                self.assertTrue(is_addressed_to_pakka(text, source_type="ambient_mic"))

    def test_direct_help_and_prep_requests_match_without_wake_word(self) -> None:
        for text in (
            "मुझे analysis group के associate role का job interview में help कर दो prepare करने के लिए।",
            "Razorpay interview prep doc bana do please",
            "Help me prepare for my system design round",
            "Passport renewal ke baare mein research for me",
            "Kal ka schedule bata do",
            "Isko samjha do clearly",
        ):
            with self.subTest(text=text):
                self.assertTrue(is_addressed_to_pakka(text, source_type="ambient_mic"))

    def test_casual_filler_and_family_chat_do_not_trigger(self) -> None:
        for text in (
            "Haan yaar pakka milte hain next week",
            "Chalo chai peete hain shaam ko",
            "Mummy dinner mein kya ban raha hai?",
            "Theek hai bhai dekh lenge baad mein",
            "Arey mast movie thi yaar",
        ):
            with self.subTest(text=text):
                self.assertFalse(is_addressed_to_pakka(text, source_type="ambient_mic"))

    def test_manual_text_and_llm_flag_always_pass(self) -> None:
        self.assertTrue(is_addressed_to_pakka("random question", source_type="manual_text"))
        self.assertTrue(is_addressed_to_pakka("random phrase", source_type="ambient_mic", llm_flagged=True))


if __name__ == "__main__":
    unittest.main()
