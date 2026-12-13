"""Summarise artifacts/hardlive/rows.jsonl: per-arm pass rates, paired bootstrap differences, per-category rates and failure examples."""
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
from gr_eval import bootstrap_diff  # noqa: E402

PASS = {"VERIFIED", "CORRECTED_AND_VERIFIED"}
rows = [json.loads(l) for l in open("artifacts/hardlive/rows.jsonl", encoding="utf-8")]
arms = ["A", "B", "C", "D", "D-RETRY"]
per = {a: [x for r in rows for x in r["arms"][a]["rows"]] for a in arms}
print("records", len(rows), "entities", len(per["A"]))
for a in arms:
    c = Counter(x["status"] for x in per[a])
    n = len(per[a])
    ok = sum(c[k] for k in PASS)
    cr = sum(r["arms"][a]["credits"] for r in rows)
    print(f"{a:8s} pass {ok}/{n} = {ok / n:.3f}  credits {cr}  statuses {dict(c)}")
for x, y in (("A", "B"), ("A", "C"), ("A", "D"), ("B", "D"), ("C", "D"), ("D", "D-RETRY"), ("A", "D-RETRY")):
    print(x, "->", y, bootstrap_diff(per[x], per[y]))
cat = defaultdict(lambda: defaultdict(lambda: [0, 0]))
for r in rows:
    for a in arms:
        for x in r["arms"][a]["rows"]:
            cat[r["category"]][a][1] += 1
            cat[r["category"]][a][0] += x["status"] in PASS
print("per category (pass/n) A | C | D")
for c, v in sorted(cat.items()):
    print(f"  {c:16s}", " | ".join(f"{v[a][0]}/{v[a][1]}" for a in ("A", "C", "D")))
print("non-passing in arm A (genuine STT-estimated failures candidates):")
for r in rows:
    for x in r["arms"]["A"]["rows"]:
        if x["status"] not in PASS:
            print("  ", r["rec"], "|", r["text"], "|", x["status"], x.get("codes"), "| sessions", r["arms"]["A"]["sessions"])
