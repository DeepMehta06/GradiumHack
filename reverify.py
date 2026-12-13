import json, sys
from collections import Counter
from gr_data import generate
from gr_extract import extract, plan_chunks
from gr_core import EntityType, Status
from gr_repair import RepairEngine
from gr_eval import bootstrap_diff

bases = {"A": "artifacts/devbench2", "B": "artifacts/devbench2", "C": "artifacts/devbench1"}
N = int(sys.argv[1])
recs = generate("dev", 60, 1001)[:N]
rows = {}
mism = {}
for arm in ("A", "B", "C"):
    rows[arm], mism[arm] = [], Counter()
    for r in recs:
        rep = json.load(open(f"{bases[arm]}/{r.id}/{arm}/report.json", encoding="utf-8"))
        d = extract(r.text, r.config)
        chunks = plan_chunks(d)
        eng = RepairEngine(None, r.config)
        res = {}
        for ch, c in zip(chunks, rep["chunks"]):
            results, _ = eng._verify(ch, c["attempts"][0]["transcript"])
            for x in results:
                res[x.entity_id] = x
        for ge in r.gold:
            if ge.type == EntityType.NAME:
                continue
            hit = next((e for e in d.entities if e.span[0] < ge.span[1] and ge.span[0] < e.span[1]), None)
            st = res[hit.id].status.value if hit else "EXTRACTION_MISSED"
            rows[arm].append({"rec": r.id, "role": ge.role, "status": st, "codes": res[hit.id].codes if hit else []})
            if st in ("MISMATCH", "NEEDS_HUMAN_REVIEW"):
                for c in res[hit.id].codes:
                    mism[arm][c] += 1
    c = Counter(x["status"] for x in rows[arm])
    n = len(rows[arm])
    print(arm, n, dict(c), "pass", round(c["VERIFIED"] / n, 3), dict(mism[arm]))
for a in ("B", "C"):
    print("A->", a, bootstrap_diff(rows["A"], rows[a]))
for r in rows["A"] + rows["B"] + rows["C"]:
    pass
for arm in ("A", "B", "C"):
    for x in rows[arm]:
        if x["status"] != "VERIFIED":
            print(arm, x["rec"], x["role"], x["status"], x["codes"])
