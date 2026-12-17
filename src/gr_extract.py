"""Rule-based document understanding and typed entity extraction.

Ambiguous dates and currencies are never resolved silently: they become Interp.AMBIGUOUS (with candidates) unless the
DocumentConfig supplies the missing convention, in which case Interp.ASSUMED_FROM_CONFIG records the assumption.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Optional

from gr_core import (Chunk, DateV, Direction, DocumentConfig, Entity, EntityType, Ident, Interp, Money, Name, Number, Percent,
                     RunConfig, TimeV)
from gr_numwords import MONTHS, MONTH_ABBR

# label phrase -> (role, critical, expected type or None, spoken label variants)
LABELS = [
    ("invoice total", "invoice_total", True, "money", ["invoice total", "total"]),
    ("grand total", "invoice_total", True, "money", ["grand total", "total"]),
    ("total amount", "invoice_total", True, "money", ["total amount", "total"]),
    ("amount paid", "amount_paid", True, "money", ["amount paid", "paid"]),
    ("paid amount", "amount_paid", True, "money", ["paid amount", "paid"]),
    ("amount due", "amount_due", True, "money", ["amount due", "due"]),
    ("balance due", "amount_due", True, "money", ["balance due", "due"]),
    ("outstanding balance", "outstanding_balance", True, "money", ["outstanding balance", "balance"]),
    ("closing balance", "closing_balance", True, "money", ["closing balance", "balance"]),
    ("opening balance", "opening_balance", True, "money", ["opening balance", "balance"]),
    ("balance", "balance", True, "money", ["balance"]),
    ("subtotal", "subtotal", True, "money", ["subtotal", "sub total"]),
    ("tax", "tax", True, "money", ["tax"]),
    ("gst", "tax", True, "money", ["gst", "tax"]),
    ("discount", "discount", True, "money", ["discount"]),
    ("debit", "debit", True, "money", ["debit"]),
    ("credit", "credit", True, "money", ["credit"]),
    ("emi", "emi", True, "money", ["emi"]),
    ("interest rate", "interest_rate", True, "percent", ["interest rate", "rate", "interest"]),
    ("rate of interest", "interest_rate", True, "percent", ["rate of interest", "rate", "interest"]),
    ("invoice no", "invoice_number", True, "ident", ["invoice number", "invoice"]),
    ("invoice number", "invoice_number", True, "ident", ["invoice number", "invoice"]),
    ("invoice id", "invoice_number", True, "ident", ["invoice number", "invoice"]),
    ("bill no", "invoice_number", True, "ident", ["bill number", "bill"]),
    ("bill number", "invoice_number", True, "ident", ["bill number", "bill"]),
    ("po number", "po_number", True, "ident", ["purchase order number", "purchase order"]),
    ("po no", "po_number", True, "ident", ["purchase order number", "purchase order"]),
    ("purchase order", "po_number", True, "ident", ["purchase order number", "purchase order"]),
    ("order number", "order_number", True, "ident", ["order number", "order"]),
    ("order no", "order_number", True, "ident", ["order number", "order"]),
    ("receipt no", "receipt_number", True, "ident", ["receipt number", "receipt"]),
    ("total due", "invoice_total", True, "money", ["total due", "total"]),
    ("total", "invoice_total", True, "money", ["total"]),
    ("sales tax", "tax", True, "money", ["sales tax", "tax"]),
    ("vat", "tax", True, "money", ["vat", "tax"]),
    ("date of issue", "issue_date", True, "date", ["date of issue", "issued"]),
    ("issued", "issue_date", True, "date", ["issued"]),
    ("due", "due_date", True, "date", ["due date", "due"]),
    ("account no", "account_number", True, "ident", ["account number", "account"]),
    ("account number", "account_number", True, "ident", ["account number", "account"]),
    ("a/c no", "account_number", True, "ident", ["account number", "account"]),
    ("ifsc", "ifsc", True, "ident", ["ifsc"]),
    ("gstin", "gstin", True, "ident", ["gstin"]),
    ("pan", "pan", True, "ident", ["pan"]),
    ("reference", "reference", True, "ident", ["reference", "ref"]),
    ("ref", "reference", True, "ident", ["reference", "ref"]),
    ("issue date", "issue_date", True, "date", ["issue date", "issued"]),
    ("invoice date", "issue_date", True, "date", ["invoice date", "issued"]),
    ("due date", "due_date", True, "date", ["due date", "due"]),
    ("payment date", "payment_date", True, "date", ["payment date", "paid"]),
    ("date", "date", True, "date", ["date"]),
    ("time", "time", True, "time", ["time"]),
    ("bill to", "bill_to", False, "name", ["bill to", "billed to"]),
    ("payee", "payee", False, "name", ["payee", "pay to"]),
    ("customer", "customer", False, "name", ["customer"]),
    ("vendor", "vendor", False, "name", ["vendor"]),
    ("name", "name", False, "name", ["name"]),
]
LABELS.sort(key=lambda r: -len(r[0]))

CUR_SYM = {"₹": "INR", "rs": "INR", "inr": "INR", "$": "USD", "usd": "USD", "us$": "USD", "€": "EUR", "eur": "EUR", "£": "GBP", "gbp": "GBP",
           "euro": "EUR", "euros": "EUR", "a$": "AUD", "au$": "AUD", "aud": "AUD", "c$": "CAD", "ca$": "CAD", "cad": "CAD"}
NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!,?\d)|\d{1,2}(?:,\d{2})*,\d{3}(?:\.\d+)?(?!,?\d)|\d+(?:\.\d+)?"
CUR = r"(?:₹|\$|€|£|(?<![A-Za-z$])(?:Rs\.?|INR|AU\$|CA\$|US\$|A\$|C\$|USD|AUD|CAD|EUR|GBP|euros?)(?![A-Za-z]))"
MULT_WORDS = {"thousand": 3, "million": 6, "mn": 6, "billion": 9, "bn": 9, "lakh": 5, "lakhs": 5, "lac": 5, "lacs": 5, "crore": 7, "crores": 7}
MULT_LETTERS = {"k": 3, "m": 6, "b": 9}
MONEY_RE = re.compile(rf"(?P<lp>\()?\s*(?P<sign>[-−–])?\s*(?:(?P<c1>{CUR})\s*)?(?P<n>{NUM})(?:\s*(?P<mw>billion|bn|million|mn|thousand|crores?|lakhs?|lacs?)\b|(?P<ms>[BMK])\b)?(?:\s*(?P<c2>{CUR}))?\s*(?P<rp>\))?(?:\s*(?P<dir>Dr|Cr|DR|CR)\b\.?)?", re.I)
FOREIGN_NUM_RE = re.compile(r"(?<![\w.,=\[])(?:\d{1,3}(?:[.\u00a0\u202f' ]\d{3})+,\d+|\d+,\d{1,2})(?!\d|,\d)")
PCT_RE = re.compile(r"(?P<n>\d+(?:\.\d+)?)\s*(?:%|percent\b|per\s+cent\b)", re.I)
TIME_RE = re.compile(r"(?<![\d:])\b(?P<h>\d{1,2}):(?P<m>\d{2})(?![\d:]|[,.]\d)\s*(?P<mer>am|pm|a\.m\.|p\.m\.)?", re.I)
TIME_HOUR_RE = re.compile(r"(?<![\d:.,/-])\b(?P<h>\d{1,2})\s*(?P<mer>am|pm|a\.m\.|p\.m\.)(?![\w])", re.I)
DATE_NUM_RE = re.compile(r"(?<![\w./-])(?P<a>\d{1,2})[/\-.](?P<b>\d{1,2})[/\-.](?P<y>\d{4}|\d{2})(?![\w]|[./-]\d)")
DATE_ISO_RE = re.compile(r"\b(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})\b")
_MON = "|".join(sorted(set(MONTHS) | set(MONTH_ABBR), key=len, reverse=True))
DATE_DMY_TXT = re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<mon>{_MON})[a-z]*\.?,?\s+(?P<y>\d{{4}})\b", re.I)
DATE_MDY_TXT = re.compile(rf"\b(?P<mon>{_MON})[a-z]*\.?\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y>\d{{4}})\b", re.I)
_money_phrases = sorted({p for p, _r, _c, t, _s in LABELS if t == "money"}, key=len, reverse=True)
PROSE_MONEY_LABEL = re.compile(r"\b(" + "|".join(re.escape(p) for p in _money_phrases) + r")\s*[:\-]?\s*$", re.I)
PROSE_ID_RE = re.compile(
    r"\b(?P<lab>invoice(?:\s+(?:no\.?|number))?|account(?:\s+(?:no\.?|number|ending(?:\s+in)?))?|acct(?:\s+no\.?)?|ref(?:erence|\.)?(?:\s+(?:no\.?|number|code))?"
    r"|confirmation(?:\s+(?:code|no\.?|number))?|ticket(?:\s+id)?|order(?:\s+(?:no\.?|number|id))?|member\s+id|group\s*#|pin)"
    r"\s*[:#]?\s*#?(?P<id>[A-Za-z0-9][A-Za-z0-9\-/]{3,}(?:[ ]\d{2,4}(?![\w%:]|\.\d|\s*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|am|pm|st|nd|rd|th|units?|items?|pcs|kg|mg)))*)", re.I)
PROSE_OTP_RE = re.compile(r"\b(?P<lab>otp)\s*[:#]?\s*(?P<id>\d{3}\s?\d{3})\b", re.I)
ID_ROLES = {"invoice": ("invoice_number", ["invoice number", "invoice"]), "account": ("account_number", ["account number", "account"]),
            "acct": ("account_number", ["account number", "account"]), "ref": ("reference", ["reference", "ref"]),
            "confirmation": ("confirmation_code", ["confirmation code", "confirmation"]), "ticket": ("ticket_id", ["ticket id", "ticket"]),
            "order": ("order_number", ["order number", "order"]), "member": ("member_id", ["member id", "member"]),
            "group": ("group_id", ["group number", "group"]), "pin": ("pin", ["pin"]), "otp": ("otp", ["otp", "code"])}
DIGIT_TOKEN_RE = re.compile(r"\S*\d\S*")
MIDLINE_LABEL_RE = re.compile(r"\s{2,}([A-Za-z][A-Za-z0-9 /.&#-]{0,38}?)\s*(?:(?<!\d):|:(?!\d))\s*(.*)$")
_NUMCELL = r"\d[\d,]*(?:\.\d+)?"
WS_ROW_RE = re.compile(rf"\s{{2,}}(?P<q>{_NUMCELL})\s{{2,}}(?P<u>{_NUMCELL})\s{{2,}}(?P<a>{_NUMCELL})\s*$")
WS_HEADER_RE = re.compile(r"(?i)^(?=.*\b(?:qty|quantity)\b)(?=.*\b(?:unit\s*price|price|rate)\b)(?=.*\b(?:amount|total)\b)")
DOC_CURRENCY_MARKERS = (("INR", r"₹|\bINR\b|\bRs\.?(?=\s*\d)"), ("EUR", r"€|\bEUR\b"), ("GBP", r"£|\bGBP\b"), ("USD", r"\bUSD\b"))
BARE_NUM_RE = re.compile(r"(?<![\w.,/:#@+$€£₹°½\-−–=\[])(?<![A-Za-z_]\()(?P<sign>[-−](?=\d))?(?P<n>(?!0\d)(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3}|\d+)(?:\.\d+)?)"
                         r"(?![\w/:@½%,.]\d|[\w/:@½%]|[-–]\d|\.\w|,\d)")
_NUM_BLOCK_PREV = frozenset({"version", "v", "ver", "python", "ios", "android", "ubuntu", "windows", "macos", "release", "build", "page", "pp", "p",
                             "no", "nr", "flight", "platform", "gate", "seat", "isbn", "tel", "phone", "fax", "mobile", "ext", "zip", "pin"})
_TIME_CUE_WORDS = frozenset({"at", "by", "until", "till", "before", "after", "around", "from"})
_SECTION_WORDS = frozenset({"part", "section", "sec", "article", "art", "clause", "chapter", "ch", "rule", "paragraph", "para", "item", "step", "figure", "fig", "table"})
_UNIT_CAPS = frozenset({"gb", "mb", "tb", "kb", "ghz", "mhz", "khz", "hz", "kg", "km", "cm", "mm", "ml", "kw", "kwh", "mw", "hp", "rpm", "mph", "kph", "dpi", "fps"})
_SYMBOL_WORDS = {"=": "equals", "+": "plus", "×": "times", "x": "times", "÷": "divided", "*": "times", "-": "minus", "−": "minus", "/": "over"}
OPERATOR_RE = re.compile(r"(?<=[\d%])\s*(?P<op>[+=×÷−]|(?<=\s)[-*x](?=\s))\s*(?=\d)")
OPERATOR_WORDS = {"+": "plus", "=": "equals", "×": "times", "x": "times", "*": "times", "÷": "divided by", "−": "minus", "-": "minus"}
PHONE_RE = re.compile(r"(?<![\w+.,/-])(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,5}\)[\s.-]?\d{2,8}|0|\d{2,8})(?:[ .-]\d{1,8}){1,4}(?![\w-]|[.,]\d)")


def _lead_words(before: str) -> list:
    """The one or two words written just before a value, used as an answer-blind binding label (operators are named as spoken)."""
    out = []
    for m in reversed(list(re.finditer(r"[A-Za-z]+|[=+×÷*/−-]|[.;:!?\d]", before[-40:]))):
        tok = m.group(0)
        if len(out) == 2 or re.fullmatch(r"[.;:!?\d]", tok):
            break
        if tok in _SYMBOL_WORDS:
            if not out:
                out.insert(0, _SYMBOL_WORDS[tok])
            break
        out.insert(0, tok.lower())
    return ["^" + " ".join(out)] if out else []  # '^': must be the words heard immediately before the value
ABBREVS = {r"\bA/c\b": ("account", "A/c"), r"\bLtd\.?": ("limited", "Ltd"), r"\bPvt\.?": ("private", "Pvt"), r"\bp\.a\.": ("per annum", "p.a.")}


class _Cell:
    """Minimal match-like wrapper so table cells reuse the money handler."""

    def __init__(self, n: str):
        self._n = n

    def group(self, name: str):
        return self._n if name == "n" else None


@dataclass
class Block:
    idx: int
    start: int
    end: int
    text: str
    label: Optional[str] = None
    label_span: Optional[tuple] = None
    value_start: int = 0
    role: str = "unknown"
    role_labels: list = field(default_factory=list)
    expected_type: Optional[str] = None
    critical_hint: Optional[bool] = None


@dataclass
class Document:
    text: str
    config: DocumentConfig
    blocks: list
    entities: list
    evidence: dict = field(default_factory=dict)


def _norm_label(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z/ ]", "", s.lower().replace("#", " no"))).strip()


LABEL_BLOCKERS = frozenset({"qty", "quantity", "items", "item", "count", "pcs", "units", "unit", "id", "no", "number", "card", "rate", "percent", "points", "pax",
                            "tel", "phone", "fax", "code", "type", "mode", "method", "terms", "days", "period", "ref", "reference"})
PRE_TAX_WORDS = frozenset({"excl", "excluding", "exclusive", "ex", "before", "pre"})
LABEL_ONLY_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 /.&#()-]{0,38}?)\s*:?\s*$")
_VAL_NUM = r"(?:RM|Rs\.?|\$|€|£|₹|USD|INR|EUR|GBP|AUD|CAD)?\s*[-(]?\d[\d,]*(?:\.\d+)?\)?\s*(?:%|SR|CR|DR|Cr|Dr)?"
VALUE_LINE_RE = {
    "money": re.compile(rf"^\s*:?\s*{_VAL_NUM}\s*$", re.I),
    "percent": re.compile(rf"^\s*:?\s*{_VAL_NUM}\s*$", re.I),
    "date": re.compile(r"^\s*:?\s*(?:\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]{3,9}\.?,?\s+\d{4}|[A-Za-z]{3,9}\.?\s+\d{1,2},?\s+\d{4})(?:\s+[\d:]+\s*(?:AM|PM)?)?\s*$", re.I),
    "ident": re.compile(r"^\s*:?\s*[A-Za-z0-9][A-Za-z0-9\-/]{3,29}\s*$"),
}


def match_label(label: str):
    n = _norm_label(label)
    for phrase, role, crit, etype, spoken in LABELS:
        extra = set(n.split()) - set(phrase.split())
        if extra & LABEL_BLOCKERS:
            continue
        if n == phrase or n.endswith(" " + phrase) or n.startswith(phrase + " ") or phrase in n.split("/") or n == phrase.replace("/", ""):
            if role == "invoice_total" and extra & PRE_TAX_WORDS:
                return "subtotal", crit, etype, [n] + spoken
            return role, crit, etype, spoken
    return None


def split_blocks(text: str) -> list:
    blocks = []
    pos = 0
    header = None
    ws_table = False
    pending = None
    for line in text.split("\n"):
        start, end = pos, pos + len(line)
        pos = end + 1
        if not line.strip():
            ws_table = False
            pending = None
            continue
        prev, pending = pending, None
        b = Block(len(blocks), start, end, line)
        if ws_table and WS_ROW_RE.search(line):
            b.role = "ws_table_row"
            blocks.append(b)
            continue
        ws_table = False
        if ":" not in line and WS_HEADER_RE.search(line):
            b.role = "table_header"
            ws_table = True
            blocks.append(b)
            continue
        if "|" in line and line.count("|") >= 2:
            cols = [c.strip() for c in line.split("|")]
            if header is None:
                header = cols
                b.label = None
                b.role = "table_header"
                blocks.append(b)
                continue
            b.role = "table_row"
            blocks.append(b)
            continue
        header = None
        if prev is not None and prev[2][2] in VALUE_LINE_RE and VALUE_LINE_RE[prev[2][2]].match(line):
            lab_text, lab_start, hit = prev
            b.label = lab_text.strip()
            b.label_span = (lab_start, lab_start + len(lab_text))
            colon = re.match(r"\s*:?\s*", line)
            b.value_start = colon.end()
            b.role, b.critical_hint, b.expected_type, b.role_labels = hit[0], hit[1], hit[2], list(hit[3])
            if b.label.lower() not in b.role_labels:
                b.role_labels = [b.label.lower()] + b.role_labels
            blocks.append(b)
            continue
        lo = LABEL_ONLY_RE.match(line)
        hit_lo = match_label(lo.group(1)) if lo and not re.search(r"\d", line) else None
        pending = (line.strip(), start + len(line) - len(line.lstrip()), hit_lo) if hit_lo else None
        m = re.match(r"^\s*([A-Za-z][A-Za-z0-9 /.&#-]{0,38}?)\s*(?:(?<!\d):|:(?!\d))\s*(.*)$", line)
        if m and re.search(r"[.!?]\s+\S", m.group(1)):
            m = None
        if not (m and m.group(2).strip() and match_label(m.group(1))):
            m2 = MIDLINE_LABEL_RE.search(line)
            if m2 and m2.group(2).strip() and match_label(m2.group(1)):
                m = m2
        if m and m.group(2).strip():
            b.label = m.group(1).strip()
            b.label_span = (start + m.start(1), start + m.end(1))
            b.value_start = m.start(2)
            hit = match_label(b.label)
            if hit:
                b.role, b.critical_hint, b.expected_type, b.role_labels = hit[0], hit[1], hit[2], list(hit[3])
            if b.label.lower() not in b.role_labels:
                b.role_labels = [b.label.lower()] + b.role_labels
        blocks.append(b)
    return blocks


def _dec(s: str) -> Decimal:
    return Decimal(s.replace(",", ""))


def _scale(s: str) -> int:
    return len(s.split(".")[1]) if "." in s else 0


def _month(w: str) -> int:
    w = w.lower()
    for i, m in enumerate(MONTHS):
        if m.startswith(w[:3]):
            return i + 1
    return MONTH_ABBR.get(w[:3], 0)


class Extractor:
    def __init__(self, text: str, config: DocumentConfig):
        self.text = text
        self.cfg = config
        codes = [c for c, rx in DOC_CURRENCY_MARKERS if re.search(rx, text)]
        self.ev = {"inr_evidence": bool(re.search(r"₹|\bINR\b", text)), "dates_day_gt12": 0,
                   "doc_currency": codes[0] if len(codes) == 1 and "$" not in text else None}
        self.blocks = split_blocks(text)
        self.entities: list = []
        self._n = 0

    def _new(self, etype, span, surface, canonical, blk, interp=Interp.RESOLVED, cands=None, evid=None, crit=None, labels=None, role=None):
        self._n += 1
        crit = crit if crit is not None else (blk.critical_hint if blk.critical_hint is not None else etype in (EntityType.MONEY, EntityType.DATE, EntityType.PERCENT, EntityType.IDENT, EntityType.TIME))
        if not labels and not blk.role_labels and etype not in (EntityType.NAME, EntityType.ABBREV):
            labels = _lead_words(self.text[blk.start:span[0]])
        e = Entity(id=f"e{self._n}", type=etype, span=span, surface=surface, canonical=canonical, interp=interp,
                   candidates=cands or [], interp_evidence=evid or [], role=role or blk.role, role_labels=list(labels or blk.role_labels),
                   critical=bool(crit), order=self._n)
        self.entities.append(e)
        return e

    def run(self) -> Document:
        for b in self.blocks:
            if b.role == "table_header":
                continue
            self._block(b)
        self.entities.sort(key=lambda e: e.span[0])
        for i, e in enumerate(self.entities):
            e.order = i
        return Document(self.text, self.cfg, self.blocks, self.entities, self.ev)

    def _block(self, b: Block):
        line = b.text
        base = b.start
        masked = list(line)
        vstart = b.value_start if b.label else 0
        taken = []

        def free(a, z):
            return all(not (a < t1 and t0 < z) for t0, t1 in taken)

        def take(a, z):
            taken.append((a, z))

        if b.role == "ws_table_row":
            m = WS_ROW_RE.search(line)
            q = m.group("q")
            if re.fullmatch(r"[1-9]\d{0,3}", q):
                take(m.start("q"), m.end("q"))
                self._new(EntityType.NUMBER, (base + m.start("q"), base + m.end("q")), q, Number(_dec(q)), b, crit=True, role="quantity",
                          labels=["quantity", "qty"])
            for grp, role, labels in (("u", "line_unit_price", ["unit price", "price"]), ("a", "line_amount", ["amount", "total"])):
                a_, z_ = m.start(grp), m.end(grp)
                take(a_, z_)
                self._money(b, base, a_, z_, _Cell(m.group(grp)), "", None, (role, True, "money", labels))
            self._numbers(b, base, line, free, take)
            return
        if b.expected_type in ("ident", "name"):
            value = line[vstart:].strip()
            va = vstart + (len(line[vstart:]) - len(line[vstart:].lstrip()))
            if b.expected_type == "ident":
                canon = Ident(re.sub(r"[\s\-/]", "", value).upper())
                self._new(EntityType.IDENT, (base + va, base + va + len(value)), value, canon, b)
            else:
                self._new(EntityType.NAME, (base + va, base + va + len(value)), value, Name(value), b, crit=False)
            return
        sect = line[vstart:]
        off = vstart
        for rx, kind in ((DATE_ISO_RE, "iso"), (DATE_DMY_TXT, "dmytxt"), (DATE_MDY_TXT, "mdytxt"), (DATE_NUM_RE, "num")):
            for m in rx.finditer(sect):
                a, z = off + m.start(), off + m.end()
                if free(a, z):
                    take(a, z)
                    self._date(b, base, a, z, m, kind)
        self._phones(b, base, line, free, take)
        for m in FOREIGN_NUM_RE.finditer(sect):
            a, z = off + m.start(), off + m.end()
            if free(a, z):
                take(a, z)
                self._new(EntityType.NUMBER, (base + a, base + z), line[a:z], None, b, Interp.AMBIGUOUS, [],
                          ["decimal comma or non-English digit grouping: the value is not interpreted and not verified"], crit=True)
        for m in PCT_RE.finditer(sect):
            a, z = off + m.start(), off + m.end()
            if free(a, z):
                take(a, z)
                self._new(EntityType.PERCENT, (base + a, base + z), line[a:z], Percent(_dec(m.group("n")), _scale(m.group("n"))), b)
        for m in TIME_RE.finditer(sect):
            a, z = off + m.start(), off + m.end()
            while z > a and line[z - 1].isspace():
                z -= 1
            if free(a, z) and int(m.group("m")) < 60 and int(m.group("h")) < 24:
                take(a, z)
                self._time(b, base, a, z, m)
        for m in TIME_HOUR_RE.finditer(sect):
            a, z = off + m.start(), off + m.end()
            if free(a, z) and 1 <= int(m.group("h")) <= 12:
                take(a, z)
                self._time(b, base, a, z, m)
        for m in MONEY_RE.finditer(sect):
            a, z = off + m.start(), off + m.end()
            while a < z and line[a].isspace():
                a += 1
            while z > a and line[z - 1].isspace():
                z -= 1
            neg_override = None
            if m.group("sign"):
                before = line[:off + m.start("sign")].rstrip()[-1:]
                if before and (before.isalnum() or before in ")%"):
                    a = off + m.end("sign")
                    while a < z and line[a].isspace():
                        a += 1
                    neg_override = False
            if not free(a, z):
                continue
            n0 = off + m.start("n")
            if not m.group("c1") and n0 > 0 and line[n0 - 1].isalnum():
                continue
            c = (m.group("c1") or m.group("c2") or "")
            monetary_role = b.expected_type == "money" or b.role in ("table_row",)
            prose = None
            if not monetary_role:
                ph = PROSE_MONEY_LABEL.search(line[max(0, a - 40):a])
                prose = match_label(ph.group(1)) if ph else None
            if not c and not monetary_role and not m.group("dir") and prose is None:
                continue
            if not c and re.fullmatch(r"\d{4}", m.group("n")) and not monetary_role and not m.group("dir"):
                continue
            take(a, z)
            self._money(b, base, a, z, m, c, neg_override, prose)
        self._prose_idents(b, base, line, free, take)
        self._numbers(b, base, line, free, take)
        self._operators(b, base, line, free, take)
        self._abbrevs(b, base, line, taken)

    def _operators(self, b, base, line, free, take):
        """'705 - 30 = 675': the operators carry meaning, so each one between two checked numbers must be heard too."""
        if self.cfg.lang != "en":
            return
        for m in OPERATOR_RE.finditer(line):
            a, z = m.start("op"), m.end("op")
            near = [e for e in self.entities if e.type in (EntityType.NUMBER, EntityType.PERCENT) and e.span[1] - base <= a and a - (e.span[1] - base) <= 3]
            after = [e for e in self.entities if e.type == EntityType.NUMBER and e.span[0] - base >= z and (e.span[0] - base) - z <= 3]
            if not (near and after) or not free(a, z):
                continue
            take(a, z)
            word = OPERATOR_WORDS[m.group("op")]
            self._new(EntityType.ABBREV, (base + a, base + z), m.group("op"), Name(word), b, crit=True, role="operator", labels=[word])

    def _numbers(self, b, base, line, free, take):
        """Bare cardinals and decimals (quantities, measurements, operands). Anything that looks like part of a code, range,
        ratio, version, phone number, year-less date or clock time is left to the not-checked list instead."""
        if self.cfg.lang != "en":
            return
        for m in BARE_NUM_RE.finditer(line):
            a, z = m.start(), m.end()
            n = m.group("n")
            if not free(a, z):
                continue
            if "," not in n and "." not in n and len(n) >= 5:
                continue
            frac = n.partition(".")[2]
            if len(frac) == 2 and (frac.endswith("0") or frac.startswith("0")):
                continue
            before = line[:a].rstrip()
            after = line[z:].lstrip()
            prev_word = re.search(r"([A-Za-z]+)\.?$", before)
            next_word = re.match(r"([A-Za-z]+)", after)
            if prev_word and prev_word.group(1).lower() in _NUM_BLOCK_PREV:
                continue
            if len(frac) == 2 and int(frac) < 60 and prev_word and prev_word.group(1).lower() in _TIME_CUE_WORDS:
                continue
            if any(w and (w.group(1).lower() in MONTHS or w.group(1).lower() in MONTH_ABBR) for w in (prev_word, next_word)):
                continue
            if re.search(r"\d[ .-]?$", line[:a]) or re.match(r"[ .-]?\d", line[z:]):
                continue
            if re.match(r"-[A-Za-z]", line[z:]):
                continue
            if frac and prev_word and prev_word.group(1).lower() in _SECTION_WORDS:
                continue
            if re.match(r"\s?h\b", line[z:]) or re.search(r"\d\s?h\s*$", line[:a]):
                continue  # '9 h-17 h', '2h 15': clock/duration notation, left in the not-checked list
            if re.match(r"\s*[A-Z]\.(?:[A-Z]\.)+", line[z:]) or re.search(r"(?:[A-Z]\.){2,}$|§$", before):
                continue
            caps = [w.group(1) for w in (prev_word, next_word) if w and re.fullmatch(r"[A-Z]{2,4}", w.group(1))]
            if any(c.lower() not in _UNIT_CAPS for c in caps):
                continue
            sc = re.match(r"\s+(thousand|million|billion|lakhs?|crores?)\b", line[z:], re.I)
            mult = Decimal(1)
            if sc:  # '1.5 million units' is 1,500,000, as spoken
                mult = Decimal(10) ** MULT_WORDS[sc.group(1).lower()]
                z += sc.end()
            take(a, z)
            value = _dec(n) * mult * (-1 if m.group("sign") else 1)
            if sc and value == value.to_integral_value():
                value = value.quantize(Decimal(1))
            self._new(EntityType.NUMBER, (base + a, base + z), line[a:z], Number(value, max(0, _scale(n) - (MULT_WORDS[sc.group(1).lower()] if sc else 0))), b, crit=True,
                      role=b.role if b.role != "unknown" else "number", labels=list(b.role_labels) + _lead_words(before))

    def _phones(self, b, base, line, free, take):
        for m in PHONE_RE.finditer(line):
            digits = re.sub(r"\D", "", m.group(0))
            if not 9 <= len(digits) <= 13:
                continue
            seps = re.findall(r"(?<=\d)[ .-](?=\d)", m.group(0))
            if "." in seps and (len(seps) < 2 or len(set(seps)) > 1):
                continue  # '935.490912' is a decimal, not a phone number; dotted phones use dots throughout (415.555.0132)
            a, z = m.start(), m.end()
            if not free(a, z) or re.search(r"\b[A-Z]{1,3}\s?$|\b(?=\w*[A-Z])(?=\w*\d)\w+\s$", line[:a]) or re.search(r"isbn(?:-?1[03])?[\s:-]*$", line[:a], re.I) or re.match(r"\s?[A-Z]{1,3}\b", line[z:]):
                continue
            take(a, z)
            self._new(EntityType.IDENT, (base + a, base + z), m.group(0), Ident(digits), b, crit=True, role="phone",
                      labels=list(b.role_labels) + ["phone", "call", "number"] + _lead_words(line[:a]))

    def _prose_idents(self, b, base, line, free, take):
        if b.expected_type in ("money", "percent", "date", "time"):
            return
        for rx in (PROSE_ID_RE, PROSE_OTP_RE):
            for m in rx.finditer(line):
                value = m.group("id").rstrip("-/")
                if not re.search(r"\d", value) or len(value) < 4:
                    continue
                a, z = m.start("id"), m.start("id") + len(value)
                if a > 0 and line[a - 1] == "#":
                    a -= 1
                if not free(a, z):
                    continue
                take(a, z)
                first = re.split(r"[\s.#]+", m.group("lab").strip().lower())[0]
                role, labels = next((v for k, v in ID_ROLES.items() if first.startswith(k)), ("identifier", [first]))
                canon = Ident(re.sub(r"[\s\-/]", "", value).upper())
                self._new(EntityType.IDENT, (base + a, base + z), value, canon, b, crit=True, labels=labels, role=role)

    def _money(self, b, base, a, z, m, cur_text, neg_override=None, prose=None):
        n = m.group("n")
        neg = bool(m.group("sign")) or bool(m.group("lp") and m.group("rp"))
        if neg_override is not None:
            neg = neg_override
        mult_key = (m.group("mw") or m.group("ms") or "").lower()
        exp = MULT_WORDS.get(mult_key) if m.group("mw") else MULT_LETTERS.get(mult_key, 0)
        amount = _dec(n) * (Decimal(10) ** (exp or 0))
        places = max(0, _scale(n) - (exp or 0))
        d = m.group("dir")
        direction = Direction.NONE if not d else (Direction.DEBIT if d.lower() == "dr" else Direction.CREDIT)
        key = cur_text.lower().rstrip(".") if cur_text else ""
        code = CUR_SYM.get(key)
        interp, evid, cands = Interp.RESOLVED, [], []
        if key in ("rs",):
            if self.cfg.default_currency == "INR" or self.ev["inr_evidence"]:
                evid.append("Rs resolved to INR by config/document evidence")
            else:
                code = None
        if key == "$":
            if self.cfg.default_currency:
                code = self.cfg.default_currency
                interp = Interp.ASSUMED_FROM_CONFIG
                evid.append(f"'$' mapped to {code} by config.default_currency")
            else:
                code = None
        if not cur_text:
            if self.cfg.default_currency:
                code = self.cfg.default_currency
                interp = Interp.ASSUMED_FROM_CONFIG
                evid.append(f"no currency marker; config.default_currency={code}")
            elif self.ev["doc_currency"]:
                code = self.ev["doc_currency"]
                evid.append(f"no marker on this amount; every currency marker in the document is {code}")
            else:
                code = None
        if d and d.lower() == "cr" and "," not in n and _scale(n) != 2:
            code = None
            evid.append("'Cr' after a short amount may mean crore or credit; not interpreted")
        if neg_override is False and not any(0 <= (base + a) - e.span[1] <= 3 for e in self.entities):
            code = None
            evid.append("one end of a range has no currency marker; the range is not interpreted")
        if code is None:
            interp = Interp.AMBIGUOUS
            evid.append("currency not established by marker, document evidence or config")
            cands = []
        canon = None if interp is Interp.AMBIGUOUS else Money(amount, code, neg, direction, places)
        if interp is Interp.AMBIGUOUS:
            canon = None
            cands = [Money(amount, None, neg, direction, places)]
        if neg_override is False and m.group("sign"):
            evid.append("dash between two amounts read as a range, not a minus sign")
        if prose is not None:
            self._new(EntityType.MONEY, (base + a, base + z), self.text[base + a:base + z], canon, b, interp, cands, evid,
                      labels=list(prose[3]), role=prose[0])
        else:
            self._new(EntityType.MONEY, (base + a, base + z), self.text[base + a:base + z], canon, b, interp, cands, evid)

    def _date(self, b, base, a, z, m, kind):
        evid, interp, cands, canon = [], Interp.RESOLVED, [], None
        if kind == "iso":
            canon = DateV(int(m.group("y")), int(m.group("m")), int(m.group("d")))
        elif kind in ("dmytxt", "mdytxt"):
            canon = DateV(int(m.group("y")), _month(m.group("mon")), int(m.group("d")))
        else:
            x, y_, yy = int(m.group("a")), int(m.group("b")), m.group("y")
            years = []
            if len(yy) == 2:
                if self.cfg.century_pivot is None:
                    years = [2000 + int(yy), 1900 + int(yy)]
                    evid.append("2-digit year with no century_pivot")
                else:
                    years = [2000 + int(yy) if int(yy) <= self.cfg.century_pivot else 1900 + int(yy)]
                    interp = Interp.ASSUMED_FROM_CONFIG
            else:
                years = [int(yy)]
            order = self.cfg.date_order
            orders = []
            if order in ("DMY", "MDY"):
                orders = [order]
                interp = Interp.ASSUMED_FROM_CONFIG
                evid.append(f"config.date_order={order}")
            elif x > 12 and y_ <= 12:
                orders = ["DMY"]
                evid.append("first field >12 so day-first")
            elif y_ > 12 and x <= 12:
                orders = ["MDY"]
                evid.append("second field >12 so month-first")
            elif x == y_:
                orders = ["DMY"]
                evid.append("day equals month; order immaterial")
            else:
                orders = ["DMY", "MDY"]
            cs = []
            for yv in years:
                for o in orders:
                    d, mo = (x, y_) if o == "DMY" else (y_, x)
                    if 1 <= mo <= 12 and 1 <= d <= 31:
                        cs.append(DateV(yv, mo, d))
            if len(cs) == 1:
                canon = cs[0]
            else:
                interp = Interp.AMBIGUOUS
                cands = cs
                evid.append("date interpretation not established; configure date_order")
        self._new(EntityType.DATE, (base + a, base + z), self.text[base + a:base + z], canon, b, interp, cands, evid)

    def _time(self, b, base, a, z, m):
        h, mi = int(m.group("h")), int(m.groupdict().get("m") or 0)
        mer = (m.group("mer") or "").lower().replace(".", "")
        if mer:
            h = h % 12 + (12 if mer == "pm" else 0)
        self._new(EntityType.TIME, (base + a, base + z), self.text[base + a:base + z], TimeV(h, mi), b)

    def _abbrevs(self, b, base, line, taken):
        for rx, (word, surf) in ABBREVS.items():
            for m in re.finditer(rx, line):
                if all(not (m.start() < t1 and t0 < m.end()) for t0, t1 in taken):
                    self._new(EntityType.ABBREV, (base + m.start(), base + m.end()), m.group(0), Name(word), b, crit=False)


def extract(text: str, config: Optional[DocumentConfig] = None) -> Document:
    return Extractor(text, config or DocumentConfig()).run()


def uncovered_tokens(doc: Document) -> list:
    """Digit-bearing tokens that no entity covers: text the verifier will not check, reported so absence is never read as success."""
    spans = [e.span for e in doc.entities]
    out = []
    for m in DIGIT_TOKEN_RE.finditer(doc.text):
        digits = [i for i in range(m.start(), m.end()) if doc.text[i].isdigit()]
        if all(any(s0 <= i < s1 for s0, s1 in spans) for i in digits):
            continue
        tok = m.group().strip(".,;:()[]{}\"'`")
        if tok:
            out.append({"text": tok, "start": m.start()})
    return out


def plan_chunks(doc: Document, run_cfg: Optional[RunConfig] = None, max_entities: int = 6) -> list:
    """Reading chunks: consecutive blocks up to chunk_max_chars and max_entities; entities are never split."""
    cfg = run_cfg or RunConfig()
    chunks, cur_blocks, cur_len, cur_ents = [], [], 0, 0

    def flush():
        nonlocal cur_blocks, cur_len, cur_ents
        if not cur_blocks:
            return
        s, e = cur_blocks[0].start, cur_blocks[-1].end
        c = Chunk(f"c{len(chunks) + 1}", doc.text[s:e], s, e)
        c.entities = [x for x in doc.entities if s <= x.span[0] < e]
        for x in c.entities:
            x.chunk_id = c.id
        chunks.append(c)
        cur_blocks, cur_len, cur_ents = [], 0, 0

    for b in doc.blocks:
        if b.role == "table_header":
            continue
        n_ent = sum(1 for x in doc.entities if b.start <= x.span[0] < b.end)
        if cur_blocks and (cur_len + len(b.text) > cfg.chunk_max_chars or cur_ents + n_ent > max_entities):
            flush()
        cur_blocks.append(b)
        cur_len += len(b.text) + 1
        cur_ents += n_ent
    flush()
    return chunks
