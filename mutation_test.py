"""Zero-credit adversarial test: single-word mutations of the spoken text must never be certified.

For every English sentence in the benchmark sets (all splits, written text only): extract, verbalize, render the spoken text, then
  1. clean round trip: every speakable entity must be VERIFIED (false-alarm check);
  2. for every number word in the spoken text, replace it with a different number word ('four' -> 'five', 'twenty' -> 'thirty',
     'hundred' -> 'thousand', 'point' dropped, 'minus' dropped). The entity whose spoken span was changed must NOT come back VERIFIED.
A VERIFIED result for a mutated entity is a silent wrong value (the worst failure for this project) and is printed.
Usage: python mutation_test.py [max_records_per_dataset] [NUMBER style, e.g. SPELLED]
"""
import os
import random
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
import gr_bench as B  # noqa: E402
from gr_core import DocumentConfig, EntityType, Interp  # noqa: E402
from gr_extract import extract, plan_chunks  # noqa: E402
from gr_repair import RepairEngine  # noqa: E402
from gr_verbalize import render_chunk, verbalize  # noqa: E402

SWAP = {"zero": "one", "one": "two", "two": "three", "three": "four", "four": "five", "five": "six", "six": "seven", "seven": "eight",
        "eight": "nine", "nine": "one", "oh": "one", "ten": "eleven", "eleven": "twelve", "twelve": "thirteen", "thirteen": "fourteen",
        "fourteen": "fifteen", "fifteen": "sixteen", "sixteen": "seventeen", "seventeen": "eighteen", "eighteen": "nineteen",
        "nineteen": "eleven", "twenty": "thirty", "thirty": "forty", "forty": "fifty", "fifty": "sixty", "sixty": "seventy",
        "seventy": "eighty", "eighty": "ninety", "ninety": "twenty", "hundred": "thousand", "thousand": "million", "million": "billion",
        "lakh": "crore", "crore": "lakh", "first": "second", "second": "third", "third": "fourth", "fourth": "fifth", "fifth": "sixth",
        "point": "", "minus": "", "debit": "credit", "credit": "debit", "plus": "minus", "equals": "", "times": "plus"}
CFG = DocumentConfig(default_currency="USD")
MARK = "QQMUTATIONQQ"
NUM_STYLE = sys.argv[2] if len(sys.argv) > 2 else None


def _stt(text):
    """An STT transcript never contains SSML: pauses are dropped."""
    return re.sub(r"\s*<break[^>]*/>\s*", " ", text)


class _Marker:
    text = MARK


def texts(max_n):
    out = []
    hard = [r for r in B.load("gradium_hard", ["dev", "val", "heldout"]) if r["lang"] == "en"]
    out += [("hard", r["id"], r["text"]) for r in hard[:max_n]]
    seen = set()
    for r in B.load("dograh", ["dev", "val", "heldout"]):
        if r["text"] not in seen:
            seen.add(r["text"])
            out.append(("dograh", r["id"], r["text"]))
    hb = B.load("hyperbots", ["dev", "val"])
    out += [("hyperbots", r["id"], r["text"]) for r in hb[:max_n // 5]]
    return out


def main():
    max_n = int(sys.argv[1]) if len(sys.argv) > 1 else 10 ** 6
    stats = Counter()
    silent = []
    alarms = []
    for src, rid, text in texts(max_n):
        cfg = CFG
        doc = extract(text, cfg)
        eng = RepairEngine(None, cfg)
        for ch in plan_chunks(doc):
            sp = [e for e in ch.entities if e.canonical is not None and e.interp != Interp.AMBIGUOUS]
            if not sp:
                continue
            verbs = {e.id: verbalize(e, NUM_STYLE if e.type == EntityType.NUMBER else None, cfg) for e in sp}
            spoken = render_chunk(ch, verbs, doc.text)
            res, _ = eng._verify(ch, _stt(spoken))
            by = {r.entity_id: r for r in res}
            for e in sp:
                if e.type in (EntityType.NAME, EntityType.ABBREV) and e.role != "operator":
                    continue
                stats["clean_entities"] += 1
                if by[e.id].status.value != "VERIFIED":
                    stats["clean_false_alarms"] += 1
                    if len(alarms) < 30:
                        alarms.append((src, rid, e.surface, by[e.id].status.value, by[e.id].codes, text[:120]))
            # locate each entity's verbalization in the spoken text and mutate one word inside it
            for e in sp:
                if e.type == EntityType.NAME or (e.type == EntityType.ABBREV and e.role != "operator"):
                    continue
                # render with a marker in this entity's place so the mutation hits this entity, not an identical value elsewhere
                marked = render_chunk(ch, {**verbs, e.id: _Marker()}, doc.text)
                if MARK not in marked:
                    continue
                words = list(re.finditer(r"[A-Za-z]+", verbs[e.id].text))
                for w in words:
                    lw = w.group(0).lower()
                    if lw not in SWAP:
                        continue
                    new_word = SWAP[lw]
                    mutated_v = verbs[e.id].text[:w.start()] + new_word + verbs[e.id].text[w.end():]
                    mutated_v = re.sub(r"\s{2,}", " ", mutated_v).strip()
                    if mutated_v == verbs[e.id].text:
                        continue
                    mutated = marked.replace(MARK, mutated_v)
                    res2, _ = eng._verify(ch, _stt(mutated))
                    r2 = {r.entity_id: r for r in res2}[e.id]
                    stats["mutations"] += 1
                    if r2.status.value == "VERIFIED":
                        # a mutation can be value-preserving only if the swapped word was a filler; record every case
                        stats["mutation_verified"] += 1
                        if len(silent) < 60:
                            silent.append((src, rid, e.surface, verbs[e.id].text, mutated_v, [str(v) for v in r2.observed]))
                    elif r2.status.value == "MISMATCH":
                        stats["mutation_mismatch"] += 1
                    else:
                        stats["mutation_review"] += 1
    print(dict(stats))
    if stats["clean_entities"]:
        print(f"clean false-alarm rate: {stats['clean_false_alarms'] / stats['clean_entities']:.4%}")
    if stats["mutations"]:
        print(f"mutations certified VERIFIED (silent wrong value): {stats['mutation_verified']}/{stats['mutations']}")
    for s in silent:
        print("  SILENT", s)
    for a in alarms:
        print("  CLEAN_ALARM", a)


if __name__ == "__main__":
    main()
