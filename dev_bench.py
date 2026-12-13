import json, sys
from gr_core import RunConfig, canonical_json
from gr_data import generate
from gr_eval import run_arms, summarize, entity_outcomes, bootstrap_diff, audit_sheet
from gr_pipeline import build_client

N = int(sys.argv[1]) if len(sys.argv) > 1 else 6
recs = generate("dev", 60, 1001)[:N]
client = build_client("runs/devbench_ledger.jsonl", "devbench1", RunConfig())
arms = run_arms(recs, client, "dev", "artifacts/devbench1")
s = summarize(arms)
rows = {a: [x for r, rep in items for x in entity_outcomes(r, rep)] for a, items in arms.items()}
print(json.dumps(s, indent=1))
for a in ("B", "C", "D", "D-RETRY"):
    print("A ->", a, bootstrap_diff(rows["A"], rows[a]))
print("C -> D", bootstrap_diff(rows["C"], rows["D"]))
print("C -> D-RETRY", bootstrap_diff(rows["C"], rows["D-RETRY"]))
audit_sheet(arms, "artifacts/devbench1/audit", 30, 7)
with open("artifacts/devbench1/summary.json", "w") as f:
    f.write(canonical_json({"summary": s}))
print("ledger", client.ledger.summary())
