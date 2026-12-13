import json, sys
from gr_core import DocumentConfig, RunConfig
from gr_pipeline import read_document, build_client

DOC = """Invoice No: INV-2026-00457
Issue Date: 14/09/2026
Invoice total: ₹12,50,000
Amount paid: ₹10,000
Amount due: ₹12,40,000
Interest rate: 8.75%
Account No: 001234
Bill To: Priyanka Venkataraman"""
CFG = DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")
rc = RunConfig()
client = build_client("runs/slice_ledger.jsonl", "slice1", rc)
rep = read_document(DOC, CFG, client=client, phase="dev", run_cfg=rc, run_dir="artifacts/slice1")
d = rep.to_dict()
print("counts", d["counts"], "credits", d["credits"], "audio_s", round(d["audio_s"], 1), "wall_s", round(d["wall_s"], 1))
for c in d["chunks"]:
    print("CHUNK", c["id"], c["stop"])
    for a in c["attempts"]:
        print(" attempt", a["n"], "tts", a["tts_session"], "stt", a["stt_session"], "temp", a["temp"], "selected", a["selected"])
        print("  text:", a["text"])
        print("  stt :", a["transcript"])
for e in d["entities"]:
    print(f'{e["role"]:<16} {e["status"]:<24} {e["codes"]} obs={e["observed"]}')
