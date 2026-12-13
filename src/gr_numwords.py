"""Number-to-words utilities (international and Indian grouping) and the word-to-number tables used by the spoken parser."""
from __future__ import annotations

from decimal import Decimal

ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
        "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
ORD_IRREG = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth",
             "twelve": "twelfth"}
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
MONTH_ABBR = {m[:3]: i + 1 for i, m in enumerate(MONTHS)}
MONTH_ABBR["sept"] = 9

WORD_VALUES = {w: i for i, w in enumerate(ONES)}
WORD_VALUES.update({"oh": 0, "o": 0})
for i, t in enumerate(TENS):
    if t:
        WORD_VALUES[t] = i * 10
SCALES = {"hundred": 100, "thousand": 1000, "lakh": 100000, "lakhs": 100000, "lac": 100000, "crore": 10000000,
          "crores": 10000000, "million": 1000000, "billion": 1000000000}
DIGIT_WORDS = {w: i for i, w in enumerate(ONES[:10])}
DIGIT_WORDS["oh"] = 0
ORD_WORDS = {}
for _w, _v in list(WORD_VALUES.items()):
    if _v and _w not in ("o", "oh"):
        _o = ORD_IRREG.get(_w) or (_w[:-1] + "ieth" if _w.endswith("y") else _w + "th")
        ORD_WORDS[_o] = _v
ORD_WORDS["thirtieth"] = 30
ORD_WORDS["thirty first"] = 31


def _below_100(n: int) -> str:
    if n < 20:
        return ONES[n]
    t, o = divmod(n, 10)
    return TENS[t] + ("-" + ONES[o] if o else "")


def _below_1000(n: int) -> str:
    h, r = divmod(n, 100)
    parts = []
    if h:
        parts.append(ONES[h] + " hundred")
    if r:
        parts.append(_below_100(r))
    return " ".join(parts)


def int_words_intl(n: int) -> str:
    if n < 0:
        raise ValueError("negative")
    if n == 0:
        return "zero"
    parts = []
    for scale, name in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        q, n = divmod(n, scale)
        if q:
            parts.append(int_words_intl(q) + " " + name)
    if n:
        parts.append(_below_1000(n))
    return " ".join(parts)


def int_words_indian(n: int) -> str:
    if n < 0:
        raise ValueError("negative")
    if n == 0:
        return "zero"
    parts = []
    q, n = divmod(n, 10 ** 7)
    if q:
        parts.append(int_words_indian(q) + " crore")
    q, n = divmod(n, 10 ** 5)
    if q:
        parts.append(_below_100(q) + " lakh")
    q, n = divmod(n, 1000)
    if q:
        parts.append(_below_100(q) + " thousand")
    if n:
        parts.append(_below_1000(n))
    return " ".join(parts)


def digits_words(s: str) -> str:
    return " ".join(ONES[int(c)] for c in s if c.isdigit())


def decimal_fraction_words(frac_digits: str) -> str:
    return "point " + digits_words(frac_digits)


def ordinal_words(n: int) -> str:
    base = int_words_intl(n)
    if "-" in base:
        a, b = base.rsplit("-", 1)
        return a + "-" + _ord_word(b)
    if " " in base:
        a, b = base.rsplit(" ", 1)
        return a + " " + _ord_word(b)
    return _ord_word(base)


def _ord_word(w: str) -> str:
    return ORD_IRREG.get(w) or (w[:-1] + "ieth" if w.endswith("y") else w + "th")


def year_words(y: int) -> str:
    if 2000 <= y <= 2009:
        return "two thousand" + (" " + ONES[y - 2000] if y > 2000 else "")
    if 1100 <= y <= 2099 and y % 100 != 0:
        a, b = divmod(y, 100)
        return _below_100(a) + " " + (("oh " + ONES[b]) if b < 10 else _below_100(b))
    return int_words_intl(y)


def decimal_to_words(value: Decimal, indian: bool) -> str:
    """Whole number part only; fraction handled by callers."""
    n = int(value)
    return int_words_indian(n) if indian else int_words_intl(n)
