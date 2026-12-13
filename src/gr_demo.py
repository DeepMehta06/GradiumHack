"""One-call notebook entry points: verifier controls, dev benchmark, findings reproduction, sealed-hash check."""
from __future__ import annotations

import hashlib
import json
import os

from gr_core import DocumentConfig, RunConfig
from gr_data import generate, to_jsonl
from gr_eval import bootstrap_diff, entity_outcomes, run_arms, summarize, verifier_controls
from gr_pipeline import read_document
from gr_ui import _play, fmt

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
