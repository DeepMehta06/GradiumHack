"""Blinded audit sheet from saved real runs. The sheet shows masked id, clip, label and type only (no expected value, arm or status)."""
import csv, json, os, random, shutil, sys

SRC = {"A": "artifacts/devbench2", "B": "artifacts/devbench2", "C": "artifacts/devbench1", "D": "artifacts/devbench2"}
N = int(sys.argv[1]) if len(sys.argv) > 1 else 40
out = "artifacts/audit1"
os.makedirs(out, exist_ok=True)
pool = []
for arm, base in SRC.items():
    for rec in sorted(os.listdir(base)):
        d = os.path.join(base, rec, arm)
        if not os.path.isfile(os.path.join(d, "report.json")):
            continue
        rep = json.load(open(os.path.join(d, "report.json"), encoding="utf-8"))
        for c in rep["chunks"]:
            sel = next((a for a in c["attempts"] if a["selected"]), None)
            if sel is None:
                continue
            wav = os.path.join(d, f"{c['id']}.a{sel['n']}.wav")
            if not os.path.isfile(wav):
                continue
            ids = set(sel["statuses"])
            for e in rep["entities"]:
                if e["id"] in ids and e["type"] in ("money", "date", "percent", "ident", "time"):
                    pool.append((arm, rec, c["id"], sel["n"], wav, e))
rng = random.Random(11)
rng.shuffle(pool)
sheet, key = [], []
for arm, rec, cid, n, wav, e in pool[:N]:
    mid = f"AUD{rng.randrange(10**6):06d}"
    shutil.copyfile(wav, os.path.join(out, mid + ".wav"))
    sheet.append({"masked_id": mid, "clip": mid + ".wav", "entity_label": e["role"].replace("_", " "), "entity_type": e["type"], "heard_value": ""})
    key.append({"masked_id": mid, "arm": arm, "record": rec, "chunk": cid, "attempt": n, "entity_id": e["id"], "expected": e["expected"], "verifier_status": e["status"]})
with open(os.path.join(out, "audit_sheet.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(sheet[0]))
    w.writeheader(); w.writerows(sheet)
with open(os.path.join(out, "audit_key.json"), "w", encoding="utf-8") as f:
    json.dump(key, f, indent=1)
print(len(sheet), "clips; pool", len(pool))
