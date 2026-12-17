"""One-call notebook entry points: offline self-test, verifier controls, contest-passage coverage and live runs, dev benchmark, findings reproduction, sealed-hash check."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os

from gr_audio import tone_wav
from gr_core import DocumentConfig, EntityType, Interp, RunConfig, Status
from gr_data import generate, to_jsonl
from gr_eval import bootstrap_diff, entity_outcomes, run_arms, summarize, verifier_controls
from gr_extract import extract, plan_chunks, uncovered_tokens
from gr_pipeline import read_document
from gr_repair import RepairEngine
from gr_spoken import parse_spoken
from gr_ui import _play, fmt, show, show_preview
from gr_verbalize import render_chunk, verbalize

INR_CFG = DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")
FINDING_INPUTS = {
    "F1 Indian grouping": "Opening balance: \u20b91,13,498.33\nClosing balance: \u20b952,27,374",
    "F2 Dr/Cr": "Debit: \u20b91,000 Dr\nCredit: \u20b944,700 Cr",
    "F3 day-first date": "Issue Date: 01/08/2027\nDue Date: 11/08/2026",
}


def controls(n: int = 10) -> dict:
    """Zero-credit logic check on the verbalized text. Detection near 100% is expected; it does not measure STT robustness."""
    vc = verifier_controls(generate("dev", n, 1001), 0)
    print("clean entities:", vc["clean_total"], "false alarms:", vc["clean_false_alarms"], "collateral flags:", vc["collateral_flags"])
    for k, v in sorted(vc["detection"].items()):
        print(f"  {k:<16} {v['detected']}/{v['total']}")
    return vc


def release_audio(rep) -> None:
    """Drop audio bytes from a finished report (every clip is already saved under its run_dir) so that one Save & Run All
    session does not accumulate audio from every live section."""
    import gc
    rep.audio = b""
    for o in rep.outcomes:
        o.audio = b""
        for a in o.attempts:
            a.audio = b""
    gc.collect()


def bench(client, n: int = 3, phase: str = "dev", arms=("A", "C", "D"), run_dir: str = "artifacts/bench") -> dict:
    """Live arms on the first n dev records. A raw text, C verbalized (verify only), D verbalized + targeted repair."""
    recs = generate("dev", 60, 1001)[:n]
    before = client.credits().get("remaining_credits")
    out = run_arms(recs, client, phase, run_dir, arms=arms)
    after = client.credits().get("remaining_credits")
    summ = summarize(out)
    print(f"{'arm':<8} {'entities':>8} {'verified':>9} {'pass':>7} {'credits':>8}")
    for a, v in summ.items():
        print(f"{a:<8} {v['entities']:>8} {v['verified_pass']:>9} {v['pass_rate']:>7.1%} {v['credits']:>8}")
        print("         statuses:", v["status_counts"], "codes:", v["mismatch_codes"])
    rows = {a: [x for r, rep in items for x in entity_outcomes(r, rep)] for a, items in out.items()}
    if "A" in rows and "C" in rows:
        print("A -> C paired bootstrap:", bootstrap_diff(rows["A"], rows["C"]))
    print("account credits before/after:", before, after)
    print("NOTE: verifier-estimated statuses, not human-confirmed; small n.")
    for items in out.values():
        for _r, rep in items:
            release_audio(rep)
    return out


def findings(client, phase: str = "scratch", path: str = "runs/findings.json") -> list:
    """Speak each finding input exactly as written (default Gradium settings), transcribe, verify, print session IDs."""
    found = []
    for name, doc_text in FINDING_INPUTS.items():
        tag = name.split()[0]
        r = read_document(doc_text, INR_CFG, client=client, phase=phase, verify=True, repair=False, verbalize_text=False,
                          run_dir=f"artifacts/findings/{tag}")
        att = r.outcomes[0].attempts[0]
        ents = [(e.role, fmt(e.canonical), r.results[e.id].status.value, r.results[e.id].codes, [fmt(o) for o in r.results[e.id].observed])
                for e in r.document.entities]
        found.append({"finding": name, "input": doc_text, "spoken_text": att.text, "stt_transcript": att.transcript,
                      "tts_session": att.tts_session, "stt_session": att.stt_session, "entities": ents})
        print("=" * 70)
        print(name)
        print("input      :", doc_text.replace("\n", " | "))
        print("STT heard  :", att.transcript)
        print("sessions   : tts", att.tts_session, "| stt", att.stt_session)
        for role, exp, st, codes, obs in ents:
            print(f"  {role:<18} expected {exp:<22} heard {obs} -> {st} {codes}")
        _play(att.audio, name, f"artifacts/audio/{tag}.wav")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(found, f, ensure_ascii=False, indent=1, default=str)
    print("saved", path)
    return found


def sealed_check(expected_prefix: str = "e750219e6eaf750a") -> bool:
    """Regenerates the sealed split from its seed and compares only its hash; contents are never printed or used."""
    h = hashlib.sha256(to_jsonl(generate("test", 60, 3003)).encode("utf-8")).hexdigest()
    print("sealed test hash prefix:", h[:16], "| expected", expected_prefix, "| match:", h.startswith(expected_prefix))
    return h.startswith(expected_prefix)


DEMO_DOC = """Invoice No: INV-2026-00457
Issue Date: 14/09/2026
Invoice total: \u20b912,50,000
Amount paid: \u20b910,000
Amount due: \u20b912,40,000
Interest rate: 8.75%
Account No: 001234
Bill To: Priyanka Venkataraman"""
PASSAGE_CFG = DocumentConfig(date_order="MDY", default_currency="USD")


def _clean_roundtrip(text: str, cfg: DocumentConfig) -> list:
    doc = extract(text, cfg)
    eng = RepairEngine(None, cfg)
    out = []
    for ch in plan_chunks(doc):
        sp = [e for e in ch.entities if e.canonical is not None and e.interp != Interp.AMBIGUOUS]
        spoken = render_chunk(ch, {e.id: verbalize(e, None, cfg) for e in sp}, doc.text)
        res, _ = eng._verify(ch, spoken)
        out += [r.status.value for e, r in zip(ch.entities, res) if e in sp]
    return out


class _FaultVoice:
    """MOCK voice for the offline self-test only. It never calls Gradium and its audio is a synthetic tone."""

    def __init__(self, mode):
        self.mode = mode

    def can_afford(self, text):
        return True

    def speak(self, text, *, tag, temp):
        if self.mode == "raise":
            raise RuntimeError("injected upstream failure")
        return {"audio": tone_wav(0.1), "transcript": {"none": None, "empty": ""}[self.mode], "tts_session": "mock", "stt_session": "mock",
                "credits": 0, "tts_latency": 0.0, "stt_latency": 0.0}


def selftest() -> dict:
    """Offline regression checks (zero credits, no Gradium call). Each case encodes a defect found by a public benchmark."""
    usd = DocumentConfig(default_currency="USD")
    inr = DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")

    def ents(text, cfg=None):
        return [(e.type, e.surface, e.interp) for e in extract(text, cfg or DocumentConfig()).entities]

    def fault(mode):
        doc = extract("Invoice total: \u20b915,000\nAmount paid: \u20b910,000", inr)
        out = RepairEngine(_FaultVoice(mode), inr, RunConfig()).run(plan_chunks(doc)[0], doc.text)
        return bool(out.final) and all(r.status not in (Status.VERIFIED, Status.CORRECTED_AND_VERIFIED) for r in out.final)

    cases = {
        "decimal comma is never read as its fraction": lambda: [e[2] for e in ents("Bezahlt: 19,99 \u20ac.", usd)] == [Interp.AMBIGUOUS],
        "currency code inside a word is not a currency": lambda: ents("Le conteneur 2210 4487 est au port.") == [],
        "'TOTAL QTY' is not an invoice total": lambda: not any(e.role == "invoice_total" for e in extract("TOTAL QTY : 8", usd).entities),
        "short amount with Cr is not silently a credit": lambda: [e[2] for e in ents("\u20b92 Cr", inr)] == [Interp.AMBIGUOUS],
        "version number is not a date": lambda: ents("Kernel 6.5.0-14 is installed.") == [],
        "grouped digits after an id label stay together": lambda: [e[1] for e in ents("Order 1183 492 matches.")] == ["1183 492"],
        "half a range is not silently verified": lambda: [e[2] for e in ents("The price is in the 40-60 euro range.")] == [Interp.AMBIGUOUS],
        "A$ and C$ carry their own currency": lambda: [e.canonical.currency for e in extract("A$10.00 and C$20.00", DocumentConfig()).entities] == ["AUD", "CAD"],
        "Indian grouping clean round trip": lambda: set(_clean_roundtrip("Opening balance: \u20b91,13,498.33\nClosing balance: \u20b952,27,374", inr)) == {"VERIFIED"},
        "24-hour time clean round trip": lambda: set(_clean_roundtrip("The last bus is at 23:50.", DocumentConfig())) == {"VERIFIED"},
        "invoice table clean round trip": lambda: set(_clean_roundtrip("Description    Qty    Unit Price    Amount\nBolt    2    3.00    6.00\n\nSubtotal    $6.00", usd)) == {"VERIFIED"},
        "spoken word time after a cue": lambda: [(o.values[0].hour, o.values[0].minute) for o in parse_spoken("meet at seven oh four") if o.type == EntityType.TIME] == [(7, 4)],
        "comma after a decimal amount keeps the decimals": lambda: [o.values[0].scale for o in parse_spoken("came to $1,814,342.28, including tax.") if o.type == EntityType.MONEY] == [2],
        "single wrong digit is never VERIFIED": lambda: "VERIFIED" not in _verify_against("Amount due: \u20b91,23,456", "Amount due: \u20b91,23,457", inr),
        "bare numbers and operators are checked (75% of 200 = 150)": lambda: [e[1] for e in ents("75% of 200 = 150", usd)] == ["75%", "200", "=", "150"],
        "garbled operand is caught ('two fifty' for 200 = 150)": lambda: "MISMATCH" in _heard("75% of 200 = 150.", "seventy five percent of two fifty.", usd),
        "dropped 'minus' is caught": lambda: "MISMATCH" in _heard("148 - 10 = 138.", "one hundred forty eight ten equals one hundred thirty eight.", usd),
        "dropped decimal point is caught": lambda: _heard("Reading: 935.490912 at noon.", "Reading: 935490912 at noon.", usd) == ["MISMATCH"],
        "'fourteen ninety five dollars' is never a silent pass": lambda: _heard("Sold for $1,495.", "sold for fourteen ninety five dollars", usd) == ["NEEDS_HUMAN_REVIEW"],
        "STT digit-run time '1430' after a cue": lambda: _heard("Lands at 14:30.", "lands at 1430", usd) == ["VERIFIED"],
        "phone read in pairs": lambda: _heard("Call (503) 804-3624.", "call five zero three eight zero four thirty six twenty four", usd) == ["VERIFIED"],
        "transcript None is contained": lambda: fault("none"),
        "empty transcript is never a pass": lambda: fault("empty"),
        "voice exception is contained": lambda: fault("raise"),
    }
    results = {}
    for name, fn in cases.items():
        try:
            results[name] = bool(fn())
        except Exception as exc:
            results[name] = False
            print("  ERROR", name, type(exc).__name__, exc)
    for name, ok in results.items():
        print(("PASS " if ok else "FAIL ") + name)
    print(f"{sum(results.values())}/{len(results)} offline self-test cases passed (voice used in fault cases is a labelled mock).")
    return results


def _heard(written: str, transcript: str, cfg: DocumentConfig) -> list:
    """Statuses for a written text judged against a fixed transcript (taken from public third-party STT output)."""
    chunks = plan_chunks(extract(written, cfg))
    ents = [e for c in chunks for e in c.entities]
    res, _ = RepairEngine(None, cfg)._verify(dataclasses.replace(chunks[0], entities=ents), transcript)
    return [r.status.value for r in res]


def _verify_against(written: str, spoken_source: str, cfg: DocumentConfig) -> list:
    base, alt = extract(written, cfg), extract(spoken_source, cfg)
    ch_b, ch_a = plan_chunks(base)[0], plan_chunks(alt)[0]
    spoken = render_chunk(ch_a, {e.id: verbalize(e, None, cfg) for e in ch_a.entities}, alt.text)
    res, _ = RepairEngine(None, cfg)._verify(ch_b, spoken)
    return [r.status.value for r in res]


def load_contest_files(passages: str = "passages.jsonl", conversations: str = "conversations.jsonl"):
    with open(passages, encoding="utf-8") as f:
        p = [json.loads(line) for line in f]
    with open(conversations, encoding="utf-8") as f:
        c = [json.loads(line) for line in f]
    print(len(p), "passages,", len(c), "conversations")
    return p, c


def passage_coverage(passages: list, cfg: DocumentConfig = None) -> list:
    """Zero-credit: what the extractor recognises in each passage and which digit tokens it does NOT check."""
    cfg = cfg or PASSAGE_CFG
    rows = []
    for p in passages:
        doc = extract(p["text"], cfg)
        rows.append((p["id"], len(doc.entities), sum(1 for e in doc.entities if e.interp == Interp.AMBIGUOUS), len(uncovered_tokens(doc))))
    print(f"{'passage':<14}{'entities':>9}{'abstained':>10}{'not checked':>12}")
    for r in rows:
        print(f"{r[0]:<14}{r[1]:>9}{r[2]:>10}{r[3]:>12}")
    print("passages:", len(rows), "| with no supported entity:", sum(1 for r in rows if r[1] == 0), "| entities:", sum(r[1] for r in rows),
          "| digit tokens not checked:", sum(r[3] for r in rows))
    return rows


def summarize_report(label: str, rep) -> None:
    print("=====", label, rep.counts(), "critical_ok", rep.all_critical_pass(), "credits", rep.credits, "not_checked", len(uncovered_tokens(rep.document)))
    for e in rep.document.entities:
        x = rep.results.get(e.id)
        print("  ", e.role, "|", e.surface, "->", x.status.value if x else None, x.codes if x else "", [fmt(o) for o in (x.observed if x else [])])
    for o in rep.outcomes:
        for a in o.attempts:
            print("  chunk", o.chunk_id, "att", a.n, "selected", a.selected, "tts", a.tts_session, "stt", a.stt_session, "|", a.transcript[:300])


def run_passages(client, passages: list, ids=("bk-001", "mixed-001", "inv-001", "inv-002"), phase: str = "scratch", cfg: DocumentConfig = None) -> dict:
    """Live: read the chosen contest passages with verification and bounded repair."""
    cfg = cfg or PASSAGE_CFG
    out = {}
    for p in passages:
        if p["id"] in ids:
            out[p["id"]] = read_document(p["text"], cfg, client=client, phase=phase, verify=True, repair=True, run_dir="artifacts/passages/" + p["id"])
            summarize_report(p["id"], out[p["id"]])
            release_audio(out[p["id"]])
    return out
