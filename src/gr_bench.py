"""Benchmark primitives: loaders for the processed public datasets, gold matching for extraction, and verifier-agreement scoring.

All scoring here is text-only and costs no credits. Gold always comes from the dataset, never from this project's own components.
"""
from __future__ import annotations

import dataclasses
import json
import os
import re
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from typing import Iterable, Optional

from gr_core import DateV, DocumentConfig, EntityType, Interp, Money, Percent
from gr_extract import extract, plan_chunks, uncovered_tokens

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROCESSED = os.path.join(ROOT, "benchdata", "processed")


def load(name: str, splits: Optional[Iterable[str]] = ("dev", "val")) -> list:
    path = os.path.join(PROCESSED, f"{name}.jsonl")
    keep = set(splits) if splits else None
    with open(path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    return [r for r in rows if keep is None or r.get("split") in keep]


def _dec(s) -> Optional[Decimal]:
    if s is None:
        return None
    try:
        return Decimal(str(s).replace(",", ""))
    except InvalidOperation:
        return None


def hyperbots_config(rec: dict, oracle: bool) -> DocumentConfig:
    if not oracle:
        return DocumentConfig()
    fmt = rec["meta"]["date_format"]
    order = {"eu": "DMY", "us": "MDY"}.get(fmt, "UNKNOWN")
    cur = rec["gold"]["entities"].get("currency")
    return DocumentConfig(date_order=order, number_style="INTL", default_currency=cur)


def hyperbots_gold(rec: dict) -> list:
    """Typed gold values: (type, role, value) with value a Decimal (money, percent), DateV, or str (ident)."""
    e = rec["gold"]["entities"]
    out = []
    for role in ("subtotal", "tax_amount", "total_amount"):
        v = _dec(e.get(role))
        if v is not None:
            out.append(("money", role, v))
    for i, li in enumerate(rec["gold"].get("line_items") or []):
        for role in ("unit_price", "total"):
            v = _dec(li.get(role))
            if v is not None:
                out.append(("money", f"line{i}_{role}", v))
    for role in ("date", "due_date"):
        if e.get(role):
            y, m, d = (int(x) for x in e[role].split("-"))
            out.append(("date", role, DateV(y, m, d)))
    if e.get("tax_rate") is not None:
        out.append(("percent", "tax_rate", Decimal(str(e["tax_rate"]))))
    for role in ("invoice_number", "po_number"):
        if e.get(role):
            out.append(("ident", role, re.sub(r"[\s\-/]", "", e[role]).upper()))
    return out


def _values_of(ent) -> list:
    """Every value an entity could mean: its canonical, or all candidates when ambiguous."""
    vals = [ent.canonical] if ent.canonical is not None else list(ent.candidates)
    out = []
    for v in vals:
        if isinstance(v, Money):
            out.append(("money", v.amount, v.currency))
        elif isinstance(v, Percent):
            out.append(("percent", v.value, None))
        elif isinstance(v, DateV):
            out.append(("date", v, None))
        elif v is not None and ent.type == EntityType.IDENT:
            out.append(("ident", v.value, None))
    return out


def score_extraction(records: list, oracle: bool) -> dict:
    """Value-level recall against gold, plus precision over extracted money/date/percent/ident entities.

    A gold value counts as found if some extracted entity carries exactly that value. An extracted entity is correct if it matches some
    gold value of its type. Ambiguous entities are abstentions, tracked separately and never counted as wrong. Currency is judged only when
    the extractor resolved one.
    """
    tp, miss, abstain_only = Counter(), Counter(), Counter()
    ent_ok, ent_wrong, ent_abst = Counter(), Counter(), Counter()
    wrong_currency = []
    uncovered = 0
    wrong_examples = defaultdict(list)
    for rec in records:
        gold = hyperbots_gold(rec)
        cfg = hyperbots_config(rec, oracle)
        doc = extract(rec["text"], cfg)
        ents = [(e, _values_of(e)) for e in doc.entities if e.type in (EntityType.MONEY, EntityType.DATE, EntityType.PERCENT, EntityType.IDENT)]
        uncovered += len(uncovered_tokens(doc))
        gold_by_type = defaultdict(list)
        for t, role, v in gold:
            gold_by_type[t].append(v)
        for t, role, v in gold:
            found = False
            ambiguous_hit = False
            for e, vals in ents:
                for vt, vv, cur in vals:
                    if vt == t and vv == v:
                        if e.interp == Interp.AMBIGUOUS:
                            ambiguous_hit = True
                        else:
                            found = True
                            exp_cur = rec["gold"]["entities"].get("currency")
                            if t == "money" and cur and exp_cur and cur != exp_cur:
                                wrong_currency.append({"id": rec["id"], "role": role, "got": cur, "want": exp_cur, "surface": e.surface})
            key = "line_item" if role.startswith("line") else role
            if found:
                tp[key] += 1
            elif ambiguous_hit:
                abstain_only[key] += 1
            else:
                miss[key] += 1
        for e, vals in ents:
            if not vals:
                continue
            t = e.type.value
            if e.interp == Interp.AMBIGUOUS:
                ent_abst[t] += 1
                continue
            if any(vv == g for vt, vv, _c in vals for g in gold_by_type.get(vt, [])):
                ent_ok[t] += 1
            else:
                ent_wrong[t] += 1
                if len(wrong_examples[t]) < 8:
                    wrong_examples[t].append({"id": rec["id"], "surface": e.surface, "role": e.role})
    roles = sorted(set(tp) | set(miss) | set(abstain_only))
    per_role = {}
    for r in roles:
        n = tp[r] + miss[r] + abstain_only[r]
        per_role[r] = {"gold": n, "found": tp[r], "abstained": abstain_only[r], "missed": miss[r], "recall": round(tp[r] / n, 4) if n else None}
    types = sorted(set(ent_ok) | set(ent_wrong) | set(ent_abst))
    per_type = {}
    for t in types:
        n = ent_ok[t] + ent_wrong[t]
        per_type[t] = {"resolved_entities": n, "matched_gold": ent_ok[t], "unmatched": ent_wrong[t], "abstained": ent_abst[t],
                       "precision": round(ent_ok[t] / n, 4) if n else None}
    g_total = sum(v["gold"] for v in per_role.values())
    g_found = sum(v["found"] for v in per_role.values())
    return {"records": len(records), "oracle_config": oracle, "gold_values": g_total, "found": g_found, "recall": round(g_found / g_total, 4) if g_total else None,
            "per_role": per_role, "per_type": per_type, "wrong_currency": wrong_currency[:20], "wrong_currency_n": len(wrong_currency),
            "unmatched_examples": dict(wrong_examples), "uncovered_tokens": uncovered}


def clean_transcript_check(records: list, oracle: bool = True, limit_examples: int = 10) -> dict:
    """Zero-credit end-to-end control: speak the verbalised text as its own perfect transcript. Every speakable entity must verify.

    This validates extraction, verbalisation, spoken-form parsing and alignment together on whole documents, but says nothing about
    real STT behaviour: any non-VERIFIED outcome here is a pipeline bug, not a Gradium error.
    """
    from gr_repair import RepairEngine
    from gr_verbalize import render_chunk, verbalize

    status = Counter()
    bad = []
    n_ent = 0
    for rec in records:
        cfg = hyperbots_config(rec, oracle) if rec.get("gold") and "entities" in (rec["gold"] or {}) else DocumentConfig()
        doc = extract(rec["text"], cfg)
        eng = RepairEngine(None, cfg)
        for ch in plan_chunks(doc):
            speakable = [e for e in ch.entities if e.canonical is not None and e.interp != Interp.AMBIGUOUS]
            if not speakable:
                continue
            verbs = {e.id: verbalize(e, None, cfg) for e in speakable}
            text = render_chunk(ch, verbs, doc.text)
            results, _ = eng._verify(ch, text)
            for e, r in zip(ch.entities, results):
                if e not in speakable:
                    continue
                n_ent += 1
                status[r.status.value] += 1
                if r.status.value != "VERIFIED" and len(bad) < limit_examples:
                    bad.append({"id": rec["id"], "entity": e.surface, "role": e.role, "status": r.status.value, "codes": r.codes, "spoken": text[:200]})
    return {"records": len(records), "speakable_entities": n_ent, "statuses": dict(status), "examples": bad}


_CHECKED = {"VERIFIED", "CORRECTED_AND_VERIFIED", "MISMATCH", "NEEDS_HUMAN_REVIEW", "UNRESOLVED"}


def dograh_agreement(records: list, asr_key: str, cfg: Optional[DocumentConfig] = None) -> dict:
    """Agreement between this verifier and the dataset's own automatic correctness labels on third-party TTS/STT output.

    Labels come from the dataset authors' target-span matcher, not from this project, and are noisy: they judge one span, this
    verifier judges every supported entity in the sentence. A disagreement is therefore a lead for manual audit, not an error count.
    """
    cats = defaultdict(lambda: Counter())
    examples = defaultdict(list)
    for rec in records:
        tr = (rec.get("asr") or {}).get(asr_key)
        lab = (rec.get("label") or {}).get(asr_key)
        if tr is None or lab is None:
            continue
        c = cats[rec["category"]]
        c["records"] += 1
        doc = extract(rec["text"], cfg or DocumentConfig())
        chunks = plan_chunks(doc)
        pairs = []
        if chunks:
            from gr_repair import RepairEngine
            eng = RepairEngine(None, cfg or DocumentConfig())
            merged = [e for ch in chunks for e in ch.entities]
            ch0 = dataclasses.replace(chunks[0], entities=merged)
            res, _ = eng._verify(ch0, tr)
            pairs = list(zip(merged, res))
        checked = [(e, r) for e, r in pairs if r.status.value in _CHECKED]
        if not checked:
            c["not_covered"] += 1
            c["not_covered_label_wrong"] += (not lab)
            continue
        c["covered"] += 1
        flagged = any(r.status.value != "VERIFIED" for _e, r in checked)
        key = ("label_ok" if lab else "label_wrong") + ("_flagged" if flagged else "_verified")
        c[key] += 1
        if (lab and flagged) or ((not lab) and not flagged):
            if len(examples[rec["category"]]) < 6:
                examples[rec["category"]].append({"id": rec["id"], "text": rec["text"], "transcript": tr, "label": lab, "statuses": [(e.surface, r.status.value, r.codes) for e, r in checked]})
    return {"asr": asr_key, "per_category": {k: dict(v) for k, v in cats.items()}, "examples": dict(examples)}


def _boundary_violation(doc, e) -> bool:
    a, z = e.span
    t = doc.text
    before = t[a - 1] if a > 0 else ""
    after = t[z] if z < len(t) else ""
    first, last = t[a], t[z - 1]
    if before.isdigit() and first.isdigit():
        return True
    if after.isdigit() and last.isdigit():
        return True
    if before in ",." and first.isdigit() and a >= 2 and t[a - 2].isdigit():
        return True
    if after in ",." and last.isdigit() and z + 1 < len(t) and t[z + 1].isdigit():
        return True
    return False


def hard_text_suite(records: list, cfg: Optional[DocumentConfig] = None) -> dict:
    """Zero-credit checks on the Gradium hard sentences (no gold exists): coverage, abstention, span-boundary invariant, clean round trip."""
    from gr_repair import RepairEngine
    from gr_verbalize import render_chunk, verbalize
    cfg = cfg or DocumentConfig()
    rows = defaultdict(Counter)
    bad = []
    for rec in records:
        key = (rec["lang"], rec["category"])
        c = rows[key]
        c["records"] += 1
        doc = extract(rec["text"], cfg)
        if doc.entities:
            c["with_entities"] += 1
        c["entities"] += len(doc.entities)
        c["ambiguous"] += sum(1 for e in doc.entities if e.interp == Interp.AMBIGUOUS)
        c["uncovered_tokens"] += len(uncovered_tokens(doc))
        for e in doc.entities:
            if _boundary_violation(doc, e):
                c["boundary_violations"] += 1
                if len(bad) < 40:
                    bad.append({"id": rec["id"], "text": rec["text"], "entity": e.surface, "kind": "boundary"})
        eng = RepairEngine(None, cfg)
        for ch in plan_chunks(doc):
            sp = [e for e in ch.entities if e.canonical is not None and e.interp != Interp.AMBIGUOUS]
            if not sp:
                continue
            text = render_chunk(ch, {e.id: verbalize(e, None, cfg) for e in sp}, doc.text)
            res, _ = eng._verify(ch, text)
            for e, r in zip(ch.entities, res):
                if e in sp:
                    c["roundtrip_entities"] += 1
                    if r.status.value == "VERIFIED":
                        c["roundtrip_verified"] += 1
                    elif len(bad) < 40:
                        bad.append({"id": rec["id"], "text": rec["text"], "entity": e.surface, "kind": "roundtrip", "status": r.status.value, "codes": r.codes})
    return {"per_lang_category": {f"{k[0]}|{k[1]}": dict(v) for k, v in rows.items()}, "examples": bad}


def _sroie_date(s: str):
    m = re.search(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})", s or "")
    if not m:
        return None
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return DateV(y + 2000 if y < 100 else y, mo, d)


def sroie_extraction(records: list) -> dict:
    """Value-level extraction check on real OCR receipts (local only: never sent to a live API).

    Gold: total and date from the dataset. The config is an oracle assumption (DMY, placeholder currency, since the verifier has no
    ringgit support); only values are compared, never currencies.
    """
    cfg = DocumentConfig(date_order="DMY", default_currency="USD")
    out = Counter()
    wrong_total_role = []
    miss = []
    for rec in records:
        out["records"] += 1
        doc = extract(rec["text"], cfg)
        money = [e for e in doc.entities if e.type == EntityType.MONEY and e.canonical is not None]
        amounts = [e.canonical.amount for e in money]
        gold_total = _dec(rec["gold"].get("total"))
        gold_date = _sroie_date(rec["gold"].get("date"))
        if gold_total is not None:
            out["total_gold"] += 1
            if gold_total in amounts:
                out["total_found_any"] += 1
            else:
                out["total_missed"] += 1
                if len(miss) < 12:
                    miss.append({"id": rec["id"], "gold_total": str(gold_total), "found": [str(a) for a in amounts[:8]]})
            roled = [e for e in money if e.role in ("invoice_total", "amount_due")]
            if roled:
                out["total_role_present"] += 1
                if any(e.canonical.amount == gold_total for e in roled):
                    out["total_role_correct"] += 1
                else:
                    out["total_role_wrong"] += 1
                    if len(wrong_total_role) < 12:
                        wrong_total_role.append({"id": rec["id"], "gold": str(gold_total), "got": [(e.surface, e.role) for e in roled]})
        if gold_date is not None:
            out["date_gold"] += 1
            dates = [e.canonical for e in doc.entities if e.type == EntityType.DATE and e.canonical is not None]
            if gold_date in dates:
                out["date_found"] += 1
            elif any(e.type == EntityType.DATE and e.canonical is None for e in doc.entities):
                out["date_abstained"] += 1
            else:
                out["date_missed"] += 1
        out["uncovered_tokens"] += len(uncovered_tokens(doc))
        out["entities"] += len(doc.entities)
    return {"counts": dict(out), "total_missed_examples": miss, "total_role_wrong_examples": wrong_total_role}


def dograh_reference_check(records: list, cfg: Optional[DocumentConfig] = None) -> dict:
    """Parser/extractor check against the dataset's own reference spoken readings (one per unique written text, split-agnostic)."""
    uniq = {}
    for r in records:
        uniq.setdefault(r["text"], {**r, "asr": {"ref": r["reference"]}, "label": {"ref": True}})
    return dograh_agreement(list(uniq.values()), "ref", cfg)
