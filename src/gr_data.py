"""Records-first synthetic financial documents.

Gold records (typed canonical values) are generated first and the document text is rendered from them, so ground truth is
independent of the extractor. Splits are disjoint by template and by entity-value pools (names, ID prefixes, banks).
The sealed test split is written to disk with a hash and is never printed.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from gr_core import (DateV, Direction, DocumentConfig, EntityType, Ident, Money, Name, Percent, TimeV, canonical_json)

INR = DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")
USD = DocumentConfig(date_order="MDY", number_style="INTERNATIONAL", default_currency="USD")

POOLS = {
    "dev": {"names": ["Priyanka Venkataraman", "Rohan Deshmukh", "Aditi Kulkarni", "Imran Sheikh", "Meera Iyer", "Karthik Subramanian"],
            "idp": ["INV", "BIL", "TAX"], "ifsc": ["SBIN", "HDFC", "ICIC"]},
    "val": {"names": ["Harshad Chaudhary", "Nandini Bhattacharya", "Gurpreet Sandhu", "Zoya Fernandes", "Tanmay Joshi"],
            "idp": ["REF", "LN", "ACC"], "ifsc": ["UTIB", "KKBK", "PUNB"]},
    "test": {"names": ["Vikram Raghunathan", "Sneha Pillai", "Arjun Malhotra", "Fatima Qureshi", "Devansh Trivedi", "Lakshmi Narayanan"],
            "idp": ["RCP", "ORD", "PO"], "ifsc": ["BARB", "CNRB", "IDIB"]},
}
TEMPLATE_SPLIT = {"INV_A": "dev", "STMT_A": "dev", "STMT_B": "val", "LOAN_A": "val", "INV_B": "test", "RCPT_A": "test", "INV_US": "test"}


def inr(v: Decimal) -> str:
    whole = int(v)
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        g = []
        while len(head) > 2:
            g.insert(0, head[-2:])
            head = head[:-2]
        if head:
            g.insert(0, head)
        s = ",".join(g + [tail])
    frac = v - whole
    return "₹" + s + (f".{int(frac * 100):02d}" if frac else "")


def usd(v: Decimal) -> str:
    return f"${int(v):,}" + (f".{int((v - int(v)) * 100):02d}" if v != int(v) else "")


@dataclass
class GoldEntity:
    role: str
    type: EntityType
    canonical: object
    surface: str
    critical: bool = True
    span: Optional[tuple] = None


@dataclass
class Record:
    id: str
    split: str
    template: str
    text: str
    config: DocumentConfig
    gold: list = field(default_factory=list)


class Gen:
    def __init__(self, seed: int):
        self.rng = random.Random(seed)

    def amount(self, lo_digits=4, hi_digits=7, paise=0.3) -> Decimal:
        n = self.rng.randint(lo_digits, hi_digits)
        v = self.rng.randint(10 ** (n - 1), 10 ** n - 1)
        v = max(1000, round(v, -2) if self.rng.random() < 0.5 else v)
        if self.rng.random() < paise:
            return Decimal(v) + Decimal(self.rng.randint(1, 99)) / 100
        return Decimal(v)

    def date_(self) -> date:
        return date(2026, 1, 1) + timedelta(days=self.rng.randint(0, 600))

    def rate(self) -> Decimal:
        return Decimal(self.rng.randint(100, 2400)) / 100

    def acct(self, split: str) -> str:
        n = self.rng.choice([8, 9, 12, 16])
        lead = self.rng.randint(0, 3)
        return "0" * lead + "".join(str(self.rng.randint(0, 9)) for _ in range(n - lead))

    def ident(self, split: str) -> str:
        return f"{self.rng.choice(POOLS[split]['idp'])}-{self.rng.randint(2025, 2027)}-{self.rng.randint(0, 99999):05d}"

    def ifsc(self, split: str) -> str:
        return self.rng.choice(POOLS[split]["ifsc"]) + "0" + "".join(self.rng.choice("0123456789ABCDEFGH") for _ in range(6))

    def name(self, split: str) -> str:
        return self.rng.choice(POOLS[split]["names"])


def _m(v: Decimal, cur="INR", neg=False, d=Direction.NONE) -> Money:
    return Money(v, cur, neg, d, 2 if v != int(v) else 0)


def make_record(template: str, rid: str, g: Gen) -> Record:
    split = TEMPLATE_SPLIT[template]
    lines, gold = [], []
    cfg = INR

    def add(label, role, etype, canon, surface, critical=True, tail=""):
        lines.append(f"{label}: {surface}{tail}")
        gold.append(GoldEntity(role, etype, canon, surface, critical))

    if template in ("INV_A", "INV_B"):
        total = g.amount()
        paid = (total * Decimal(g.rng.randint(5, 80)) / 100).quantize(Decimal("1")) if total == int(total) else (total * Decimal(g.rng.randint(5, 80)) / 100).quantize(Decimal("0.01"))
        due = total - paid
        ident = g.ident(split)
        L = {"INV_A": ("Invoice No", "Issue Date", "Due Date", "Invoice total", "Amount paid", "Amount due"),
             "INV_B": ("Invoice Number", "Invoice Date", "Payment Date", "Grand total", "Paid amount", "Balance due")}[template]
        add(L[0], "invoice_number", EntityType.IDENT, Ident(ident.replace("-", "")), ident)
        d1, d2 = g.date_(), g.date_()
        add(L[1], "issue_date", EntityType.DATE, DateV(d1.year, d1.month, d1.day), d1.strftime("%d/%m/%Y"))
        add(L[2], "due_date" if template == "INV_A" else "payment_date", EntityType.DATE, DateV(d2.year, d2.month, d2.day), d2.strftime("%d/%m/%Y"))
        add(L[3], "invoice_total", EntityType.MONEY, _m(total), inr(total))
        add(L[4], "amount_paid", EntityType.MONEY, _m(paid), inr(paid))
        add(L[5], "amount_due", EntityType.MONEY, _m(due), inr(due))
        r = g.rate()
        add("Interest rate", "interest_rate", EntityType.PERCENT, Percent(r, 2 if r * 10 != int(r * 10) else (1 if r != int(r) else 0)), f"{r.normalize():f}%".replace("E+", ""))
        a = g.acct(split)
        add("Account No", "account_number", EntityType.IDENT, Ident(a), a)
        n = g.name(split)
        lines.append(f"Bill To: {n}")
        gold.append(GoldEntity("bill_to", EntityType.NAME, Name(n), n, False))
    elif template in ("STMT_A", "STMT_B"):
        deb, cre = g.amount(3, 5), g.amount(3, 5)
        ob = g.amount(5, 7) + deb
        cb = ob - deb + cre
        add("Opening balance", "opening_balance", EntityType.MONEY, _m(ob), inr(ob))
        add("Debit", "debit", EntityType.MONEY, _m(deb, d=Direction.DEBIT), inr(deb), tail=" Dr")
        add("Credit", "credit", EntityType.MONEY, _m(cre, d=Direction.CREDIT), inr(cre), tail=" Cr")
        add("Closing balance", "closing_balance", EntityType.MONEY, _m(cb), inr(cb))
        ifs = g.ifsc(split)
        add("IFSC", "ifsc", EntityType.IDENT, Ident(ifs), ifs)
        h, mi = g.rng.randint(1, 12), g.rng.choice([0, 5, 15, 30, 45, 55])
        pm = g.rng.random() < 0.5
        add("Time", "time", EntityType.TIME, TimeV(h % 12 + (12 if pm else 0), mi), f"{h}:{mi:02d} {'pm' if pm else 'am'}")
    elif template == "LOAN_A":
        out = g.amount(5, 8)
        emi = g.amount(4, 5)
        ident = g.ident(split)
        add("Reference", "reference", EntityType.IDENT, Ident(ident.replace("-", "")), ident)
        add("Outstanding balance", "outstanding_balance", EntityType.MONEY, _m(out), inr(out))
        add("EMI", "emi", EntityType.MONEY, _m(emi), inr(emi))
        r = g.rate()
        add("Rate of interest", "interest_rate", EntityType.PERCENT, Percent(r, 2 if r * 10 != int(r * 10) else (1 if r != int(r) else 0)), f"{r.normalize():f}%")
        d1 = g.date_()
        add("Payment date", "payment_date", EntityType.DATE, DateV(d1.year, d1.month, d1.day), d1.strftime("%d/%m/%Y"))
    elif template == "RCPT_A":
        sub = g.amount(3, 6)
        tax = (sub * Decimal("0.18")).quantize(Decimal("0.01"))
        disc = (sub * Decimal(g.rng.randint(1, 10)) / 100).quantize(Decimal("0.01"))
        tot = sub + tax - disc
        add("Subtotal", "subtotal", EntityType.MONEY, _m(sub), inr(sub))
        add("GST", "tax", EntityType.MONEY, _m(tax), inr(tax))
        add("Discount", "discount", EntityType.MONEY, _m(disc), inr(disc))
        add("Total amount", "invoice_total", EntityType.MONEY, _m(tot), inr(tot))
        ident = g.ident(split)
        add("Ref", "reference", EntityType.IDENT, Ident(ident.replace("-", "")), ident)
    elif template == "INV_US":
        cfg = USD
        total = g.amount(4, 6)
        paid = (total * Decimal(g.rng.randint(5, 80)) / 100).quantize(Decimal("0.01"))
        due = total - paid
        d1 = g.date_()
        ident = g.ident(split)
        add("Invoice Number", "invoice_number", EntityType.IDENT, Ident(ident.replace("-", "")), ident)
        add("Invoice Date", "issue_date", EntityType.DATE, DateV(d1.year, d1.month, d1.day), d1.strftime("%m/%d/%Y"))
        add("Grand total", "invoice_total", EntityType.MONEY, _m(total, "USD"), usd(total))
        add("Paid amount", "amount_paid", EntityType.MONEY, _m(paid, "USD"), usd(paid))
        add("Balance due", "amount_due", EntityType.MONEY, _m(due, "USD"), usd(due))
    text = "\n".join(lines)
    pos = 0
    for ge in gold:
        i = text.find(ge.surface, pos)
        ge.span = (i, i + len(ge.surface))
        pos = i + len(ge.surface)
    return Record(rid, split, template, text, cfg, gold)


def generate(split: str, n: int, seed: int) -> list:
    templates = [t for t, s in TEMPLATE_SPLIT.items() if s == split]
    g = Gen(seed)
    return [make_record(templates[i % len(templates)], f"{split}-{i:04d}", g) for i in range(n)]


def to_jsonl(records: list) -> str:
    return "\n".join(canonical_json({"id": r.id, "split": r.split, "template": r.template, "text": r.text, "config": r.config,
                                     "gold": [{"role": e.role, "type": e.type, "canonical": e.canonical, "surface": e.surface, "critical": e.critical, "span": e.span} for e in r.gold]})
                     for r in records) + "\n"


def write_split(records: list, path: str) -> str:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    data = to_jsonl(records)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(data)
    h = hashlib.sha256(data.encode("utf-8")).hexdigest()
    with open(path + ".sha256", "w") as f:
        f.write(h + "\n")
    return h


def verify_hash(path: str) -> bool:
    with open(path, "rb") as f:
        h = hashlib.sha256(f.read()).hexdigest()
    with open(path + ".sha256") as f:
        return f.read().strip() == h
