import unittest
from decimal import Decimal as D
from gr_core import DateV, Direction, DocumentConfig, EntityType as T, Ident, Interp, Money, Percent, RunConfig, TimeV
from gr_extract import extract, plan_chunks
from gr_verbalize import render_chunk, styles_for, verbalize

INV = """Invoice No: INV-2026-00457
Issue Date: 14/09/2026
Due Date: 30/09/2026
Invoice total: ₹12,50,000.00
Amount paid: ₹10,000
Interest rate: 8.75%
Account No: 001234
Bill To: Priyanka Venkataraman"""
CFG = DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")


def ents(text, cfg=CFG):
    return {e.role: e for e in extract(text, cfg).entities}


class TestExtract(unittest.TestCase):
    def test_roles_and_values(self):
        e = ents(INV)
        self.assertEqual(e["invoice_total"].canonical, Money(D("1250000.00"), "INR", False, Direction.NONE, 2))
        self.assertEqual(e["amount_paid"].canonical.amount, D(10000))
        self.assertEqual(e["issue_date"].canonical, DateV(2026, 9, 14))
        self.assertEqual(e["interest_rate"].canonical, Percent(D("8.75"), 2))
        self.assertEqual(e["invoice_number"].canonical, Ident("INV202600457"))
        self.assertEqual(e["account_number"].canonical, Ident("001234"))
        self.assertTrue(e["invoice_total"].critical)
        self.assertFalse(e["bill_to"].critical)

    def test_leading_zero_preserved(self):
        self.assertEqual(ents("Account No: 0012345678901234")["account_number"].canonical.value, "0012345678901234")

    def test_ambiguous_date_not_resolved(self):
        e = extract("Due Date: 03/04/2026", DocumentConfig()).entities[0]
        self.assertEqual(e.interp, Interp.AMBIGUOUS)
        self.assertIsNone(e.canonical)
        self.assertEqual(len(e.candidates), 2)

    def test_config_resolves_with_assumption_flag(self):
        e = extract("Due Date: 03/04/2026", DocumentConfig(date_order="DMY")).entities[0]
        self.assertEqual(e.interp, Interp.ASSUMED_FROM_CONFIG)
        self.assertEqual(e.canonical, DateV(2026, 4, 3))

    def test_unambiguous_day_gt12(self):
        e = extract("Due Date: 25/12/2026", DocumentConfig()).entities[0]
        self.assertEqual(e.interp, Interp.RESOLVED)
        self.assertEqual(e.canonical, DateV(2026, 12, 25))

    def test_two_digit_year_ambiguous_without_pivot(self):
        e = extract("Paid on: 14-09-26", DocumentConfig(date_order="DMY")).entities[0]
        self.assertEqual(e.interp, Interp.AMBIGUOUS)

    def test_dollar_not_resolved_without_config(self):
        e = extract("Invoice total: $1,250.50", DocumentConfig()).entities[0]
        self.assertEqual(e.interp, Interp.AMBIGUOUS)
        e = extract("Invoice total: $1,250.50", DocumentConfig(default_currency="USD")).entities[0]
        self.assertEqual(e.canonical.currency, "USD")
        self.assertEqual(e.interp, Interp.ASSUMED_FROM_CONFIG)

    def test_rs_needs_evidence(self):
        self.assertEqual(extract("Amount due: Rs. 12,50,000", DocumentConfig()).entities[0].interp, Interp.AMBIGUOUS)
        self.assertEqual(extract("Amount due: Rs. 12,50,000", DocumentConfig(default_currency="INR")).entities[0].canonical.currency, "INR")

    def test_negative_and_direction(self):
        m = extract("Balance: (₹4,200.00) Dr", CFG).entities[0].canonical
        self.assertTrue(m.negative)
        self.assertEqual(m.direction, Direction.DEBIT)
        self.assertEqual(extract("Credit: ₹15,000 Cr", CFG).entities[0].canonical.direction, Direction.CREDIT)
        self.assertTrue(extract("Net change: -₹500.75", CFG).entities[0].canonical.negative)

    def test_time(self):
        self.assertEqual(extract("Time: 3:30 pm", CFG).entities[0].canonical, TimeV(15, 30))

    def test_missing_and_duplicate_entities(self):
        d = extract("Amount paid: ₹10,000\nAmount due: ₹10,000", CFG)
        self.assertEqual([e.canonical.amount for e in d.entities], [D(10000), D(10000)])
        self.assertEqual(extract("Notes: thank you", CFG).entities, [])
        self.assertEqual(extract("", CFG).entities, [])

    def test_chunking_keeps_entities_whole(self):
        d = extract(INV, CFG)
        ch = plan_chunks(d, RunConfig(chunk_max_chars=120))
        self.assertTrue(len(ch) >= 2)
        self.assertEqual(sum(len(c.entities) for c in ch), len([e for e in d.entities]))
        for c in ch:
            for e in c.entities:
                self.assertTrue(c.start <= e.span[0] and e.span[1] <= c.end)


class TestVerbalize(unittest.TestCase):
    def v(self, text, role, style=None, cfg=CFG):
        e = ents(text, cfg)[role]
        return verbalize(e, style, cfg)

    def test_spec_examples(self):
        self.assertEqual(self.v("Invoice total: ₹12,50,000", "invoice_total").text, "twelve lakh fifty thousand rupees")
        self.assertEqual(self.v("Invoice total: ₹1,250.50", "invoice_total").text, "one thousand two hundred fifty rupees and fifty paise")
        self.assertEqual(self.v("Interest rate: 8.75%", "interest_rate").text, "eight point seven five percent")
        self.assertEqual(self.v("Issue Date: 14/09/2026", "issue_date").text, "September fourteenth, twenty twenty-six")
        self.assertEqual(self.v("Account No: 001234", "account_number").text, "zero zero one two three four")

    def test_all_styles_pass_self_check(self):
        samples = [("Invoice total: ₹12,50,000.50", "invoice_total"), ("Invoice total: ₹1,250.50", "invoice_total"), ("Balance: (₹4,200.00) Dr", "balance"),
                   ("Credit: ₹15,000 Cr", "credit"), ("Net change: -₹500.75", "unknown"), ("Interest rate: 8.75%", "interest_rate"),
                   ("Interest rate: 12%", "interest_rate"), ("Issue Date: 14/09/2026", "issue_date"), ("Time: 3:30 pm", "time"),
                   ("Time: 9:05 am", "time"), ("Invoice No: INV-2026-00457", "invoice_number"), ("Account No: 0012345678901234", "account_number"),
                   ("GSTIN: 27ABCDE1234F1Z5", "gstin"), ("IFSC: ABCD0001234", "ifsc"), ("Account No: 001234", "account_number")]
        for text, role in samples:
            d = extract(text, CFG)
            for e in d.entities:
                for style in styles_for(e.type):
                    v = verbalize(e, style, CFG)
                    self.assertTrue(v.self_check_ok, (text, style, v.text, v.self_check_value))

    def test_international_grouping(self):
        cfg = DocumentConfig(number_style="INTERNATIONAL", default_currency="USD")
        self.assertEqual(self.v("Invoice total: $1,250,000.00", "invoice_total", cfg=cfg).text, "one million two hundred fifty thousand dollars")

    def test_unresolved_entity_cannot_be_verbalized(self):
        e = extract("Due Date: 03/04/2026", DocumentConfig()).entities[0]
        with self.assertRaises(ValueError):
            verbalize(e)

    def test_render_preserves_labels_and_unrelated_text(self):
        d = extract("Invoice total: ₹15,000\nNote: payment terms net 30", CFG)
        c = plan_chunks(d)[0]
        verbs = {e.id: verbalize(e, None, CFG) for e in c.entities}
        out = render_chunk(c, verbs, d.text)
        self.assertEqual(out, "Invoice total: fifteen thousand rupees. Note: payment terms net thirty.")


if __name__ == "__main__":
    unittest.main()
