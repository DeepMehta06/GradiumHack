import unittest
import requests
import fakes  # noqa: F401
from fakes import FakeResp, FakeSession, ok_tts, ok_stt
from gr_audio import assemble, tone_wav, wav_info, validate_tts_wav
from gr_budget import BudgetGuard, Ledger
from gr_core import ApiError, BudgetExceeded, RunConfig, stable_hash
from gr_http import GradiumClient


def client(script, budget=None, balance=None):
    led = Ledger()
    g = BudgetGuard(led, budget, balance_start=balance)
    c = GradiumClient("MOCK", led, g, RunConfig(max_retries=2), session=FakeSession(script), sleep=lambda s: None)
    return c, led, g


class TestHttp(unittest.TestCase):
    def test_tts_ok_records_session_id(self):
        c, led, _ = client([ok_tts("SID-A")])
        r = c.tts("Hello there, this is a test.", phase="scratch", tag="t")
        self.assertEqual(r.session_id, "SID-A")
        self.assertEqual(led.entries[0].credits_est, len("Hello there, this is a test."))
        self.assertTrue(led.entries[0].ok)

    def test_retry_on_429_then_success_counts_only_success(self):
        c, led, _ = client([FakeResp(429, json_body={"detail": "slow"}), ok_tts()])
        c.tts("Retry me please, thank you.", phase="scratch")
        self.assertEqual([e.ok for e in led.entries], [False, True])
        self.assertEqual(led.entries[0].credits_est, 0)

    def test_5xx_and_timeout_possibly_billed(self):
        c, led, _ = client([FakeResp(500, json_body={"detail": "boom"}), requests.Timeout(), ok_tts()])
        c.tts("Flaky network call text.", phase="scratch")
        self.assertTrue(led.entries[0].possibly_billed and led.entries[1].possibly_billed)
        self.assertEqual(led.spent(), 3 * len("Flaky network call text."))

    def test_4xx_not_retried(self):
        c, led, _ = client([FakeResp(422, json_body={"detail": "bad voice"})])
        with self.assertRaises(ApiError):
            c.tts("Bad request text here.", phase="scratch")
        self.assertEqual(len(led.entries), 1)

    def test_guard_blocks_before_send(self):
        c, led, _ = client([ok_tts()], budget=dict(phase_caps=dict(scratch=10)))
        with self.assertRaises(BudgetExceeded):
            c.tts("This text is longer than ten characters.", phase="scratch")
        self.assertEqual(len(c.http.calls), 0)

    def test_guard_applies_to_stt_and_dictionary_tts(self):
        c, led, _ = client([ok_tts(), ok_stt("hello")], budget=dict(phase_caps=dict(scratch=26)))
        r = c.tts("Twenty five chars here..", phase="scratch", pronunciation_id="DICT1")
        self.assertEqual(c.http.calls[0][2]["json"]["pronunciation_id"], "DICT1")
        with self.assertRaises(BudgetExceeded):
            c.stt(r.audio, phase="scratch")

    def test_reserve_enforced(self):
        c, _, g = client([ok_tts()], balance=25_100)
        with self.assertRaises(BudgetExceeded):
            c.tts("x" * 200, phase="dev")

    def test_stt_parses_text_and_params(self):
        c, _, _ = client([ok_stt("rupees fifteen thousand", "S2")])
        r = c.stt(tone_wav(1.0), phase="scratch", keywords=["Priya"], boost=3)
        self.assertEqual(r.text, "rupees fifteen thousand")
        self.assertEqual(r.session_id, "S2")
        import json
        cfg = json.loads(c.http.calls[0][2]["params"]["json_config"])
        self.assertEqual(cfg["language"], "en")
        self.assertEqual(cfg["keywords"]["boost"], 3)

    def test_too_long_text_rejected(self):
        c, _, _ = client([])
        with self.assertRaises(ValueError):
            c.tts("x" * 1501, phase="scratch")


class TestAudio(unittest.TestCase):
    def test_assemble_duration(self):
        a, b = tone_wav(1.0), tone_wav(0.5)
        out = assemble([a, b], 250)
        self.assertAlmostEqual(wav_info(out).duration_s, 1.75, places=2)

    def test_validate_flags(self):
        self.assertIn("INVALID_WAV", validate_tts_wav(b"junk", 30))
        self.assertIn("AUDIO_SUSPECT_DURATION", validate_tts_wav(tone_wav(0.5), 500))

    def test_hash_stable(self):
        self.assertEqual(stable_hash(RunConfig()), stable_hash(RunConfig()))
        self.assertNotEqual(stable_hash(RunConfig()), stable_hash(RunConfig(tts_temp=0.0)))


if __name__ == "__main__":
    unittest.main()


class TestStreamingWav(unittest.TestCase):
    def test_placeholder_header_fixed(self):
        import struct
        from gr_audio import fix_wav_header
        w = bytearray(tone_wav(1.0))
        struct.pack_into("<I", w, 4, 0xFFFFFFFF)
        struct.pack_into("<I", w, 40, 0xFFFFFFFF)
        fixed, patched = fix_wav_header(bytes(w))
        self.assertTrue(patched)
        self.assertAlmostEqual(wav_info(bytes(w)).duration_s, 1.0, places=2)
        self.assertAlmostEqual(wav_info(fixed).duration_s, 1.0, places=2)


class TestScaledBudget(unittest.TestCase):
    def test_budget_for_balance_scales_and_guard_enforces(self):
        from gr_budget import budget_for_balance
        b = budget_for_balance(20_000)
        self.assertEqual(b["reserve_emergency"] + b["reserve_submission"], 4000)
        self.assertLessEqual(sum(b["phase_caps"].values()), 16_000)
        c, led, g = client([ok_tts()], budget=b)
        r = c.tts("Hello there.", phase="scratch")
        self.assertTrue(r.audio)
