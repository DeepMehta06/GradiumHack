"""Rule-based document understanding and typed entity extraction.

Ambiguous dates and currencies are never resolved silently: they become Interp.AMBIGUOUS (with candidates) unless the
DocumentConfig supplies the missing convention, in which case Interp.ASSUMED_FROM_CONFIG records the assumption.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Optional

from gr_core import (Chunk, DateV, Direction, DocumentConfig, Entity, EntityType, Ident, Interp, Money, Name, Percent,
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

CUR_SYM = {"₹": "INR", "rs": "INR", "inr": "INR", "$": "USD", "usd": "USD", "€": "EUR", "eur": "EUR", "£": "GBP", "gbp": "GBP"}
NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!,?\d)|\d{1,2}(?:,\d{2})*,\d{3}(?:\.\d+)?(?!,?\d)|\d+(?:\.\d+)?"
CUR = r"(?:₹|Rs\.?|INR|\$|USD|€|EUR|£|GBP)"
MONEY_RE = re.compile(rf"(?P<lp>\()?\s*(?P<sign>[-−–])?\s*(?:(?P<c1>{CUR})\s*)?(?P<n>{NUM})(?:\s*(?P<c2>{CUR}))?\s*(?P<rp>\))?(?:\s*(?P<dir>Dr|Cr|DR|CR)\b\.?)?", re.I)
PCT_RE = re.compile(r"(?P<n>\d+(?:\.\d+)?)\s*%")
TIME_RE = re.compile(r"\b(?P<h>\d{1,2}):(?P<m>\d{2})\s*(?P<mer>am|pm|a\.m\.|p\.m\.)?", re.I)
DATE_NUM_RE = re.compile(r"\b(?P<a>\d{1,2})[/\-.](?P<b>\d{1,2})[/\-.](?P<y>\d{4}|\d{2})\b")
DATE_ISO_RE = re.compile(r"\b(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})\b")
_MON = "|".join(sorted(set(MONTHS) | set(MONTH_ABBR), key=len, reverse=True))
DATE_DMY_TXT = re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<mon>{_MON})[a-z]*\.?,?\s+(?P<y>\d{{4}})\b", re.I)
DATE_MDY_TXT = re.compile(rf"\b(?P<mon>{_MON})[a-z]*\.?\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y>\d{{4}})\b", re.I)
ABBREVS = {r"\bA/c\b": ("account", "A/c"), r"\bLtd\.?": ("limited", "Ltd"), r"\bPvt\.?": ("private", "Pvt"), r"\bp\.a\.": ("per annum", "p.a.")}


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
    return re.sub(r"[^a-z/ ]", "", s.lower()).strip()


def match_label(label: str):
    n = _norm_label(label)
    for phrase, role, crit, etype, spoken in LABELS:
        if n == phrase or n.endswith(" " + phrase) or n.startswith(phrase + " ") or phrase in n.split("/") or n == phrase.replace("/", ""):
            return role, crit, etype, spoken
    return None


def split_blocks(text: str) -> list:
    blocks = []
    pos = 0
    header = None
    for line in text.split("\n"):
        start, end = pos, pos + len(line)
        pos = end + 1
        if not line.strip():
            continue
        b = Block(len(blocks), start, end, line)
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
        m = re.match(r"^\s*([A-Za-z][A-Za-z0-9 /.&-]{0,38}?)\s*:\s*(.*)$", line)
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
        self.ev = {"inr_evidence": bool(re.search(r"₹|\bINR\b", text)), "dates_day_gt12": 0}
        self.blocks = split_blocks(text)
        self.entities: list = []
        self._n = 0

    def _new(self, etype, span, surface, canonical, blk, interp=Interp.RESOLVED, cands=None, evid=None, crit=None, labels=None, role=None):
        self._n += 1
        crit = crit if crit is not None else (blk.critical_hint if blk.critical_hint is not None else etype in (EntityType.MONEY, EntityType.DATE, EntityType.PERCENT, EntityType.IDENT, EntityType.TIME))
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
        for m in PCT_RE.finditer(sect):
            a, z = off + m.start(), off + m.end()
            if free(a, z):
                take(a, z)
                self._new(EntityType.PERCENT, (base + a, base + z), line[a:z], Percent(_dec(m.group("n")), _scale(m.group("n"))), b)
        for m in TIME_RE.finditer(sect):
            a, z = off + m.start(), off + m.end()
            if free(a, z) and int(m.group("m")) < 60 and int(m.group("h")) < 24:
                take(a, z)
                self._time(b, base, a, z, m)
        for m in MONEY_RE.finditer(sect):
            a, z = off + m.start(), off + m.end()
            while a < z and line[a].isspace():
                a += 1
            while z > a and line[z - 1].isspace():
                z -= 1
            if not free(a, z):
                continue
            c = (m.group("c1") or m.group("c2") or "")
            monetary_role = b.expected_type == "money" or b.role in ("table_row",)
            if not c and not monetary_role:
                continue
            if not c and re.fullmatch(r"\d{4}", m.group("n")) and not monetary_role:
                continue
            take(a, z)
            self._money(b, base, a, z, m, c)
        if b.role == "table_row":
            pass
        self._abbrevs(b, base, line, taken)

    def _money(self, b, base, a, z, m, cur_text):
        n = m.group("n")
        neg = bool(m.group("sign")) or bool(m.group("lp") and m.group("rp"))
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
            else:
                code = None
        if code is None:
            interp = Interp.AMBIGUOUS
            evid.append("currency not established by marker, document evidence or config")
            cands = []
        canon = None if interp is Interp.AMBIGUOUS else Money(_dec(n), code, neg, direction, _scale(n))
        if interp is Interp.AMBIGUOUS:
            canon = None
            cands = [Money(_dec(n), None, neg, direction, _scale(n))]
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
        h, mi = int(m.group("h")), int(m.group("m"))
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
