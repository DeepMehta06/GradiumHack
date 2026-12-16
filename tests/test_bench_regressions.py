"""Regression tests for bugs found by running the public benchmarks (hyperbots invoices): each failed before its fix."""
import unittest
from decimal import Decimal as D

from gr_core import DocumentConfig, EntityType as T, Interp
from gr_extract import extract, plan_chunks
from gr_repair import RepairEngine
from gr_spoken import parse_spoken
from gr_verbalize import render_chunk, verbalize

AUD = DocumentConfig(date_order="DMY", number_style="INTL", default_currency="AUD")

TABLE = """Description                                Qty    Unit Price        Amount
Pallet wrap film 500mm                      21         10.60        222.60
Freight charge, LTL                          5        339.79      1,698.95

                                                    Subtotal     A$3,567.71"""


def verify_clean(text, cfg):
    doc = extract(text, cfg)
    eng = RepairEngine(None, cfg)
    out = []
    for ch in plan_chunks(doc):
        sp = [e for e in ch.entities if e.canonical is not None and e.interp != Interp.AMBIGUOUS]
        spoken = render_chunk(ch, {e.id: verbalize(e, None, cfg) for e in sp}, doc.text)
        res, _ = eng._verify(ch, spoken)
        out += [(e.surface, r.status.value, r.codes) for e, r in zip(ch.entities, res) if e in sp]
    return out


class TestLabels(unittest.TestCase):
    def roles(self, text, cfg=AUD):
        return {e.role: e.surface for e in extract(text, cfg).entities}

    def test_hash_and_bill_no_labels(self):
        self.assertEqual(self.roles("Invoice #: BILL-2025-87508")["invoice_number"], "BILL-2025-87508")
        self.assertEqual(self.roles("Bill No.: INV72888")["invoice_number"], "INV72888")
        self.assertEqual(self.roles("PO Number: PO-547506")["po_number"], "PO-547506")

    def test_label_in_a_second_column(self):
        t = "5828 Riverside Dr, Pune, MH 445098, IN        Invoice No.: SI-52154"
        self.assertEqual(self.roles(t)["invoice_number"], "SI-52154")

    def test_sentence_before_a_label_is_not_part_of_the_label(self):
        es = extract("Invoice #INV-2026-00417. Bill to: Priya.", AUD).entities
        self.assertIn(T.IDENT, [e.type for e in es])


class TestWhitespaceTable(unittest.TestCase):
    def test_rows_become_unit_price_and_amount(self):
        es = [(e.role, e.canonical.amount, e.canonical.currency) for e in extract(TABLE, AUD).entities if e.type == T.MONEY]
        self.assertEqual(es[:4], [("line_unit_price", D("10.60"), "AUD"), ("line_amount", D("222.60"), "AUD"),
                                  ("line_unit_price", D("339.79"), "AUD"), ("line_amount", D("1698.95"), "AUD")])

    def test_quantity_is_not_mistaken_for_money(self):
        amounts = [e.canonical.amount for e in extract(TABLE, AUD).entities if e.type == T.MONEY]
        self.assertNotIn(D(21), amounts)
        self.assertNotIn(D(5), amounts)

    def test_document_currency_evidence_resolves_marker_less_cells_only_when_unambiguous(self):
        eur = "Description    Qty    Unit Price    Amount\nBolt    2    3.00    6.00\n\nSubtotal    €6.00"
        es = [e for e in extract(eur, DocumentConfig()).entities if e.role == "line_amount"]
        self.assertEqual(es[0].canonical.currency, "EUR")
        usd = eur.replace("€", "$")
        es = [e for e in extract(usd, DocumentConfig()).entities if e.role == "line_amount"]
        self.assertEqual(es[0].interp, Interp.AMBIGUOUS)

    def test_clean_roundtrip_whole_table(self):
        out = verify_clean(TABLE, AUD)
        self.assertTrue(out)
        self.assertTrue(all(s == "VERIFIED" for _surf, s, _c in out), out)


class TestParserDigitWords(unittest.TestCase):
    def test_digit_word_starting_a_scale_phrase_is_not_swallowed_by_a_preceding_identifier(self):
        obs = parse_spoken("Freight charge, LTL 5 three hundred thirty-nine euros and seventy-nine cents")
        money = [o for o in obs if o.type == T.MONEY]
        self.assertEqual([m.values[0].amount for m in money], [D("339.79")])

    def test_digit_word_before_currency_word_is_not_part_of_an_identifier(self):
        obs = parse_spoken("box of 100 105 eight dollars and twenty-five cents")
        money = [o for o in obs if o.type == T.MONEY]
        self.assertEqual([m.values[0].amount for m in money], [D("8.25")])

    def test_abbreviation_period_does_not_cut_label_context(self):
        obs = [o for o in parse_spoken("Invoice No.: S I, two zero two, five six three") if o.type == T.IDENT]
        self.assertEqual(obs[0].context[-2:], ["invoice", "no"])


class TestCurrencies(unittest.TestCase):
    def test_australian_and_canadian_dollars_round_trip(self):
        for code in ("AUD", "CAD"):
            out = verify_clean(f"Amount due: 1,234.50 {code}", DocumentConfig())
            self.assertEqual([s for _a, s, _c in out], ["VERIFIED"], (code, out))

    def test_prefixed_dollar_symbols_carry_their_own_currency(self):
        es = [e.canonical.currency for e in extract("Total: A$10.00 and C$20.00 and US$30.00", DocumentConfig()).entities if e.type == T.MONEY]
        self.assertEqual(es, ["AUD", "CAD", "USD"])


if __name__ == "__main__":
    unittest.main()


class TestTrailingPunctuationAndHourOnlyTimes(unittest.TestCase):
    def test_comma_after_a_decimal_amount_does_not_drop_the_decimals(self):
        for t in ("came to $1,814,342.28, including tax.", "came to $4,222,618.23, including tax."):
            money = [o for o in parse_spoken(t) if o.type == T.MONEY]
            self.assertEqual(len(money), 1)
            self.assertEqual(money[0].values[0].scale, 2)

    def test_hour_only_meridiem_times_round_trip(self):
        for t in ("Breakfast is served at 7 PM in the dining room.", "Doors open 9am, close 5 p.m.", "Pay 12 pm"):
            out = verify_clean(t, DocumentConfig())
            self.assertTrue(out and all(s == "VERIFIED" for _a, s, _c in out), (t, out))

    def test_hour_only_pattern_does_not_touch_dates_or_ids(self):
        es = extract("Ref 2025-03-14 and code A12pm9", DocumentConfig()).entities
        self.assertFalse([e for e in es if e.type == T.TIME])


class TestForeignNumberFormatsFailSafe(unittest.TestCase):
    def amb(self, text):
        return [e for e in extract(text, DocumentConfig(default_currency="EUR")).entities]

    def test_decimal_comma_amount_is_never_read_as_its_fraction(self):
        for t, surf in (("Bezahlt: 19,99 €.", "19,99"), ("Preis: 8,50 €.", "8,50"), ("Total 1.234,56 €", "1.234,56"), ("Gerade sind es 12,5 %", "12,5")):
            es = self.amb(t)
            self.assertEqual([e.surface for e in es], [surf], t)
            self.assertEqual(es[0].interp, Interp.AMBIGUOUS)
            self.assertIsNone(es[0].canonical)

    def test_valid_english_and_indian_grouping_is_untouched(self):
        for t in ("Total $1,234.50", "Total ₹1,23,456.78", "Total 12,34,567", "Items 5, 10 and 15"):
            self.assertFalse([e for e in extract(t, DocumentConfig(default_currency="USD")).entities if e.interp == Interp.AMBIGUOUS], t)


class TestSpanBoundaries(unittest.TestCase):
    def ents(self, text, **kw):
        return [(e.type.value, e.surface) for e in extract(text, DocumentConfig(date_order="DMY", **kw)).entities]

    def test_currency_code_inside_a_word_is_not_a_currency(self):
        self.assertEqual(self.ents("Le conteneur 2210 4487 est au port."), [])
        self.assertEqual([e for e in self.ents("Der Zähler zeigt 100 Eurokurse") if e[0] == "money"], [])

    def test_euro_word_is_read_whole(self):
        self.assertEqual(self.ents("Cost 25 euros", default_currency=None), [("money", "25 euros")])

    def test_version_numbers_are_not_dates(self):
        self.assertEqual(self.ents("Kernel 6.5.0-14 is installed."), [])

    def test_ratio_with_grouped_digits_is_not_a_time(self):
        self.assertEqual(self.ents("The scale is 1:25,000."), [])
        self.assertEqual(self.ents("Meet at 7:04, then 8:30."), [("time", "7:04"), ("time", "8:30")])

    def test_digit_groups_after_an_id_label_stay_together(self):
        self.assertEqual(self.ents("Order 1183 492 matches."), [("ident", "1183 492")])
        self.assertEqual(self.ents("Order 4471 on 12 March"), [("ident", "4471")])

    def test_unverified_half_of_a_range_is_reported_as_not_checked(self):
        from gr_extract import uncovered_tokens
        doc = extract("The price is in the 40-60 euro range.", DocumentConfig())
        self.assertEqual([t["text"] for t in uncovered_tokens(doc)], ["40-60"])


class TestRangesAndPositions(unittest.TestCase):
    def test_range_with_one_currency_marker_is_not_silently_half_verified(self):
        es = extract("The price is in the 40-60 euro range.", DocumentConfig()).entities
        self.assertEqual([(e.surface, e.interp) for e in es], [("60 euro", Interp.AMBIGUOUS)])

    def test_range_with_both_markers_still_resolves(self):
        es = extract("Revenue of $1.95B–$2.05B", DocumentConfig(default_currency="USD")).entities
        self.assertEqual([e.interp for e in es], [Interp.ASSUMED_FROM_CONFIG] * 2)

    def test_two_same_type_entities_bind_by_order_despite_other_types_between(self):
        out = verify_clean("Dose: 500 mg at 08:00 and 20:00.", DocumentConfig())
        self.assertEqual([s for _a, s, _c in out], ["VERIFIED", "VERIFIED", "VERIFIED"])

    def test_hyphen_after_a_number_is_a_range_not_a_minus_in_spoken_text(self):
        money = [o for o in parse_spoken("forty-sixty euros") if o.type == T.MONEY]
        for m in money:
            self.assertFalse(m.values[0].negative)


class TestCroreVersusCredit(unittest.TestCase):
    def test_short_amount_with_cr_is_not_silently_a_credit(self):
        es = extract("₹2 Cr ke illegal liquor", DocumentConfig(default_currency="INR")).entities
        self.assertEqual([e.interp for e in es], [Interp.AMBIGUOUS])

    def test_ledger_style_credit_is_unchanged(self):
        es = extract("Balance: ₹1,500.00 Cr", DocumentConfig(default_currency="INR")).entities
        self.assertEqual(es[0].interp, Interp.RESOLVED)
        self.assertEqual(es[0].canonical.direction.value, "credit")


class TestSpokenClockTimes(unittest.TestCase):
    def times(self, text):
        return [(o.values[0].hour, o.values[0].minute) for o in parse_spoken(text) if o.type == T.TIME]

    def test_word_times_after_a_time_cue(self):
        self.assertEqual(self.times("meet at seven oh four tomorrow"), [(7, 4)])
        self.assertEqual(self.times("begins at one eighteen on channel four"), [(1, 18)])
        self.assertEqual(self.times("lands at four fifty two"), [(4, 52)])
        self.assertEqual(self.times("lands at sixteen eighteen"), [(16, 18)])

    def test_no_cue_or_a_following_unit_means_it_is_not_a_time(self):
        self.assertEqual(self.times("sold in nineteen thirty"), [])
        self.assertEqual(self.times("pay at five thirty dollars"), [])
        self.assertEqual(self.times("at five thirty percent"), [])

    def test_capital_spaced_meridiem(self):
        self.assertEqual(self.times("served at seven P M in the dining room"), [(19, 0)])
        self.assertEqual(self.times("served at seven A M"), [(7, 0)])


class TestMeridiemlessTimesCompareLikeWithLike(unittest.TestCase):
    def verdict(self, written, spoken):
        cfg = DocumentConfig()
        doc = extract(written, cfg)
        ch = plan_chunks(doc)[0]
        res, _ = RepairEngine(None, cfg)._verify(ch, spoken)
        return res[0].status.value

    def test_source_without_meridiem_accepts_a_spoken_time_without_meridiem(self):
        self.assertEqual(self.verdict("Meet at 7:04 tomorrow.", "Meet at seven oh four tomorrow."), "VERIFIED")

    def test_wrong_minutes_still_fail(self):
        self.assertNotEqual(self.verdict("Meet at 7:04 tomorrow.", "Meet at seven oh five tomorrow."), "VERIFIED")
        self.assertNotEqual(self.verdict("Meet at 7:04 tomorrow.", "Meet at eight oh four tomorrow."), "VERIFIED")

    def test_source_with_meridiem_still_requires_it(self):
        self.assertNotEqual(self.verdict("Meet at 7:04 PM.", "Meet at seven oh four."), "VERIFIED")


class TestClockWordsDoNotPreemptMeridiemTimes(unittest.TestCase):
    def test_24h_times_round_trip_through_their_meridiem_verbalisation(self):
        for t in ("The last bus is at 23:50.", "The flight lands at 00:15 local time.", "The dentist can see you at 15:10.", "Kick-off is at 20:45.",
                  "The train leaves at 14:30 from platform 3."):
            out = verify_clean(t, DocumentConfig())
            self.assertTrue(out and all(s == "VERIFIED" for _a, s, _c in out), (t, out))
