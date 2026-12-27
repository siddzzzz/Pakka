from __future__ import annotations

import io
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config import PRISM_THRESHOLDS, SUPPORTED_LANGUAGES
from backend.db import Base, Commitment, sanitize_session_id
from backend.main import _compact_ledger_item, _strip_audio_for_ws
from backend.services.assistant_service import _fmt_min, find_free_slots
from backend.services.clone_service import _zero_and_close
from backend.services.cowork_service import (
    _parse_due_dt,
    build_calendar_and_wa_links,
    create_safe_upi_intent,
    format_first_mile_calendar_pack,
)
from backend.services.demo_service import DEMO_SCENARIOS
from backend.services.email_service import _decode_str, _is_promotional_email
from backend.services.llm_service import _format_debrief_md, _parse_json_safely as llm_parse_json
from backend.services.pipeline import _detect_collision, serialize_commitment, serialize_utterance
from backend.services.prism_service import _extract_choice_probs
from backend.services.stt_service import _extract_transcript, _normalize_dictate_lang
from backend.services.token_factory_service import _parse_json as tf_parse_json


def _make_memory_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    return engine, sessionmaker(bind=engine)()


class TestSessionAndHTTPHelpers(unittest.TestCase):
    def test_sanitize_session_id_normalizes_valid_and_rejects_bad(self) -> None:
        self.assertEqual(sanitize_session_id("abc_123-XYZ"), "abc_123-XYZ")
        self.assertEqual(sanitize_session_id("  sess-0123  "), "sess-0123")
        self.assertEqual(sanitize_session_id("short"), "default")
        self.assertEqual(sanitize_session_id(""), "default")
        self.assertEqual(sanitize_session_id(None), "default")
        self.assertEqual(sanitize_session_id("../../etc/passwd"), "default")
        self.assertEqual(sanitize_session_id("!!!"), "default")
        self.assertEqual(sanitize_session_id("a" * 120), "default")

    def test_strip_audio_for_ws_removes_only_audio_base64(self) -> None:
        ev = {"type": "COLLISION_DETECTED", "audio_base64": "AAAA", "spoken_alert": "Clash!"}
        out = _strip_audio_for_ws(ev)
        self.assertNotIn("audio_base64", out)
        self.assertEqual(out["spoken_alert"], "Clash!")
        self.assertIn("audio_base64", ev)

    def test_strip_audio_for_ws_noop_when_absent(self) -> None:
        ev = {"type": "RESCHEDULED", "id": "1"}
        self.assertIs(_strip_audio_for_ws(ev), ev)

    def test_compact_ledger_item_replaces_ics_payload_with_marker(self) -> None:
        item = {"id": "c1", "ics_payload": "BEGIN:VCALENDAR\nEND:VCALENDAR"}
        comp = _compact_ledger_item(item)
        self.assertEqual(comp["ics_payload"], "1")
        self.assertEqual(_compact_ledger_item({"id": "c2", "ics_payload": None})["ics_payload"], None)


class TestSTTAndBufferPurge(unittest.TestCase):
    def test_normalize_dictate_lang_accepts_supported_codes(self) -> None:
        for code in ("hi-IN", "bn-IN", "ta-IN", "te-IN", "kn-IN", "ml-IN", "mr-IN", "gu-IN", "pa-IN", "od-IN", "en-IN"):
            self.assertEqual(_normalize_dictate_lang(code), code)

    def test_normalize_dictate_lang_defaults_unknown_to_hi_in(self) -> None:
        for bad in ("fr-FR", "xx-YY", "", "unknown"):
            self.assertEqual(_normalize_dictate_lang(bad), "hi-IN")

    def test_extract_transcript_handles_objects_and_dicts(self) -> None:
        self.assertEqual(_extract_transcript(SimpleNamespace(text="  hi there  ")), "hi there")
        self.assertEqual(_extract_transcript(SimpleNamespace(transcript="kal bill")), "kal bill")
        self.assertEqual(_extract_transcript({"output": "done"}), "done")
        self.assertEqual(_extract_transcript(None), "")

    def test_zero_and_close_purges_bytesio_in_ram(self) -> None:
        buf = io.BytesIO(b"secret audio frame bytes")
        _zero_and_close(buf)
        self.assertTrue(buf.closed)


class TestCoworkLinksAndTools(unittest.TestCase):
    def test_parse_due_dt_handles_ist_and_invalid_values(self) -> None:
        dt = _parse_due_dt("2026-12-27T18:00:00+05:30")
        self.assertEqual(dt.hour, 18)
        self.assertIsNotNone(dt.tzinfo)
        dt_fb = _parse_due_dt("not-a-date")
        self.assertIsNotNone(dt_fb.tzinfo)
        dt_none = _parse_due_dt(None)
        self.assertIsNotNone(dt_none.tzinfo)

    def test_build_calendar_and_wa_links_produces_all_three(self) -> None:
        links = build_calendar_and_wa_links(
            "Send pitch deck", "Rohan", "outbound", "2026-12-27T18:00:00+05:30", "Sending deck now."
        )
        self.assertIn("calendar.google.com", links["gcal_url"])
        self.assertIn("wa.me", links["whatsapp_url"])
        self.assertIn("BEGIN:VCALENDAR", links["ics_payload"])
        self.assertIn("Send pitch deck", links["ics_payload"])

    def test_build_calendar_and_wa_links_handles_missing_due_iso(self) -> None:
        links = build_calendar_and_wa_links("Call mom", "Mom", "outbound", None, "Calling soon")
        self.assertIn("calendar.google.com", links["gcal_url"])
        self.assertIn("BEGIN:VEVENT", links["ics_payload"])

    def test_cowork_function_tools_return_structured_packs(self) -> None:
        pack = format_first_mile_calendar_pack("Pitch deck", "2026-12-27T18:00:00+05:30", "Rohan", "Draft")
        self.assertIn("gcal_url", pack)
        self.assertIn("whatsapp_url", pack)
        upi = create_safe_upi_intent("BESCOM", 1800.0, "Power bill")
        self.assertIn("upi://pay?", upi)
        self.assertIn("1800.00", upi)


class TestDebriefAndJSONParsers(unittest.TestCase):
    def test_format_debrief_md_includes_all_sections(self) -> None:
        md = _format_debrief_md(
            stats={"locked": 2, "inbound": 1, "fillers_blocked": 3, "collisions": 1},
            outbound=[{"title": "Send deck", "counterparty": "Rohan"}],
            inbound=[{"title": "Rent receipt", "counterparty": "Priya"}],
            tomorrow_needs_time=[{"title": "Call plumber"}],
        )
        self.assertIn("Locked", md)
        self.assertIn("Send deck", md)
        self.assertIn("Rent receipt", md)
        self.assertIn("Call plumber", md)

    def test_format_debrief_md_handles_empty_day(self) -> None:
        md = _format_debrief_md(
            stats={"locked": 0, "inbound": 0, "fillers_blocked": 0, "collisions": 0},
            outbound=[],
            inbound=[],
        )
        self.assertIsInstance(md, str)
        self.assertGreater(len(md), 10)

    def test_llm_and_tf_json_parsers_handle_fences_and_noise(self) -> None:
        raw = 'Sure! Here is JSON:\n```json\n{"classification": "hard", "confidence": 0.91}\n```'
        self.assertEqual(llm_parse_json(raw)["classification"], "hard")
        self.assertEqual(tf_parse_json(raw)["classification"], "hard")
        self.assertEqual(llm_parse_json("totally invalid text"), {})
        self.assertEqual(tf_parse_json("not json"), {})


class TestPrismThresholdsAndExtraction(unittest.TestCase):
    def test_thresholds_ordered_strictly(self) -> None:
        self.assertGreater(PRISM_THRESHOLDS["hard"], PRISM_THRESHOLDS["soft"])
        self.assertGreater(PRISM_THRESHOLDS["soft"], 0.0)
        self.assertLessEqual(PRISM_THRESHOLDS["hard"], 1.0)

    def test_extract_choice_probs_from_model_dump_and_dict(self) -> None:
        keys = ["hard_commitment", "soft_maybe", "polite_filler"]
        obj = SimpleNamespace(model_dump=lambda: {"probabilities": {"hard_commitment": 8, "soft_maybe": 1, "polite_filler": 1}})
        probs = _extract_choice_probs(obj, keys)
        self.assertAlmostEqual(probs["hard_commitment"], 0.8, places=3)
        self.assertAlmostEqual(sum(probs.values()), 1.0, places=3)

        d = {"scores": {"hard_commitment": 0.5, "soft_maybe": 0.5, "polite_filler": 0.0}}
        probs2 = _extract_choice_probs(d, keys)
        self.assertAlmostEqual(probs2["hard_commitment"], 0.5, places=3)

    def test_extract_choice_probs_unknown_shape_returns_uniform(self) -> None:
        keys = ["a", "b", "c"]
        probs = _extract_choice_probs(SimpleNamespace(foo="bar"), keys)
        for k in keys:
            self.assertAlmostEqual(probs[k], 0.333, places=2)


class TestAssistantTimeWindowsAndCollisions(unittest.TestCase):
    def setUp(self) -> None:
        self.engine, self.db = _make_memory_db()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_fmt_min_edge_cases(self) -> None:
        self.assertEqual(_fmt_min(0), "12:00 AM")
        self.assertEqual(_fmt_min(9 * 60 + 5), "9:05 AM")
        self.assertEqual(_fmt_min(12 * 60), "12:00 PM")
        self.assertEqual(_fmt_min(18 * 60 + 30), "6:30 PM")

    def test_find_free_slots_splits_around_booked_blocks(self) -> None:
        self.db.add(
            Commitment(
                id="cmt_blk_1",
                title="Meeting",
                direction="outbound",
                counterparty="Team",
                due_iso="2026-12-27T10:00:00+05:30",
                status="scheduled",
                sincerity_prob=0.95,
                created_at="2026-12-27T08:00:00+05:30",
            )
        )
        self.db.add(
            Commitment(
                id="cmt_blk_2",
                title="Dentist",
                direction="outbound",
                counterparty="Doctor",
                due_iso="2026-12-27T16:00:00+05:30",
                status="scheduled",
                sincerity_prob=0.95,
                created_at="2026-12-27T08:00:00+05:30",
            )
        )
        self.db.commit()
        slots = find_free_slots(self.db, "2026-12-27", min_slot_min=60)
        self.assertGreaterEqual(len(slots), 3)
        # 8-10 AM, 11 AM-4 PM, 5-10 PM
        self.assertEqual(slots[0]["start_min"], 8 * 60)
        self.assertEqual(slots[0]["end_min"], 10 * 60)

    def test_detect_collision_excludes_self_and_distant_tasks(self) -> None:
        self.db.add(
            Commitment(
                id="cmt_col_1",
                title="Standup",
                direction="outbound",
                counterparty="Team",
                due_iso="2026-12-27T10:00:00+05:30",
                status="scheduled",
                sincerity_prob=0.95,
                created_at="2026-12-27T08:00:00+05:30",
            )
        )
        self.db.commit()
        self.assertEqual(_detect_collision(self.db, "2026-12-27T10:30:00+05:30"), "cmt_col_1")
        self.assertIsNone(_detect_collision(self.db, "2026-12-27T10:30:00+05:30", exclude_id="cmt_col_1"))
        self.assertIsNone(_detect_collision(self.db, "2026-12-27T12:00:00+05:30"))
        self.assertIsNone(_detect_collision(self.db, None))
        self.assertIsNone(_detect_collision(self.db, "bad-iso"))

    def test_serialize_commitment_rounds_probs(self) -> None:
        c = Commitment(
            id="cmt_ser_1",
            title="Test",
            direction="outbound",
            counterparty="Self",
            due_iso=None,
            status="scheduled",
            sincerity_prob=0.9123456,
            deferral_risk_prob=0.1234567,
            created_at="2026-12-27T08:00:00+05:30",
        )
        out = serialize_commitment(c)
        self.assertEqual(out["sincerity_prob"], 0.9123)
        self.assertEqual(out["deferral_risk_prob"], 0.1235)

    def test_serialize_utterance_handles_corrupt_scores_json(self) -> None:
        u = SimpleNamespace(
            id="u1",
            timestamp_ist="2026-12-27T10:00:00+05:30",
            source_type="ambient_mic",
            stt_engine="saaras",
            detected_lang="hi-IN",
            transcript_text="hello",
            audio_purged=True,
            classification="filler",
            prism_scores_json="{broken",
        )
        out = serialize_utterance(u)
        self.assertEqual(out["prism_scores"], {"hard": 0.0, "soft": 0.0, "filler": 1.0})


class TestEmailAndDemoCatalog(unittest.TestCase):
    def test_decode_str_plain_and_empty(self) -> None:
        self.assertEqual(_decode_str("Hello World"), "Hello World")
        self.assertEqual(_decode_str(""), "")
        self.assertEqual(_decode_str(None), "")

    def test_promo_filter_variants(self) -> None:
        for subj, body in (
            ("Mega Sale 50% off", "Shop now"),
            ("Coupon inside", "Apply promo code SAVE10"),
            ("Newsletter", "Click to unsubscribe anytime"),
        ):
            self.assertTrue(_is_promotional_email(subj, body), subj)

    def test_demo_scenarios_well_formed(self) -> None:
        self.assertGreaterEqual(len(DEMO_SCENARIOS), 4)
        for sc in DEMO_SCENARIOS:
            self.assertIn("text", sc)
            self.assertIn("language_code", sc)
            self.assertIn("stt_engine", sc)

    def test_supported_languages_include_ten_indic_plus_english(self) -> None:
        codes = {l["code"] for l in SUPPORTED_LANGUAGES}
        for required in ("hi-IN", "ta-IN", "te-IN", "kn-IN", "ml-IN", "bn-IN", "mr-IN", "gu-IN", "pa-IN", "od-IN", "en-IN"):
            self.assertIn(required, codes)


class TestSTTAndTTSMockedPaths(unittest.TestCase):
    def test_stt_saaras_auto_uses_unknown_and_purges(self) -> None:
        from backend.services.stt_service import transcribe_ephemeral

        fake_client = SimpleNamespace(
            speech_to_text=SimpleNamespace(
                transcribe=lambda **_kw: SimpleNamespace(text="kal 10 baje bill", language_code="hi-IN")
            )
        )
        with patch("backend.services.stt_service.get_sarvam_client", return_value=fake_client), patch(
            "backend.services.stt_service.log_telemetry"
        ):
            res = transcribe_ephemeral(b"RIFF0000WAVE", mode="auto", language_code="hi-IN")
        self.assertEqual(res["stt_engine"], "saaras")
        self.assertEqual(res["detected_lang"], "hi-IN")
        self.assertTrue(res["audio_purged"])
        self.assertEqual(res["bytes_saved"], 0)

    def test_stt_dictate_retries_on_saaras_after_api_error(self) -> None:
        from sarvamai.core.api_error import ApiError
        from backend.services.stt_service import transcribe_ephemeral

        def bad_dictate(**_kw):
            raise ApiError(status_code=400, body="unsupported codec")

        fake_client = SimpleNamespace(
            dictate=SimpleNamespace(transcribe=bad_dictate),
            speech_to_text=SimpleNamespace(
                transcribe=lambda **_kw: SimpleNamespace(text="recovered text", language_code="hi-IN")
            ),
        )
        with patch("backend.services.stt_service.get_sarvam_client", return_value=fake_client), patch(
            "backend.services.stt_service.log_telemetry"
        ):
            res = transcribe_ephemeral(b"audio-bytes", mode="dictate", language_code="hi-IN")
        self.assertEqual(res["stt_engine"], "saaras")
        self.assertEqual(res["transcript"], "recovered text")
        self.assertTrue(res["audio_purged"])

    def test_tts_empty_text_skips_api_call(self) -> None:
        from backend.services.tts_service import synthesize_speech

        res = synthesize_speech("   ", language_code="hi-IN")
        self.assertIsNone(res["audio_base64"])
        self.assertEqual(res["format"], "mp3")

    def test_tts_returns_mp3_base64_from_mocked_bulbul(self) -> None:
        from backend.services.tts_service import synthesize_speech

        fake_client = SimpleNamespace(
            text_to_speech=SimpleNamespace(
                convert=lambda **_kw: SimpleNamespace(audios=["UklGRg=="])
            )
        )
        with patch("backend.services.tts_service.get_sarvam_client", return_value=fake_client), patch(
            "backend.services.tts_service.log_telemetry"
        ):
            res = synthesize_speech("Kal **6 baje** bill bharo https://example.com", language_code="hi-IN")
        self.assertEqual(res["audio_base64"], "UklGRg==")
        self.assertEqual(res["format"], "mp3")

    def test_translate_empty_text_returns_cleanly(self) -> None:
        from backend.services.translate_service import translate_text

        res = translate_text("  ", target_language_code="ta-IN")
        self.assertEqual(res["translated_text"], "")
        self.assertTrue(res["integrity_ok"])

    def test_translate_uses_sarvam_translate_when_mayura_raises_api_error(self) -> None:
        from sarvamai.core.api_error import ApiError
        from backend.services.translate_service import translate_text

        calls = []

        def fake_translate(**kw):
            calls.append(kw["model"])
            if len(calls) == 1:
                raise ApiError(status_code=503, body="busy")
            return SimpleNamespace(translated_text="பில் 2450")

        fake_client = SimpleNamespace(text=SimpleNamespace(translate=fake_translate))
        with patch("backend.services.translate_service.get_sarvam_client", return_value=fake_client), patch(
            "backend.services.translate_service.log_telemetry"
        ):
            res = translate_text("Bill 2450", target_language_code="ta-IN")
        self.assertEqual(res["model"], "sarvam-translate:v1")
        self.assertTrue(res["integrity_ok"])
        self.assertEqual(len(calls), 2)

    def test_prism_evaluate_sincerity_classifies_hard_soft_filler(self) -> None:
        from backend.services.prism_service import evaluate_sincerity

        cases = [
            ({"hard_commitment": 0.92, "soft_maybe": 0.05, "polite_filler": 0.03}, "hard", "scheduled"),
            ({"hard_commitment": 0.55, "soft_maybe": 0.35, "polite_filler": 0.10}, "soft", "soft_maybe"),
            ({"hard_commitment": 0.05, "soft_maybe": 0.10, "polite_filler": 0.85}, "filler", "filler_dropped"),
        ]
        for probs, exp_cls, exp_status in cases:
            fake_client = SimpleNamespace(
                decisions=SimpleNamespace(
                    create=lambda **_kw: SimpleNamespace(answers={"sincerity": SimpleNamespace(probabilities=probs)})
                )
            )
            with patch("backend.services.prism_service.get_sarvam_client", return_value=fake_client), patch(
                "backend.services.prism_service.log_telemetry"
            ):
                out = evaluate_sincerity("quote", "ctx")
            self.assertEqual(out["classification"], exp_cls)
            self.assertEqual(out["status"], exp_status)

    def test_prism_deferral_risk_triggers_only_on_two_plus_loop(self) -> None:
        from backend.services.prism_service import evaluate_deferral_risk

        fake_client = SimpleNamespace(
            decisions=SimpleNamespace(
                create=lambda **_kw: SimpleNamespace(
                    answers={"deferral_type": SimpleNamespace(probabilities={"procrastination_loop": 0.88, "legitimate_reschedule": 0.12})}
                )
            )
        )
        with patch("backend.services.prism_service.get_sarvam_client", return_value=fake_client), patch(
            "backend.services.prism_service.log_telemetry"
        ):
            r1 = evaluate_deferral_risk("Task", 1, "later")
            r2 = evaluate_deferral_risk("Task", 2, "later")
        self.assertFalse(r1["trigger_circuit_breaker"])
        self.assertTrue(r2["trigger_circuit_breaker"])

    def test_token_factory_race_computes_speedup_multiplier(self) -> None:
        from backend.services.token_factory_service import run_prism_vs_token_factory_race

        fake_tf = {
            "models": [
                {"model": "qwen", "status": "ok", "latency_ms": 400, "classification": "hard", "confidence": 0.9},
                {"model": "gemma", "status": "ok", "latency_ms": 600, "classification": "hard", "confidence": 0.85},
            ],
            "agreement": "2/2 models agree: HARD",
        }
        fake_prism = {
            "classification": "hard",
            "sincerity_prob": 0.94,
            "scores": {"hard": 0.94, "soft": 0.04, "filler": 0.02},
        }
        with patch("backend.services.token_factory_service.evaluate_sincerity", return_value=fake_prism), patch(
            "backend.services.token_factory_service.verify_with_token_factory", return_value=fake_tf
        ):
            race = run_prism_vs_token_factory_race("Kal 6 baje bill bharna hai")
        self.assertEqual(race["avg_token_factory_ms"], 500)
        self.assertEqual(len(race["models"]), 3)
        self.assertGreater(race["speedup_multiplier"], 0)


if __name__ == "__main__":
    unittest.main()
