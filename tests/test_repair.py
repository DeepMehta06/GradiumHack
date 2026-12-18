"""MOCK voice for unit tests only: transcripts are scripted by the test, no Gradium call is made."""
import unittest
from gr_audio import tone_wav
from gr_core import DocumentConfig, RunConfig, Status
from gr_extract import extract, plan_chunks
from gr_repair import RepairEngine

CFG = DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")
DOC = "Invoice total: ₹15,000\nAmount paid: ₹10,000"
GOOD = "Invoice total, rupees 15,000. Amount paid, rupees 10,000."
BAD_TOTAL = "Invoice total, rupees 50,000. Amount paid, rupees 10,000."
BAD_PAID = "Invoice total, rupees 15,000. Amount paid, rupees 1,000."
UNCERTAIN = "Invoice total, 15,000. Amount paid, rupees 10,000."


class MockVoice:
    def __init__(self, fn, afford=True):
        self.fn, self.afford, self.calls = fn, afford, []

    def can_afford(self, text):
        return self.afford

    def speak(self, text, *, tag, temp):
        self.calls.append((tag, text, temp))
        return {"audio": tone_wav(0.2), "transcript": self.fn(text, len(self.calls), temp), "tts_session": f"mock-tts-{len(self.calls)}",
                "stt_session": f"mock-stt-{len(self.calls)}", "credits": 100, "tts_latency": 0.0, "stt_latency": 0.0}


def setup(fn, **kw):
    d = extract(DOC, CFG)
    chunk = plan_chunks(d)[0]
    v = MockVoice(fn, **kw)
    return d, chunk, v, RepairEngine(v, CFG, RunConfig())


def st(out, d, role):
    e = next(x for x in d.entities if x.role == role)
    return next(r for r in out.final if r.entity_id == e.id)


class TestRepair(unittest.TestCase):
    def test_clean_first_attempt_one_call(self):
        d, ch, v, eng = setup(lambda t, n, tmp: GOOD)
        out = eng.run(ch, d.text)
        self.assertEqual(len(v.calls), 1)
        self.assertTrue(all(r.status == Status.VERIFIED for r in out.final))
        self.assertEqual(out.stop_reason, "all_determinate")

    def test_targeted_style_change_corrects_only_failing(self):
        def fn(t, n, tmp):
            return GOOD if "50,000" not in t and "15,000 rupees" in t else BAD_TOTAL
        d, ch, v, eng = setup(fn)
        out = eng.run(ch, d.text)
        self.assertEqual(st(out, d, "invoice_total").status, Status.CORRECTED_AND_VERIFIED)
        self.assertEqual(st(out, d, "amount_paid").status, Status.VERIFIED)
        a1, a2 = out.attempts[0], out.attempts[1]
        paid = next(e.id for e in d.entities if e.role == "amount_paid")
        self.assertEqual(a1.styles[paid], a2.styles[paid])
        self.assertEqual(len(a2.changed), 1)
        self.assertIn("15,000 rupees", a2.text)

    def test_regression_rejected(self):
        def fn(t, n, tmp):
            return BAD_TOTAL if n == 1 else BAD_PAID
        d, ch, v, eng = setup(fn)
        out = eng.run(ch, d.text)
        self.assertEqual(out.best, 0)
        self.assertTrue(out.attempts[1].regressed)
        self.assertEqual(st(out, d, "amount_paid").status, Status.VERIFIED)
        self.assertEqual(st(out, d, "invoice_total").status, Status.UNRESOLVED)

    def test_bounded_attempts_unresolved(self):
        d, ch, v, eng = setup(lambda t, n, tmp: BAD_TOTAL)
        out = eng.run(ch, d.text)
        self.assertLessEqual(len(v.calls), RunConfig().max_attempts_per_chunk)
        self.assertEqual(st(out, d, "invoice_total").status, Status.UNRESOLVED)
        self.assertEqual(out.stop_reason, "max_attempts")

    def test_no_repair_leaves_mismatch(self):
        d, ch, v, eng = setup(lambda t, n, tmp: BAD_TOTAL)
        out = eng.run(ch, d.text, repair=False)
        self.assertEqual(len(v.calls), 1)
        self.assertEqual(st(out, d, "invoice_total").status, Status.MISMATCH)

    def test_retry_mode_same_text_resamples(self):
        d, ch, v, eng = setup(lambda t, n, tmp: BAD_TOTAL if n == 1 else GOOD)
        out = eng.run(ch, d.text, mode="retry")
        texts = {c[1] for c in v.calls}
        self.assertEqual(len(texts), 1)
        self.assertEqual(len({c[2] for c in v.calls}), 2)
        self.assertEqual(st(out, d, "invoice_total").status, Status.CORRECTED_AND_VERIFIED)

    def test_uncertainty_is_not_correction(self):
        d, ch, v, eng = setup(lambda t, n, tmp: BAD_TOTAL if n == 1 else UNCERTAIN)
        out = eng.run(ch, d.text)
        self.assertNotIn(st(out, d, "invoice_total").status, (Status.VERIFIED, Status.CORRECTED_AND_VERIFIED))

    def test_budget_stop(self):
        d, ch, v, eng = setup(lambda t, n, tmp: BAD_TOTAL, afford=False)
        out = eng.run(ch, d.text)
        self.assertEqual(len(v.calls), 0)
        self.assertEqual(out.stop_reason, "budget")

    def test_ambiguous_entity_is_not_spoken_or_verified(self):
        d = extract("Due Date: 03/04/2026\nAmount paid: ₹10,000", DocumentConfig(default_currency="INR"))
        ch = plan_chunks(d)[0]
        v = MockVoice(lambda t, n, tmp: "Amount paid, rupees 10,000.")
        out = RepairEngine(v, DocumentConfig(default_currency="INR")).run(ch, d.text)
        date = next(r for r in out.final if r.status == Status.AMBIGUOUS)
        self.assertEqual(date.codes, ["INPUT_AMBIGUOUS"])


if __name__ == "__main__":
    unittest.main()


class TestRawMode(unittest.TestCase):
    def test_raw_mode_speaks_document_text_unchanged_and_never_repairs(self):
        d = extract(DOC, CFG)
        ch = plan_chunks(d)[0]
        v = MockVoice(lambda t, n, tmp: BAD_TOTAL)
        out = RepairEngine(v, CFG).run(ch, d.text, verbalize_text=False)
        self.assertEqual(len(v.calls), 1)
        self.assertIn("₹15,000", v.calls[0][1])
        self.assertEqual(out.stop_reason, "repair_disabled")
