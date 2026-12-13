"""Zero-credit replay of the saved live transcripts (arms A, B, C, first attempt) of artifacts/hardlive through the CURRENT verifier.

Post-hoc by construction: the verifier changed after the live run, so these numbers are reported separately from the live ones.
"""
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
from gr_core import DocumentConfig, EntityType, Interp  # noqa: E402
from gr_eval import bootstrap_diff  # noqa: E402
from gr_extract import extract, plan_chunks  # noqa: E402
from gr_repair import RepairEngine  # noqa: E402

CFG = DocumentConfig(default_currency="USD")
rows = [json.loads(l) for l in open("artifacts/hardlive/rows.jsonl", encoding="utf-8")]
out = {a: [] for a in "ABC"}
for r in rows:
    d = extract(r["text"], CFG)
    chunks = plan_chunks(d)
    for arm in "ABC":
        rep = json.load(open(f"artifacts/hardlive/runs/{r['rec'].replace(':', '_')}/{arm}/report.json", encoding="utf-8"))
        eng = RepairEngine(None, CFG)
        res = {}
        for ch, c in zip(chunks, rep["chunks"]):
            results, _ = eng._verify(ch, c["attempts"][0]["transcript"])
            res.update({x.entity_id: x for x in results})
        for e in d.entities:
            if e.canonical is None or e.interp == Interp.AMBIGUOUS or e.type == EntityType.NAME:
                continue
            x = res[e.id]
            out[arm].append({"rec": r["rec"], "role": e.role, "status": x.status.value, "codes": x.codes, "text": r["text"]})
for arm in "ABC":
    c = Counter(x["status"] for x in out[arm])
    n = len(out[arm])
    print(arm, n, dict(c), "pass", round(c["VERIFIED"] / n, 3))
for a in ("B", "C"):
    print("A ->", a, bootstrap_diff(out["A"], out[a]))
for arm in "AC":
    for x in out[arm]:
        if x["status"] != "VERIFIED":
            print(arm, x["rec"], "|", x["text"], "|", x["status"], x["codes"])
