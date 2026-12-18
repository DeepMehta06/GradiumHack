"""Regression tests for defects found on 16 Dec 2026 by the Dograh (Whisper/Nova-3 transcripts of 7 TTS models), Gradium hard-sentence
and Hyperbots suites. Each failed before its fix. Transcripts are copied from those datasets; no Gradium call is made."""
import dataclasses
import unittest
from decimal import Decimal as D

from gr_core import DocumentConfig, EntityType as T
from gr_extract import extract, plan_chunks, uncovered_tokens
from gr_repair import RepairEngine
from gr_spoken import parse_spoken
from gr_verbalize import verbalize

USD = DocumentConfig(default_currency="USD")


def judge(text, transcript, cfg=USD):
    doc = extract(text, cfg)
    chunks = plan_chunks(doc)
    ents = [e for c in chunks for e in c.entities]
    res, _ = RepairEngine(None, cfg)._verify(dataclasses.replace(chunks[0], entities=ents), transcript)
    return [(e.surface, r.status.value, r.codes) for e, r in zip(ents, res)]


def statuses(text, transcript, cfg=USD):
    return [s for _surf, s, _c in judge(text, transcript, cfg)]


class TestSpokenForms(unittest.TestCase):
    def test_colloquial_money_pair_is_never_a_silent_pass(self):
        out = judge("The painting sold for $1,495 at the auction house.", "the painting sold for fourteen ninety five dollars at the auction house")
        self.assertEqual(out[0][1], "NEEDS_HUMAN_REVIEW")
        self.assertEqual(statuses("It cost $14.95 today.", "it cost fourteen ninety five dollars today"), ["NEEDS_HUMAN_REVIEW"])

    def test_cents_only_amount(self):
        m = [o for o in parse_spoken("it costs seven cents") if o.type == T.MONEY]
        self.assertEqual(m[0].values[0].amount, D("0.07"))

    def test_four_digit_time_run_after_cue(self):
        self.assertEqual(statuses("Her flight lands at 14:30.", "her flight lands at 1430"), ["VERIFIED"])

    def test_three_digit_time_run_goes_to_review_not_mismatch(self):
        self.assertEqual(judge("Meet at 7:04 tomorrow.", "Meet at 704 tomorrow.")[0][1:], ("NEEDS_HUMAN_REVIEW", ["TIME_HEARD_AS_DIGIT_RUN"]))

    def test_split_hour_minute_and_glued_meridiem(self):
        self.assertEqual(statuses("It departs at 3:52 every weekday.", "It departs at 3, 52 every weekday."), ["VERIFIED"])
        self.assertEqual(statuses("Land at 2 PM.", "Land at 2pm."), ["VERIFIED"])

    def test_ordinal_day_with_comma(self):
        self.assertEqual(statuses("Scheduled for 27th July 1981.", "Scheduled for 27th, July 1981."), ["VERIFIED"])

    def test_year_is_not_a_time(self):
        self.assertFalse(any(o.type == T.TIME for o in parse_spoken("by 2026 the plan")))


class TestNumberCoverage(unittest.TestCase):
    def test_operands_and_operators_are_checked(self):
        self.assertEqual([e.surface for e in extract("The key gives 75% of 200 = 150.", USD).entities], ["75%", "200", "=", "150"])

    def test_garbled_operand_is_caught(self):
        out = judge("The key gives 75% of 200 = 150.", "the key gives seventy five percent of two fifty for question four")
        self.assertIn("MISMATCH", [s for _a, s, _c in out])

    def test_dropped_minus_is_caught(self):
        out = judge("Check that 148 - 10 = 138 first.", "check that one hundred forty eight ten equals one hundred thirty eight first")
        self.assertEqual([c for s, _st, c in out if s == "-"], [["OPERATOR_NOT_HEARD"]])
        self.assertEqual(set(statuses("Check that 148 - 10 = 138 first.", "Check that 148 - 10 = 138 first.")), {"VERIFIED"})

    def test_decimal_is_not_a_phone_number_and_a_dropped_point_is_caught(self):
        e = extract("The sensor read 935.490912 at noon.", USD).entities
        self.assertEqual([(x.type, x.canonical.value) for x in e], [(T.NUMBER, D("935.490912"))])
        self.assertEqual(statuses("The sensor read 935.490912 at noon.", "The sensor read 935490912 at noon."), ["MISMATCH"])

    def test_digit_by_digit_and_unit_words(self):
        self.assertEqual(statuses("Sent to 5599 Danforth Hwy.", "sent to five five nine nine danforth highway"), ["VERIFIED"])
        self.assertEqual(statuses("It weighs 8746 lb.", "it weighs eight thousand seven hundred forty six pounds"), ["VERIFIED"])
        self.assertEqual(statuses("It runs 20 percent faster.", "it runs twenty percent faster"), ["VERIFIED"])

    def test_negative_measurement(self):
        self.assertEqual(statuses("It is -3.5°C now.", "it is minus three point five degrees now"), ["VERIFIED"])

    def test_codes_ranges_versions_and_yearless_dates_stay_unchecked(self):
        doc = extract("Use v2.4 on BA-2490, 40-60 units, Python 3.10, due Nov 20, zip 60066.", USD)
        self.assertEqual([e for e in doc.entities if e.type == T.NUMBER], [])
        self.assertTrue({"40-60", "3.10", "20", "60066"} <= {u["text"] for u in uncovered_tokens(doc)})

    def test_phone_keeps_written_grouping_and_accepts_pair_readings(self):
        e = [x for x in extract("Call (503) 804-3624 today.", USD).entities if x.role == "phone"][0]
        self.assertEqual(verbalize(e, None, USD).text, "five zero three, eight zero four, three six two four")
        self.assertEqual(statuses("Call (503) 804-3624 today.", "call five zero three eight zero four thirty six twenty four today"), ["VERIFIED"])

    def test_digit_run_after_cue_is_not_a_time_when_more_digits_follow(self):
        self.assertEqual(statuses("Reach the desk at (212) 719-8201 today.", "Reach the desk at 212 719 8201 today"), ["VERIFIED"])

    def test_whitespace_table_cells_do_not_merge(self):
        table = ("Description                                Qty    Unit Price        Amount\n"
                 "Pallet wrap film 500mm                      21         10.60        222.60")
        cfg = DocumentConfig(default_currency="AUD")
        doc = extract(table, cfg)
        self.assertIn(("21", "quantity"), [(x.surface, x.role) for x in doc.entities])
        from test_bench_regressions import verify_clean
        self.assertEqual({s for _a, s, _c in verify_clean(table, cfg)}, {"VERIFIED"})

    def test_same_label_siblings_bind_by_order(self):
        self.assertEqual(statuses("Posologie : 500 mg à 08:00 et 20:00.", "Posologie : 500 mg à eight o'clock a m et eight o'clock p m."),
                         ["VERIFIED", "VERIFIED", "VERIFIED"])


class TestLiveGradiumTranscripts(unittest.TestCase):
    """Transcripts from live Gradium TTS+STT runs in the contest notebook (16 Dec 2026)."""
    MDY = DocumentConfig(date_order="MDY", default_currency="USD")

    def test_direction_spoken_first_survives_stt_full_stops(self):
        e = extract("Nov 03: AMAZON.COM 23.49 DR.", self.MDY).entities[-1]
        self.assertEqual(verbalize(e, None, self.MDY).text, "debit of twenty-three dollars and forty-nine cents")
        self.assertEqual(statuses("Nov 03: AMAZON 23.49 DR. Nov 04: ZELLE 41.85 DR.",
                                  "November 3, Amazon, debit of $23.49. November 4, Zelle, debit of $41.85.", self.MDY), ["VERIFIED", "VERIFIED"])

    def test_lead_words_bind_only_when_adjacent(self):
        text = "Driver: Mohammed Zubair, plate 8KLM731, Toyota Camry, 4.93★. PIN 7719."
        heard = "driver Muhammad Zubair, plate 8, KLM 731, Toyota Camry 4.93, pin 7719."
        self.assertEqual(statuses(text, heard, self.MDY), ["VERIFIED", "VERIFIED"])

    def test_pounds_for_lb_does_not_steal_the_fare(self):
        text = "Baggage 1 checked bag (50 lb) + 1 carry-on. Fare USD 436.20 incl. taxes."
        heard = "baggage 1 checked bag 50 pounds plus one carry-on. fare $436.20 including taxes."
        self.assertEqual(set(statuses(text, heard, self.MDY)), {"VERIFIED"})

    def test_digit_run_with_meridiem_is_a_time(self):
        self.assertEqual([o.values for o in parse_spoken("R 245 p.m.") if o.type == T.TIME][0][0].hour, 14)


class TestHeldOutLiveAndMutation(unittest.TestCase):
    """Defects found on 17 Dec 2026 by the live held-out hard-sentence run and by mutation_test.py."""

    def test_plus_or_minus_is_not_a_negative_sign(self):
        self.assertEqual(statuses("The limit is 10 ± 1 seconds.", "The limit is 10 plus or minus 1 seconds."), ["VERIFIED", "VERIFIED"])

    def test_stt_comma_inside_decimal_goes_to_review(self):
        out = judge("The reading was 77.1169° S, 48.4733° E at dawn.", "The reading was 77.1,169 degrees S, 48.4733 degrees E at dawn.")
        self.assertEqual(out[0][1:], ("NEEDS_HUMAN_REVIEW", ["STT_MALFORMED_NUMBER"]))

    def test_meridiem_is_spoken_as_written(self):
        e = extract("The store opens at 9 a.m. sharp.", USD).entities[0]
        self.assertEqual(verbalize(e, None, USD).text, "nine o'clock a.m.")

    def test_cue_word_time_style_for_repair(self):
        t = "Flight AX 2174 SFO→JFK dep Nov 20 06:15, arr 14:45, seat 14C."
        e = extract(t, USD).entities[0]
        self.assertEqual(verbalize(e, "CUE_WORDS", USD).text, "at six fifteen a.m.")
        e2 = extract("Meet at 08:30 today.", USD).entities[0]
        self.assertEqual(verbalize(e2, "CUE_WORDS", USD).text, "eight thirty a.m.")

    def test_mutation_dropped_point_is_caught(self):
        self.assertEqual(statuses("Upgrade to 1.0 now.", "upgrade to one zero now"), ["MISMATCH"])

    def test_mutation_phone_sign_is_checked(self):
        self.assertEqual(judge("Call +44 20 7946 0018.", "call minus four four, two zero, seven nine four six, zero zero one eight")[0][2], ["SIGN_WRONG"])

    def test_mutation_dropped_equals_is_caught_even_with_is_elsewhere(self):
        out = judge("The answer is that 7 − 3 = 4.", "the answer is that seven minus three four")
        self.assertIn(("=", "MISMATCH", ["OPERATOR_NOT_HEARD"]), out)


class TestStyleProbe(unittest.TestCase):
    """17 Dec live style probe on dev long decimals: Gradium STT formats long decimals in ways no number has."""

    def test_stt_malformed_decimals_go_to_review_not_mismatch(self):
        for text, heard in (("The station sits at 51.3425° S.", "The station sits at 51.342.5 degrees S."),
                            ("The sensor read 935.490912 at noon.", "The censor read 935.4-90912 at noon."),
                            ("The logbook says 88.7120° N.", "The logbook says 88.7,120 degrees N.")):
            self.assertEqual(judge(text, heard)[0][1:], ("NEEDS_HUMAN_REVIEW", ["STT_MALFORMED_NUMBER"]), heard)

    def test_dotted_date_is_not_a_malformed_decimal(self):
        self.assertFalse(any("malformed_grouping" in o.flags for o in parse_spoken("on 12.10.2026 we met")))

    def test_number_repair_styles_and_digits_only_for_decimals(self):
        from gr_verbalize import styles_for
        self.assertEqual(styles_for(T.NUMBER), ["WORDS", "SPELLED", "DIGITS"])
        e = extract("We need 100 chairs.", USD).entities[0]
        self.assertEqual(verbalize(e, "DIGITS", USD).text, verbalize(e, "WORDS", USD).text)
        d = extract("It read 77.1169 at dawn.", USD).entities[0]
        self.assertEqual(verbalize(d, "SPELLED", USD).text, "seven seven point one one six nine")

    def test_magnitude_suffix_and_spoken_decimal_scale(self):
        for heard in ("Revenue hit $2.3B in the quarter.", "revenue hit two point three billion dollars in the quarter",
                      "revenue hit $2.3 billion in the quarter"):
            self.assertEqual(statuses("Revenue hit $2.3B in the quarter.", heard), ["VERIFIED"], heard)
        self.assertEqual(statuses("Revenue hit $2.3B in the quarter.", "revenue hit two point four billion dollars"), ["MISMATCH"])
        self.assertEqual(statuses("The fund holds 1.5 million units.", "the fund holds one point five million units"), ["VERIFIED"])
        self.assertEqual(statuses("The fund holds 1.5 million units.", "the fund holds one point five units"), ["MISMATCH"])

    def test_house_number_after_at_is_not_a_time(self):
        self.assertEqual(statuses("The property at 404 Walnut Pl, Unit 140 has been empty.",
                                  "The property at 404 Walnut Pl, Unit 140 has been empty."), ["VERIFIED", "VERIFIED"])

    def test_degree_sign_compass_letter_and_unit_glue(self):
        self.assertEqual(statuses("Set the marker to 13.0408° S, 104.4992° W now.",
                                  "set the marker to one three point zero four zero eight° S, one zero four point four nine nine two° W now"),
                         ["VERIFIED", "VERIFIED"])
        self.assertEqual(statuses("Preheat to 220°C now.", "preheat to 220°C now"), ["VERIFIED"])
        self.assertEqual(statuses("Your PIN 7719 is valid.", "Your PIN 7719 is valid."), ["VERIFIED"])


class TestRound3Fixes(unittest.TestCase):
    """18 Dec: the round-2 pipeline failure and the two raw-form verifier gaps (dev reasoning only; round-3 set fixed before)."""

    def test_dropped_zero_group_is_review_not_pass(self):
        s = statuses("The wire was $4,004,789.85 last week.", "the wire was $4,4,789.85 last week")
        self.assertEqual(s, ["NEEDS_HUMAN_REVIEW"])

    def test_spelled_money_style_reads_back(self):
        e = extract("The wire was $4,004,789.85 last week.", USD).entities[0]
        v = verbalize(e, "SPELLED", USD)
        self.assertEqual(v.text, "four zero zero four seven eight nine dollars and eighty-five cents")
        self.assertTrue(v.self_check_ok)
        for heard in ("the wire was four zero zero four seven eight nine dollars and eighty-five cents last week",
                      "the wire was 4004789 dollars and 85 cents last week"):
            self.assertEqual(statuses("The wire was $4,004,789.85 last week.", heard), ["VERIFIED"], heard)
        self.assertEqual(statuses("The wire was $4,004,789.85 last week.", "the wire was 4004788 dollars and 85 cents"), ["MISMATCH"])
        self.assertEqual(verbalize(extract("Pay $250 now.", USD).entities[0], "SPELLED", USD).text, "two hundred fifty dollars")

    def test_spelled_identifier_without_currency_stays_identifier(self):
        o = parse_spoken("account four zero zero four seven eight nine")
        self.assertEqual([(x.type, x.values[0].value) for x in o], [(T.IDENT, "4004789")])

    def test_raw_us_dollars_and_magnitude_letter(self):
        self.assertEqual(statuses("The deal was worth $4.2 million.", "the deal was worth 4.2 million U.S. dollars"), ["VERIFIED"])
        self.assertEqual(statuses("Revenue hit $2.3B in the quarter.", "revenue hit 2.3b dollars in the quarter"), ["VERIFIED"])
        self.assertEqual(statuses("Revenue hit $2.3B in the quarter.", "revenue hit 2.4b dollars in the quarter"), ["MISMATCH"])
        self.assertEqual([o.type for o in parse_spoken("a 3m rope")], [])

    def test_repair_moves_to_spelled_money_after_garbled_grouping(self):
        from gr_core import RunConfig, Status
        from test_repair import MockVoice
        doc = extract("The wire was $4,004,789.85 last week.", USD)
        chunk = plan_chunks(doc)[0]
        # MOCK transcripts: STT drops the zero group whenever the amount is read as number words, as Gradium did in round 2
        v = MockVoice(lambda t, n, tmp: "the wire was 4004789 dollars and 85 cents last week" if "four zero zero four" in t
                      else "the wire was $4,4,789.85 last week")
        out = RepairEngine(v, USD, RunConfig()).run(chunk, doc.text)
        self.assertEqual([r.status for r in out.final], [Status.CORRECTED_AND_VERIFIED])
        self.assertEqual(len(v.calls), 2)
        self.assertIn("four zero zero four seven eight nine dollars", v.calls[1][1])


if __name__ == "__main__":
    unittest.main()
