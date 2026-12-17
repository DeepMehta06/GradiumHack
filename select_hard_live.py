"""Pre-registered selection of the live hard-sentence test set (held-out split only, chosen before any live run).

Rule: English rows of the held-out split; per category, rank by number of checkable entities (desc), then id; take the top K.
Gradium hard sentences: K=3 per category. Dograh (unique texts): K=2 per covered category (round 1), K=4 (round 2).
Round 2 (python select_hard_live.py out.json 2) excludes every round-1 text; it was fixed before the 17 Dec style probe.
"""
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
import gr_bench as B
from gr_core import DocumentConfig, EntityType, Interp
from gr_extract import extract, plan_chunks
from gr_verbalize import render_chunk, verbalize

CFG = DocumentConfig(default_currency="USD")


def checkable(text):
    doc = extract(text, CFG)
    ents = [e for e in doc.entities if e.canonical is not None and e.interp != Interp.AMBIGUOUS and e.type not in (EntityType.NAME,)]
    return doc, ents


def cost(text):
    doc, ents = checkable(text)
    spoken = " ".join(render_chunk(c, {e.id: verbalize(e, None, CFG) for e in c.entities if e.canonical is not None and e.interp != Interp.AMBIGUOUS}, doc.text) for c in plan_chunks(doc))
    att = lambda n: n * 1.0 + (n / 14.0) * 2.5 + 4  # TTS 1 credit/char; STT ~2.5 credits/s at ~14 chars/s; overhead
    return att(len(text)), att(len(spoken))


def pick(rows, k, key_id, skip=0, exclude=frozenset()):
    by = defaultdict(list)
    for r in rows:
        doc, ents = checkable(r["text"])
        if ents and r["text"] not in exclude:
            by[r["category"]].append((-len(ents), r[key_id], r))
    out = []
    for cat in sorted(by):
        out += [r for _n, _i, r in sorted(by[cat], key=lambda t: (t[0], t[1]))[skip:skip + k]]
    return out


hard = [r for r in B.load("gradium_hard", ["heldout"]) if r["lang"] == "en"]
dograh_all = [r for r in B.load("dograh", ["heldout"])]
uniq = {}
for r in dograh_all:
    uniq.setdefault(r["text"], r)
dograh = list(uniq.values())

# round 2 (17 Dec, pre-registered before the style probe): the next sentences under the same ranking, excluding every text of round 1
ROUND = int(sys.argv[2]) if len(sys.argv) > 2 else 1
used = frozenset()
if ROUND == 2:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "benchdata", "hard_live_selection.json"), encoding="utf-8") as f:
        used = frozenset(s["text"] for s in json.load(f))
sel = [{"src": "gradium/tts-hard-sentences-202610", "id": r["id"], "category": r["category"], "text": r["text"]} for r in pick(hard, 3, "id", 0, used)]
sel += [{"src": "DograhAI-hq/tts-verbalization-audio", "id": r["id"].split("/")[-1], "category": r["category"], "text": r["text"]}
        for r in pick(dograh, 2 if ROUND == 1 else 4, "id", 0, used)]
# a Dograh text must not duplicate a hard-sentence text
seen, final = set(), []
for s in sel:
    if s["text"] not in seen:
        seen.add(s["text"])
        final.append(s)
tot_a = tot_c = 0
for s in final:
    a, c = cost(s["text"])
    tot_a += a
    tot_c += c
print(len(final), "sentences;", sum(1 for s in final if s["src"].startswith("gradium")), "gradium,", sum(1 for s in final if s["src"].startswith("Dograh")), "dograh")
print("est credits: raw arm", round(tot_a), "| pipeline first attempt", round(tot_c), "| with ~35% repair overhead", round(tot_a + tot_c * 1.35))
json.dump(final, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=0)
for s in final:
    print(s["src"][:7], s["category"], "|", s["text"])
