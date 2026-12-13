import unittest
from gr_core import EntityType, Status
from gr_data import generate, to_jsonl, write_split, verify_hash
from gr_eval import extraction_score, verifier_controls, bootstrap_diff
from gr_extract import extract
from gr_spoken import parse_spoken
from gr_align import Aligner
import os, tempfile


class TestData(unittest.TestCase):
    def test_deterministic_and_split_disjoint(self):
        a, b = generate("dev", 12, 5), generate("dev", 12, 5)
        self.assertEqual(to_jsonl(a), to_jsonl(b))
        dev, val, test = generate("dev", 30, 1), generate("val", 30, 1), generate("test", 30, 1)
        tpl = lambda rs: {r.template for r in rs}
        self.assertFalse(tpl(dev) & tpl(val) or tpl(dev) & tpl(test) or tpl(val) & tpl(test))
        names = lambda rs: {g.surface for r in rs for g in r.gold if g.type == EntityType.NAME}
        self.assertFalse(names(dev) & names(val) or names(dev) & names(test) or names(val) & names(test))

    def test_hash_roundtrip_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.jsonl")
            write_split(generate("test", 5, 1), p)
            self.assertTrue(verify_hash(p))
            with open(p, "a") as f:
                f.write("x")
            self.assertFalse(verify_hash(p))

    def test_gold_spans_match_text(self):
        for r in generate("dev", 20, 3) + generate("val", 10, 3):
            for g in r.gold:
                self.assertEqual(r.text[g.span[0]:g.span[1]], g.surface)

    def test_extraction_recovers_gold_on_dev_val(self):
        for split in ("dev", "val"):
            es = extraction_score(generate(split, 30, 11))
            self.assertEqual((es["missed"], es["wrong"], es["ambiguous"]), (0, 0, 0), es["detail"][:5])

    def test_extraction_counts_a_miss(self):
        r = generate("dev", 1, 1)[0]
        from gr_data import GoldEntity
        r.gold.append(GoldEntity("invented", EntityType.MONEY, None, "x", True, (len(r.text) + 5, len(r.text) + 6)))
        self.assertEqual(extraction_score([r])["missed"], 1)

    def test_text_controls_clean_and_detect(self):
        vc = verifier_controls(generate("dev", 8, 21), 0)
        self.assertEqual(vc["clean_false_alarms"], 0)
        for k, v in vc["detection"].items():
            self.assertEqual(v["detected"], v["total"], k)

    def test_short_identifier_is_unverifiable_not_false_alarm(self):
        d = extract("Account No: 793", __import__("gr_core").DocumentConfig())
        r = Aligner().align(d.entities, parse_spoken("Account No: seven nine three."))
        self.assertEqual(r.results[0].status, Status.UNVERIFIABLE)

    def test_time_oclock(self):
        from gr_core import TimeV
        o = [x for x in parse_spoken("Time: six o'clock p m.") if x.type == EntityType.TIME]
        self.assertEqual(o[0].values, [TimeV(18, 0)])

    def test_bootstrap_paired(self):
        a = [{"rec": str(i), "status": "MISMATCH" if i % 2 else "VERIFIED"} for i in range(20)]
        b = [{"rec": str(i), "status": "VERIFIED"} for i in range(20)]
        r = bootstrap_diff(a, b)
        self.assertAlmostEqual(r["diff"], 0.5)
        self.assertGreater(r["ci95"][0], 0)


if __name__ == "__main__":
    unittest.main()
