import unittest
from decimal import Decimal as D

from gr_core import Direction, DocumentConfig, EntityType as T, Interp
from gr_extract import extract, uncovered_tokens
from gr_pipeline import read_document
from gr_ui import coverage_html, report_html
from test_ui import V

USD = DocumentConfig(date_order="MDY", default_currency="USD")

NUM003 = ("Q3 FY26 revenue was $1.84B, up 23% YoY and 4.5% QoQ; non-GAAP EPS $0.93 vs. $0.81 consensus. "
          "Share count 1,019.4M. Guidance: $1.95B–$2.05B for Q4.")
STMT = ("Statement for account ending 4471. Nov 03: AMAZON.COM *MKTP 23.49 DR. Nov 04: ZELLE/P2P/DOORDASH 41.85 DR. "
        "Nov 05: ACH CR PAYROLL OCT 4,850.00 CR. Closing balance 12,071.37. Minimum amount due $0.00. APR 36.99%.")


def money(text, cfg=USD):
    return [e for e in extract(text, cfg).entities if e.type == T.MONEY]


class TestMagnitudeSuffix(unittest.TestCase):
    def test_billion_suffix_scales_the_amount(self):
        amounts = [e.canonical.amount for e in money(NUM003)]
        self.assertEqual(amounts, [D(1840000000), D("0.93"), D("0.81"), D(1950000000), D(2050000000)])

    def test_range_dash_is_not_a_minus_sign(self):
        es = money(NUM003)
        self.assertFalse(any(e.canonical.negative for e in es))
        self.assertTrue(any("range" in " ".join(e.interp_evidence) for e in es))

    def test_real_minus_sign_survives(self):
        es = money("Net change: -$500 against $1.95B-$2.05B")
        self.assertTrue(es[0].canonical.negative)
        self.assertFalse(any(e.canonical.negative for e in es[1:]))

    def test_words_and_indian_units(self):
        self.assertEqual(money("Raised ₹5 crore and ₹2.5 lakh and $3 million", DocumentConfig(default_currency="INR"))[0].canonical.amount, D(50000000))
        es = money("Raised ₹5 crore and ₹2.5 lakh and $3 million")
        self.assertEqual([e.canonical.amount if e.canonical else e.candidates[0].amount for e in es], [D(50000000), D(250000), D(3000000)])

    def test_share_count_without_currency_is_not_money(self):
        self.assertEqual([e.surface for e in money("Share count 1,019.4M.")], [])

    def test_scaled_amount_round_trips_through_verbalizer(self):
        from gr_verbalize import verbalize
        e = money("Revenue $1.84B", USD)[0]
        v = verbalize(e, None, USD)
        self.assertTrue(v.self_check_ok, v.text)
        self.assertIn("billion", v.text)


class TestStatementProse(unittest.TestCase):
    def test_currencyless_amounts_with_dr_cr_and_prose_labels(self):
        es = money(STMT)
        got = [(e.canonical.amount, e.canonical.direction) for e in es]
        self.assertEqual(got, [(D("23.49"), Direction.DEBIT), (D("41.85"), Direction.DEBIT), (D("4850.00"), Direction.CREDIT),
                               (D("12071.37"), Direction.NONE), (D("0.00"), Direction.NONE)])
        roles = [e.role for e in es]
        self.assertEqual(roles[-2:], ["closing_balance", "amount_due"])

    def test_without_default_currency_amounts_stay_ambiguous(self):
        es = money(STMT, DocumentConfig())
        self.assertTrue(all(e.interp == Interp.AMBIGUOUS for e in es))

    def test_account_ending(self):
        ids = [e for e in extract(STMT, USD).entities if e.type == T.IDENT]
        self.assertEqual([(e.canonical.value, e.role) for e in ids], [("4471", "account_number")])


class TestProseIdentifiers(unittest.TestCase):
    def idents(self, text):
        return [(e.canonical.value, e.role) for e in extract(text, USD).entities if e.type == T.IDENT]

    def test_invoice_account_reference(self):
        t = "Invoice #INV-2026-00417. Pay to account 50200012345678, ref GPU-417-Q4."
        self.assertEqual(self.idents(t), [("INV202600417", "invoice_number"), ("50200012345678", "account_number"), ("GPU417Q4", "reference")])

    def test_booking_ids_and_pin(self):
        t = "Confirmation code 6XK9QZ. Ticket ID 4512389076. PIN 7719. Ref. no. CS/2026/Q4/0098."
        self.assertEqual(self.idents(t), [("6XK9QZ", "confirmation_code"), ("4512389076", "ticket_id"), ("7719", "pin"), ("CS2026Q40098", "reference")])

    def test_words_that_merely_follow_a_label_word_are_ignored(self):
        self.assertEqual(self.idents("In order to proceed, see the reference material."), [])


class TestCoverage(unittest.TestCase):
    def test_uncovered_tokens_are_listed(self):
        doc = extract("Total due $40.70 by 11/30/2026 on GPU H100 at seat 14C", USD)
        toks = [t["text"] for t in uncovered_tokens(doc)]
        self.assertIn("H100", toks)
        self.assertIn("14C", toks)
        self.assertNotIn("$40.70", toks)

    def test_nothing_extracted_is_reported_as_unverified_not_success(self):
        text = "We use AdamW with lr 3e-4 for 100k steps."
        rep = read_document(text, USD, voice=V())
        h = report_html(rep)
        self.assertIn("nothing was verified", h)
        self.assertNotIn("<b>yes</b>", h)
        self.assertIn("3e-4", h)
        self.assertEqual(coverage_html(rep.document).count("Not checked"), 1)

    def test_report_json_carries_not_checked(self):
        rep = read_document("Invoice total: $15,000 on rack H100", USD, voice=V())
        self.assertEqual([t["text"] for t in rep.to_dict()["not_checked"]], ["H100"])


if __name__ == "__main__":
    unittest.main()


class TestRegressionsFoundOnContestPassages(unittest.TestCase):
    def test_time_with_colon_is_not_swallowed_as_a_label(self):
        ts = [e.surface for e in extract("ETA 14:35 PST, ETD 15:10. POC: Dr. A. K. Menon.", USD).entities if e.type == T.TIME]
        self.assertEqual(ts, ["14:35", "15:10"])

    def test_time_surface_has_no_trailing_space(self):
        ts = [e.surface for e in extract("Cancellation free until 25/11 23:59 CET.", USD).entities if e.type == T.TIME]
        self.assertEqual(ts, ["23:59"])

    def test_reference_code_label(self):
        ids = [(e.canonical.value, e.role) for e in extract("Pay to account 50200012345678, reference code GPU-417-Q4.", USD).entities if e.type == T.IDENT]
        self.assertEqual(ids, [("50200012345678", "account_number"), ("GPU417Q4", "reference")])

    def test_labeled_line_still_splits_on_label_colon(self):
        es = {e.role: e for e in extract("Invoice total: $15,000\nTime: 3:30 pm", USD).entities}
        self.assertEqual(es["invoice_total"].canonical.amount, D(15000))
        self.assertEqual(es["time"].canonical.hour, 15)


class TestHashPrefix(unittest.TestCase):
    def test_hash_before_an_identifier_is_not_read_aloud_as_hashtag(self):
        from gr_extract import plan_chunks
        from gr_verbalize import render_chunk, verbalize
        doc = extract("Invoice #INV-2026-00417. Bill to: Priya.", USD)
        e = [x for x in doc.entities if x.type == T.IDENT][0]
        self.assertEqual(e.canonical.value, "INV202600417")
        ch = plan_chunks(doc)[0]
        spoken = render_chunk(ch, {e.id: verbalize(e, None, USD)}, doc.text)
        self.assertNotIn("#", spoken)
        self.assertTrue(spoken.startswith("Invoice I N V"))
