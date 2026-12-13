# 21 — Bug register (found by the public-benchmark and fuzz work, 13 Dec 2026)

Severity: **S1** silent wrong value or wrong claim of verification; **S2** false reject / lost coverage (fail-safe but wasteful); **S3** robustness. Every fixed item has a regression test in `tests/test_bench_regressions.py` or `tests/test_fuzz_faults.py` that failed before the fix. "Found by" names the benchmark that exposed it. Fixes are general rules, not rules keyed to individual benchmark sentences.

## Fixed

| ID | Sev | Found by | Defect | Fix |
|---|---|---|---|---|
| B-01 | S2 | Hyperbots | Labels `Invoice #`, `Bill No.`, `PO Number`, `Total Due`, `Sales Tax`, `VAT`, `Date of Issue`, two-column mid-line labels not recognised; oracle recall 0.385 (invoice no. 45 %, PO no. 0 %) | label vocabulary, `#`→"no" normalisation, mid-line label rule |
| B-02 | S2 | Hyperbots | Whitespace-aligned line-item tables ignored (1 % of line values found) | header + row detection, unit-price/amount roles, document-level currency evidence only when unambiguous |
| B-03 | S1 | tests | A sentence followed by a label (`Invoice #INV-… . Bill to: …`) was swallowed as one label, losing the identifier | label may not span a sentence boundary |
| B-04 | S1 | Hyperbots | A$ / C$ / US$ / "Australian dollars" unsupported; amounts silently spoken as plain "dollars" | AUD/CAD currencies in extractor, verbaliser and parser |
| B-05 | S1 | Hyperbots clean round trip | Parser: an identifier prefix swallowed the next digit word ("LTL 5 three hundred thirty-nine euros" → ident LTL53 and €139.79 instead of €339.79) | digit word followed by a scale/currency/minor word starts a number, never extends an identifier |
| B-06 | S2 | Hyperbots | Parser: label context cut at an abbreviation full stop (`Bill No.:`) → label affinity lost → needless human review | abbreviation period does not end the context |
| B-07 | S1 | Hyperbots | Bare `Total` unrecognised and the line-item role "total" stole the grand total → SWAP_SUSPECTED; `Date` vs `Due Date` ambiguous | `Total` label; a label already claimed by a longer sibling label is down-weighted |
| B-08 | S2 | Gradium hard | Aligner position score counted observed entities of other types (two times around "500 mg" → BINDING_AMBIGUOUS) | rank within type |
| B-09 | S2 | Dograh (Whisper) | `$1,814,342.28, including…` lost its decimals in the tokeniser → PRECISION_LOST on correct audio | trailing comma after a decimal amount no longer breaks the token |
| B-10 | **S1** | Gradium hard | `19,99 €` extracted as **€99**, `12,5 %` as **5 %** (decimal comma) | decimal-comma / foreign grouping → AMBIGUOUS, not interpreted, listed |
| B-11 | **S1** | Gradium hard | Currency codes matched inside words: `Conteneur 2210` → **2210 EUR** | letter codes need word boundaries; `euro(s)` read whole |
| B-12 | S1 | Gradium hard | `6.5.0-14` produced a date `5.0-14`; `1:25,000` produced a time `1:25` | boundary look-arounds on numeric dates and times |
| B-13 | S1 | Gradium hard | `40-60 euro`: only `60 euro` extracted and "verified" while `40` was hidden by the uncovered-token check; parser read `40-sixty` as a minus | half-range with one marker → AMBIGUOUS; uncovered-token check is per digit; parser: hyphen directly after a number is not a sign |
| B-14 | S1 | Gradium hard | `order 1183 492` captured only `1183` | space-grouped digit groups stay with an id label (not before months/units/times) |
| B-15 | **S1** | SROIE | `TOTAL QTY : 8` read as **invoice total, money 8** (label prefix match) | label blockers (qty, items, id, card, rate, …) |
| B-16 | **S1** | benkum | `₹2 Cr` (2 crore) read as ₹2 **credit** | short `Cr` amounts without grouping or two decimals → AMBIGUOUS |
| B-17 | S2 | Dograh | Hour-only `7 PM` not extracted; spoken `seven oh four` / `four fifty two` / `seven P M` not parsed as times; meridiem-less source vs meridiem-less speech flagged ambiguous | hour-only meridiem times; cue-gated word times (`at`, `by`, `until`…); case-insensitive "P M"; compare like with like when the source has no meridiem |
| B-18 | S3 | fault injection | STT transcript `None` crashed the verifier; one voice/API exception aborted a whole document run; budget stop returned no per-entity results | transcript coerced to text; exceptions contained per chunk with `VOICE_ERROR` / `NOT_ATTEMPTED` NEEDS_HUMAN_REVIEW results |
| B-19 | S2 | SROIE | Label on one line, value on the next (OCR layout) never bound (3/141 totals found) | label-only line + value-only line merge (typed value patterns only) |
| B-20 | S2 | SROIE | `TOTAL (EXCLUDING GST)` labelled invoice total | pre-tax qualifiers give role `subtotal` |

| B-21 | S2 | hard suite (self-inflicted) | The new cue-gated word-time parser pre-empted "at eleven fifty p m", producing meridiem-less alternatives → NEEDS_HUMAN_REVIEW on 24-hour times (EN round trip fell 96→90) | word-time rule defers when a meridiem/o'clock follows; regression test added |

## Open limitations (documented, not fixed)

| ID | Sev | Description | Evidence |
|---|---|---|---|
| L-01 | S2 | Colloquial pair readings ("fourteen ninety five dollars" for $1,495) are flagged | Nova-3, 16 of 85 correct-labelled currency records |
| L-02 | S2 | Times transcribed as digit runs without a separator ("704", "118", "352") cannot be separated from numbers by an answer-blind parser; flagged | Whisper, 49 of 98 correct-labelled time records |
| L-03 | S2 | SROIE receipts: 33 % of totals not captured; 13 % of captured "totals" are a different total line (tax-summary column, pre-rounding amount) | 157 dev+val receipts |
| L-04 | S2 | Not extracted at all: bare cardinals, decimals, ordinals, fractions, phones, units, ISBN, URLs, versions, drug doses (reported as "not checked") | Dograh coverage 0 for those categories |
| L-05 | S1-risk | Non-English text with English-looking numbers is still extracted and spoken with an English voice; only decimal-comma/grouping forms abstain | hard sentences DE/ES/FR/PT |
| L-06 | S2 | Dr/Cr with a full stop from the STT stays DIRECTION_LOST (kept conservative) | notebook inv-002 |
| L-07 | — | All speech-correctness numbers are verifier-estimated; no listening audit has been done | — |
| L-09 | S2 | `$0.07` spoken/heard as "seven cents" (no major unit) is not parsed as money; flagged | live arm A, 1 entity |
| L-10 | S2 | Gradium STT returns 24-hour times as digit runs ("1430", "1800") — flagged in raw arms, repaired by arm D | live, 5 of 42 entities |
| L-08 | — | Dograh labels are automatic and noisy; agreement tables are leads, audited by reading text only | doc 20 |
