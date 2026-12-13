"""Budgeted, resumable LIVE arm comparison on English Gradium hard sentences (dev split). Exploratory local run, spend capped.

Expected values come from this project's own extractor applied to the written sentence (the dataset has no gold), so extraction misses
cannot be counted here; correctness of the speech is estimated by the project's own verifier, not by a human listener.
"""
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
import gr_bench as B  # noqa: E402
from gr_core import DocumentConfig, EntityType, Interp, RunConfig  # noqa: E402
from gr_data import GoldEntity, Record  # noqa: E402
from gr_eval import entity_outcomes, run_arms  # noqa: E402
from gr_extract import extract  # noqa: E402
from gr_pipeline import build_client  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 36
CAP = int(sys.argv[2]) if len(sys.argv) > 2 else 12000
OUT = "artifacts/hardlive"
RES = os.path.join(OUT, "rows.jsonl")
CFG = DocumentConfig(default_currency="USD")
ARMS = ("A", "B", "C", "D", "D-RETRY")


def sample():
    by_cat = defaultdict(list)
    for r in B.load("gradium_hard", ("dev",)):
        if r["lang"] != "en":
            continue
        doc = extract(r["text"], CFG)
        ents = [e for e in doc.entities if e.canonical is not None and e.interp != Interp.AMBIGUOUS and e.type != EntityType.NAME]
        if ents:
            by_cat[r["category"]].append((r, doc, ents))
    picked, i = [], 0
    cats = sorted(by_cat)
    while len(picked) < N and any(by_cat[c] for c in cats):
        c = cats[i % len(cats)]
        i += 1
        if by_cat[c]:
            picked.append(by_cat[c].pop(0))
    return picked


def main():
    os.makedirs(OUT, exist_ok=True)
    done = set()
    if os.path.exists(RES):
        done = {json.loads(l)["rec"] for l in open(RES, encoding="utf-8")}
    client = build_client(os.path.join(OUT, "ledger.jsonl"), "hardlive", RunConfig(), auto_budget=True)
    client.guard.cfg["phase_caps"]["dev"] = CAP
    start_spent = client.ledger.spent("dev")
    for r, doc, ents in sample():
        if r["id"] in done:
            continue
        if client.ledger.spent("dev") - start_spent > CAP - 400:
            print("stopping: spend limit reached")
            break
        gold = [GoldEntity(e.role, e.type, e.canonical, e.surface, e.critical, e.span) for e in ents]
        rec = Record(r["id"].replace(":", "_"), "dev", r["category"], r["text"], CFG, gold)
        arms = run_arms([rec], client, "dev", os.path.join(OUT, "runs"), ARMS)
        row = {"rec": r["id"], "category": r["category"], "text": r["text"], "arms": {}}
        for a, items in arms.items():
            _, rep = items[0]
            sel = [(at.tts_session, at.stt_session, at.transcript) for o in rep.outcomes for at in o.attempts if at.selected]
            row["arms"][a] = {"rows": entity_outcomes(rec, rep), "credits": rep.credits, "sessions": sel}
        with open(RES, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        print(r["id"], {a: row["arms"][a]["credits"] for a in row["arms"]}, "spent", client.ledger.spent("dev") - start_spent, flush=True)
    print("ledger", client.ledger.summary())


if __name__ == "__main__":
    main()
