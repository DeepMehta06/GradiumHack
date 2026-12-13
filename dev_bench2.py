import json, sys
from gr_core import RunConfig, canonical_json
from gr_data import generate
from gr_eval import run_arms, summarize, entity_outcomes, bootstrap_diff, audit_sheet
from gr_pipeline import build_client

N = 6
recs = generate("dev", 60, 1001)[:N]
client = build_client("runs/devbench2_ledger.jsonl", "devbench2", RunConfig())
arms = run_arms(recs, client, "dev", "artifacts/devbench2", c_cache_dir="artifacts/devbench1")
s = summarize(arms)
rows = {a: [x for r, rep in items for x in entity_outcomes(r, rep)] for a, items in arms.items()}
print(json.dumps(s, indent=1))
for a in ("B", "D", "D-RETRY"):
    print("A ->", a, bootstrap_diff(rows["A"], rows[a]))
print("C -> D", bootstrap_diff(rows["C"], rows["D"]))
with open("artifacts/devbench2/summary.json", "w") as f:
    f.write(canonical_json({"summary": s}))
print("ledger", client.ledger.summary())
