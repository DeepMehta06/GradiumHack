"""Seeded fuzz, property, mutation and fault-injection tests. Voices here are MOCKS: no Gradium call is made and no audio is real."""
import random
import unittest
from decimal import Decimal as D

from gr_audio import tone_wav
from gr_core import DocumentConfig, EntityType as T, RunConfig, Status
from gr_extract import extract, plan_chunks, uncovered_tokens
from gr_repair import RepairEngine
from gr_spoken import parse_spoken
from test_bench_regressions import verify_clean

ALPHABET = list("0123456789 ,.:/-–%₹$€£()#\n\t") + list("abcdefghijklmnopqrstuvwxyzABCXYZ") + ["Rs", "INR", "USD", "Dr", "Cr", "Total:", "Invoice", " lakh", " crore", "AM", "pm", "é", "ß", "日本", "\u202f", "\u00a0"]
SPOKEN = ["zero", "one", "two", "three", "five", "ten", "twenty", "hundred", "thousand", "lakh", "million", "point", "and", "rupees", "dollars", "cents",
          "paise", "percent", "minus", "debit", "credit", "o'clock", "am", "pm", "I", "N", "V", "-", ",", ".", "12", "1,23,456", "₹", "$", "of", "the"]


class TestRobustnessFuzz(unittest.TestCase):
    def test_extractor_never_raises_and_spans_are_consistent(self):
        rng = random.Random(20261213)
        for _ in range(2500):
            text = "".join(rng.choice(ALPHABET) for _ in range(rng.randint(0, 120)))
            cfg = rng.choice([DocumentConfig(), DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR"),
                              DocumentConfig(date_order="MDY", default_currency="USD")])
            doc = extract(text, cfg)
            spans = sorted(e.span for e in doc.entities)
            for (a, z) in spans:
                self.assertTrue(0 <= a < z <= len(text), (text, a, z))
            for (a0, z0), (a1, z1) in zip(spans, spans[1:]):
                self.assertLessEqual(z0, a1, text)
            uncovered_tokens(doc)
            plan_chunks(doc)

    def test_spoken_parser_never_raises_on_token_soup(self):
        rng = random.Random(7)
        for _ in range(3000):
            text = " ".join(rng.choice(SPOKEN) for _ in range(rng.randint(0, 40)))
            parse_spoken(text)

    def test_extremely_large_inputs_complete(self):
        parse_spoken("nine " * 400)
        extract("₹" + "9" * 5000 + " and " + "1,23," * 800, DocumentConfig())
        extract("\n".join(f"Invoice no: INV-{i:05d}  Total: ${i}.00" for i in range(2000)), DocumentConfig(default_currency="USD"))

    def test_empty_and_whitespace_documents(self):
        for t in ("", " ", "\n\n", "\t"):
            doc = extract(t, DocumentConfig())
            self.assertEqual(doc.entities, [])
            self.assertEqual(plan_chunks(doc), [])


def rand_money(rng):
    style = rng.choice(["INTL", "INDIAN"])
    whole = rng.choice([rng.randint(1, 999), rng.randint(1000, 99999), rng.randint(100000, 99999999)])
    cents = rng.choice([None, rng.randint(0, 99)])
    digits = f"{whole:,}" if style == "INTL" else _indian(whole)
    s = digits + (f".{cents:02d}" if cents is not None else "")
    return ("$" + s, DocumentConfig(default_currency="USD")) if style == "INTL" else ("₹" + s, DocumentConfig(default_currency="INR", number_style="INDIAN", date_order="DMY"))


def _indian(n):
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


class TestRoundTripProperty(unittest.TestCase):
    def test_random_amounts_percentages_dates_and_ids_verify_when_spoken_cleanly(self):
        rng = random.Random(99)
        n = 0
        for _ in range(600):
            kind = rng.choice(["money", "money", "pct", "date", "id"])
            if kind == "money":
                m, cfg = rand_money(rng)
                text = f"Amount due: {m}"
            elif kind == "pct":
                text, cfg = f"Tax rate: {rng.randint(1, 99)}.{rng.randint(0, 99):02d}%", DocumentConfig()
            elif kind == "date":
                text, cfg = f"Due date: {rng.randint(13, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(2020, 2030)}", DocumentConfig(date_order="DMY")
            else:
                text, cfg = f"Invoice no: INV-{rng.randint(10000, 99999)}-{rng.randint(10, 99)}", DocumentConfig()
            out = verify_clean(text, cfg)
            self.assertTrue(out, text)
            self.assertTrue(all(s == "VERIFIED" for _a, s, _c in out), (text, out))
            n += 1
        self.assertEqual(n, 600)


class TestMutationDetection(unittest.TestCase):
    def test_every_single_digit_change_is_flagged(self):
        rng = random.Random(5)
        checked = 0
        for _ in range(400):
            m, cfg = rand_money(rng)
            digits = [i for i, c in enumerate(m) if c.isdigit()]
            i = rng.choice(digits)
            new = rng.choice([c for c in "0123456789" if c != m[i]])
            mutated = m[:i] + new + m[i + 1:]
            if i == digits[0] and new == "0":
                continue
            base = extract(f"Amount due: {m}", cfg)
            alt = extract(f"Amount due: {mutated}", cfg)
            from gr_verbalize import render_chunk, verbalize
            ch_b, ch_a = plan_chunks(base)[0], plan_chunks(alt)[0]
            spoken = render_chunk(ch_a, {e.id: verbalize(e, None, cfg) for e in ch_a.entities}, alt.text)
            res, _ = RepairEngine(None, cfg)._verify(ch_b, spoken)
            self.assertNotEqual(res[0].status, Status.VERIFIED, (m, mutated, spoken))
            checked += 1
        self.assertGreater(checked, 350)


class ScriptedVoice:
    """MOCK voice. mode selects the injected fault."""

    def __init__(self, mode):
        self.mode, self.calls = mode, 0

    def can_afford(self, text):
        return True

    def speak(self, text, *, tag, temp):
        self.calls += 1
        if self.mode == "raise":
            raise RuntimeError("503 upstream")
        transcript = {"none": None, "empty": "", "garbage": "\x00 ??? ###", "wrong_type": 12345}.get(self.mode, "")
        return {"audio": tone_wav(0.1), "transcript": transcript, "tts_session": "mock", "stt_session": "mock", "credits": 10, "tts_latency": 0.0, "stt_latency": 0.0}


class TestFaultInjection(unittest.TestCase):
    def run_mode(self, mode):
        cfg = DocumentConfig(date_order="DMY", default_currency="INR")
        doc = extract("Invoice total: ₹15,000\nAmount paid: ₹10,000", cfg)
        ch = plan_chunks(doc)[0]
        voice = ScriptedVoice(mode)
        return RepairEngine(voice, cfg, RunConfig()).run(ch, doc.text), voice

    def test_no_fault_ever_produces_a_verified_status(self):
        for mode in ("none", "empty", "garbage", "wrong_type", "raise"):
            out, _ = self.run_mode(mode)
            self.assertTrue(out.final, mode)
            for r in out.final:
                self.assertNotIn(r.status, (Status.VERIFIED, Status.CORRECTED_AND_VERIFIED), (mode, r))

    def test_voice_exception_is_contained_and_recorded(self):
        out, voice = self.run_mode("raise")
        self.assertEqual(voice.calls, 1)
        self.assertTrue(out.stop_reason.startswith("voice_error:RuntimeError"))
        self.assertTrue(all(r.status == Status.NEEDS_HUMAN_REVIEW and "VOICE_ERROR" in r.codes for r in out.final))


if __name__ == "__main__":
    unittest.main()
