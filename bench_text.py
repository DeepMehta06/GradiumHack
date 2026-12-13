"""Text-only (zero-credit) benchmark runner. Usage: python bench_text.py <suite> [--split dev,val]

Suites: hyperbots. The held-out split is refused unless --heldout is passed explicitly.
"""
import argparse
import json
from collections import Counter, defaultdict
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
import gr_bench as B  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("suite")
    ap.add_argument("--split", default="dev,val")
    ap.add_argument("--heldout", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    splits = a.split.split(",")
    if "heldout" in splits and not a.heldout:
        sys.exit("heldout is frozen: pass --heldout only for the single final evaluation")
    out = {}
    if a.suite == "hyperbots":
        recs = B.load("hyperbots", splits)
        for oracle in (False, True):
            out["oracle" if oracle else "no_config"] = B.score_extraction(recs, oracle)
    elif a.suite == "hyperbots_clean":
        recs = B.load("hyperbots", splits)
        out = {"oracle": B.clean_transcript_check(recs, True)}
        print(json.dumps(out, indent=1, ensure_ascii=False)[:4000])
        path = a.out or os.path.join(B.ROOT, "benchdata", "results", f"{a.suite}_{'_'.join(splits)}.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump(out, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)
        return
    elif a.suite == "hard":
        recs = B.load("gradium_hard", splits)
        out = B.hard_text_suite(recs)
        path = a.out or os.path.join(B.ROOT, "benchdata", "results", f"hard_{'_'.join(splits)}.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump(out, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)
        tot = Counter()
        for k, v in sorted(out["per_lang_category"].items()):
            tot.update(v)
        by_lang = defaultdict(Counter)
        for k, v in out["per_lang_category"].items():
            by_lang[k.split("|")[0]].update(v)
        for lang, v in sorted(by_lang.items()):
            print(lang, dict(v))
        for e in out["examples"][:25]:
            print(e)
        return
    elif a.suite == "sroie":
        out = B.sroie_extraction(B.load("sroie", splits))
        path = a.out or os.path.join(B.ROOT, "benchdata", "results", f"sroie_{'_'.join(splits)}.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump(out, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)
        print(out["counts"])
        for e in out["total_missed_examples"][:8]:
            print("MISS", e)
        for e in out["total_role_wrong_examples"][:8]:
            print("WRONG", e)
        return
    elif a.suite == "dograh_ref":
        res = B.dograh_reference_check(B.load("dograh", splits), B.DocumentConfig(default_currency="USD"))
        path = a.out or os.path.join(B.ROOT, "benchdata", "results", f"dograh_ref_{'_'.join(splits)}.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump(res, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)
        for cat, c in sorted(res["per_category"].items()):
            if c.get("covered"):
                print(f"  {cat:26s} unique texts={c['records']:3d} covered={c['covered']:3d} verified={c.get('label_ok_verified',0):3d} flagged={c.get('label_ok_flagged',0):3d}")
        for cat, ex in res["examples"].items():
            for e in ex[:4]:
                print("   FLAG", cat, "|", e["text"], "|", e["transcript"], "|", e["statuses"])
        return
    elif a.suite == "dograh":
        recs = [r for r in B.load("dograh", splits)]
        dcfg = B.DocumentConfig(default_currency="USD")
        out = {k: B.dograh_agreement(recs, k, dcfg) for k in ("whisper", "nova3")}
        path = a.out or os.path.join(B.ROOT, "benchdata", "results", f"dograh_{'_'.join(splits)}.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump(out, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)
        for k, v in out.items():
            print("==", k)
            tot = Counter()
            for cat, c in sorted(v["per_category"].items()):
                tot.update(c)
                print(f"  {cat:30s} n={c.get('records',0):4d} covered={c.get('covered',0):4d} ok_ver={c.get('label_ok_verified',0):4d} ok_flag={c.get('label_ok_flagged',0):4d} wrong_flag={c.get('label_wrong_flagged',0):4d} wrong_ver={c.get('label_wrong_verified',0):4d}")
            print("  TOTAL", dict(tot))
        return
    else:
        sys.exit(f"unknown suite {a.suite}")
    path = a.out or os.path.join(B.ROOT, "benchdata", "results", f"{a.suite}_{'_'.join(splits)}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(out, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False, default=str)
    for k, v in out.items():
        print(f"== {k}: records {v['records']} gold {v['gold_values']} found {v['found']} recall {v['recall']} uncovered_tokens {v['uncovered_tokens']} wrong_currency {v['wrong_currency_n']}")
        for r, s in v["per_role"].items():
            print(f"   {r:16s} gold {s['gold']:4d} found {s['found']:4d} abst {s['abstained']:4d} miss {s['missed']:4d} recall {s['recall']}")
        for t, s in v["per_type"].items():
            print(f"   [type {t}] resolved {s['resolved_entities']} matched {s['matched_gold']} unmatched {s['unmatched']} abst {s['abstained']} precision {s['precision']}")
        for t, ex in v["unmatched_examples"].items():
            print("   unmatched", t, ex[:4])
        if v["wrong_currency"]:
            print("   wrong currency", v["wrong_currency"][:5])


if __name__ == "__main__":
    main()
