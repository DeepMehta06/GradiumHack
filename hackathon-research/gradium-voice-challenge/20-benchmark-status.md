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


## 8. Coverage and robustness pass (16 Dec 2026, zero credits, local)

Goal: close the open limitations L-01, L-02, L-04, L-09 and L-10 without adding false accepts. All numbers are dev+val, so they are post-hoc (the code was tuned while looking at these splits). The heldout splits and the sealed test are still unopened. `run_tests.ps1` gives **183 tests passing**, 18 of them new in `tests/test_session3_regressions.py`. The notebook `selftest()` passes 24/24, including 7 new cases.

**What changed (general rules, not keyed to individual sentences):**
- **New checked entities:**
  - bare cardinals and decimals (`NUMBER`), including signed measurements, grouped quantities, the Qty column of invoice tables and operands;
  - arithmetic operators between numbers (`+ - = × ÷`), which must be heard, in order;
  - phone numbers (`IDENT`), with the written grouping kept when spoken.

  Still in the not-checked list: codes, ranges, ratios, versions, year-less dates, legal citations, clock notation like `9 h 30`, ungrouped runs of 5+ digits and leading-zero numbers.
- **Parser:** now reads:
  - digit-by-digit readings ("five five nine nine") and "two oh four";
  - year readings ("nineteen ninety eight") and phone pair readings ("thirty six twenty four");
  - STT digit-run times after a cue ("at 1430", "1800 hours"), split times ("at 3, 52") and glued meridiems ("2pm");
  - "27th, July" and cents-only amounts.

  Also: it tells binary minus from a sign, and unit abbreviations in caps ("26 HR") no longer join identifiers.
- **Never a silent pass:** colloquial pair readings ("fourteen ninety five dollars", "forty six thirty seven feet") keep both readings and go to NEEDS_HUMAN_REVIEW. A 3-digit time run ("at 704") also goes to NEEDS_HUMAN_REVIEW, not MISMATCH.
- **Aligner:** a bare number gets the words written just before it as an answer-blind binding label, with operators named as spoken (`=` becomes "equals"). Siblings that share a label bind by order.

**Dograh (third-party TTS, Whisper / Nova-3 transcripts, 5,684 / 5,700 records):**

| | covered records | label OK & verified | label OK & flagged | label wrong & flagged | label wrong & verified |
|---|---|---|---|---|---|
| Whisper before | 672 | 234 | 53 | 275 | 110 |
| Whisper after | **2,085** | **747** | **37** | **1,114** | 187 |
| Nova-3 before | 670 | 294 | 22 | 318 | 36 |
| Nova-3 after | **2,087** | **602** | 159 | **1,224** | 102 |

How to read this table:
- **Coverage tripled.** The verifier now flags about 4 times as many label-wrong records.
- **Nova-3 "label OK & flagged" rose** because new categories are covered. Most of these are deliberate NEEDS_HUMAN_REVIEW cases:
  - colloquial pair readings (Unit 32, Currency 16);
  - phone numbers read as group cardinals ("five hundred three, eight hundred four…"). These are not reassembled because that would need the expected value.
- **"Label wrong & verified" rose with coverage.** A manual text audit sampled every new category. In each case the error was in a word the verifier does not check (unit words "ml"→"mole", street types "Pl"→"Peel", compass letters) or was a label artefact (identical transcript).
- **Two genuine false accepts were found and fixed.** Both were introduced during this pass:
  - a decimal read as a dotted phone number (`935.490912` heard as `935490912` was VERIFIED);
  - dropped operators ("148 ten equals 138").

  Math "label wrong & verified" is now 0 for both ASRs.

**Dograh reference readings (correct speech by construction):**
- 100%: Cardinal 31/31, Decimal 32/32, Mathematical Expression 33/33, Phone 22/22, Unit 31/31, Currency 33/33, Time 33/33, Date 21/21.
- Partial: Geographic 25/31; Address 19/32 (the rest are street numbers spoken in hundreds-pairs, which go to review).

**Clean round trips:**
- Hyperbots: 4,029/4,029 VERIFIED (previously 2,776 checked entities).
- Gradium hard sentences: EN 249/249, DE 250/250, ES 241/241, PT 225/225, FR 232/233 (previously EN 96, DE 69, ES 73, PT 58, FR 71/72).
- Not-checked digit tokens in the EN hard sentences: 371 → 178.

**Unchanged:**
- Synthetic controls: 0 missed, 0 wrong, 0 false alarms; 100% detection of every injected error class; swap detection 135/135 and 105/105.
- Hyperbots extraction recall (1.000 with the oracle config, 0.6375 with no config) and SROIE.

**Not done:** the saved live Gradium transcripts (`artifacts/`) are not in the repository, so the live arm results in sections 4-5 were not replayed with this code. Re-run them in the notebook.

## 9. Live run in the TensorTonic notebook (16 Dec 2026, Aayush Kolte's notebook, saved as Version 1)

Built from `notebook/cells.json` (55 cells). The key was supplied by the platform as `GRADIUM_API_KEY`. Python 3.11.12; ipywidgets is missing, and nothing depends on it. Offline checks passed: self-test 24/24, controls 70 clean entities with 0 false alarms and 100 % detection, sealed hash match. On the 30 contest passages the extractor finds 110 entities, with 71 digit tokens not checked.

The live runs found three defects; all were fixed and re-run (B-35 to B-37):
- Dr/Cr amounts were UNRESOLVED because STT put a full stop before a trailing "Debit".
- "50 lb" heard as "50 pounds" competed with the fare.
- Lead-word labels were matched non-adjacently (PIN 7719 vs 4.93).

**Contest passages after the fixes** (one run, verifier-estimated, 2,936 credits): all critical values pass in all 4 passages.

| Passage | Result | Credits |
|---|---|---|
| inv-001 | 11/11 VERIFIED | 709 |
| inv-002 | 7/7 VERIFIED, first attempt (before the fix: 3 UNRESOLVED Dr/Cr) | 507 |
| bk-001 | 5 VERIFIED + 2 CORRECTED_AND_VERIFIED | 1,077 |
| mixed-001 | 4 VERIFIED + 1 CORRECTED_AND_VERIFIED | 643 |

**Demo document:** 7 VERIFIED and 1 UNVERIFIABLE (name) on the first attempt, 434 credits.

**Findings reproduced live:**
- F1: ₹1,13,498.33 heard as "1,013,498 rupees 33 cents"; ₹52,27,374 heard as 52,207,374.
- F2: "Dr" heard as "drive" and "Cr" as "crown" (DIRECTION_LOST).
- F3: 01/08/2027 (DMY) heard as "January 8th, 2027".

**Not run:** the arm comparison (cell 51), to keep within the 10K credit cap. Total spent in this session: 7,867 credits. Session IDs are in the saved notebook outputs.

## 10. Held-out live test, mutation testing and Save & Run All safety (17 Dec 2026, notebook Version 2)

**Held-out hard sentences, live (frozen code, one run, verifier-estimated, 8,844 credits).**
- Data: 65 English sentences: 44 from `gradium/tts-hard-sentences-202610` and 21 Dograh texts.
- Split: the held-out split, never used for tuning.
- Selection rule (`select_hard_live.py`, `benchdata/hard_live_selection.json`), fixed before any live call: per category, the most checkable values first, ties broken by id.

| Arm | Values verified |
|---|---|
| A, raw Gradium | 93/98 (94.9 %) |
| D, pipeline with repair | 94/98 (95.9 %) |

The paired bootstrap A→D is +0.01 (CI −0.02, +0.05): no detectable difference on sentences this short. Raw Gradium already reads most of them correctly.

Flagged raw readings:
1. "10 ± 1": heard "plus or minus 1". This was a verifier false alarm, fixed afterwards (B-38).
2. "AB-22": heard "A, B-2, 2". Fixed by the pipeline.
3. "Deadline: 17:00": heard "deadline 1700". Fixed by the pipeline.
4. Two coordinates where **Gradium STT put a comma inside the decimal**: "77.1169" heard as "77.1,169", "12.2875" heard as "12.200,875". The pipeline could not repair these, because the defect is in the transcript formatting.

The pipeline arm also failed on "9 a.m.": our verbalization "a m" was heard as "a minute" (B-39).

**Post-hoc replay** of the saved transcripts with the fixed verifier (zero credits; reported separately, not a frozen result): A 94/98, D 95/98.

**Mutation testing** (`mutation_test.py`, zero credits). Every English sentence of the three sets was used, 4,769 speakable values in all. Each number word in the verifier's own spoken text was replaced in turn (digit, tens, scale, point, minus, plus, equals, debit/credit swaps): 20,292 mutations.
- First run (after fixing the test harness): 9 silent wrong values. These were a dropped "point" before a zero, "+44" heard as "minus four four", and a dropped "equals" with "is" elsewhere in the sentence.
- Same run: 14 clean false alarms. These came from ambiguous dates competing for binding, a phone number after "at" read as a clock time, a UPS code mistaken for a phone number, and a year after "at" read as a time.
- **After the fixes (B-40 to B-44): 0/20,292 mutations certified and 0/4,769 clean false alarms.** The other mutations: 20,043 MISMATCH, 249 sent to human review.

**Notebook runtime limits found:**
- TensorTonic stops any cell after **5 minutes**.
- A long session can also end with "RunError: the cell ended without reporting how it finished". The session was in fact reset.

What was done about them:
- The hard-sentence section is split into resumable cells, each stopping at 230 s.
- The live runners release audio from memory once it is saved to disk.
- Measured in a fresh session: passages 120 s, arm comparison 112 s.

**Arm comparison (dev records, live, fresh session):** A raw 17/22 (77.3 %): 2 day-first dates, 2 lost Dr/Cr directions, 1 Indian-grouped amount. C verbalized 22/22. D 22/22. A→C +0.23 (CI 0.13, 0.50), n = 3 records.

**Passages re-run with the new code:** inv-001, inv-002 and mixed-001 pass every critical value. bk-001 had "dep Nov 20, six fifteen a.m." transcribed as "November 26.15 a.m."; a new repair style (B-45) puts "at" before the time. Credits for the whole project so far: about 24,000 of the 25,000 cap.

## 11. Accuracy push: probe-driven repair styles and a fresh held-out round (17 Dec 2026, notebook Version 3)

**Order of work** (each step committed before the next):
1. The round-2 selection was pre-registered (`benchdata/hard_live_selection_r2.json`, commit f636a01): 55 held-out sentences, no text from round 1.
2. A live **style probe on the dev split** (9 long decimals × 4 spoken forms, one attempt each, about 2,950 credits) gave WORDS 6/9, SPELLED 6/9, DIGITS 6/9 and pause-after-"point" 1/9. Number repair now tries WORDS → SPELLED → DIGITS; the pause style was dropped.
3. Code was frozen (commit 7d8392c) and round 2 was run live once.

**Round 2 (fresh held-out, live, verifier-estimated, 8,907 credits):**

| Arm | Values verified |
|---|---|
| A, raw Gradium | 61/78 (78.2 %) |
| D, pipeline with repair | **77/78 (98.7 %)** |

Paired bootstrap A→D: **+0.21 (CI 0.10, 0.31)**, n = 55 sentences.
- The one pipeline failure: "$4,004,789.85" was transcribed as "$4,4,789.85" in all 3 attempts. STT drops the zero thousands group. It stays UNRESOLVED, which is honest.
- Raw failures include "$4,004,789.85" → "$4,4,789.85", "13.0408" → "13,408", "46.2026" → "46 2026", "20:00" → "20,000", "06:00" → "six hours", and decimals with a comma inside ("611.5,423").
- Two raw failures are **verifier gaps on raw forms**, not Gradium errors: "4.2 million U.S. dollars" and "2.3b dollars". These are not fixed yet (post-freeze), so they slightly *understate* raw Gradium.
- The round-1 and round-2 sentence sets differ in mix: round 2 is 39 of 55 from Dograh, which has longer numbers. Round 1's A/D figures (93/98, 94/98) are therefore not directly comparable.

**Memory leak found and contained.**
- Measured in the notebook: kernel memory grew from 43 MB to 369 MB over 23 live sentences (≈ 14 MB per sentence) against a 1 GiB container limit. This caused the earlier "RunError … session reset" crashes.
- Python holds only about 9 MB of it, and `malloc_trim` frees nothing, so the leak is native (HTTP/SSL layer).
- `run_hard` now runs each sentence in a forked child process. Over the last 2 sentences kernel memory stayed flat (363 → 365 MB).

**Mutation testing per spoken style** (all English sentences of the three sets): WORDS 0/20,391, SPELLED 0/20,384, DIGITS 0/19,440 mutations certified; 0 clean false alarms in each. 200 tests pass.

**Credits:** about 35,600 used of the 36,000 cap.

## 12. Round 3: the largest fresh live test (18 Dec 2026, notebook Version 4)

**Order of work** (each step committed before the next):
1. The round-3 selection was pre-registered (`benchdata/hard_live_selection_r3.json`, commit 9861529, sha256 prefix `4737d649`): 116 English
   sentences. Stratum *heldout*: every remaining held-out sentence with a checkable value (19; the held-out pool is now used up). Stratum *val*:
   the val split, never sent to Gradium before, 4 per category (97).
2. Fixes from the round-2 failure and dev reasoning only (commit a0d8b29, frozen before the run): a SPELLED money style tried first when STT
   garbles the digit grouping; a zero-padded candidate for malformed grouping ('4,4,789' → review, not mismatch); a 4th repair attempt;
   the L-13 raw forms. 205 tests pass; mutation testing unchanged (0 wrong values certified in WORDS, SPELLED and DIGITS; spelled money
   0/416); text-only benchmarks byte-identical. A zero-credit read-back check on the round-3 texts found 0 problems and changed nothing.
3. Round 3 was run live once in the notebook.

**Round 3 (live, verifier-estimated, 16,500 credits):**

| Arm | All 152 values | heldout (22) | val (130) |
|---|---|---|---|
| A, raw Gradium | 128/152 (84.2 %) | 20/22 | 108/130 |
| D, pipeline with repair | **150/152 (98.7 %)** | **22/22** | 128/130 |

Paired bootstrap A→D: **+0.14 (CI 0.08, 0.22)**, n = 116 sentences.
- **Neither pipeline miss is a wrong value passed**: both are NEEDS_HUMAN_REVIEW caused by STT formatting (L-15, L-16).
- Rounds 2 and 3 together (both fresh, both frozen): pipeline 227/230 = 98.7 %, raw 189/230 = 82.2 %. No value was silently passed wrong.
- The 99 % target was not reached: on 152 values it needed at most one miss. Fixing L-15/L-16 now would be tuned on seen failures and
  needs another fresh set to measure; none is left in the held-out or val pools.

**Credits:** about 52,100 used of the 60,000 working cap (notebook account showed 84,387 remaining before this round).

