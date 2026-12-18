"""Deterministic typed verbalization with alternative styles (used by repair) and a zero-credit text-only self-check.

Only entity spans are rewritten; all other document text is left as written (abbreviation entities excepted).
"""
from __future__ import annotations

import math
import re
from decimal import Decimal
from typing import Optional

from gr_compare import compare, norm_ident
from gr_core import (Chunk, DateV, Direction, DocumentConfig, Entity, EntityType, Ident, Interp, Money, Name, Number,
                     Percent, TimeV, Verbalization)
from gr_numwords import (MONTHS, decimal_fraction_words, digits_words, int_words_indian, int_words_intl, ordinal_words,
                         year_words)
from gr_spoken import parse_spoken

CURRENCY_NAMES = {"INR": ("rupee", "rupees", "paisa", "paise"), "USD": ("dollar", "dollars", "cent", "cents"),
                  "EUR": ("euro", "euros", "cent", "cents"), "GBP": ("pound", "pounds", "penny", "pence"),
                  "AUD": ("Australian dollar", "Australian dollars", "cent", "cents"), "CAD": ("Canadian dollar", "Canadian dollars", "cent", "cents")}

STYLES = {
    EntityType.MONEY: ["WORDS", "DIGITS_WORD", "WORDS_INTL", "WORDS_BREAK", "SPELLED"],
    EntityType.PERCENT: ["WORDS", "DIGITS_WORD"],
    EntityType.DATE: ["MONTH_ORDINAL", "DAY_OF_MONTH", "DIGITS_MONTH"],
    EntityType.TIME: ["AMPM_WORDS", "DIGITS_AMPM", "CUE_WORDS"],
    EntityType.IDENT: ["CHAR_COMMAS", "CHAR_BREAKS", "CHAR_SPACED_DIGITS"],
    EntityType.NAME: ["AS_WRITTEN"],
    EntityType.ABBREV: ["EXPAND"],
    EntityType.NUMBER: ["WORDS", "SPELLED", "DIGITS"],  # order from the 17 Dec live probe (dev split)
}

_TIME_CUES = frozenset({"at", "by", "until", "till", "before", "after", "around", "from"})


def styles_for(etype: EntityType) -> list:
    return list(STYLES[etype])


def _indian(entity: Entity, cfg: DocumentConfig) -> bool:
    return cfg.number_style == "INDIAN" or bool(re.search(r",\d{2},\d{3}|\b(?:lakhs?|lacs?|crores?)\b", entity.surface, re.I))


def _canon(entity: Entity):
    if entity.canonical is None:
        raise ValueError(f"entity {entity.id} has no resolved canonical value (ambiguous input must be resolved first)")
    return entity.canonical


def _money_words(m: Money, indian: bool, style: str) -> str:
    major = int(m.amount)
    minor = int((m.amount - major) * 100)
    names = CURRENCY_NAMES.get(m.currency or "", ("unit", "units", "subunit", "subunits"))
    parts = []
    if m.negative:
        parts.append("minus")
    if style == "DIGITS_WORD":
        whole = f"{major:,}" if not indian else _indian_digits(major)
        txt = whole
        if m.amount != m.amount.to_integral_value():
            txt += "." + f"{minor:02d}"
        parts.append(txt)
        parts.append(names[0] if m.amount == 1 else names[1])
    else:
        if style == "SPELLED" and major >= 1000:
            # last resort: STT wrote 'four million four thousand ...' as '$4,4,789.85' in every attempt; spelled digits come back as a
            # plain digit run
            words = digits_words(str(major))
        else:
            words = int_words_indian(major) if (indian and style != "WORDS_INTL") else int_words_intl(major)
        parts.append(words)
        if style == "WORDS_BREAK":
            parts.append('<break time="0.3s" />')
        parts.append(names[0] if major == 1 else names[1])
        if minor:
            parts.append("and " + int_words_intl(minor))
            if m.currency == "GBP":
                parts.append(names[2] if minor == 1 else names[3])
            else:
                parts.append(names[2] if minor == 1 else names[3])
    out = " ".join(parts)
    word = {Direction.DEBIT: "debit", Direction.CREDIT: "credit"}.get(m.direction)
    if word and style == "DIGITS_WORD":
        out += ", " + word
    elif word:
        # 'debit of ...': STT inserted full stops between an amount and a trailing 'Debit', making it read as the next line's label
        out = word + " of " + out
    return out


def _indian_digits(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])


def _ident_groups(digits: str) -> list:
    if len(digits) <= 6:
        return [digits]
    n = min(math.ceil(len(digits) / 4), len(digits) // 3)
    size, extra = divmod(len(digits), n)
    out, pos = [], 0
    for i in range(n):
        step = size + (1 if i < extra else 0)
        out.append(digits[pos:pos + step])
        pos += step
    return out


def _ident_runs(value: str) -> list:
    return re.findall(r"[A-Za-z]+|\d+", norm_ident(value))


def _ident_text(canon: Ident, style: str) -> str:
    sep = ", " if style != "CHAR_BREAKS" else ' <break time="0.3s" /> '
    segs = []
    for run in _ident_runs(canon.value):
        if run.isdigit():
            if style == "CHAR_SPACED_DIGITS":
                segs.append(" ".join(run))
            else:
                segs.append(sep.join(digits_words(g) for g in _ident_groups(run)))
        else:
            segs.append(" ".join(run.upper()))
    return sep.join(segs)


def _date_text(d: DateV, style: str) -> str:
    month = MONTHS[d.month - 1].capitalize()
    if style == "DIGITS_MONTH":
        return f"{month} {d.day}, {d.year}"
    day = ordinal_words(d.day)
    yr = year_words(d.year)
    if style == "DAY_OF_MONTH":
        return f"the {day} of {month}, {yr}"
    return f"{month} {day}, {yr}"


def _time_text(t: TimeV, style: str) -> str:
    h12 = t.hour % 12 or 12
    mer = "p.m." if t.hour >= 12 else "a.m."
    if style == "DIGITS_AMPM":
        return f"{h12}:{t.minute:02d} {mer}"
    mins = "" if t.minute == 0 else (" oh " + int_words_intl(t.minute) if t.minute < 10 else " " + int_words_intl(t.minute))
    return int_words_intl(h12) + (" o'clock" if t.minute == 0 else mins) + " " + mer


def _percent_text(p: Percent, style: str) -> str:
    if style == "DIGITS_WORD":
        return f"{p.value} percent"
    ip, _, fp = str(p.value).partition(".")
    txt = int_words_intl(int(ip))
    if fp:
        txt += " " + decimal_fraction_words(fp)
    return txt + " percent"


def _number_text(n: Number, indian: bool, style: str, after_time_cue: bool = False) -> str:
    sign = "minus " if n.value < 0 else ""
    ip, _, fp = str(abs(n.value)).partition(".")
    if style == "DIGITS" and fp:  # digits only help long decimals; whole numbers in digits merged with table cells
        whole = _indian_digits(int(ip)) if indian else f"{int(ip):,}"
        return sign + whole + ("." + fp if fp else "")
    if style == "SPELLED" and fp:
        # every digit on its own: 'seven seven point one one six nine' (repair style for long decimals)
        return sign + digits_words(ip) + " " + decimal_fraction_words(fp)
    if not fp and 1900 <= int(ip) <= 2099 and style == "WORDS" and not after_time_cue:
        return sign + year_words(int(ip))  # '2023' in prose is a year: 'twenty twenty-three', which the parser reads back exactly
    txt = int_words_indian(int(ip)) if indian else int_words_intl(int(ip))
    if fp:
        txt += " " + decimal_fraction_words(fp)
    return sign + txt


def verbalize(entity: Entity, style: Optional[str] = None, cfg: Optional[DocumentConfig] = None, aliases: Optional[dict] = None) -> Verbalization:
    cfg = cfg or DocumentConfig()
    style = style or STYLES[entity.type][0]
    c = _canon(entity)
    if entity.type == EntityType.MONEY:
        text = _money_words(c, _indian(entity, cfg), style)
    elif entity.type == EntityType.PERCENT:
        text = _percent_text(c, style)
    elif entity.type == EntityType.DATE:
        text = _date_text(c, style)
    elif entity.type == EntityType.TIME:
        text = _time_text(c, style)
        if style == "CUE_WORDS" and not any(l.startswith("^") and l.split()[-1] in _TIME_CUES for l in entity.role_labels):
            # repair style: 'dep Nov 20, six fifteen a.m.' was transcribed as 'November 26.15 a.m.'; a leading cue keeps
            # the time from fusing with a number spoken just before it
            text = "at " + text
    elif entity.type == EntityType.IDENT and entity.role == "phone" and style != "CHAR_SPACED_DIGITS":
        sep = ", " if style != "CHAR_BREAKS" else ' <break time="0.3s" /> '
        text = sep.join(digits_words(g) for g in re.findall(r"\d+", entity.surface))  # keep the written grouping: 415, 555, 0132
        if entity.surface.lstrip().startswith("+"):
            text = "plus " + text
    elif entity.type == EntityType.IDENT:
        text = _ident_text(c, style)
    elif entity.type == EntityType.NAME:
        text = (aliases or {}).get(c.value, entity.surface)
    elif entity.type == EntityType.ABBREV:
        text = c.value
    elif entity.type == EntityType.NUMBER:
        # 'at nineteen forty-nine' would be heard as a clock time, so a year-like number after a time cue is read as a cardinal
        cue = any(l.startswith("^") and l.split()[-1] in _TIME_CUES for l in entity.role_labels)
        text = _number_text(c, _indian(entity, cfg), style, cue)
    else:
        raise ValueError(entity.type)
    ok, val = self_check(entity, text)
    return Verbalization(entity.id, style, text, ok, val)


def self_check(entity: Entity, text: str) -> tuple:
    """Text-only: parse the verbalization with the (answer-blind) spoken parser and compare with the canonical value.
    Costs zero credits. NAME and ABBREV are not machine-checkable and pass only when unchanged/known."""
    if entity.type in (EntityType.NAME, EntityType.ABBREV):
        return True, None
    clean = re.sub(r"<break[^>]*/>", " ", text)
    obs = [o for o in parse_spoken(clean) if o.type == entity.type or (entity.type == EntityType.MONEY and o.type == EntityType.NUMBER)]
    if len(obs) != 1 or len(obs[0].values) != 1:
        return False, None
    val = obs[0].values[0]
    return compare(entity.canonical, val) == [], val


def render_chunk(chunk: Chunk, verbs: dict, doc_text: str) -> str:
    """Replace entity spans in the chunk with their verbalizations and make line ends sentence-like."""
    text = chunk.text
    for e in sorted(chunk.entities, key=lambda x: -x.span[0]):
        v = verbs.get(e.id)
        if v is None:
            continue
        a, z = e.span[0] - chunk.start, e.span[1] - chunk.start
        text = text[:a] + v.text + text[z:]
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    lines = [ln if re.search(r"[.!?]$", ln) else ln + "." for ln in lines]
    out = " ".join(lines)
    out = re.sub(r"\s*\|\s*", ", ", out)
    out = re.sub(r"(?<=\S) {2,}(?=\S)", ", ", out)
    return out
