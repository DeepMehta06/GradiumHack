"""Answer-blind spoken-form parser.

Input: a transcript string only (no expected values). Output: ObservedEntity list in transcript order.
It reads the forms Gradium STT was observed to produce (digits with commas, '12 lakh 50,000', '8.75%', 'March 4th, 2026',
'3.30 p.m.', letter/digit runs such as 'A, B, C, 1, 3, 2') as well as spelled number words used by our verbalizer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Optional

from gr_core import DateV, Direction, EntityType, Ident, Money, Number, ObservedEntity, Percent, TimeV
from gr_numwords import DIGIT_WORDS, MONTHS, MONTH_ABBR, ORD_WORDS, SCALES, WORD_VALUES

CURRENCY_WORDS = {"rupees": "INR", "rupee": "INR", "rs": "INR", "inr": "INR", "dollars": "USD", "dollar": "USD", "usd": "USD",
                  "euros": "EUR", "euro": "EUR", "eur": "EUR", "pounds": "GBP", "pound": "GBP", "gbp": "GBP"}
CURRENCY_SYMS = {"₹": "INR", "$": "USD", "€": "EUR", "£": "GBP"}
CURRENCY_ADJ = {"australian": "AUD", "canadian": "CAD", "us": "USD"}
_DOLLAR_WORDS = {"dollar", "dollars"}
MINOR_WORDS = {"paise", "paisa", "paisi", "paisas", "cents", "cent", "pence", "penny", "paisai", "pays", "pace", "pies", "pise", "paisay", "pyse", "pacey", "pacy", "paisey"}
MINOR_ONLY = {"cents": None, "cent": None, "paise": "INR", "paisa": "INR", "pence": "GBP", "penny": "GBP"}
LABEL_CAPS = frozenset({"pin", "otp", "id", "ref", "no", "acct", "order", "ticket", "code"})
UNIT_ABBR = frozenset({"hr", "hrs", "lb", "lbs", "ml", "kg", "km", "ft", "mg", "oz", "gb", "mb", "tb", "kb", "cm", "mm", "kw", "kwh", "hz",
                       "ghz", "mhz", "mph", "kph", "yd", "mi", "sec", "min", "mins", "pcs", "qty"})
_SYM_WORDS = {"+": "plus", "=": "equals", "×": "times", "÷": "divided"}
_MAG = {"b": "billion", "bn": "billion", "m": "million", "mn": "million", "k": "thousand"}
NEG_WORDS = {"minus", "negative"}
DIR_WORDS = {"debit": Direction.DEBIT, "dr": Direction.DEBIT, "credit": Direction.CREDIT, "cr": Direction.CREDIT}
MONTH_WORDS = {m: i + 1 for i, m in enumerate(MONTHS)}
MONTH_WORDS.update(MONTH_ABBR)
WORD_NUMS = {w: v for w, v in WORD_VALUES.items() if w not in ("o", "oh")}

TOKEN_RE = re.compile(r"""
 (?P<ord>\d+(?:st|nd|rd|th)\b)
|(?P<phone>(?:\+\d{1,3}[ .-]?)?\(\d{2,5}\)[ .-]?\d{2,8}(?:[ .-]\d{2,8}){0,3}(?![\w-]))
|(?P<commadec>(?!\d{1,2}\.\d{1,2}\.\d{2,4}\b)\d+\.\d+(?:[.,-]\d+)+(?![\d,.]\d|[\w-]))
|(?P<badnum>\d{1,3}(?:,\d{1,3}){2,}(?:\.\d+)?(?!\d|,\d))
|(?P<numdate>\d{1,4}[-/]\d{1,2}[-/]\d{2,4}\b)
|(?P<alnum>[A-Za-z0-9]+(?:[-/][A-Za-z0-9]+)+)
|(?P<mix>(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]+)
|(?P<time>\d{1,2}:\d{2})
|(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!,?\d)|\d{1,2}(?:,\d{2})*,\d{3}(?:\.\d+)?(?!,?\d)|\d+(?:\.\d+)?)
|(?P<word>[A-Za-z]+(?:'[A-Za-z]+)?)
|(?P<sym>[₹$€£%@=+×÷])
|(?P<punct>[,.;:()\-/!?])
""", re.X)


@dataclass
class Tok:
    kind: str
    text: str
    low: str
    start: int
    value: Optional[Decimal] = None


def normalize(text: str) -> str:
    t = text.replace("’", "'")
    t = re.sub(r"(?<=\b\d)(?=[apAP]\.?[mM]\b)|(?<=\b\d\d)(?=[apAP]\.?[mM]\b)", " ", t)
    t = re.sub(r"\b([apAP])\.\s?[mM]\b\.?", lambda m: m.group(1).lower() + "m", t)
    t = re.sub(r"(?<=[A-Za-z])-(?=[a-z])", " ", t)
    t = re.sub(r"\b([apAP]) ?[mM]\b", lambda m: m.group(1).lower() + "m", t)
    t = re.sub(r"\bper\s+cent\b", "percent", t, flags=re.I)
    t = re.sub(r"\bRs\.", "Rs", t)
    # '$2.3B', '€1.95bn': a magnitude suffix glued to an amount after a currency sign
    t = re.sub(r"(?<=[$€£₹])(\d+(?:\.\d+)?)\s?(bn|mn|[BMK])\b", lambda m: m.group(1) + " " + _MAG[m.group(2).lower()], t)
    # raw STT forms: '2.3b dollars' (a magnitude letter before a currency word) and '4.2 million U.S. dollars'
    t = re.sub(r"\b(\d+(?:\.\d+)?)\s?(bn|mn|[bBmMkK])\b(?=\s+(?:(?:U\.\s?S\.|US)\s+)?(?:dollars?|euros?|pounds?|rupees?)\b)",
               lambda m: m.group(1) + " " + _MAG[m.group(2).lower()], t)
    t = re.sub(r"\bU\.\s?S\.(?=\s+dollars?\b)", "US", t)
    return t


def tokenize(text: str) -> list:
    toks = []
    for m in TOKEN_RE.finditer(normalize(text)):
        kind = m.lastgroup
        s = m.group(0)
        v = None
        if kind == "badnum":
            if _WELL_FORMED.fullmatch(s):
                kind = "num"
            else:
                kind = "badnum"
        if kind == "num":
            v = Decimal(s.replace(",", ""))
        toks.append(Tok(kind, s, s.lower(), m.start(), v))
    return toks


_WELL_FORMED = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,2}(?:,\d{2})*,\d{3}(?:\.\d+)?")


def _badnum_candidates(s: str) -> list:
    whole, _, frac = s.partition(".")
    groups = whole.split(",")
    plain = "".join(groups)
    padded = groups[0] + "".join(g.zfill(2) for g in groups[1:-1]) + groups[-1].zfill(3)
    # STT wrote '$4,4,789.85' for 'four million four thousand ...': a dropped zero group, padded in international grouping
    padded_intl = groups[0] + "".join(g.zfill(3) for g in groups[1:])
    out = []
    for c in (plain, padded, padded_intl):
        v = Decimal(c + ("." + frac if frac else ""))
        if v not in out:
            out.append(v)
    return out


def _dec_places(s: str) -> int:
    return len(s.split(".")[1]) if "." in s else 0


class _Parser:
    def __init__(self, text: str):
        self.t = tokenize(text)
        self.src = normalize(text)
        self.n = len(self.t)
        self.used = [False] * self.n
        self.out = []
        self._prev_word_val = 0
        self._alts = None

    def tk(self, i):
        return self.t[i] if 0 <= i < self.n else None

    def is_word(self, i, vocab=None):
        k = self.tk(i)
        return k is not None and k.kind == "word" and (vocab is None or k.low in vocab)

    def free(self, i):
        return 0 <= i < self.n and not self.used[i]

    def read_number(self, i, allow_point=True):
        """Read a number phrase at i. Returns (value, scale_places, j, flags) or None."""
        total = Decimal(0)
        cur = Decimal(0)
        j = i
        prev = None
        seen = False
        places = 0
        flags = set()
        last_scale = None
        while j < self.n and self.free(j):
            k = self.t[j]
            if k.kind == "punct" and k.text == "," and prev == "scale":
                nx = self.tk(j + 1)
                if nx is not None and self.free(j + 1) and (nx.kind == "num" or (nx.kind == "word" and nx.low in WORD_NUMS)):
                    j += 1
                    continue
                break
            if k.kind == "commadec":
                # Gradium STT wrote '77.1,169' for 'seventy-seven point one one six nine': a comma inside the decimal part is never
                # valid grouping, so the digits are read in order and the value is sent to human review, never certified
                if seen:
                    break
                whole, _, rest = k.text.partition(".")
                digits = re.sub(r"\D", "", rest)
                cur = Decimal(whole + "." + digits)
                self._alts = [cur]
                places = len(digits)
                flags.add("malformed_grouping")
                seen = True
                j += 1
                break
            if k.kind == "badnum":
                if seen:
                    break
                alts = _badnum_candidates(k.text)
                self._alts = alts
                cur = alts[0]
                places = _dec_places(k.text)
                flags.add("malformed_grouping")
                seen = True
                j += 1
                break
            if k.kind == "num":
                if prev in ("num", "word"):
                    break
                cur += k.value
                places = max(places, _dec_places(k.text))
                flags.add("digit_token")
                prev = "num"
                seen = True
                j += 1
                continue
            if k.kind == "word":
                w = k.low
                if w in SCALES:
                    if not seen and w != "hundred":
                        break
                    sc = Decimal(SCALES[w])
                    if w == "hundred":
                        cur = (cur or Decimal(1)) * 100
                        prev = "hundred"
                    else:
                        if last_scale is not None and sc >= last_scale:
                            flags.add("nonmonotone_scale")
                        last_scale = sc
                        total += (cur or Decimal(1)) * sc
                        cur = Decimal(0)
                        prev = "scale"
                    seen = True
                    flags.add("scale_word")
                    j += 1
                    continue
                if w in WORD_NUMS:
                    v = WORD_NUMS[w]
                    if prev == "num":
                        break
                    if prev == "word":
                        pv = self._prev_word_val
                        if not (pv >= 20 and pv % 10 == 0 and 0 < v < 10):
                            break
                    cur += v
                    self._prev_word_val = v
                    prev = "word"
                    seen = True
                    flags.add("word_numeral")
                    j += 1
                    continue
                if w == "and" and prev in ("scale", "hundred"):
                    nxt, nxt2 = self.tk(j + 1), self.tk(j + 2)
                    if nxt is not None and (nxt.kind == "num" or nxt.low in WORD_NUMS) and not (nxt2 is not None and nxt2.low in MINOR_WORDS):
                        j += 1
                        prev = "and"
                        continue
                break
            break
        if not seen:
            return None
        value = total + cur
        if allow_point and self.is_word(j, {"point"}) and self.free(j):
            digs = ""
            q = j + 1
            while q < self.n and self.free(q):
                k = self.t[q]
                if k.kind == "word" and k.low in DIGIT_WORDS:
                    digs += str(DIGIT_WORDS[k.low])
                    q += 1
                elif k.kind == "num" and "," not in k.text and "." not in k.text and not digs:
                    digs = k.text
                    q += 1
                    break
                else:
                    break
            if digs:
                value = value + Decimal("0." + digs)
                places = max(places, len(digs))
                j = q
                flags.add("decimal_spoken")
                if self.is_word(j, SCALES) and self.free(j) and self.t[j].low != "hundred" and total == 0:
                    # 'two point three billion' = 2,300,000,000
                    sc = Decimal(SCALES[self.t[j].low])
                    value, places, j = value * sc, max(0, places - len(str(sc)) + 1), j + 1
                    flags.add("scale_word")
        return value, places, j, flags

    def mark(self, a, b):
        for q in range(a, b):
            self.used[q] = True

    def context(self, start):
        ctx = []
        q = start - 1
        while q >= 0 and len(ctx) < 6:
            k = self.t[q]
            if k.kind == "word":
                ctx.append(k.low)
            elif k.kind == "sym" and k.text in _SYM_WORDS:
                ctx.append(_SYM_WORDS[k.text])  # '35 + 273 = 308' carries the same binding cues as 'plus' / 'equals'
            elif k.kind == "punct" and k.text in ".;":
                prev = self.t[q - 1] if q >= 1 else None
                if k.text == "." and prev is not None and prev.kind == "word" and len(prev.text) <= 3 and ctx == []:
                    q -= 1
                    continue
                break
            q -= 1
        return list(reversed(ctx))

    def emit(self, etype, values, a, b, flags, raw=""):
        self.mark(a, b)
        self.out.append(ObservedEntity(etype, values, (a, b), self.context(a), set(flags), raw))

    def month_day_year(self):
        i = 0
        while i < self.n:
            k = self.t[i]
            if k.kind == "word" and k.low in MONTH_WORDS and self.free(i):
                a, b = i, i + 1
                month = MONTH_WORDS[k.low]
                day = None
                p = i - 1
                if self.free(p) and self.tk(p) is not None and self.t[p].low == "of":
                    p -= 1
                elif self.free(p) and self.tk(p) is not None and self.t[p].text == "," and self.tk(p - 1) is not None and self.t[p - 1].kind == "ord":
                    p -= 1
                if self.free(p) and self.t[p].kind in ("ord", "num") and self._day_ok(self.t[p]):
                    day = self._day_val(self.t[p])
                    a = p
                elif self.free(p) and self.t[p].kind == "word" and self.t[p].low in ORD_WORDS:
                    day = ORD_WORDS[self.t[p].low]
                    a = p
                    if p - 1 >= 0 and self.free(p - 1) and self.t[p - 1].low in ("twenty", "thirty"):
                        day += WORD_NUMS[self.t[p - 1].low]
                        a = p - 1
                if day is None:
                    q = i + 1
                    if self.free(q) and self.t[q].kind in ("ord", "num") and self._day_ok(self.t[q]):
                        day = self._day_val(self.t[q])
                        b = q + 1
                    elif self.free(q) and self.t[q].kind == "word" and self.t[q].low in ORD_WORDS:
                        day = ORD_WORDS[self.t[q].low]
                        b = q + 1
                    elif self.free(q) and self.t[q].kind == "word" and self.t[q].low in ("twenty", "thirty") and self.is_word(q + 1, ORD_WORDS):
                        day = WORD_NUMS[self.t[q].low] + ORD_WORDS[self.t[q + 1].low]
                        b = q + 2
                q = b
                if self.tk(q) is not None and self.t[q].low == "," and self.free(q):
                    q2 = q + 1
                else:
                    q2 = q
                yr = self.read_year(q2)
                year = 0
                flags = {"date_words"}
                if yr is not None:
                    year, jj = yr
                    b = jj
                else:
                    flags.add("year_missing")
                if day is not None:
                    self.emit(EntityType.DATE, [DateV(year, month, day)], a, b, flags)
                    i = b
                    continue
            i += 1

    def _day_ok(self, k):
        try:
            v = int(re.match(r"\d+", k.text).group(0))
        except Exception:
            return False
        return 1 <= v <= 31 and ("," not in k.text) and ("." not in k.text)

    def _day_val(self, k):
        return int(re.match(r"\d+", k.text).group(0))

    def read_year(self, i):
        if not self.free(i):
            return None
        k = self.t[i]
        if k.kind == "num" and re.fullmatch(r"(19|20)\d\d", k.text):
            return int(k.text), i + 1
        r = self.read_number(i, allow_point=False)
        if r is None:
            return None
        v, _, j, fl = r
        if "word_numeral" in fl and v in (19, 20):
            r2 = self.read_number(j, allow_point=False)
            if r2 is not None and 0 <= r2[0] < 100:
                return int(v) * 100 + int(r2[0]), r2[2]
        if "word_numeral" in fl and 2000 <= v <= 2099:
            return int(v), j
        return None

    def numeric_dates(self):
        for i, k in enumerate(self.t):
            if k.kind == "numdate" and self.free(i):
                parts = re.split(r"[-/]", k.text)
                vals = [int(p) for p in parts]
                cands = []
                if len(parts[0]) == 4:
                    y, m, d = vals
                    if 1 <= m <= 12 and 1 <= d <= 31:
                        cands.append(DateV(y, m, d))
                else:
                    a, b, y = vals
                    if len(parts[2]) == 2:
                        ys = [2000 + y, 1900 + y]
                    else:
                        ys = [y]
                    for yy in ys:
                        if 1 <= b <= 12 and 1 <= a <= 31:
                            cands.append(DateV(yy, b, a))
                        if 1 <= a <= 12 and 1 <= b <= 31 and a != b:
                            cands.append(DateV(yy, a, b))
                if cands:
                    self.emit(EntityType.DATE, cands, i, i + 1, {"numeric_date"}, k.text)

    TIME_CUES = frozenset({"at", "by", "until", "till", "before", "after", "around", "from"})

    def _small(self, i, lo, hi):
        k = self.tk(i)
        if k is None or k.kind != "word" or not self.free(i):
            return None
        v = WORD_NUMS.get(k.low)
        if v is None or k.low in ("oh", "o") or not (lo <= v <= hi):
            return None
        return int(v)

    def _clock_word_time(self, i):
        prev = self.tk(i - 1)
        if prev is None or prev.kind != "word" or prev.low not in self.TIME_CUES:
            return False
        h = self._small(i, 1, 19)
        j = i + 1
        if h is not None and h == 20:
            h = None
        if h is None:
            if self.is_word(i, {"twenty"}) and self.free(i):
                low = self._small(i + 1, 1, 3)
                if low is None:
                    return False
                h, j = 20 + low, i + 2
            else:
                return False
        if h > 23:
            return False
        if self.is_word(j, {"oh", "zero", "o"}) and self.free(j):
            d = self._small(j + 1, 1, 9)
            if d is None:
                return False
            m, end = d, j + 2
        else:
            t = self._small(j, 10, 19)
            if t is not None:
                m, end = t, j + 1
            else:
                tens = self._small(j, 20, 50)
                if tens is None or tens % 10:
                    return False
                m, end = tens, j + 1
                u = self._small(j + 1, 1, 9)
                if u is not None:
                    m, end = tens + u, j + 2
        nxt = self.tk(end)
        if nxt is not None and nxt.kind == "word" and nxt.low in ("am", "pm", "o'clock", "oclock"):
            return False
        if nxt is not None and nxt.kind == "punct" and nxt.text == ",":
            nxt = self.tk(end + 1)  # 'at seven zero two, four two zero, ...' is a phone number, not 7:02
        if nxt is not None and (nxt.kind == "num" or (nxt.kind == "word" and (nxt.low in WORD_NUMS or nxt.low in ("oh", "point")))):
            return False
        if nxt is not None and nxt.kind == "word" and (nxt.low in SCALES or nxt.low in CURRENCY_WORDS or nxt.low in CURRENCY_ADJ or nxt.low in MINOR_WORDS or nxt.low == "percent"):
            return False
        if nxt is not None and nxt.kind == "sym":
            return False
        self._emit_time(h, m, None, i, end)
        return True

    def times(self):
        for i, k in enumerate(self.t):
            if not self.free(i):
                continue
            if k.kind == "word" and self._clock_word_time(i):
                continue
            if k.kind == "time":
                h, m = map(int, k.text.split(":"))
                mer = self.t[i + 1].low if self.is_word(i + 1, {"am", "pm"}) else None
                b = i + (2 if mer else 1)
                self._emit_time(h, m, mer, i, b)
            elif k.kind == "num" and re.fullmatch(r"\d{1,2}\.\d{2}", k.text):
                h, m = map(int, k.text.split("."))
                mer = self.t[i + 1].low if self.is_word(i + 1, {"am", "pm"}) else None
                pq = i - 1
                while pq >= 0 and self.t[pq].kind == "punct" and self.t[pq].text in ",:":
                    pq -= 1
                prevw = self.t[pq].low if pq >= 0 and self.t[pq].kind == "word" else ""
                nextw = self.t[i + 1].low if self.is_word(i + 1) else ""
                if h <= 23 and m <= 59 and (mer or prevw in ("at", "time", "by", "before", "after") or nextw in ("ist", "hours", "utc")):
                    self._emit_time(h, m, mer, i, i + (2 if mer else 1))
            elif k.kind == "num" and re.fullmatch(r"\d{1,2}", k.text) and self.is_word(i + 1, {"o'clock", "oclock"}) and self.is_word(i + 2, {"am", "pm"}) and 1 <= int(k.text) <= 12:
                self._emit_time(int(k.text), 0, self.t[i + 2].low, i, i + 3)
            elif k.kind == "num" and re.fullmatch(r"\d{1,2}", k.text) and self.is_word(i + 1, {"am", "pm"}) and 1 <= int(k.text) <= 12:
                self._emit_time(int(k.text), 0, self.t[i + 1].low, i, i + 2)
            elif k.kind == "num" and re.fullmatch(r"\d{3,4}", k.text):
                self._digit_run_time(i, k)
            elif k.kind == "num" and re.fullmatch(r"\d{1,2}", k.text) and self._split_digit_time(i, k):
                continue
            elif k.kind == "word" and k.low in WORD_NUMS and k.low not in ("oh", "o"):
                r = self.read_number(i, allow_point=False)
                if r is None:
                    continue
                h, _, j, _f = r
                if 1 <= h <= 12 and self.is_word(j, {"o'clock", "oclock"}) and self.free(j):
                    j += 1
                    if self.is_word(j, {"am", "pm"}) and self.free(j):
                        self._emit_time(int(h), 0, self.t[j].low, i, j + 1)
                elif 1 <= h <= 12 and self.is_word(j, {"am", "pm"}) and self.free(j):
                    self._emit_time(int(h), 0, self.t[j].low, i, j + 1)
                elif 1 <= h <= 12 and self.free(j):
                    if self.is_word(j, {"oh"}):
                        j += 1
                    r2 = self.read_number(j, allow_point=False)
                    if r2 is not None and 0 < r2[0] < 60 and self.is_word(r2[2], {"am", "pm"}):
                        self._emit_time(int(h), int(r2[0]), self.t[r2[2]].low, i, r2[2] + 1)

    def _digit_run_time(self, i, k):
        """STT writes spoken clock times without a separator ("at 1430", "1800 hours", "at 704"). Only read as a time after a
        time cue or before "hours"; a 3-digit run is flagged because "seven hundred four" is transcribed the same way."""
        prev = self.tk(i - 1)
        nxt = self.tk(i + 1)
        if nxt is not None and nxt.kind == "word" and nxt.low in ("am", "pm") and self.free(i + 1):
            h, m = int(k.text[:-2]), int(k.text[-2:])
            if 1 <= h <= 12 and m <= 59:  # 'R 245 p.m.': a digit run with a meridiem is a clock time
                self._emit_time(h, m, nxt.low, i, i + 2)
            return
        hours_after = nxt is not None and nxt.kind == "word" and nxt.low in ("hours", "hrs")
        cue_before = prev is not None and prev.kind == "word" and prev.low in self.TIME_CUES
        if not (hours_after or cue_before):
            return
        if not hours_after and nxt is not None and nxt.kind == "word" and nxt.text[:1].isupper() and nxt.low not in ("am", "pm"):
            return  # 'at 404 Walnut Pl': a house number before a name, not a clock time
        if nxt is not None and (nxt.kind == "num" or (nxt.kind == "punct" and nxt.text == "-" and self.tk(i + 2) is not None and self.t[i + 2].kind == "num")):
            return
        if nxt is not None and not hours_after and (nxt.kind == "sym" or (nxt.kind == "word" and (nxt.low in SCALES or nxt.low in CURRENCY_WORDS
                                                    or nxt.low in CURRENCY_ADJ or nxt.low in MINOR_WORDS or nxt.low in ("percent", "am", "pm")))):
            return
        h, m = int(k.text[:-2]), int(k.text[-2:])
        if h > 23 or m > 59 or (len(k.text) == 4 and not hours_after and k.text[:2] in ("19", "20")):
            return
        end = i + 2 if hours_after else i + 1
        self._emit_time(h, m, None, i, end)
        self.out[-1].flags.add("digit_run" if len(k.text) == 3 else "digit_run4")
        self.out[-1].raw = k.text

    def _split_digit_time(self, i, k):
        """'at 3, 52' / 'at 4 52': STT split an hour and a two-digit minute after a time cue (the digit form of 'three fifty two')."""
        prev = self.tk(i - 1)
        if prev is None or prev.kind != "word" or prev.low not in self.TIME_CUES:
            return False
        j = i + 1
        if self.tk(j) is not None and self.t[j].text == "," and self.free(j):
            j += 1
        mk = self.tk(j)
        if mk is None or mk.kind != "num" or not re.fullmatch(r"\d\d", mk.text) or not self.free(j):
            return False
        h, m = int(k.text), int(mk.text)
        if h > 23 or m > 59:
            return False
        nxt = self.tk(j + 1)
        if len(mk.text) == 2 and nxt is not None and nxt.kind == "punct" and nxt.text == "-":
            return False
        if nxt is not None and (nxt.kind in ("num", "sym") or (nxt.kind == "punct" and nxt.text in ",.:" and self.tk(j + 2) is not None
                                                             and self.t[j + 2].kind == "num" and self.t[j + 2].start == nxt.start + 1)):
            return False
        if nxt is not None and nxt.kind == "word" and (nxt.low in SCALES or nxt.low in CURRENCY_WORDS or nxt.low in CURRENCY_ADJ
                                                       or nxt.low in MINOR_WORDS or nxt.low == "percent"):
            return False
        mer = nxt.low if nxt is not None and nxt.kind == "word" and nxt.low in ("am", "pm") else None
        self._emit_time(h, m, mer, i, j + (2 if mer else 1))
        self.out[-1].flags.add("split_digits")
        return True

    def _emit_time(self, h, m, mer, a, b):
        if m > 59 or h > 23:
            return
        flags = {"time"}
        if mer:
            hh = h % 12 + (12 if mer == "pm" else 0)
            self.emit(EntityType.TIME, [TimeV(hh, m)], a, b, flags | {"meridiem"})
        elif h <= 12:
            self.emit(EntityType.TIME, [TimeV(h, m), TimeV((h % 12) + 12, m)] if h != 0 else [TimeV(0, m)], a, b, flags | {"no_meridiem"})
        else:
            self.emit(EntityType.TIME, [TimeV(h, m)], a, b, flags)

    def idents(self):
        i = 0
        while i < self.n:
            if not self.free(i) or not self._ident_ok(i):
                i += 1
                continue
            j = i
            parts = []
            last_end_ok = i
            while j < self.n and self.free(j):
                k = self.t[j]
                if len(parts) >= 3 and all(p.isdigit() for p in parts) and all(len(p) == 1 for p in parts[:3]) and k.kind == "word" and 10 <= WORD_NUMS.get(k.low, 0) <= 99:
                    # phone-style pairs after spelled digits: "eight oh four, thirty six twenty four"
                    r = self.read_number(j, allow_point=False)
                    if r is not None and r[3] == {"word_numeral"} and 10 <= r[0] <= 99:
                        parts.append(str(int(r[0])))
                        j = last_end_ok = r[2]
                        continue
                if parts and j > 0 and self._glued_by_symbol(j):
                    break  # '180°C' is a number and a unit, not the identifier 180C
                if self._ident_ok(j) or (parts and k.kind == "word" and k.text.isupper() and 2 <= len(k.text) <= 4 and k.low not in UNIT_ABBR
                                         and k.low not in ("ist", "inr", "usd", "eur", "gbp", "tds", "emi", "upi", "pa", "am", "pm") and k.low not in LABEL_CAPS):
                    parts.append(self._ident_text(k))
                    j += 1
                    last_end_ok = j
                    continue
                if k.kind == "punct" and k.text in ",-/()" and j + 1 < self.n and self.free(j + 1) and self._ident_ok(j + 1) \
                        and not (k.text == "," and self._written_vs_spelled(j - 1, j + 1)) \
                        and not (k.text == "-" and not (self.t[j - 1].start + len(self.t[j - 1].text) == k.start == self.t[j + 1].start - 1)):
                    j += 1
                    continue
                break
            text = "".join(parts)
            has_digit = any(c.isdigit() for c in text)
            has_alpha = any(c.isalpha() for c in text)
            multi_tokens = len(parts) >= 2
            ok = False
            if has_digit and has_alpha and len(text) >= 4:
                ok = True
            elif has_digit and not has_alpha and (len(text) >= 5 or (text.startswith("0") and len(text) >= 3) or (multi_tokens and len(text) >= 4)):
                ok = True
            elif has_alpha and not has_digit and multi_tokens and len(text) >= 3 and all(len(p) == 1 for p in parts):
                ok = True
            if ok and text.isdigit() and self._currency_after_run(last_end_ok):
                # 'four zero zero four seven eight nine dollars' or '4004789 dollars': an amount read digit by digit, left to numbers()
                i = last_end_ok
            elif ok:
                self.emit(EntityType.IDENT, [Ident(text.upper())], i, last_end_ok, {"ident_run"}, text)
                i = last_end_ok
            else:
                i += 1

    def _ident_ok(self, i):
        k = self.t[i]
        if k.kind in ("alnum", "mix", "phone"):
            return k.kind != "alnum" or any(c.isdigit() for c in k.text)
        if k.kind == "num":
            return "," not in k.text and "." not in k.text
        if k.kind == "word":
            if k.low in DIGIT_WORDS and k.low != "oh":
                prv = self.tk(i - 1)
                if prv is not None and prv.kind == "word" and (prv.low in SCALES or prv.low == "and" or (
                        prv.low in WORD_NUMS and WORD_NUMS[prv.low] >= 20 and WORD_NUMS[prv.low] % 10 == 0)):
                    return False
                nxt = self.tk(i + 1)
                if nxt is not None and nxt.kind == "word" and (nxt.low in SCALES or nxt.low in CURRENCY_WORDS or nxt.low in CURRENCY_ADJ
                                                               or nxt.low in MINOR_WORDS or nxt.low == "percent"):
                    return False
                return not self._after_point(i)
            if len(k.text) == 1 and k.text.isupper():
                prv = self.tk(i - 1)
                if k.text in "NSEW" and prv is not None and (prv.low in ("degrees", "degree") or "°" in self.src[prv.start + len(prv.text):k.start]):
                    return False  # '48.47 degrees S, one zero four ...': a compass direction, not part of an identifier
                return True
            if k.text.isupper() and 2 <= len(k.text) <= 6 and k.low not in ("ist", "inr", "usd", "eur", "gbp", "tds", "emi", "upi", "pa") and k.low not in LABEL_CAPS:
                nxt = self.tk(i + 1)
                return nxt is not None and nxt.kind in ("num", "mix", "alnum") and "," not in nxt.text
        return False

    def _currency_after_run(self, q):
        if self.is_word(q, DIGIT_WORDS) and self.t[q].low != "oh":
            q += 1  # the last spelled digit is refused by _ident_ok because a currency word follows it
        return self.is_word(q, set(CURRENCY_WORDS)) or (self.is_word(q, set(CURRENCY_ADJ)) and self.is_word(q + 1, _DOLLAR_WORDS))

    def _glued_by_symbol(self, j):
        a, b = self.t[j - 1], self.t[j]
        gap = self.src[a.start + len(a.text):b.start]
        return bool(gap.strip())

    def _written_vs_spelled(self, p, q):
        """'500mm, seven' or '18x12x10, three': a written code and a spelled digit word are two values, not one identifier."""
        a, b = self.tk(p), self.tk(q)
        if a is None or b is None:
            return False
        if a.kind in ("mix", "alnum") and b.kind == "num" and a.text[-1:].isalpha() and a.text[:1].isdigit():
            return True  # '500mm, 21': a measurement and the next table cell
        return (a.kind in ("mix", "alnum") and b.kind == "word") or (a.kind == "word" and b.kind in ("mix", "alnum"))

    def _after_point(self, i):
        q = i - 1
        while q >= 0 and self.t[q].kind == "word" and self.t[q].low in DIGIT_WORDS:
            q -= 1
        return q >= 0 and self.t[q].kind == "word" and self.t[q].low == "point"

    def _ident_text(self, k):
        if k.kind == "word" and k.low in DIGIT_WORDS:
            return str(DIGIT_WORDS[k.low])
        return re.sub(r"[^A-Za-z0-9]", "", k.text)

    def numbers(self):
        i = 0
        while i < self.n:
            if not self.free(i):
                i += 1
                continue
            k = self.t[i]
            starts_number = k.kind in ("num", "badnum", "commadec") or (k.kind == "word" and (k.low in WORD_NUMS or k.low in SCALES))
            sym_before = k.kind == "sym" and k.text in CURRENCY_SYMS
            cur_before = k.kind == "word" and k.low in CURRENCY_WORDS
            if not (starts_number or sym_before or cur_before):
                i += 1
                continue
            a = i
            cur_code = None
            flags = set()
            j = i
            if sym_before:
                cur_code = CURRENCY_SYMS[k.text]
                j = i + 1
                flags.add("currency_symbol")
            elif cur_before:
                if not (self.free(i + 1) and self.tk(i + 1) is not None and (self.t[i + 1].kind == "num" or self.t[i + 1].low in WORD_NUMS)):
                    i += 1
                    continue
                cur_code = CURRENCY_WORDS[k.low]
                j = i + 1
                flags.add("currency_word")
            self._alts = None
            r = self.read_number(j)
            if r is None:
                i += 1
                continue
            value, places, e, nf = r
            alts = self._alts
            pair = None
            if cur_code is None and nf == {"word_numeral"} and 1 <= value <= 99 and not alts:
                pr = self._pair_tail(e)
                if pr is not None:
                    pair = (value, pr[0])
                    value, e = value * 100 + pr[0], pr[1]
                    nf = nf | {"pair_reading"}
            if cur_code is None and pair is None and nf == {"word_numeral"} and not alts:
                special = False
                if 0 <= value <= 9 and self.is_word(e, DIGIT_WORDS) and self.free(e):
                    q, digs = e, str(int(value))
                    while q < self.n and self.free(q) and self.is_word(q, DIGIT_WORDS) and not (self.is_word(q + 1, SCALES)):
                        digs += str(DIGIT_WORDS[self.t[q].low])
                        q += 1
                    if q >= e + 2 or (q == e + 1 and (self.t[e].low in ("zero", "oh", "o") or self.is_word(q, {"point"}))):
                        value, e, special = Decimal(digs), q, True
                        nf = nf | {"digit_sequence"}
                if not special and 1 <= value <= 99:
                    yr = self._year_tail(e)
                    if yr is not None:
                        # 'nineteen ninety eight' is a year reading; 'forty six thirty seven' or 'four eighty six' is a colloquial pair,
                        # which is never a silent pass (the aligner sends a match to human review)
                        nf = nf | {"year_reading" if value in (19, 20) else "colloquial_pair"}
                        value, e, special = value * 100 + yr[0], yr[1], True
                if special and self.is_word(e, {"point"}) and self.free(e) and self.is_word(e + 1, DIGIT_WORDS):
                    q, frac = e + 1, ""
                    while q < self.n and self.free(q) and self.is_word(q, DIGIT_WORDS):
                        frac += str(DIGIT_WORDS[self.t[q].low])
                        q += 1
                    value, places, e = value + Decimal("0." + frac), len(frac), q
            if cur_code is None and nf <= {"word_numeral", "digit_token"} and places == 0 and 0 < value < 100 and not alts \
                    and self.is_word(e, set(MINOR_ONLY)) and self.free(e):
                self.emit(EntityType.MONEY, [Money(value / Decimal(100), MINOR_ONLY[self.t[e].low], False, Direction.NONE, 2)], a, e + 1,
                          flags | nf | {"minor_only"})
                i = e + 1
                continue
            flags |= nf
            if self.is_word(e, {"percent"}) and self.free(e) or (self.tk(e) is not None and self.t[e].kind == "sym" and self.t[e].text == "%" and self.free(e)):
                self.emit(EntityType.PERCENT, [Percent(value, places)], a, e + 1, flags | {"percent"})
                i = e + 1
                continue
            if cur_code is None and self.is_word(e, set(CURRENCY_ADJ)) and self.free(e) and self.is_word(e + 1, _DOLLAR_WORDS) and self.free(e + 1):
                cur_code = CURRENCY_ADJ[self.t[e].low]
                e += 2
                flags.add("currency_word")
                r2 = self._minor(e)
                if r2:
                    frac, e = r2
                    value += frac
                    places = max(places, 2)
                    flags.add("minor_unit")
            elif cur_code is None and self.is_word(e, set(CURRENCY_WORDS)) and self.free(e):
                cur_code = CURRENCY_WORDS[self.t[e].low]
                e += 1
                flags.add("currency_word")
                r2 = self._minor(e)
                if r2:
                    frac, e = r2
                    value += frac
                    places = max(places, 2)
                    flags.add("minor_unit")
            elif cur_code is not None:
                r2 = self._minor(e)
                if r2:
                    frac, e = r2
                    value += frac
                    places = max(places, 2)
                    flags.add("minor_unit")
            neg = False
            q = a - 1
            binary = q >= 2 and self.t[q].low == "minus" and self.t[q - 1].low == "or" and self.t[q - 2].low == "plus"
            binary = binary or q >= 1 and ((self.t[q].kind == "word" and self.t[q].low == "minus") or (self.t[q].kind == "punct" and self.t[q].text == "-")) and (
                self.t[q - 1].kind == "num" or self.t[q - 1].low in WORD_NUMS or self.t[q - 1].low in SCALES)
            if q >= 0 and self.free(q) and not binary and ((self.t[q].kind == "word" and self.t[q].low in NEG_WORDS) or (self.t[q].kind == "punct" and self.t[q].text == "-" and not (q >= 1 and self.t[q - 1].kind in ("num", "word") and (self.t[q - 1].kind == "num" or self.t[q - 1].low in WORD_NUMS) and self.t[q].start == self.t[q - 1].start + len(self.t[q - 1].text)))):
                neg = True
                a = q
                flags.add("sign_word")
            direction = Direction.NONE
            q = e
            if self.tk(q) is not None and self.t[q].kind == "punct" and self.t[q].text == "," and self.free(q):
                q += 1
            if self.is_word(q, set(DIR_WORDS)) and self.free(q):
                direction = DIR_WORDS[self.t[q].low]
                e = q + 1
                flags.add("direction_word")
            elif a - 2 >= 0 and self.is_word(a - 1, {"of"}) and self.is_word(a - 2, {"debit", "credit"}) and self.free(a - 2) and cur_code:
                direction = DIR_WORDS[self.t[a - 2].low]
                a = a - 2
                flags.add("direction_word")
            if pair is not None and "minor_unit" not in flags:
                # "fourteen ninety five dollars" is heard as 1495 or as 14.95: both readings are kept, so it is never a silent pass
                alts = [value, pair[0] + pair[1] / Decimal(100)]
            vals = alts if alts else [value]
            if cur_code:
                self.emit(EntityType.MONEY, [Money(v, cur_code, neg, direction, places) for v in vals], a, e, flags)
            else:
                self.emit(EntityType.NUMBER, [Number(-v if neg else v, places) for v in vals], a, e, flags)
            i = e

    def _year_tail(self, e):
        """'nineteen ninety eight' = 1998, 'twenty twenty five' = 2025, 'nineteen oh five' = 1905 (no currency word follows)."""
        if self.is_word(e, {"oh", "o", "zero"}) and self.free(e):
            d = self._small(e + 1, 1, 9)
            return (Decimal(d), e + 2) if d is not None and not self.is_word(e + 2, WORD_NUMS) else None
        r2 = self.read_number(e, allow_point=False)
        if r2 is None or r2[3] != {"word_numeral"} or not 10 <= r2[0] <= 99:
            return None
        return r2[0], r2[2]

    def _pair_tail(self, e):
        """Colloquial pair reading before a currency word: 'fourteen ninety five dollars' (1495 or 14.95), 'twelve oh one dollars'."""
        if self.is_word(e, {"oh", "o"}) and self.free(e):
            d = self._small(e + 1, 1, 9)
            end = e + 2
            if d is None or (self.is_word(end, WORD_NUMS) and self.free(end)):
                return None
            v2 = d
        else:
            r2 = self.read_number(e, allow_point=False)
            if r2 is None or r2[3] != {"word_numeral"} or not 10 <= r2[0] <= 99:
                return None
            v2, end = r2[0], r2[2]
        nxt = self.tk(end)
        if nxt is None or not self.free(end) or nxt.kind != "word":
            return None
        if nxt.low in CURRENCY_WORDS or (nxt.low in CURRENCY_ADJ and self.is_word(end + 1, _DOLLAR_WORDS)):
            return Decimal(v2), end
        return None

    def _minor(self, e):
        k = self.tk(e)
        skip = 0
        if k is not None and k.kind == "punct" and k.text == ",":
            skip = 1
        if self.is_word(e + skip, {"and"}):
            skip += 1
        r = self.read_number(e + skip, allow_point=False)
        if r is None:
            return None
        v, _, j, _f = r
        if self.is_word(j, MINOR_WORDS) and 0 <= v < 100:
            return v / Decimal(100), j + 1
        return None

    def run(self):
        self.numeric_dates()
        self.month_day_year()
        self.times()
        self.idents()
        self.numbers()
        self.out.sort(key=lambda o: o.token_span[0])
        return self.out


def parse_spoken(text: str) -> list:
    return _Parser(text).run()
