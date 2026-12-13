"""Pipeline tests with a MOCK voice (unit tests only; no Gradium call)."""
import unittest
from gr_audio import tone_wav, wav_info
from gr_core import DocumentConfig, Status
from gr_pipeline import read_document

CFG = DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")
DOC = """Invoice No: INV-2026-00457
Issue Date: 14/09/2026
Invoice total: ₹12,50,000
Amount paid: ₹10,000
Interest rate: 8.75%
Account No: 001234
Bill To: Priyanka Venkataraman"""


class MockVoice:
    def __init__(self, fn):
        self.fn, self.calls = fn, []

    def can_afford(self, text):
        return True

    def speak(self, text, *, tag, temp):
        self.calls.append(text)
        return {"audio": tone_wav(0.5), "transcript": self.fn(text, len(self.calls)), "tts_session": f"mock-{len(self.calls)}", "stt_session": f"mock-s{len(self.calls)}",
                "credits": 50, "tts_latency": 0.0, "stt_latency": 0.0}

    def synthesize(self, text, *, tag, temp):
        self.calls.append(text)
        return {"audio": tone_wav(0.5), "tts_session": "mock", "credits": len(text), "tts_latency": 0.0}


GOOD = ("Invoice number INV-2026-00457. Issue date, September 14th, 2026. Invoice total, 12 lakh 50,000 rupees. Amount paid, rupees 10,000. "
        "Interest rate, 8.75%. Account number 001234. Bill to Priyanka Venkataraman.")


class TestPipeline(unittest.TestCase):
    def test_end_to_end_mock_all_pass(self):
        v = MockVoice(lambda t, n: GOOD)
        rep = read_document(DOC, CFG, voice=v)
        bad = [(r.entity_id, r.status, r.codes) for r in rep.results.values() if r.status != Status.VERIFIED]
        self.assertEqual(bad, [])
        self.assertTrue(rep.all_critical_pass())
        self.assertGreater(rep.audio_s, 0.4)
        self.assertEqual(rep.counts()["VERIFIED"], len(rep.document.entities))

    def test_report_serializes(self):
        rep = read_document(DOC, CFG, voice=MockVoice(lambda t, n: GOOD))
        from gr_core import canonical_json
        self.assertIn("VERIFIED", canonical_json(rep.to_dict()))
        self.assertEqual(len(rep.sessions()), len(rep.outcomes))

    def test_verify_false_marks_unverifiable_and_never_claims_pass(self):
        v = MockVoice(lambda t, n: GOOD)
        rep = read_document(DOC, CFG, voice=v, verify=False)
        self.assertTrue(all(r.status == Status.UNVERIFIABLE for r in rep.results.values()))
        self.assertFalse(rep.all_critical_pass())

    def test_seeded_stt_error_is_repaired_or_flagged_never_silent(self):
        def fn(t, n):
            return GOOD.replace("12 lakh 50,000", "1,250" if n == 1 else "12 lakh 50,000")
        rep = read_document(DOC, CFG, voice=MockVoice(fn))
        tot = next(e for e in rep.document.entities if e.role == "invoice_total")
        self.assertEqual(rep.results[tot.id].status, Status.CORRECTED_AND_VERIFIED)


if __name__ == "__main__":
    unittest.main()
