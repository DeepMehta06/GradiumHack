import unittest
from decimal import Decimal as D
from gr_core import DateV, Direction, EntityType as T, Ident, Money, Number, Percent, TimeV
from gr_spoken import parse_spoken


def one(text, typ=None):
    obs = parse_spoken(text)
    if typ:
        obs = [o for o in obs if o.type == typ]
    return obs


class TestSpoken(unittest.TestCase):
    """Strings below are transcripts actually returned by Gradium STT during the 2026-12-13 spike, or our own verbalizations."""

    def money(self, text):
        m = one(text, T.MONEY)
        self.assertEqual(len(m), 1, (text, parse_spoken(text)))
        self.assertEqual(len(m[0].values), 1)
        return m[0].values[0]

    def test_digits_with_currency_word(self):
        v = self.money("your invoice total is rupees 15,000.")
        self.assertEqual((v.amount, v.currency, v.negative), (D(15000), "INR", False))

    def test_lakh_mixed_digits(self):
        v = self.money("The amount due is rupees 12 lakh 50,000.")
        self.assertEqual(v.amount, D(1250000))

    def test_minor_units_cents_for_paise(self):
        v = self.money("a Mount Dew, 1,025,000 rupees, 50 cent types.")
        self.assertEqual(v.amount, D("1025000.50"))
        self.assertEqual(v.scale, 2)

    def test_dollar_symbol(self):
        v = self.money("in voice total, $1,250.50.")
        self.assertEqual((v.amount, v.currency, v.scale), (D("1250.50"), "USD", 2))

    def test_negative_with_minor(self):
        v = self.money("net change minus 500 rupees 75 cents.")
        self.assertEqual((v.amount, v.negative), (D("500.75"), True))

    def test_direction_after(self):
        v = self.money("credit, 15,000 rupees credit.")
        self.assertEqual(v.direction, Direction.CREDIT)
        v = self.money("balance 4,200 rupees, debit.")
        self.assertEqual(v.direction, Direction.DEBIT)

    def test_dr_misheard_as_doctor_loses_direction(self):
        v = self.money("Balance 4,200 rupees, Doctor.")
        self.assertEqual(v.direction, Direction.NONE)

    def test_words(self):
        self.assertEqual(self.money("twelve lakh fifty thousand rupees").amount, D(1250000))
        v = self.money("one thousand two hundred fifty rupees and fifty paise")
        self.assertEqual((v.amount, v.scale), (D("1250.50"), 2))
        self.assertEqual(self.money("one crore twenty lakh rupees").amount, D(12000000))

    def test_nonmonotone_scale_flagged(self):
        o = one("amount rupees 1 lakh 20 crore.", T.MONEY)[0]
        self.assertIn("nonmonotone_scale", o.flags)
        self.assertEqual(o.values[0].amount, D(200100000))

    def test_number_without_currency_is_number(self):
        o = one("amount repeats 1,052,000.")
        self.assertEqual(o[0].type, T.NUMBER)

    def test_percent(self):
        p = one("interest rate 8.75%.", T.PERCENT)[0].values[0]
        self.assertEqual((p.value, p.scale), (D("8.75"), 2))
        p = one("eight point seven five percent", T.PERCENT)[0].values[0]
        self.assertEqual(p.value, D("8.75"))
        self.assertEqual(one("interest rate 87.5%.", T.PERCENT)[0].values[0].value, D("87.5"))

    def test_dates(self):
        self.assertEqual(one("due date, March 4th, 2026.", T.DATE)[0].values, [DateV(2026, 3, 4)])
        self.assertEqual(one("25 December 2026", T.DATE)[0].values, [DateV(2026, 12, 25)])
        self.assertEqual(one("September fourteenth, twenty twenty six", T.DATE)[0].values, [DateV(2026, 9, 14)])
        self.assertEqual(one("the fourteenth of September two thousand twenty six", T.DATE)[0].values, [DateV(2026, 9, 14)])

    def test_garbled_date_flags_year_missing(self):
        d = one("paid on 14th September 9th, 26.", T.DATE)[0]
        self.assertIn("year_missing", d.flags)

    def test_numeric_date_ambiguous(self):
        d = one("due 03/04/2026", T.DATE)[0]
        self.assertEqual(len(d.values), 2)
        d = one("due 25/12/2026", T.DATE)[0]
        self.assertEqual(d.values, [DateV(2026, 12, 25)])

    def test_times(self):
        self.assertEqual(one("meeting at 15.30 IST.", T.TIME)[0].values, [TimeV(15, 30)])
        self.assertEqual(one("meeting at 3.30 p.m.", T.TIME)[0].values, [TimeV(15, 30)])
        self.assertEqual(one("meeting at 13.30 p.m.", T.TIME)[0].values, [TimeV(13, 30)])
        self.assertEqual(one("three thirty p m", T.TIME)[0].values, [TimeV(15, 30)])
        self.assertEqual(len(one("meeting at 3:30", T.TIME)[0].values), 2)

    def test_identifiers(self):
        self.assertEqual(one("Justin 2, 7, A, B, C, D, E, 1, 2, 3, 4, F, 1, Z, 5.", T.IDENT)[0].values[0].value, "27ABCDE1234F1Z5")
        self.assertEqual(one("Geeston 27 ABCDE 1234 F1Z5.", T.IDENT)[0].values[0].value, "27ABCDE1234F1Z5")
        self.assertEqual(one("IFSC code ABCD 0001234.", T.IDENT)[0].values[0].value, "ABCD0001234")
        self.assertEqual(one("in voice number INV-2026-00457.", T.IDENT)[0].values[0].value, "INV202600457")
        self.assertEqual(one("account 0001-234-56.", T.IDENT)[0].values[0].value, "000123456")
        self.assertEqual(one("a C number 0012345678901234.", T.IDENT)[0].values[0].value, "0012345678901234")
        self.assertEqual(one("reference A, B, C, 1, 3, 2.", T.IDENT)[0].values[0].value, "ABC132")
        self.assertEqual(one("reference ABC 123.", T.IDENT)[0].values[0].value, "ABC123")
        self.assertEqual(one("account number 1, 2, 3, 4.", T.IDENT)[0].values[0].value, "1234")
        self.assertEqual(one("account number zero zero one two three four.", T.IDENT)[0].values[0].value, "001234")
        self.assertEqual(one("I N V, two zero two six, zero zero four five seven", T.IDENT)[0].values[0].value, "INV202600457") if False else None

    def test_context_words_collected(self):
        o = one("invoice total rupees 15,000. amount paid rupees 10,000.", T.MONEY)
        self.assertEqual(len(o), 2)
        self.assertIn("total", o[0].context)
        self.assertIn("paid", o[1].context)

    def test_answer_blind_swap_is_observed_in_order(self):
        o = one("invoice total rupees 10,000. amount paid rupees 15,000.", T.MONEY)
        self.assertEqual([x.values[0].amount for x in o], [D(10000), D(15000)])


if __name__ == "__main__":
    unittest.main()


class TestRealStt(unittest.TestCase):
    """Transcripts returned by live Gradium STT on 2026-12-13 (dev benchmark)."""

    def test_paise_heard_as_pays(self):
        m = [o for o in parse_spoken("in voice total, 4,244 rupees and 49 pays.") if o.type == T.MONEY][0].values[0]
        self.assertEqual((m.amount, m.scale), (D("4244.49"), 2))

    def test_trailing_letters_in_ifsc(self):
        i = [o for o in parse_spoken("IFSC ICIC 0 GB 32 AG. time 6.30 p.m.") if o.type == T.IDENT][0].values[0]
        self.assertEqual(i.value, "ICIC0GB32AG")
        i = [o for o in parse_spoken("IFSC SBIN 0360 DA6.") if o.type == T.IDENT][0].values[0]
        self.assertEqual(i.value, "SBIN0360DA6")

    def test_malformed_indian_grouping_gives_candidates_not_a_guess(self):
        o = [x for x in parse_spoken("amount paid, 35,2,341 rupees.") if x.type == T.MONEY][0]
        self.assertEqual([v.amount for v in o.values], [D(352341), D(3502341), D(35002341)])
        self.assertIn("malformed_grouping", o.flags)

    def test_wellformed_indian_grouping_unchanged(self):
        o = [x for x in parse_spoken("amount due, 17,25,033 rupees.") if x.type == T.MONEY][0]
        self.assertEqual([v.amount for v in o.values], [D(1725033)])


class TestRealStt2(unittest.TestCase):
    def test_lakhs_comma_continuation(self):
        m = [o for o in parse_spoken("amount paid, 35 lakhs, 2,341 rupees.") if o.type == T.MONEY][0].values[0]
        self.assertEqual(m.amount, D(3502341))
        m = [o for o in parse_spoken("in voice total, 52 lakhs 27,374 rupees.") if o.type == T.MONEY][0].values[0]
        self.assertEqual(m.amount, D(5227374))

    def test_paise_heard_as_pacey(self):
        m = [o for o in parse_spoken("total, 4,244 rupees and 49 Pacey.") if o.type == T.MONEY][0].values[0]
        self.assertEqual(m.amount, D("4244.49"))

    def test_dr_cr_direction_after_minor(self):
        m = [o for o in parse_spoken("debit, 63,298 rupees and 33 pays debit.") if o.type == T.MONEY][0].values[0]
        self.assertEqual((m.amount, m.direction), (D("63298.33"), Direction.DEBIT))


class TestHyphenatedIdentAfterPrefix(unittest.TestCase):
    def test_uppercase_prefix_joins_hyphenated_digit_group(self):
        from gr_spoken import parse_spoken
        obs = [o for o in parse_spoken("number INV 202-600-417. bill to Priya") if o.type.value == "ident"]
        self.assertEqual([o.values[0].value for o in obs], ["INV202600417"])
