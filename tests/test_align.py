import unittest
from gr_align import Aligner, check_names
from gr_core import DocumentConfig, Status
from gr_extract import extract
from gr_spoken import parse_spoken

CFG = DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")
INV = """Invoice total: ₹15,000
Amount paid: ₹10,000
Amount due: ₹5,000
Interest rate: 8.75%
Due Date: 30/09/2026"""


def run(doc_text, transcript, cfg=CFG):
    d = extract(doc_text, cfg)
    r = Aligner().align(d.entities, parse_spoken(transcript))
    return d, r, {x.entity_id: x for x in r.results}


def st(res, role, d):
    e = next(x for x in d.entities if x.role == role)
    return res[e.id]


GOOD = ("Invoice total: fifteen thousand rupees. Amount paid: ten thousand rupees. Amount due: five thousand rupees. "
        "Interest rate: eight point seven five percent. Due Date: September thirtieth, twenty twenty six.")
GOOD_STT = ("Invoice total, rupees 15,000. Amount paid, rupees 10,000. Amount due, rupees 5,000. "
            "Interest rate, 8.75%. Due date, September 30th, 2026.")


class TestAlign(unittest.TestCase):
    def test_all_verified_from_stt_style_digits(self):
        d, r, res = run(INV, GOOD_STT)
        self.assertTrue(all(x.status == Status.VERIFIED for x in r.results), [(x.entity_id, x.status, x.codes) for x in r.results])
        self.assertEqual(r.unexpected, [])

    def test_all_verified_from_word_transcript(self):
        d, r, res = run(INV, GOOD)
        self.assertTrue(all(x.status == Status.VERIFIED for x in r.results), [(x.entity_id, x.status, x.codes) for x in r.results])

    def test_value_swap_between_labels_is_mismatch_not_pass(self):
        t = GOOD_STT.replace("rupees 10,000", "rupees XX").replace("rupees 15,000", "rupees 10,000").replace("rupees XX", "rupees 15,000")
        d, r, res = run(INV, t)
        a, b = st(res, "invoice_total", d), st(res, "amount_paid", d)
        self.assertEqual((a.status, b.status), (Status.MISMATCH, Status.MISMATCH))
        self.assertIn("VALUE_BELONGS_TO_OTHER_ENTITY", a.codes)

    def test_value_mismatch_wrong_digit(self):
        d, r, res = run(INV, GOOD_STT.replace("rupees 15,000", "rupees 50,000"))
        x = st(res, "invoice_total", d)
        self.assertEqual(x.status, Status.MISMATCH)
        self.assertIn("VALUE_MISMATCH", x.codes)

    def test_missing_entity(self):
        d, r, res = run(INV, GOOD_STT.replace("Amount paid, rupees 10,000. ", ""))
        self.assertEqual(st(res, "amount_paid", d).status, Status.MISMATCH)
        self.assertIn("MISSING_IN_TRANSCRIPT", st(res, "amount_paid", d).codes)
        self.assertEqual(st(res, "amount_due", d).status, Status.VERIFIED)

    def test_duplicated_reading_creates_unexpected_not_pass_for_extra(self):
        d, r, res = run(INV, GOOD_STT + " Amount due, rupees 5,000.")
        self.assertEqual(len(r.unexpected), 1)
        self.assertTrue(all(x.status == Status.VERIFIED for x in r.results))

    def test_equal_values_do_not_bind_wrong_entity(self):
        txt = "Amount paid: ₹10,000\nAmount due: ₹10,000"
        d, r, res = run(txt, "Amount paid, rupees 10,000. Amount due, rupees 20,000.")
        self.assertEqual(st(res, "amount_paid", d).status, Status.VERIFIED)
        self.assertEqual(st(res, "amount_due", d).status, Status.MISMATCH)

    def test_dropped_sign(self):
        d, r, res = run("Net change: -₹500.75", "Net change, 500 rupees 75 cents.")
        x = r.results[0]
        self.assertEqual(x.status, Status.MISMATCH)
        self.assertIn("SIGN_LOST", x.codes)

    def test_dr_heard_as_doctor(self):
        d, r, res = run("Balance: (₹4,200.00) Dr", "Balance minus 4,200 rupees, Doctor.")
        self.assertEqual(r.results[0].status, Status.MISMATCH)
        self.assertIn("DIRECTION_LOST", r.results[0].codes)

    def test_indian_grouping_misheard_1_025_000(self):
        d, r, res = run("Invoice total: ₹1,25,000.50", "Invoice total, 1,025,000 rupees, 50 cents.")
        self.assertEqual(r.results[0].status, Status.MISMATCH)

    def test_date_variants(self):
        d, r, res = run("Due Date: 30/09/2026", "Due date, September 3rd, 2026.")
        self.assertEqual(r.results[0].status, Status.MISMATCH)
        d, r, res = run("Due Date: 30/09/2026", "Due date, 30th September.")
        self.assertEqual(r.results[0].status, Status.MISMATCH)
        self.assertIn("YEAR_MISSING", r.results[0].codes)

    def test_percent_precision(self):
        d, r, res = run("Interest rate: 8.75%", "Interest rate, 8%.")
        self.assertIn("PRECISION_LOST", r.results[0].codes)

    def test_ident_leading_zero_lost(self):
        d, r, res = run("Account No: 001234", "Account number 1, 2, 3, 4.")
        self.assertEqual(r.results[0].status, Status.MISMATCH)
        self.assertIn("LEADING_ZERO_LOST", r.results[0].codes)

    def test_ident_verified(self):
        d, r, res = run("Account No: 001234", "Account number zero zero one two three four.")
        self.assertEqual(r.results[0].status, Status.VERIFIED)

    def test_ambiguous_input_not_verified(self):
        d, r, res = run("Due Date: 03/04/2026", "Due date, March 4th, 2026.", DocumentConfig())
        self.assertEqual(r.results[0].status, Status.AMBIGUOUS)

    def test_time_without_meridiem_needs_review(self):
        d, r, res = run("Time: 3:30 pm", "Time, 3.30.")
        self.assertEqual(r.results[0].status, Status.NEEDS_HUMAN_REVIEW)

    def test_names(self):
        d = extract("Bill To: Priyanka Venkataraman", CFG)
        res = {}
        check_names(d.entities, "Bill to Priyanka Venkataraman.", res)
        self.assertEqual(res[d.entities[0].id].status, Status.VERIFIED)
        check_names(d.entities, "Bill to Priyanka Venkatraman.", res)
        self.assertEqual(res[d.entities[0].id].status, Status.UNVERIFIABLE)


if __name__ == "__main__":
    unittest.main()


class TestConfigAssumptionDoesNotFakeSwapCode(unittest.TestCase):
    def test_plain_value_mismatch_has_no_belongs_code(self):
        d = extract("Issue Date: 01/08/2027\nDue Date: 15/02/2027", CFG)
        r = Aligner().align(d.entities, parse_spoken("Issue date, January 8th, 2027. Due date, February 15th, 2027."))
        a = r.results[0]
        self.assertEqual(a.status, Status.MISMATCH)
        self.assertNotIn("VALUE_BELONGS_TO_OTHER_ENTITY", a.codes)
        self.assertIn("DATE_MISMATCH", a.codes)
