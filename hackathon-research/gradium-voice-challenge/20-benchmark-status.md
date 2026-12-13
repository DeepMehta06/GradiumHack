# 20 — Benchmark, testing and hardening status

Last updated 13 Dec 2026. Everything below was run locally and is **exploratory**: the contest only judges work done in the TensorTonic notebook, so the final evidence must be re-run there (see "Next step"). Nothing in this file is a human-audited claim: speech correctness is always "estimated by this project's own verifier from a Gradium STT transcript".

## 1. Resources inspected

| Resource | Status | Use |
|---|---|---|
| Contest kit (`passages.jsonl`, `conversations.jsonl`) | inspected, only 2 sample files exist | extraction coverage on 30 passages (doc 19) |
| HF `gradium/tts-hard-sentences-202610` (CC-BY-4.0, 2,500 rows, EN/FR/ES/PT/DE × 20 categories) | downloaded, ingested | text-only: extraction coverage, span-boundary invariant, clean round trip; live arms on English |
| HF `hyperbots-inc/synthetic-invoice-extraction` (CC-BY-4.0, 200 invoices) | downloaded, ingested | independent extraction gold (dates, ids, money, line items) |
| HF `DograhAI-hq/tts-verbalization-audio` (7,560 rows: 7 TTS models × 1,080 EN sentences, Whisper + Nova-3 transcripts, automatic correctness labels, human-style reference readings) | metadata downloaded (audio not), ingested | verifier-vs-label agreement on third-party output; parser check against reference readings |
| HF `jsdnrs/ICDAR2019-SROIE` (real receipts) | first 200 test rows' text via datasets-server | real OCR-noise extraction; **kept local, never sent to a live API** |
| HF `benkum/tts-robustness-benchmark` (license "other", 959 rows, mostly Indic scripts) | rows via datasets-server (parquet unreadable locally) | fail-safe / robustness only |
| HF `alamgirqazi/invoice-ocr-synthetic` | ground-truth JSON only (images 3.2 GB not downloaded) | value pool, not yet used |
| Apple PolyNorm-Bench (`apple-aiml-research/ml-speech-polynorm-bench`, licence NOASSERTION) | README + layout read; data files not downloaded | same 27 categories as Dograh; not used (Dograh's reference readings cover the same ground) |
| Kaggle `google-nlu/text-normalization` | page reachable, needs Kaggle login, ~1 GB | **not used** (login + size; unnecessary) |
| async-voice-ai TTS-normalization Space | not reached | **not used** |

Registry with revisions, licences, file hashes, split rule: `benchdata/registry.json`. Split rule: `sha1("gr-bench-v1|dataset|id") mod 100` → <50 dev, <75 val, else **heldout (45 Hyperbots invoices, 43 SROIE, 1,848 Dograh rows, 239 benkum, ~25% of hard sentences) — never opened; `bench_text.py` refuses it without `--heldout`.** All numbers below are dev+val and therefore **post-hoc**: the extractor and parser were changed while looking at these splits.

## 2. Test suite

`./run_tests.ps1` → **165 tests, all passing** (was 115). New: `tests/test_bench_regressions.py` (one test per bug found by a benchmark, each failed before its fix), `tests/test_fuzz_faults.py` (2,500-case extractor fuzz with span invariants, 3,000-case parser token-soup fuzz, large inputs, 600-case seeded round-trip property test over money/percent/date/id, 400-case single-digit-mutation detection, fault injection: None/empty/garbage/wrong-type transcripts and voice exceptions — no fault produces VERIFIED). Voices in these tests are labelled MOCKS and make no Gradium call. Zero credits.

Controls (synthetic dev/val, `dev_checks.py`): extraction gold 420/220 entities, 0 missed / 0 wrong / 0 spurious; clean transcripts 210/165 entities, 0 false alarms; injected-error detection (digit change, transpose, magnitude, sign, Dr/Cr swap, paise drop, dd/mm swap, leading zero) **100% detected**, 0 collateral. Replay of the saved real STT transcripts (`reverify.py 6`): A 61.9 %, B 61.9 %, C 97.6 % unchanged by this session's changes.

## 3. Text-only benchmark results (zero credits)

**Hyperbots invoices (dev+val = 155 invoices, 2,640 gold values):**

| Setting | Recall | Notes |
|---|---|---|
| Before this session's fixes, oracle config | 0.385 | invoice no. 45 %, PO no. 0 %, line items 1 % |
| After fixes, oracle config (date order + currency given) | **2640/2640 = 1.000**, entity precision 1.0, 0 wrong currency | post-hoc: label vocabulary and layouts were fixed while looking at these records |
| After fixes, no config | 1683/2640 = 0.6375 | remaining 37 % are *abstentions* (ambiguous `$` currency, dd/mm vs mm/dd), 0 wrong values, 0 wrong currencies |
| Clean-transcript end-to-end control (verbalise → parse → align) | **2776/2776 VERIFIED** | was 1,821 before the fixes below |

Synthetic, templated, English invoices: easy. Do not read 1.000 as real-world recall.

**SROIE real receipts (157 dev+val, local only, oracle DMY, placeholder currency, values compared only):** total value found anywhere in extracted money 95/141 = 67.4 % (was 3/141); a "total"-role entity was produced for 104 receipts and equals the gold total in 90 (86.5 %), wrong in 14 (tax-summary rows, pre-rounding totals, "TOTAL" columns); date found 104/139 = 74.8 %, abstained 27, missed 8. 4,180 digit tokens reported "not checked". This is the honest picture of OCR-noise receipts: roughly a third of totals are not captured and a measurable share of captured "totals" are the wrong total line.

**Gradium hard sentences (dev+val, 379 rows per language), no gold:** extraction + clean round trip. EN: 110 entities, 96 speakable, 96/96 round-trip VERIFIED; DE 69/69, ES 73/73, PT 58/58, FR 71/72. Non-English rows mostly abstain (ambiguous entities: DE 41, ES 43, FR 41, PT 53; EN 14) — decimal commas and foreign grouping are now abstentions, not silent partial values (bug B-10). This round trip proves verbaliser/parser self-consistency, not extraction correctness.

**Dograh verifier agreement (dev+val; third-party TTS audio, Whisper/Nova-3 transcripts, config `default_currency=USD`, English only; labels are the dataset's automatic target-span labels):**

| ASR | Category | covered | label OK & verified | label OK & flagged (false reject) | label wrong & flagged | label wrong & verified |
|---|---|---|---|---|---|---|
| Whisper | Currency | 231 | 122 | 0 | 109 | 0 |
| Whisper | Date | 147 | 34 | 4 | 73 | 36 |
| Whisper | Time | 231 | 49 | 49 | 84 | 49 |
| Nova-3 | Currency | 231 | 69 | 16 | 139 | 7 |
| Nova-3 | Date | 146 | 51 | 0 | 93 | 2 |
| Nova-3 | Time | 230 | 145 | 6 | 77 | 2 |

"Label wrong & verified" would be false accepts if the labels were truth. I **manually audited every distinct case** in these cells (Whisper date 20 unique, Whisper time 22 unique, Nova-3 currency 6 unique, Nova-3 time 1, Nova-3 date 1 unique): all are label artefacts, not verifier errors — the transcript carries the same value in a different surface form (e.g. "4th June 2014" written back as digits, "10.15" for 10:15, "three hundred and one point one six dollars" for $301.16) that the dataset's string matcher rejects. I did not find a genuine false accept, but this audit is by reading text, not by listening, and covers dev+val only. Genuine false rejects remain: Nova-3 colloquial pair reading "fourteen ninety five dollars" for $1,495 (16 flagged), Whisper digit-run times without a separator ("704", "118", "352") which no answer-blind parser can separate from numbers (49 flagged). Bare cardinals, decimals, ordinals, phones, units, ISBN etc. are not extracted at all (0 coverage), by design.

**Dograh reference readings (independent spoken forms, unique texts):** Currency 33/33, Date 21/21 (8 sentences have year-less dates, not covered), Time 33/33, Mathematical Expression 9/9 (digits only) verify against the dataset's own reference reading.

## 4. Live results

See section 5. Notebook live results from earlier sessions remain in doc 19.

## 5. Live arm comparison on Gradium hard sentences (local account, exploratory)

36 English dev sentences (stratified round-robin over 12 categories that yielded speakable entities; 42 entities), `default_currency=USD`, all five arms, live Gradium TTS+STT, voice `Bla6SbVMczYnOhfK`, spend cap 12,000 credits, **5,857 credits used (ledger estimate; account balance 119,065 → 113,329), 236 calls, 0 failed**. Local account only; no pooling assumed. Expected values are this project's own extraction of the written sentence (the dataset has no gold), so extraction misses are not counted. Pass = VERIFIED or CORRECTED_AND_VERIFIED **as judged by this verifier on Gradium STT transcripts, not by a human listener**. Code snapshot = before the final parser/aligner time fixes.

| Arm | Pass | Rate | Credits (this arm) | Statuses |
|---|---|---|---|---|
| A raw text, default rewrite | 29/42 | 69.0 % | 1,483 | 9 MISMATCH, 4 NEEDS_HUMAN_REVIEW |
| B raw text, `rewrite_rules=none` | 30/42 | 71.4 % | 1,466 | 9 MISMATCH, 3 NHR |
| C verbalised, verify only | 39/42 | 92.9 % | 2,327 | 2 MISMATCH, 1 NHR |
| D verbalised + targeted repair (reuses C attempt 1) | 41/42 | 97.6 % | 221 extra | 39 VERIFIED, 2 CORRECTED, 1 NHR |
| D-RETRY blind resampling | 39/42 | 92.9 % | 360 extra | 1 UNRESOLVED, 2 NHR |

Paired bootstrap over entities (n=36 sentences): A→B +0.02 (CI −0.05, 0.10) **no detectable difference**; A→C +0.24 (0.12, 0.38); A→D +0.29 (0.15, 0.43); B→D +0.26 (0.13, 0.42); C→D +0.05 (0.00, 0.13); D→D-RETRY −0.05 (−0.12, 0.00). Small sample, one voice, one run per arm: treat as indicative. Note that D's incremental credit figure excludes the 2,327 spent on its reused first attempt.

Where raw speech failed in this run (verifier-estimated, all in arm A): 24-hour times come back from Gradium STT as digit runs ("1430", "1800", "14.30"); `$0.07` heard as "seven cents" (value equivalent, verifier cannot confirm); `INV-2026-144` heard as "in voice I N V dash 2 026-144"; a time range `12:00-14:00` heard as "12 to 1400". Failures in arm C: the verbaliser's own "two thirty p m" came back as "230 pence meters" and "seven oh five a m" as "705 Amet" — i.e. a weakness of this project's verbalisation style, which arm D repaired by changing style. Candidate findings with real session IDs are in `artifacts/hardlive/finding_candidates.json` (TTS/STT IDs, e.g. TTS N4t_ZF-JjOc / STT h-DWQkejG20; TTS 0UKW3bzy59k / STT qt7QBjJKp5s; TTS Z2wqRMM2TtU / STT sGxQDNulvIs). They are **unconfirmed until someone listens to the audio** (`artifacts/hardlive/runs/*/*/c1.a1.wav`).

**Post-hoc replay (zero credits, same saved transcripts, current verifier, `reverify_hard.py`):** A 33/42 = 78.6 %, B 33/42 = 78.6 %, C 40/42 = 95.2 %; A→C +0.17 (0.03, 0.32). The improvement over the live-time numbers comes from parser/aligner fixes made after seeing these failures, so it is **reported separately and is not a frozen result**. D and D-RETRY cannot be replayed (they need new audio).

## 6. Limits that remain (not hidden)

- Verification is by this project's STT-transcript parser, never by a human ear. The 40-clip audit sheet (`artifacts/audit1/audit_sheet.csv`) is still unlistened.
- The live arm comparison is 36 sentences / 42 entities / one voice on the local account; the contest-judged evidence still has to be produced in the notebook.
- Hyperbots and the synthetic dev/val are templated; SROIE shows real-layout recall of totals ≈ 67 %.
- English only. Non-English text abstains on decimal commas but other non-English content (e.g. English-looking digits inside French text) is still extracted and spoken with an English voice.
- Unsupported entity types are listed per document as "not checked", never silently dropped.
- All text benchmarks used dev+val after the code was tuned on them; the heldout splits have **not** been touched.

## 7. Credits and next step

Local account: 119,065 → 113,329 credits (this session's only live spend, 5,857 estimated). Notebook account untouched this session (≈110,300 from earlier). No heldout split and no sealed test file opened (sealed hash prefix `e750219e6eaf750a`).

Next: (1) re-upload `notebook/gradium_verifier.py` (now 172,967 bytes, includes every fix above; `check_notebook.py` passes) and re-run the notebook demo/controls; (2) listen to the finding-candidate clips and the 40-clip audit sheet; (3) once the code is frozen, run the heldout splits **once** (`bench_text.py ... --heldout`) and the sealed test **once**, in the notebook; (4) optionally extend the live comparison to the Dograh-style categories with the notebook account.
