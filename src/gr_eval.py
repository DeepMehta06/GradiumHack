"""Evaluation harness.

* extraction_score: gold entities missed / wrong / ambiguous after extraction (misses count as failures end-to-end).
* verifier_controls: zero-credit seeded-error controls on the verbalized text (detection rate by error kind, false alarms).
* run_arms: live arms A (raw text, default rewrite), B (raw text, rewrite none), C (verbalized, verify only),
  D (verbalized + targeted repair, attempt 1 reuses C audio), D-RETRY (verbalized + blind resample, attempt 1 reuses C audio).
* metrics: verifier-estimated entity outcomes, paired bootstrap CI, blinded audit sheet. Verifier agreement is a proxy;
  ground truth for TTS correctness requires the human audit.
"""
from __future__ import annotations

import csv
import json
import os
import random
import re
from collections import Counter, defaultdict
from decimal import Decimal
from typing import Optional

from gr_align import Aligner
from gr_compare import compare
from gr_core import (DateV, Direction, DocumentConfig, EntityType, Ident, Interp, Money, Name, Percent, RunConfig, Status,
                     TimeV, PASS_STATUSES, canonical_json)
from gr_extract import extract, plan_chunks
from gr_pipeline import DocumentReport, LiveVoice, read_document
from gr_spoken import parse_spoken
from gr_verbalize import render_chunk, verbalize


def extraction_score(records: list) -> dict:
    tot = missed = wrong = ambiguous = spurious = 0
    detail = []
    for r in records:
        d = extract(r.text, r.config)
        used = set()
        for ge in r.gold:
            if ge.type == EntityType.NAME:
                continue
            tot += 1
            hit = next((e for e in d.entities if e.id not in used and e.span[0] < ge.span[1] and ge.span[0] < e.span[1]), None)
            if hit is None:
                missed += 1
                detail.append((r.id, ge.role, "MISSED", ge.surface))
                continue
            used.add(hit.id)
            if hit.interp == Interp.AMBIGUOUS or hit.canonical is None:
                ambiguous += 1
                detail.append((r.id, ge.role, "AMBIGUOUS", ge.surface))
            elif compare(ge.canonical, hit.canonical) != [] or hit.type != ge.type:
                wrong += 1
                detail.append((r.id, ge.role, "WRONG", f"{ge.surface} -> {hit.canonical}"))
        spurious += sum(1 for e in d.entities if e.id not in used and e.type not in (EntityType.NAME, EntityType.ABBREV))
    return {"gold": tot, "missed": missed, "wrong": wrong, "ambiguous": ambiguous, "spurious": spurious,
            "recall": (tot - missed - wrong - ambiguous) / tot if tot else 0.0, "detail": detail}


def perturb(canon, kind: str, rng: random.Random):
    if isinstance(canon, Money):
        a = canon.amount
        if kind == "digit_change":
            s = str(int(a))
            i = rng.randrange(len(s))
            nd = str((int(s[i]) + rng.randint(1, 9)) % 10)
            if i == 0 and nd == "0":
                nd = "1"
            return Money(Decimal(s[:i] + nd + s[i + 1:]) + (a - int(a)), canon.currency, canon.negative, canon.direction, canon.scale)
        if kind == "magnitude":
            return Money(a * 10 if rng.random() < 0.5 else (a / 10).quantize(Decimal("0.01")), canon.currency, canon.negative, canon.direction, 2)
        if kind == "digit_transpose":
            s = str(int(a))
            if len(s) < 2:
                return None
            i = rng.randrange(len(s) - 1)
            if s[i] == s[i + 1]:
                return None
            t = s[:i] + s[i + 1] + s[i] + s[i + 2:]
            return Money(Decimal(t) + (a - int(a)), canon.currency, canon.negative, canon.direction, canon.scale)
        if kind == "paise_drop" and a != int(a):
            return Money(Decimal(int(a)), canon.currency, canon.negative, canon.direction, 0)
        if kind == "sign_flip":
            return Money(a, canon.currency, not canon.negative, canon.direction, canon.scale)
        if kind == "direction_swap" and canon.direction != Direction.NONE:
            return Money(a, canon.currency, canon.negative, Direction.CREDIT if canon.direction == Direction.DEBIT else Direction.DEBIT, canon.scale)
    if isinstance(canon, Percent):
        if kind == "digit_change":
            return Percent(canon.value + Decimal("0.5") if canon.value < 20 else canon.value - Decimal("0.5"), canon.scale)
        if kind == "paise_drop" and canon.value != int(canon.value):
            return Percent(Decimal(int(canon.value)), 0)
        if kind == "magnitude":
            return Percent(canon.value * 10 if canon.value < 10 else canon.value / 10, canon.scale)
    if isinstance(canon, DateV):
        if kind in ("digit_change", "date_dm_swap"):
            if kind == "date_dm_swap" and canon.day <= 12 and canon.day != canon.month:
                return DateV(canon.year, canon.day, canon.month)
            return DateV(canon.year, canon.month, canon.day + 1 if canon.day < 28 else canon.day - 1)
        if kind == "magnitude":
            return DateV(canon.year + 1, canon.month, canon.day)
    if isinstance(canon, TimeV) and kind in ("digit_change", "magnitude"):
        return TimeV((canon.hour + 12) % 24 if kind == "magnitude" else canon.hour, (canon.minute + 5) % 60 if kind == "digit_change" else canon.minute)
    if isinstance(canon, Ident):
        v = canon.value
        if kind == "leading_zero" and v.startswith("0"):
            return Ident(v.lstrip("0"))
        if kind in ("digit_change", "digit_transpose") and len(v) > 2:
            i = rng.randrange(len(v))
            ch = v[i]
            nc = str((int(ch) + 1) % 10) if ch.isdigit() else chr((ord(ch) - 65 + 1) % 26 + 65)
            return Ident(v[:i] + nc + v[i + 1:])
    return None


SEED_KINDS = ["digit_change", "magnitude", "digit_transpose", "paise_drop", "sign_flip", "direction_swap", "leading_zero", "date_dm_swap"]


def _render_with(chunk, doc, cfg, override: dict) -> str:
    verbs = {}
    for e in chunk.entities:
        if e.canonical is None or e.interp == Interp.AMBIGUOUS:
            continue
        ent = e
        if e.id in override:
            import copy
            ent = copy.copy(e)
            ent.canonical = override[e.id]
        verbs[e.id] = verbalize(ent, None, cfg)
    return render_chunk(chunk, verbs, doc.text)


def verifier_controls(records: list, seed: int = 0) -> dict:
    """Zero-credit controls on the verbalized transcript (words, no STT). Clean controls must be all-VERIFIED;
    each seeded perturbation of one entity must be non-VERIFIED for that entity and must not damage the others."""
    rng = random.Random(seed)
    clean_total = clean_fp = 0
    by_kind = defaultdict(lambda: [0, 0])
    collateral = 0
    swaps = [0, 0]
    misses = []
    for r in records:
        d = extract(r.text, r.config)
        chunks = plan_chunks(d)
        al = Aligner()
        for ch in chunks:
            t = _render_with(ch, d, r.config, {})
            res = al.align(ch.entities, parse_spoken(t)).results
            for x in res:
                ent = next(e for e in ch.entities if e.id == x.entity_id)
                if ent.type in (EntityType.NAME, EntityType.ABBREV) or ent.canonical is None:
                    continue
                clean_total += 1
                if x.status != Status.VERIFIED:
                    clean_fp += 1
                    misses.append(("clean_false_alarm", r.id, ent.role, x.codes))
            for e in ch.entities:
                if e.type in (EntityType.NAME, EntityType.ABBREV) or e.canonical is None:
                    continue
                for kind in SEED_KINDS:
                    p = perturb(e.canonical, kind, rng)
                    if p is None or p == e.canonical:
                        continue
                    t = _render_with(ch, d, r.config, {e.id: p})
                    res = {x.entity_id: x for x in al.align(ch.entities, parse_spoken(t)).results}
                    by_kind[kind][1] += 1
                    if res[e.id].status != Status.VERIFIED:
                        by_kind[kind][0] += 1
                    else:
                        misses.append(("undetected", r.id, e.role, kind))
                    for o in ch.entities:
                        if o.id != e.id and o.type not in (EntityType.NAME, EntityType.ABBREV) and o.canonical is not None and res[o.id].status != Status.VERIFIED:
                            collateral += 1
            same = defaultdict(list)
            for e in ch.entities:
                if e.canonical is not None and e.type == EntityType.MONEY:
                    same[e.type].append(e)
            for ents in same.values():
                for i in range(len(ents)):
                    for j in range(i + 1, len(ents)):
                        a, b = ents[i], ents[j]
                        if a.canonical == b.canonical:
                            continue
                        t = _render_with(ch, d, r.config, {a.id: b.canonical, b.id: a.canonical})
                        res = {x.entity_id: x for x in al.align(ch.entities, parse_spoken(t)).results}
                        swaps[1] += 1
                        if res[a.id].status != Status.VERIFIED and res[b.id].status != Status.VERIFIED:
                            swaps[0] += 1
                        else:
                            misses.append(("swap_undetected", r.id, a.role, b.role))
    return {"clean_total": clean_total, "clean_false_alarms": clean_fp,
            "detection": {k: {"detected": v[0], "total": v[1], "rate": v[0] / v[1] if v[1] else None} for k, v in by_kind.items()},
            "collateral_flags": collateral, "swap": {"detected": swaps[0], "total": swaps[1]}, "problems": misses[:40]}


class CachedVoice:
    """Serves attempt 1 from a previous arm's recorded call (same text and temp) at zero credits; everything else goes live."""

    def __init__(self, live, cache: dict):
        self.live, self.cache = live, dict(cache)

    def can_afford(self, text):
        return any(k[0] == text for k in self.cache) or self.live.can_afford(text)

    def speak(self, text, *, tag, temp):
        k = (text, temp)
        if k in self.cache:
            out = dict(self.cache.pop(k))
            out["credits"] = 0
            out["cached"] = True
            return out
        return self.live.speak(text, tag=tag, temp=temp)

    def synthesize(self, text, *, tag, temp):
        return self.live.synthesize(text, tag=tag, temp=temp)


class _NoLive:
    def can_afford(self, text):
        return False

    def speak(self, text, *, tag, temp):
        raise RuntimeError("cached run expected; live call refused")


class RecordingVoice:
    def __init__(self, live):
        self.live, self.calls = live, {}

    def can_afford(self, text):
        return self.live.can_afford(text)

    def speak(self, text, *, tag, temp):
        out = self.live.speak(text, tag=tag, temp=temp)
        self.calls[(text, temp)] = out
        return out


def load_attempt_cache(arm_dir: str) -> dict:
    """Rebuild a CachedVoice cache from a previous real run's saved report.json and wav files (attempt 1 of every chunk)."""
    with open(os.path.join(arm_dir, "report.json"), encoding="utf-8") as f:
        rep = json.load(f)
    cache = {}
    for c in rep["chunks"]:
        a = c["attempts"][0]
        with open(os.path.join(arm_dir, f"{c['id']}.a1.wav"), "rb") as f:
            audio = f.read()
        cache[(a["text"], a["temp"])] = {"audio": audio, "transcript": a["transcript"], "tts_session": a["tts_session"],
                                         "stt_session": a["stt_session"], "credits": 0, "tts_latency": 0.0, "stt_latency": 0.0}
    return cache


ARMS = ["A", "B", "C", "D", "D-RETRY"]


def run_arms(records: list, client, phase: str, run_dir: str, arms=("A", "B", "C", "D", "D-RETRY"), c_cache_dir: Optional[str] = None) -> dict:
    out = {a: [] for a in arms}
    for r in records:
        rc = RunConfig()
        reports = {}
        if "A" in arms:
            v = LiveVoice(client, phase, rc, os.path.join(run_dir, r.id, "A"))
            reports["A"] = read_document(r.text, r.config, voice=v, verify=True, repair=False, verbalize_text=False, run_cfg=rc, run_dir=os.path.join(run_dir, r.id, "A"))
        if "B" in arms:
            rcB = RunConfig(tts_rewrite_rules="none")
            v = LiveVoice(client, phase, rcB, os.path.join(run_dir, r.id, "B"))
            reports["B"] = read_document(r.text, r.config, voice=v, verify=True, repair=False, verbalize_text=False, run_cfg=rcB, run_dir=os.path.join(run_dir, r.id, "B"))
        need_c = any(a in arms for a in ("C", "D", "D-RETRY"))
        rec = None
        if need_c and c_cache_dir:
            rec = RecordingVoice(None)
            rec.calls = load_attempt_cache(os.path.join(c_cache_dir, r.id, "C"))
            reports["C"] = read_document(r.text, r.config, voice=CachedVoice(_NoLive(), rec.calls), verify=True, repair=False, run_cfg=rc)
        elif need_c:
            live = LiveVoice(client, phase, rc, os.path.join(run_dir, r.id, "C"))
            rec = RecordingVoice(live)
            reports["C"] = read_document(r.text, r.config, voice=rec, verify=True, repair=False, run_cfg=rc, run_dir=os.path.join(run_dir, r.id, "C"))
        if "D" in arms:
            live = LiveVoice(client, phase, rc, os.path.join(run_dir, r.id, "D"))
            reports["D"] = read_document(r.text, r.config, voice=CachedVoice(live, rec.calls), verify=True, repair=True, mode="style", run_cfg=rc, run_dir=os.path.join(run_dir, r.id, "D"))
        if "D-RETRY" in arms:
            live = LiveVoice(client, phase, rc, os.path.join(run_dir, r.id, "DR"))
            reports["D-RETRY"] = read_document(r.text, r.config, voice=CachedVoice(live, rec.calls), verify=True, repair=True, mode="retry", run_cfg=rc, run_dir=os.path.join(run_dir, r.id, "DR"))
        for a, rep in reports.items():
            out[a].append((r, rep))
    return out


def entity_outcomes(record, rep: DocumentReport) -> list:
    """One row per gold entity (critical or not, names excluded), including extraction misses as failures."""
    rows = []
    for ge in record.gold:
        if ge.type == EntityType.NAME:
            continue
        hit = next((e for e in rep.document.entities if e.span[0] < ge.span[1] and ge.span[0] < e.span[1]), None)
        if hit is None:
            rows.append({"rec": record.id, "role": ge.role, "type": ge.type.value, "status": "EXTRACTION_MISSED", "attempts": 0})
            continue
        res = rep.results.get(hit.id)
        att = 0
        for o in rep.outcomes:
            if any(x.entity_id == hit.id for x in o.final):
                att = len(o.attempts)
        rows.append({"rec": record.id, "role": ge.role, "type": ge.type.value, "status": res.status.value if res else "NONE", "codes": res.codes if res else [], "attempts": att})
    return rows


def summarize(arm_reports: dict) -> dict:
    s = {}
    for arm, items in arm_reports.items():
        rows = [row for r, rep in items for row in entity_outcomes(r, rep)]
        c = Counter(x["status"] for x in rows)
        n = len(rows)
        ok = sum(c[k] for k in ("VERIFIED", "CORRECTED_AND_VERIFIED"))
        s[arm] = {"entities": n, "verified_pass": ok, "pass_rate": ok / n if n else 0.0, "status_counts": dict(c),
                  "credits": sum(rep.credits for _, rep in items), "records": len(items),
                  "mismatch_codes": dict(Counter(code for x in rows if x["status"] in ("MISMATCH", "UNRESOLVED") for code in x.get("codes", [])))}
    return s


def bootstrap_diff(a_rows: list, b_rows: list, seed: int = 0, iters: int = 2000) -> dict:
    """Paired by record: per-record pass-rate difference mean and 95% percentile bootstrap CI."""
    by = defaultdict(lambda: [0, 0, 0, 0])
    for x in a_rows:
        by[x["rec"]][0] += x["status"] in ("VERIFIED", "CORRECTED_AND_VERIFIED")
        by[x["rec"]][1] += 1
    for x in b_rows:
        by[x["rec"]][2] += x["status"] in ("VERIFIED", "CORRECTED_AND_VERIFIED")
        by[x["rec"]][3] += 1
    recs = list(by)
    rng = random.Random(seed)

    def stat(sample):
        pa = sum(by[r][0] for r in sample) / max(1, sum(by[r][1] for r in sample))
        pb = sum(by[r][2] for r in sample) / max(1, sum(by[r][3] for r in sample))
        return pb - pa
    base = stat(recs)
    boots = sorted(stat([rng.choice(recs) for _ in recs]) for _ in range(iters))
    return {"diff": base, "ci95": (boots[int(0.025 * iters)], boots[int(0.975 * iters)]), "n_records": len(recs)}


def audit_sheet(arm_reports: dict, out_dir: str, n: int, seed: int = 0) -> tuple:
    """Blinded audit: the sheet shows only a masked id, the clip and the entity type/label (never the expected value, arm or status).
    The reviewer types the value they hear; the key file stays separate."""
    rng = random.Random(seed)
    pool = []
    for arm, items in arm_reports.items():
        for r, rep in items:
            for o in rep.outcomes:
                if o.best < 0:
                    continue
                a = o.attempts[o.best]
                for res in o.final:
                    e = next((x for x in rep.document.entities if x.id == res.entity_id), None)
                    if e is None or e.type in (EntityType.NAME, EntityType.ABBREV) or e.canonical is None:
                        continue
                    pool.append((arm, r.id, o.chunk_id, a.n, e, res))
    rng.shuffle(pool)
    os.makedirs(out_dir, exist_ok=True)
    sheet, key = [], []
    for i, (arm, rid, cid, an, e, res) in enumerate(pool[:n]):
        mid = f"AUD{rng.randrange(10**6):06d}"
        clip = os.path.join(out_dir, f"{mid}.wav")
        o = next(o for (a_, items) in arm_reports.items() if a_ == arm for (r, rep) in items if r.id == rid for o in rep.outcomes if o.chunk_id == cid)
        with open(clip, "wb") as f:
            f.write(o.attempts[o.best].audio)
        sheet.append({"masked_id": mid, "clip": os.path.basename(clip), "entity_label": e.role.replace("_", " "), "entity_type": e.type.value, "heard_value": ""})
        key.append({"masked_id": mid, "arm": arm, "record": rid, "chunk": cid, "entity_id": e.id, "expected": canonical_json(e.canonical), "verifier_status": res.status.value})
    with open(os.path.join(out_dir, "audit_sheet.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["masked_id", "clip", "entity_label", "entity_type", "heard_value"])
        w.writeheader()
        w.writerows(sheet)
    kp = os.path.join(out_dir, "audit_key.json")
    with open(kp, "w", encoding="utf-8") as f:
        json.dump(key, f, indent=1)
    return os.path.join(out_dir, "audit_sheet.csv"), kp
