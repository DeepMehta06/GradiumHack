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


SECTIONS = [
    ("markdown", """# Gradium closed-loop spoken-document verifier

Reads precision-critical documents (invoices, statements, bookings) aloud with **live Gradium TTS**, transcribes the audio with **live Gradium STT** (unboosted), parses the transcript *without access to the expected values*, aligns it field by field, and reports one status per entity. Failing chunks are repaired within a bounded budget. No pre-recorded audio is ever used.

**Run order:** run the cells top to bottom. The environment cell and the implementation cells cost no credits; sections 1-4 cost no credits; sections 5-8 call Gradium and say so in their headings. Do not paste an API key into any cell: the notebook supplies it from the environment.

**Status meanings:** VERIFIED, CORRECTED_AND_VERIFIED, MISMATCH, AMBIGUOUS, UNVERIFIABLE, UNRESOLVED, NEEDS_HUMAN_REVIEW. All statuses are the verifier's own estimate from an STT transcript, not a human listening check."""),
    ("code", SETUP),
    ("markdown", """## Implementation
Every module of the verifier is defined in the cells below, in dependency order: core types, number-word tables, budget guard, audio helpers, Gradium HTTP client, answer-blind spoken-form parser, entity comparison, extractor and chunk planner, verbalizer, field-aware aligner, repair engine, pipeline, report UI, synthetic data, evaluation, and the one-call entry points used in the sections that follow. Run them once per session; nothing in them calls Gradium."""),
    ("@modules", None),
    ("markdown", """## 1. Setup (no credits)
Opens a budget-guarded Gradium client. The API key comes from the environment and is never printed. Reserves and per-phase caps are scaled to the live balance, and each account is budgeted on its own."""),
    ("code", """os.makedirs("runs", exist_ok=True); os.makedirs("artifacts", exist_ok=True)
client = build_client("runs/ledger.jsonl", "nb", RunConfig(), auto_budget=True)
bal = client.credits()
print("credits remaining:", bal["remaining_credits"], "of", bal["allocated_credits"])
print("reserves:", client.guard.cfg["reserve_emergency"], client.guard.cfg["reserve_submission"], "phase caps:", client.guard.cfg["phase_caps"])"""),
    ("markdown", """## 2. Offline self-test (no credits)
Seventeen regression cases, each encoding a defect found by a public benchmark: silent decimal-comma misreads, currency codes inside words, quantity rows read as totals, `Cr` ambiguity, version numbers read as dates, truncated ids, half-ranges, clock-word times, and three upstream-fault cases (None transcript, empty transcript, raised exception). The fault cases use a labelled mock voice; no Gradium call is made."""),
    ("code", """r_self = selftest()
assert all(r_self.values()), 'offline self-test failed'"""),
    ("markdown", """## 3. Verifier controls and sealed-split integrity (no credits)
Injects eight classes of error (digit change, transposition, magnitude, sign flip, Dr/Cr swap, dd/mm swap, paise drop, leading zero) into the verbalized text and checks that each is detected without flagging clean entities. Detection near 100% is expected because the transcript is our own wording: this validates the comparison logic, not robustness to real STT noise. The sealed test split is regenerated only to compare its hash; its contents are never printed or used."""),
    ("code", """vc = controls(10)
assert not vc["problems"] and vc["clean_false_alarms"] == 0 and vc["collateral_flags"] == 0, vc["problems"]
print("sealed split integrity:"); sealed_ok = sealed_check()"""),
    ("markdown", """## 4. Contest passages: what is checked and what is not (no credits)
Runs the extractor over the 30 provided passages. 'Abstained' entities are recognised but deliberately not judged (ambiguous reading), and 'not checked' counts digit tokens that no supported entity type covers. Both are reported, never hidden."""),
    ("code", """P, C = load_contest_files()
coverage = passage_coverage(P)"""),
    ("markdown", """## 5. Demo document (preview costs nothing; the read costs credits)
The preview shows which values will be checked. The next cell reads the document aloud with live Gradium TTS, transcribes it with live Gradium STT, verifies each entity and repairs failing chunks within the budget."""),
    ("code", "show_preview(DEMO_DOC, INR_CFG)"),
    ("code", """rep = read_document(DEMO_DOC, INR_CFG, client=client, phase="scratch", verify=True, repair=True, run_dir="artifacts/demo")
show(rep)"""),
    ("markdown", """## 6. Live: contest passages (costs credits)
Reads four of the provided passages (a booking, a mixed document and two invoices) with verification and bounded repair. Every attempt's TTS and STT session IDs are printed so any result can be traced."""),
    ("code", "PR = run_passages(client, P)"),
    ("markdown", """## 7. Live: arm comparison on development records (costs credits)
A = raw text, C = verbalized and verified only, D = verbalized with targeted repair (reuses C's first audio). Three development records only, so differences are not statistically meaningful here. Statuses are the verifier's own estimate, not a human listening check."""),
    ("code", "bench_out = bench(client, 3)"),
    ("markdown", """## 8. Live: candidate findings (costs credits)
Speaks each input exactly as written with default Gradium settings, transcribes it, and verifies it. Sampling varies between calls, so a finding may not repeat: cite the session IDs of the run you submit, and confirm each one by listening to the saved clip before filing."""),
    ("code", "found = findings(client)"),
    ("markdown", """## Known limits
- Claims are verifier-estimated from an STT transcript; they are not human-audited.
- Checked: dates, times, money, percentages, labelled identifiers, phone numbers, bare numbers and arithmetic operators. Not checked, and listed per document: unit words, ordinals, fractions, ISBNs, URLs, versions, ranges, legal citations; names only pass when every token is heard.
- Decimal-comma and foreign number formats abstain instead of being interpreted.
- Gradium STT writes 24-hour times as digit runs (for example 1700) and sometimes puts a comma inside a decimal (77.1,169); these are flagged or sent to review, never certified.
- Colloquial pair readings ("fourteen ninety five dollars") and 3-digit time runs ("at 704") go to human review even when the audio may be right.
- Non-English documents are only partly covered."""),
]


HARD_MD = """## 9. Live: hardest held-out sentences from Hugging Face (costs credits)
Sixty-five English sentences from the **held-out** splits of two public datasets, never used while building or tuning this verifier:
[gradium/tts-hard-sentences-202610](https://huggingface.co/datasets/gradium/tts-hard-sentences-202610) (CC-BY-4.0, 3 per category) and the
written texts of [DograhAI-hq/tts-verbalization-audio](https://huggingface.co/datasets/DograhAI-hq/tts-verbalization-audio) (CC-BY-4.0, 2 per covered category).
The selection rule was fixed before any live call: per category, the sentences with the most checkable values, ties broken by id.
Each sentence is read twice with live Gradium TTS and transcribed with live Gradium STT: **A** = the raw text as written, **D** = this verifier's
verbalization with targeted repair. Expected values come from this project's own extractor (the datasets have no gold), so a pass means
"the verifier heard the written value", estimated from the STT transcript, not a human listening check. The run is resumable: each run cell stops before the notebook's 5-minute limit and the next one continues; the last cell prints the table."""

HARD_CODE = '''import json as _json, os as _os
HARD_SET = [
@ROWS@
]
HARD_CAP = 15000          # credits this section may spend
HARD_LOG = "runs/hard_live.jsonl"
HCFG = DocumentConfig(default_currency="USD")


def _hard_one(client, src, rid, cat, text, log, arm_set=("A", "C", "D")):
    """Read one sentence in each arm and append its row to the log."""
    doc = extract(text, HCFG)
    ents = [e for e in doc.entities if e.canonical is not None and e.interp != Interp.AMBIGUOUS and e.type != EntityType.NAME]
    rec = Record(rid.replace(":", "_"), "heldout", cat, text, HCFG,
                 [GoldEntity(e.role, e.type, e.canonical, e.surface, e.critical, e.span) for e in ents])
    arms = run_arms([rec], client, "dev", "artifacts/hard/" + rec.id, arms=arm_set)
    row = {"id": rid, "src": src, "category": cat, "text": text, "arms": {}}
    for a, items in arms.items():
        _r, rep = items[0]
        att = [t for o in rep.outcomes for t in o.attempts if t.selected]
        row["arms"][a] = {"rows": entity_outcomes(rec, rep), "credits": rep.credits,
                          "heard": " | ".join(t.transcript for t in att), "sessions": [(t.tts_session, t.stt_session) for t in att]}
    with open(log, "a", encoding="utf-8") as f:
        f.write(_json.dumps(row, ensure_ascii=False, default=str) + "\\n")


def run_hard(client, cap=HARD_CAP, time_limit=230, hard_set=None, log=None, arm_set=("A", "C", "D")):
    """Resumable: finished sentences are kept in the log. Each call stops before the notebook's 5-minute cell limit.

    Each sentence runs in a short-lived forked child process: memory used by the HTTP/audio layer grows by ~14 MB per sentence in
    this notebook (measured: 43 MB -> 369 MB over 23 sentences, 1 GiB limit), and only a process exit returns it."""
    import multiprocessing as _mp, time as _time
    hard_set, log = hard_set or HARD_SET, log or HARD_LOG
    ctx = _mp.get_context("fork") if "fork" in _mp.get_all_start_methods() else None
    t0 = _time.time()

    def load():
        d = {}
        if _os.path.exists(log):
            for line in open(log, encoding="utf-8"):
                r = _json.loads(line); d[r["id"]] = r
        return d
    done = load()
    for src, rid, cat, text in hard_set:
        if rid in done:
            continue
        if sum(a["credits"] for r in done.values() for a in r["arms"].values()) > cap - 400:
            print("credit limit for this section reached"); break
        if time_limit == 0 or _time.time() - t0 > time_limit:
            if time_limit:
                print(f"{len(done)}/{len(hard_set)} done; time budget for this cell used, the next cell continues")
            break
        try:
            if ctx is not None:
                p = ctx.Process(target=_hard_one, args=(client, src, rid, cat, text, log, arm_set))
                p.start(); p.join()
                if p.exitcode != 0:
                    raise RuntimeError(f"worker exit code {p.exitcode}")
            else:
                _hard_one(client, src, rid, cat, text, log, arm_set)
        except Exception as exc:
            print("stopped:", rid, type(exc).__name__, exc); break
        done = load()
        if rid not in done:
            print("stopped:", rid, "no result written"); break
        row = done[rid]
        spent = sum(a["credits"] for r in done.values() for a in r["arms"].values())
        print(f"{len(done):>2}/{len(hard_set)} {cat:<24} A {_passes(row, 'A')}  D {_passes(row, 'D')}  credits {spent}")
    return [done[r[1]] for r in hard_set if r[1] in done]


def _passes(row, arm):
    rs = row["arms"][arm]["rows"]
    return f"{sum(x['status'] in ('VERIFIED', 'CORRECTED_AND_VERIFIED') for x in rs)}/{len(rs)}"


def report_hard(results, strata=None):
    from collections import defaultdict
    cat = defaultdict(lambda: {"A": [0, 0], "D": [0, 0]})
    for row in results:
        for a in ("A", "D"):
            for x in row["arms"][a]["rows"]:
                cat[row["category"]][a][0] += x["status"] in ("VERIFIED", "CORRECTED_AND_VERIFIED")
                cat[row["category"]][a][1] += 1
    print(f"{'category':<26} {'raw A':>9} {'pipeline D':>11}")
    tot = {"A": [0, 0], "D": [0, 0]}
    for c in sorted(cat):
        for a in ("A", "D"):
            tot[a][0] += cat[c][a][0]; tot[a][1] += cat[c][a][1]
        print(f"{c:<26} {cat[c]['A'][0]:>4}/{cat[c]['A'][1]:<4} {cat[c]['D'][0]:>5}/{cat[c]['D'][1]:<4}")
    for a in ("A", "D"):
        print(f"arm {a}: {tot[a][0]}/{tot[a][1]} values verified ({tot[a][0] / max(tot[a][1], 1):.1%})")
    ra = [x for row in results for x in row["arms"]["A"]["rows"]]
    rd = [x for row in results for x in row["arms"]["D"]["rows"]]
    if ra:
        print("paired bootstrap A -> D (per sentence):", bootstrap_diff(ra, rd))
    for name in sorted(set((strata or {}).values())):
        sub = [r for r in results if strata.get(r["id"]) == name]
        for a in ("A", "D"):
            xs = [x for r in sub for x in r["arms"][a]["rows"]]
            ok = sum(x["status"] in ("VERIFIED", "CORRECTED_AND_VERIFIED") for x in xs)
            print(f"stratum {name:<8} arm {a}: {ok}/{len(xs)} ({ok / max(len(xs), 1):.1%})")
    print("credits: A", sum(r["arms"]["A"]["credits"] for r in results), "| pipeline", sum(v["credits"] for r in results for k, v in r["arms"].items() if k != "A"))
    print("\\nRaw Gradium readings the verifier flagged (finding candidates; confirm by listening to artifacts/hard/<id>/A):")
    for row in results:
        bad = [x for x in row["arms"]["A"]["rows"] if x["status"] not in ("VERIFIED", "CORRECTED_AND_VERIFIED")]
        if bad:
            s = row["arms"]["A"]["sessions"]
            print(f"- [{row['category']}] {row['text']}\\n    heard: {row['arms']['A']['heard']}\\n    "
                  f"{[(x['type'], x['status'], x.get('codes')) for x in bad]}  tts/stt {s}")
    print("\\nPipeline (D) values not verified:")
    for row in results:
        bad = [x for x in row["arms"]["D"]["rows"] if x["status"] not in ("VERIFIED", "CORRECTED_AND_VERIFIED")]
        if bad:
            print(f"- [{row['category']}] {row['text']}\\n    heard: {row['arms']['D']['heard']}\\n    "
                  f"{[(x['type'], x['status'], x.get('codes')) for x in bad]}  tts/stt {row['arms']['D']['sessions']}")
'''


HARD2_MD = """## 10. Live: second, fresh held-out round (costs credits)
Fifty-five more English held-out sentences, chosen by the same rule (next in rank, no sentence from section 9) and fixed **before** the
17 Dec changes were measured live. Those changes came from section 9 and from a dev-split probe of how Gradium carries long decimals:
numbers get repair styles WORDS -> SPELLED -> DIGITS, times get a cue-word style, and transcripts with impossible digit grouping go to review.
Same two arms (A raw, D verbalized with repair); same caveats. Resumable cells under the 5-minute limit; the last cell prints the table."""


def hard_section2():
    with open("benchdata/hard_live_selection_r2.json", encoding="utf-8") as f:
        sel = json.load(f)
    rows = ",\n".join("    " + json.dumps([s["src"].split("/")[0], s["id"], s["category"], s["text"]], ensure_ascii=False) for s in sel)
    define = "HARD_SET2 = [\n" + rows + "\n]\nHARD_LOG2 = \"runs/hard_live_r2.jsonl\"\nHARD_CAP2 = 9500"
    run = ("# Continue round 2 (stops itself before the 5-minute cell limit; does nothing once all sentences are done)\n"
           "hard_results2 = run_hard(client, cap=HARD_CAP2, hard_set=HARD_SET2, log=HARD_LOG2)")
    return ([("markdown", HARD2_MD), ("code", define)] + [("code", run)] * 4
            + [("code", "report_hard(run_hard(client, cap=HARD_CAP2, time_limit=0, hard_set=HARD_SET2, log=HARD_LOG2))")])


HARD3_MD = """## 11. Live: third round, the largest (costs credits)
116 English sentences fixed on 18 Dec **before** the round-3 changes: every remaining held-out sentence with a checkable value (the
held-out pool is then used up), plus the **val** split, never sent to Gradium before (it was used only for zero-credit text checks), 4 per
category. Changes since section 10, all from the section-10 failure and dev reasoning: a last-resort SPELLED style for money when STT garbles
the digit grouping ('$4,4,789.85' for $4,004,789.85), a fourth repair attempt, and two raw-form readings ('4.2 million U.S. dollars',
'2.3b dollars'). Arms A (raw) and D (pipeline); results are reported per stratum and together."""


def hard_section3():
    with open("benchdata/hard_live_selection_r3.json", encoding="utf-8") as f:
        sel = json.load(f)
    rows = ",\n".join("    " + json.dumps([s["src"].split("/")[0], s["id"], s["category"], s["text"]], ensure_ascii=False) for s in sel)
    strata = json.dumps({s["id"]: s["stratum"] for s in sel}, ensure_ascii=False)
    define = ("HARD_SET3 = [\n" + rows + "\n]\nSTRATA3 = " + strata + "\nHARD_LOG3 = \"runs/hard_live_r3.jsonl\"\nHARD_CAP3 = 22000\n"
              "ARMS3 = (\"A\", \"C\", \"D\")  # C is D's first attempt, reused by D at no extra cost")
    run = ("# Continue round 3 (stops itself before the 5-minute cell limit; does nothing once all sentences are done)\n"
           "hard_results3 = run_hard(client, cap=HARD_CAP3, hard_set=HARD_SET3, log=HARD_LOG3, arm_set=ARMS3)")
    return ([("markdown", HARD3_MD), ("code", define)] + [("code", run)] * 10
            + [("code", "report_hard(run_hard(client, cap=HARD_CAP3, time_limit=0, hard_set=HARD_SET3, log=HARD_LOG3, arm_set=ARMS3), STRATA3)")])


def hard_section():
    """Section 9: live test on the pre-registered held-out hard sentences (benchdata/hard_live_selection.json)."""
    with open("benchdata/hard_live_selection.json", encoding="utf-8") as f:
        sel = json.load(f)
    rows = ",\n".join("    " + json.dumps([s["src"].split("/")[0], s["id"], s["category"], s["text"]], ensure_ascii=False) for s in sel)
    run = ("# Continue the run (stops itself before the 5-minute cell limit; does nothing once all sentences are done)\n"
           "hard_results = run_hard(client)")
    return ([("markdown", HARD_MD), ("code", HARD_CODE.replace("@ROWS@", rows))] + [("code", run)] * 4
            + [("code", "report_hard(run_hard(client, time_limit=0))")])


def main():
    cells = []
    for kind, body in SECTIONS:
        if kind == "markdown" and body.startswith("## Known limits"):
            cells += [cell(k, s) for k, s in hard_section()]
            cells += [cell(k, s) for k, s in hard_section2()]
            cells += [cell(k, s) for k, s in hard_section3()]
        if kind == "@modules":
            cells += [cell(k, s) for k, s in modules_source()]
        else:
            cells.append(cell(kind, body))
    nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}, "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
    os.makedirs("notebook", exist_ok=True)
    with open("notebook/cells.json", "w", encoding="utf-8") as f:
        json.dump([{"type": c["cell_type"], "source": "".join(c["source"])} for c in cells], f, ensure_ascii=False)
    with open("notebook/gradium_voice_verifier.ipynb", "w", encoding="utf-8") as f:
        json.dump(nb, f, ensure_ascii=False, separators=(",", ":"))
    single = "from __future__ import annotations\n" + "\n\n".join(c["source"] if isinstance(c["source"], str) else "".join(c["source"]) for c in cells if c["cell_type"] == "code" and "".join(c["source"]).startswith("from __future__"))
    single = single.replace("from __future__ import annotations\n# =====", "# =====")
    single = single.replace("from __future__ import annotations\n", "", 0)
    with open("notebook/gradium_verifier.py", "w", encoding="utf-8") as f:
        f.write(single)
    print("cells", len(cells), "max cell bytes", max(len("".join(c["source"]).encode()) for c in cells))


main()
