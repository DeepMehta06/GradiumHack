"""Builds notebook/gradium_voice_verifier.ipynb by inlining src/gr_*.py (one cell per module) plus demo cells."""
import json, os, re

LIMIT = 7000
ORDER = ["gr_core", "gr_numwords", "gr_budget", "gr_audio", "gr_http", "gr_spoken", "gr_compare", "gr_extract", "gr_verbalize",
         "gr_align", "gr_repair", "gr_pipeline", "gr_ui", "gr_data", "gr_eval", "gr_demo"]
IMPORT = re.compile(r"^from gr_\w+ import (?:\([^)]*\)|[^\n]*(?:\\\n[^\n]*)*)\n", re.M)


def strip_imports(src: str) -> str:
    out, lines, i = [], src.split("\n"), 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("from gr_") and " import " in ln:
            if "(" in ln and ")" not in ln:
                while ")" not in lines[i]:
                    i += 1
            i += 1
            continue
        out.append(ln)
        i += 1
    return "\n".join(out)


def cell(kind, src):
    c = {"cell_type": kind, "metadata": {}, "source": src.splitlines(True)}
    if kind == "code":
        c.update({"outputs": [], "execution_count": None})
    return c


def modules_source():
    cells = []
    for m in ORDER:
        with open(f"src/{m}.py", encoding="utf-8") as f:
            src = strip_imports(f.read())
        src = src.replace("from __future__ import annotations\n", "")
        parts, cur = [], ""
        for blk in src.split("\n\n\n"):
            if cur and len((cur + blk).encode("utf-8")) > LIMIT:
                parts.append(cur)
                cur = ""
            cur += blk + "\n\n\n"
        parts.append(cur)
        for i, part in enumerate(parts):
            cells.append(("code", f"from __future__ import annotations\n# ===== {m} ({i + 1}/{len(parts)}) =====\n" + part.rstrip() + "\n"))
    return cells


INTRO = """# Gradium closed-loop spoken-document verifier
Reads precision-critical documents aloud with Gradium TTS, transcribes the audio with Gradium STT (unboosted), parses the transcript
without access to the expected values, and reports a status for every entity. Failing chunks are repaired within a bounded budget.
Speech is always produced by live Gradium calls; this notebook never ships pre-recorded audio."""
SETUP = """import os, getpass, sys
print(sys.version)
import importlib
for m in ("requests", "IPython", "ipywidgets", "numpy"):
    try:
        importlib.import_module(m); print(m, "ok")
    except Exception as e:
        print(m, "MISSING", e)
if not (os.environ.get("GRADIUM_API_KEY") or os.environ.get("GRADIUM_KEY")):
    os.environ["GRADIUM_API_KEY"] = getpass.getpass("Gradium API key (not echoed, not stored): ")
os.makedirs("runs", exist_ok=True); os.makedirs("artifacts", exist_ok=True)"""
CREDITS = """client = build_client("runs/ledger.jsonl", "nb", RunConfig(), auto_budget=True)
print(client.credits())
print("reserves:", client.guard.cfg["reserve_emergency"], client.guard.cfg["reserve_submission"], "caps:", client.guard.cfg["phase_caps"])"""
DEMO = '''DOC = """Invoice No: INV-2026-00457
Issue Date: 14/09/2026
Invoice total: ₹12,50,000
Amount paid: ₹10,000
Amount due: ₹12,40,000
Interest rate: 8.75%
Account No: 001234
Bill To: Priyanka Venkataraman"""
CFG = DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")
show_preview(DOC, CFG)'''
RUN = """rep = read_document(DOC, CFG, client=client, phase="scratch", verify=True, repair=True, run_dir="artifacts/demo")
show(rep)"""

CONTROLS = """# Zero-credit check of the comparison/alignment logic (no Gradium call). Detection is expected to be ~100% because the
# transcript is our own wording; this validates logic, not robustness to real STT noise.
vc = verifier_controls(generate("dev", 10, 1001), 0)
print("clean entities:", vc["clean_total"], "false alarms:", vc["clean_false_alarms"], "collateral flags:", vc["collateral_flags"])
for k, v in sorted(vc["detection"].items()):
    print(f"  {k:<16} {v['detected']}/{v['total']}")"""

BENCH = """# Live benchmark on a few dev records. Arms: A raw text, C verbalized (verify only), D verbalized + targeted repair
# (D reuses C's audio for attempt 1). Cost is roughly 1,200-1,500 credits per record. Change N to run more.
N = 3
bench_recs = generate("dev", 60, 1001)[:N]
before = client.credits()
arms = run_arms(bench_recs, client, "dev", "artifacts/bench", arms=("A", "C", "D"))
after = client.credits()
summ = summarize(arms)
print(f"{'arm':<4} {'entities':>8} {'verified':>9} {'pass':>7} {'credits':>8}")
for a, v in summ.items():
    print(f"{a:<4} {v['entities']:>8} {v['verified_pass']:>9} {v['pass_rate']:>7.1%} {v['credits']:>8}")
    print("     statuses:", v["status_counts"], "codes:", v["mismatch_codes"])
print("account credits before/after:", before.get("remaining_credits"), after.get("remaining_credits"))
print("NOTE: statuses are the verifier's own estimate; with this few records the differences are not statistically meaningful.")"""

FINDINGS = """
# Reproduce the candidate findings with live calls. Each input is spoken exactly as written (no verbalization, default Gradium
# settings), transcribed by Gradium STT, and judged by the answer-blind verifier. Sampling varies between calls, so a finding
# may or may not repeat on a given run: keep the session IDs of the run you cite.
FINDING_INPUTS = {
    "F1 Indian grouping": ("Opening balance: \\u20b91,13,498.33\\nClosing balance: \\u20b952,27,374", DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")),
    "F2 Dr/Cr": ("Debit: \\u20b91,000 Dr\\nCredit: \\u20b944,700 Cr", DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")),
    "F3 day-first date": ("Issue Date: 01/08/2027\\nDue Date: 11/08/2026", DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")),
}
findings = []
for name, (doc_text, fcfg) in FINDING_INPUTS.items():
    r = read_document(doc_text, fcfg, client=client, phase="scratch", verify=True, repair=False, verbalize_text=False, run_dir="artifacts/findings/" + name.split()[0])
    att = r.outcomes[0].attempts[0]
    ents = [(e.role, fmt(e.canonical), r.results[e.id].status.value, r.results[e.id].codes, [fmt(o) for o in r.results[e.id].observed]) for e in r.document.entities]
    findings.append({"finding": name, "input": doc_text, "spoken_text": att.text, "stt_transcript": att.transcript,
                     "tts_session": att.tts_session, "stt_session": att.stt_session, "entities": ents})
    print("=" * 70); print(name); print("input      :", doc_text.replace("\\n", " | ")); print("STT heard  :", att.transcript)
    print("sessions   : tts", att.tts_session, "| stt", att.stt_session)
    for role, exp, st_, codes, obs in ents:
        print(f"  {role:<18} expected {exp:<22} heard {obs} -> {st_} {codes}")
    _play(att.audio, name, "artifacts/audio/" + name.split()[0] + ".wav")
import json as _json
with open("runs/findings.json", "w", encoding="utf-8") as _f:
    _json.dump(findings, _f, ensure_ascii=False, indent=1, default=str)
print("saved runs/findings.json")"""

SEALED = """# Integrity check only: regenerate the sealed test split from its seed and compare its hash. Contents are not printed or used.
import hashlib as _h
_sealed = _h.sha256(to_jsonl(generate("test", 60, 3003)).encode("utf-8")).hexdigest()
print("sealed test hash prefix:", _sealed[:16], "| expected e750219e6eaf750a | match:", _sealed.startswith("e750219e6eaf750a"))"""


def main():
    cells = [cell("markdown", INTRO), cell("code", SETUP)]
    for k, s in modules_source():
        cells.append(cell(k, s))
    cells += [cell("markdown", "## Run"), cell("code", CREDITS), cell("code", DEMO), cell("code", RUN),
              cell("markdown", "## Verifier controls (zero credits)"), cell("code", CONTROLS),
              cell("markdown", "## Dev benchmark (live, ~4,000 credits for N=3)"), cell("code", BENCH),
              cell("markdown", "## Findings reproduction (live, a few hundred credits)"), cell("code", FINDINGS),
              cell("markdown", "## Sealed-test integrity"), cell("code", SEALED)]
    nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
    os.makedirs("notebook", exist_ok=True)
    with open("notebook/gradium_voice_verifier.ipynb", "w", encoding="utf-8") as f:
        json.dump(nb, f, ensure_ascii=False, separators=(",", ":"))
    single = "from __future__ import annotations\n" + "\n\n".join(c["source"] if isinstance(c["source"], str) else "".join(c["source"]) for c in cells if c["cell_type"] == "code" and "".join(c["source"]).startswith("from __future__"))
    single = single.replace("from __future__ import annotations\n# =====", "# =====")
    single = single.replace("from __future__ import annotations\n", "", 0)
    with open("notebook/gradium_verifier.py", "w", encoding="utf-8") as f:
        f.write(single)
    print("cells", len(cells), "max cell bytes", max(len("".join(c["source"]).encode()) for c in cells))


main()
