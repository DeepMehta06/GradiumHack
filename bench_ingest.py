"""Builds benchdata/processed/*.jsonl and benchdata/registry.json from the public benchmark downloads in benchdata/raw.

Every record keeps its source row id and dataset revision. Splits are assigned by a salted hash of (dataset, id), so they are
stable across runs and independent of record content. Exact-duplicate texts (after whitespace/case normalisation) are dropped
across datasets and counted in the registry.
"""
import csv
import hashlib
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(ROOT, "benchdata", "raw")
OUT = os.path.join(ROOT, "benchdata", "processed")
SALT = "gr-bench-v1"

REVISIONS = {
    "gradium/tts-hard-sentences-202610": "89c08881c90c3161a8e4433edd78ba7d5bf8d5ed",
    "DograhAI-hq/tts-verbalization-audio": "84e065eb1ad76aa89af89750c134fe77301e8320",
    "hyperbots-inc/synthetic-invoice-extraction": "d896aa34de210ab5ccd2d2730d417254e8926763",
    "alamgirqazi/invoice-ocr-synthetic": "673ff85be462eb7f3715ec188a295dd17ca11115",
    "jsdnrs/ICDAR2019-SROIE": "bffe40c26759f3376ec2b3ae9031dbba54cd587c",
    "benkum/tts-robustness-benchmark": "abf97e0b3cf486a9ed7c2197423cf4ea6bb2c305",
}
LICENSES = {
    "gradium/tts-hard-sentences-202610": "CC-BY-4.0",
    "DograhAI-hq/tts-verbalization-audio": "CC-BY-4.0",
    "hyperbots-inc/synthetic-invoice-extraction": "CC-BY-4.0",
    "alamgirqazi/invoice-ocr-synthetic": "CC-BY-4.0",
    "jsdnrs/ICDAR2019-SROIE": "CC-BY-4.0 (card); underlying receipts are real documents, kept local, never sent to a live API",
    "benkum/tts-robustness-benchmark": "other (see card); used text-only for fail-safe checks",
}


def split_of(dataset: str, rid: str) -> str:
    h = int(hashlib.sha1(f"{SALT}|{dataset}|{rid}".encode()).hexdigest()[:8], 16) % 100
    return "dev" if h < 50 else ("val" if h < 75 else "heldout")


def norm_key(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_rows(dataset: str, split: str, total: int, cache: str) -> list:
    path = os.path.join(RAW, cache)
    if os.path.exists(path):
        return json.load(open(path, encoding="utf-8"))
    rows, off = [], 0
    while off < total:
        n = min(100, total - off)
        url = f"https://datasets-server.huggingface.co/rows?dataset={dataset}&config=default&split={split}&offset={off}&length={n}"
        d = json.load(urllib.request.urlopen(url, timeout=120))
        got = [r["row"] for r in d["rows"]]
        if not got:
            break
        rows += got
        off += len(got)
    for r in rows:
        r.pop("image", None)
    json.dump(rows, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    return rows


def write(name: str, recs: list) -> str:
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, name)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    return p


def main() -> None:
    seen: dict = {}
    dups: dict = {}
    registry = {"salt": SALT, "datasets": {}, "inaccessible": {}}

    def take(dataset: str, rid: str, text: str) -> bool:
        k = norm_key(text)
        if k in seen:
            dups.setdefault(dataset, []).append({"id": rid, "same_as": seen[k]})
            return False
        seen[k] = f"{dataset}:{rid}"
        return True

    def reg(dataset, purpose, components, files, n_in, n_out, extra=None):
        registry["datasets"][dataset] = {
            "revision": REVISIONS[dataset], "license": LICENSES[dataset], "purpose": purpose, "components": components,
            "raw_files": {f: sha256_file(os.path.join(RAW, f)) for f in files if os.path.exists(os.path.join(RAW, f))},
            "records_in": n_in, "records_out": n_out, "duplicates_dropped": len(dups.get(dataset, [])), **(extra or {})}

    recs = []
    with open(os.path.join(RAW, "gradium_hard.csv"), encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        rid = f"{r['item_id']}:{r['language']}"
        if not take("gradium/tts-hard-sentences-202610", rid, r["sentence"] + "|" + r["language"]):
            continue
        recs.append({"id": rid, "source": "gradium_hard", "split": split_of("gradium", r["item_id"]), "kind": "hard_sentence", "lang": r["language"].lower(),
                     "category": r["category"], "text": r["sentence"], "gold": None,
                     "prov": {"dataset": "gradium/tts-hard-sentences-202610", "item_id": r["item_id"], "english": r["english"]}})
    write("gradium_hard.jsonl", recs)
    reg("gradium/tts-hard-sentences-202610", "hard token types inside short sentences; no gold, no audio",
        ["extraction coverage", "verbalization self-check", "TTS+STT live arms", "fail-safe on non-English"], ["gradium_hard.csv"], len(rows), len(recs),
        {"languages": sorted({r["lang"] for r in recs}), "ground_truth": "none (text only); verification is by our verifier, human audit needed"})

    recs = []
    h = [json.loads(l) for l in open(os.path.join(RAW, "hyperbots_test.jsonl"), encoding="utf-8")]
    for r in h:
        if not take("hyperbots-inc/synthetic-invoice-extraction", r["id"], r["ocr_text"]):
            continue
        recs.append({"id": r["id"], "source": "hyperbots", "split": split_of("hyperbots", r["id"]), "kind": "extraction", "lang": "en",
                     "category": f"{r['country']}/{r['date_format']}/{r['layout']}", "text": r["ocr_text"], "gold": r["labels"],
                     "meta": {"country": r["country"], "date_format": r["date_format"], "layout": r["layout"]},
                     "prov": {"dataset": "hyperbots-inc/synthetic-invoice-extraction", "id": r["id"]}})
    write("hyperbots.jsonl", recs)
    reg("hyperbots-inc/synthetic-invoice-extraction", "independent gold labels for invoice fields and line items from layout-preserving OCR text",
        ["document understanding", "entity extraction", "locale detection"], ["hyperbots_test.jsonl"], len(h), len(recs),
        {"ground_truth": "synthetic generator labels (independent of this project)"})

    recs = []
    meta = [json.loads(l) for l in open(os.path.join(RAW, "dograh_metadata.jsonl"), encoding="utf-8")]
    for r in meta:
        rid = f"{r['model']}/{r['item_id']}"
        recs.append({"id": rid, "source": "dograh", "split": split_of("dograh", r["item_id"]), "kind": "reading", "lang": "en", "category": r["category"],
                     "text": r["written"], "reference": r["spoken_reference"], "target_span": r["target_span"],
                     "asr": {"whisper": r["whisper_transcript"], "nova3": r["nova3_transcript"]},
                     "label": {"whisper": r["whisper_correct"], "nova3": r["nova3_correct"]}, "model": r["model"],
                     "prov": {"dataset": "DograhAI-hq/tts-verbalization-audio", "item_id": r["item_id"], "file": r["file_name"]}})
    write("dograh.jsonl", recs)
    reg("DograhAI-hq/tts-verbalization-audio", "real ASR transcripts of 7 other TTS models plus reference readings and automatic verdicts",
        ["spoken-form parser", "semantic alignment", "verification (false accept / reject vs an independent labeller)"], ["dograh_metadata.jsonl"], len(meta), len(recs),
        {"ground_truth": "reference reading is human-written; correctness labels are automatic (whisper/nova3 canonicalised), not human audio audits"})

    recs = []
    sro = fetch_rows("jsdnrs/ICDAR2019-SROIE", "test", 347, "sroie_test_rows.json")[:200]
    for r in sro:
        rid = r["key"]
        text = "\n".join(r["words"])
        if not take("jsdnrs/ICDAR2019-SROIE", rid, text):
            continue
        recs.append({"id": rid, "source": "sroie", "split": split_of("sroie", rid), "kind": "ocr_extraction", "lang": "en", "category": "receipt", "text": text,
                     "gold": r["entities"], "flags": {"real_world_documents": True, "live_api_allowed": False},
                     "prov": {"dataset": "jsdnrs/ICDAR2019-SROIE", "key": rid}})
    write("sroie.jsonl", recs)
    reg("jsdnrs/ICDAR2019-SROIE", "real scanned-receipt OCR lines with date/total gold, for OCR-noise extraction only",
        ["document understanding", "entity extraction (OCR noise)"], ["sroie_README.md"], len(sro), len(recs),
        {"ground_truth": "human annotation of company/date/address/total", "restriction": "text kept local; never sent to Gradium", "images_not_downloaded": True})

    recs = []
    b = fetch_rows("benkum/tts-robustness-benchmark", "train", 959, "benkum_all.json")
    for i, r in enumerate(b):
        rid = f"bk{i:04d}"
        if not take("benkum/tts-robustness-benchmark", rid, r["text"]):
            continue
        recs.append({"id": rid, "source": "benkum", "split": split_of("benkum", rid), "kind": "hard_sentence", "lang": r["language"], "category": r["category"],
                     "text": r["text"], "gold": None, "prov": {"dataset": "benkum/tts-robustness-benchmark", "row": i}})
    write("benkum.jsonl", recs)
    reg("benkum/tts-robustness-benchmark", "Indian-language and code-mixed text; used only to check that unsupported input fails safely",
        ["fail-safe on unsupported scripts", "extraction false positives"], ["benkum_README.md"], len(b), len(recs),
        {"ground_truth": "none (CER-oriented, audio not provided)"})

    g = json.load(open(os.path.join(RAW, "alamgir_gt.json"), encoding="utf-8"))
    keep = ("document_currency", "document_total_amount", "document_total_net", "document_total_tax", "document_date", "document_number", "locale", "supplier_name")
    pool = [{k: r.get(k) for k in keep} | {"file_name": r["file_name"]} for r in g]
    write("alamgir_values.jsonl", pool)
    registry["datasets"]["alamgirqazi/invoice-ocr-synthetic"] = {
        "revision": REVISIONS["alamgirqazi/invoice-ocr-synthetic"], "license": LICENSES["alamgirqazi/invoice-ocr-synthetic"],
        "purpose": "independent value pool (currencies, totals, dates, numbers, locales) for property and boundary tests; images (3.2 GB) not downloaded",
        "components": ["verbalization round trip", "typed value handlers"], "raw_files": {"alamgir_gt.json": sha256_file(os.path.join(RAW, "alamgir_gt.json"))},
        "records_in": len(g), "records_out": len(pool), "ground_truth": "values only; no OCR text available without images"}

    registry["inaccessible"] = {
        "kaggle google-nlu/text-normalization": "not downloaded: requires a Kaggle login and is a ~1 GB multi-lingual corpus (see bench status for the reason)",
    }
    registry["duplicates"] = {k: len(v) for k, v in dups.items()}
    registry["split_rule"] = "sha1(salt|dataset|id) mod 100: <50 dev, <75 val, else heldout"
    json.dump(registry, open(os.path.join(ROOT, "benchdata", "registry.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    for name in sorted(os.listdir(OUT)):
        rows = [json.loads(l) for l in open(os.path.join(OUT, name), encoding="utf-8")]
        c = {}
        for r in rows:
            c[r.get("split", "-")] = c.get(r.get("split", "-"), 0) + 1
        print(name, len(rows), c)


if __name__ == "__main__":
    sys.exit(main())
