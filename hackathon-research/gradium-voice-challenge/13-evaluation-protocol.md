# 13 Evaluation protocol

Research question: **Does closed-loop semantic verification plus targeted repair (Arm D) measurably improve speech correctness over Gradium's native text rewriting (Arms A, B) and over our standalone context-aware verbalization (Arm C)?** Secondary: how much of any gain is just re-sampling (Arm D-RETRY), what coverage the verifier achieves, and at what latency and credit cost.

No result in this file exists yet. Numbers below are definitions or design targets, never findings.

## 1. Independent ground truth

**Principle.** The extractor never produces the labels used to grade the extractor.

**Gold document schema** (`gold/<split>/<doc_id>.json`):
```json
{
  "doc_id": "inv-dev-007", "split": "dev", "layout_family": "invoice_a", "template_id": "inv_a_3",
  "source": "human|generated", "locale": {"date_order":"DMY","number_style":"INDIAN","decimal_sep":".","currency":"INR","lang":"en"},
  "text": "...original document text...",
  "entities": [{
    "id":"e1","span":[112,121],"surface":"₹15,000","type":"money",
    "canonical":{"amount":"15000","currency":"INR","negative":false,"direction":"none","scale":0},
    "role":"invoice_total","role_labels":["invoice total","total"],"critical":true,
    "interp":"resolved","ambiguous_candidates":[],
    "acceptable_spoken":{"type":"canonical_equal","notes":"any parse equal to canonical; amount without paise is acceptable when scale=0"},
    "expected_verbalization_checks":["text_parse(verbalization)==canonical"]
  }],
  "expected_chunks": null
}
```
`acceptable_spoken` is defined by canonical equality plus explicit exceptions, not by string lists, so correct paraphrases ("fifteen thousand rupees" or "rupees fifteen thousand") are not penalized.

**Authoring paths (two, deliberately different):**
1. **Records first, then render.** Structured records (`invoice_no`, parties, line items, totals, dates) are written as data; a renderer produces several surface layouts and writes entity spans/canonicals at render time. Labels come from the records, so the extractor is not involved. Limitation: the renderer's surface formats may share assumptions with the extractor.
2. **Human wild documents.** Documents typed or pasted by the user in styles not produced by the renderer (messy statements, mixed formats, abbreviations), annotated by hand into the same schema before running the extractor on them. At least 3 wild documents in dev, 2 in validation, 4 in test.

**Independence limits to state in the report.** One human plus an AI assistant authored both the generator and the extractor. Mitigations: (a) generator and extractor are separate code paths with separate tests; (b) the sealed test set is produced by a seeded script whose output is written to disk and not shown in any AI session until the freeze (only the SHA-256 is displayed); (c) wild test documents are annotated by the user without the AI's help; (d) a second annotator re-annotates 15% of entities if a person is available (Cohen's kappa reported), else the single-annotator limitation is printed; (e) an annotation validator checks spans point to the stated surfaces and canonicals round-trip through `Decimal`.

**Two corpus levels (to fit credits):**
- **Level 1, text-only corpus** (zero credits): dev 100, validation 50, test 50 documents. Used for extraction, verbalization and parser metrics, and fault-injection tests.
- **Level 2, audio subset** (credit-limited): dev 40, validation 30, test 40 reading chunks, drawn from Level 1 documents with the same split.

## 2. Splits and separation

- **Template-level separation.** Each `template_id` belongs to exactly one split. The test split also contains one **held-out layout family** (for example a bank statement with Dr/Cr columns, if dev and validation use only invoices, receipts and utility bills) plus the wild documents.
- **Entity-value separation.** Values and names are sampled from disjoint pools per split (disjoint amount ranges/digits patterns where the type allows, disjoint name lists, disjoint identifier prefixes). Type distribution is matched across splits.
- **Ambiguity cases.** Each split includes documents whose true interpretation is ambiguous without config (for example `03/04/2026` with no locale); the correct system behaviour is to hold or ask, scored as correct abstention.
- **No test-specific rules.** The sealed test set is read for the first time after freeze. Any rule or threshold change after the sealed run is reported separately as post-hoc and never replaces the frozen results.
- **Hashes.** `dataset_hash` = SHA-256 over canonical JSON of each split; recorded in the notebook before the dev phase ends for test, after generation for others. `config_hash`, `code_hash`, `experiment_id` as in doc 12.
- **Model drift.** Gradium's `default` TTS model alias has changed before (release note 2026-12-02). Record the date, `model_name`, and run the sealed test within one calendar day.

## 3. Experimental arms (controlled)

All arms use the same chunks, voice, `output_format`, STT config, and `temp` (unset, documented default 0.7; run-to-run variance measured in S3).

| Arm | Text sent | `rewrite_rules` | Verification | Repair |
|---|---|---|---|---|
| A | source text unchanged | default (voice language) | verify for scoring only | none |
| B | source text unchanged | `"none"` | verify for scoring only | none |
| C | our verbalization (entity spans only) | default | verify for scoring only | none |
| D | same attempt-1 audio as C (paired) | default | verify | targeted repair, limits per doc 12 |
| D-RETRY | same attempt-1 audio as C | default | verify | blind re-sample of identical text, same attempt and credit limits |

For A, B and C verification is applied *to measure* them; their outputs are not repaired or altered by it. D reuses C's first-attempt audio (paired design, allowed because inputs and parameters are identical). Reuse is only valid for same text, same config, same session; every reused result carries its original session id.
Secondary ablations: dictionary on/off for names/identifiers (P1); boosted vs unboosted STT on name chunks (diagnostic).

Hypotheses (pre-registered here): H1: D has a higher audited critical-entity correct rate than C. H2: C is no worse than A and B (if C is worse, report it). H3: D exceeds D-RETRY. A null or negative result on any hypothesis is reported as such.

## 4. Controls

| ID | Control | Purpose | Cost note |
|---|---|---|---|
| C1 | Spelled twin: fully spelled-out version of the same chunk through TTS then STT | Diagnostic evidence for STT/parser noise floor; not definitive attribution | credits per doc 16 |
| C2 | Human-recorded clips: the user reads about 20 test items; STT only | Bounds STT error on real speech for the same entity types (single speaker, limitation noted) | STT only, small |
| C3 | Seeded-error audio: gold-wrong text (digit change, swapped values, dropped sign, wrong date, wrong id) spoken by live Gradium | Measures verifier false acceptance on real audio without depending on Gradium to err | live TTS |
| C4 | Text-only round trip: verbalized text -> spoken parser -> compare with gold | Catches verbalization/parser inconsistencies before audio | zero credits |
| C5 | Mock-transcript tests for verifier/aligner: scripted transcripts with swaps, sign loss, drops, extras | Deterministic verification tests | zero credits |
| C6 | Cross-config STT: same audio with a second unboosted `delay_in_frames` | Evidence of STT decoding variance on disagreements | STT only |

Keyword boosting (name tokens) runs only as a diagnostic on a subset; its results are tabulated separately and can never raise a status.

## 5. Metrics and definitions

Let `E` be gold entities in the evaluated chunks, `s(e)` the final automated status, `a(e)` the audited truth in {correct, wrong, unclear, unaudited}. Critical subset `E_c`.

**Stage metrics (separate):**
1. **Extraction** (Level 1): entity-level precision, recall, F1 against gold on span (exact), type, canonical, role, criticality, interp; plus exact-match document rate. Reported per type.
2. **Verbalization** (Level 1, C4): fraction of entities whose text-only parse of the verbalization equals gold canonical; plus a style-coverage table.
3. **Spoken-form parser** (Level 1): accuracy on a human-labeled spoken-phrase set (about 150 phrases in dev, 60 in test) written without looking at the parser.
4. **Speech correctness** (Level 2, audited): blinded audit of audio (section 6).
5. **Verification accuracy** (Level 2): verifier decisions vs audited truth.
6. **End-to-end**: document-level outcomes, below.

**Coverage and honesty metrics:**
- Verification coverage = |s in {VERIFIED, CAV, MISMATCH, UNRESOLVED}| / |E| (determinate outcomes).
- Abstention rate = |s in {AMBIGUOUS, UNVERIFIABLE, NEEDS_HUMAN_REVIEW}| / |E|. Coverage + abstention = 1.
- Automated verified rate (AVR) = |s in {VERIFIED, CAV}| / |E|. This is "verified-correct divided by all expected entities" in automated terms. Never replaced by the next metric.
- Accuracy among determinate entities = |{VERIFIED, CAV}| / |determinate|. Always printed with coverage next to it.
- Critical versions of all of the above over `E_c`.
- Document-level critical pass rate (automated) = documents where every critical entity has s in {VERIFIED, CAV}; **audited document-level correct rate** = documents where every critical entity audited `correct`, over audited documents only.

**Verifier quality (against audited truth, entities with a in {correct, wrong}):**
- False acceptance rate (FAR) = P(s in {VERIFIED, CAV} | a=wrong).
- False rejection rate (FRR) = P(s in {MISMATCH, UNRESOLVED} | a=correct).
- Error-detection precision/recall at two operating points: strict (flag = MISMATCH, UNRESOLVED, AMBIGUOUS, NEEDS_HUMAN_REVIEW) and lenient (flag = MISMATCH, UNRESOLVED).
- Abstention rate within audited-correct and audited-wrong classes.
- Seeded-error set (C3) gives FAR on known-bad audio, reported separately because it is constructed, not natural.

**Repair metrics:**
- Correction success rate = first-attempt MISMATCH entities finishing as CAV / first-attempt MISMATCH entities (also at chunk level).
- Correction regression rate = repair attempts that fixed the target but broke a previously verified entity / total repair attempts; plus `final_regressions` (selected attempt worse than attempt 1 for any entity; policy target 0).
- Compare D vs D-RETRY on the same failing chunks (paired).

**Operations:** latency (per chunk first pass; per document including repairs; p50, p95, measured with `time.perf_counter`), credits (ledger sums, reconciled against the credits endpoint before/after each experiment batch; discrepancy beyond 3% flagged), API error and retry counts.

**Statistics.** Proportions with Wilson 95% intervals. Entities within a chunk are correlated, so intervals for entity-level rates use chunk-clustered bootstrap (2,000 resamples, fixed seed). Arm comparisons are paired by chunk: report McNemar exact test on the chunk-level outcome "any critical entity wrong" and a paired bootstrap on rate differences. With about 40 chunks per arm, expect wide intervals; say so. No multiple-comparison claims beyond H1-H3.

## 6. Blinded manual audio audit

Goal: independent speech correctness labels, free of the pipeline's predictions.
1. **Sample frame.** All test chunks for Arms A and D; a random 50% of Arm B and C chunks; all seeded-error clips; C1 twins for failing chunks plus 10 passing; 10% duplicates (to measure the reviewer's own consistency). Stratify and record inclusion probabilities for inverse-probability weighting of headline rates.
2. **Blinding.** An export step creates clips named by random codes, in random order, with arm, chunk status, transcript, expected values and pipeline verdict removed. The reviewer sees only: an audio player and the *gold text for the chunk* (what should have been said).
3. **Free-entry first, then judge.** For each critical entity the reviewer *types the value as heard* (digits, date, id) before seeing a checkbox; a script compares typed value to gold canonical with the same typed-equality used by the verifier. Then the reviewer tags non-numeric issues: pronunciation (E_TTS_PRON), naturalness (1-5), unclear. Typing the heard value reduces confirmation bias versus ticking "correct".
4. **Two passes.** Pass 1 sample. Pass 2 repeats the 10% duplicates after a delay; intra-rater agreement reported. If a second person is available, they audit 20% (Cohen's kappa).
5. **Unblinding.** Done by script after labels are frozen; disagreements between audit and pipeline go to the error-attribution ladder (doc 12 section 11).
6. **Notebook mechanics.** The audit cell plays clips with `IPython.display.Audio`, collects entries via `input()` (or widgets if available), and saves to a JSON file in the working folder after each clip. If neither input mechanism works, the fallback is a printed code list plus a typed Python list in a cell.
7. **Reviewer effort estimate (assumption, check in practice):** about 35 seconds per clip including typing, about 200 clips, about 2 hours.
8. **Limitations printed with results:** single reviewer (unless a second exists), single accent for C2, reviewer fatigue, audit subset is a sample.

## 7. Threats to validity (printed in the notebook)

Format-level circularity between generator and extractor; AI-assisted authorship; synthetic data realism; small n; STT and TTS correlated errors (both neural, possibly similar number-formatting priors); model drift; stochastic TTS; single voice; English only; no scanned or noisy documents; audited sample vs full set; verifier tuned on dev and validation only.

## 8. Reporting template

Table 1 stage metrics; Table 2 per-arm coverage/AVR/critical accuracy/abstention with intervals; Table 3 verifier quality (FAR, FRR, precision, recall, C3 results); Table 4 repair metrics with D vs D-RETRY; Table 5 latency and credits per arm; Table 6 error-attribution counts (definitive vs probable); Section: "Where Gradium worked well / went wrong" with session ids (feeds the 1-5 findings). Every table prints `experiment_id`, dataset/config/code hashes, run date, and whether results are live-run or cached.
