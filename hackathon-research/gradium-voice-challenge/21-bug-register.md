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

| B-22 | S2 | Dograh (Nova-3) | "fourteen ninety five dollars" for $1,495 → VALUE_MISMATCH (L-01) | A pair reading before a currency word keeps both readings (1495 / 14.95) → NEEDS_HUMAN_REVIEW, never a pass |
| B-23 | S2 | Dograh (Whisper), live arm A | STT digit-run times ("at 1430", "1800 hours"), split times ("at 3, 52") and glued "2pm" were missed (L-02, L-10) | Digit-run and split-digit times are read after a time cue; 3-digit runs ("704") → NEEDS_HUMAN_REVIEW; a glued meridiem is split off |
| B-24 | S2 | live arm A | "seven cents" for $0.07 was not parsed (L-09) | Amounts in cents, paise or pence alone are read |
| B-25 | S2 | Dograh (Whisper) | "27th, July 1981" (with a comma) was missed | An ordinal day may be followed by a comma |
| B-26 | S2 | Gradium hard (FR) | Two times under the same label → BINDING_AMBIGUOUS | Siblings sharing a label bind by order when the binding is one-to-one |
| B-27 | S1 | Dograh math | "75% of 200 = 150" spoken "seventy five percent of two fifty" was reported verified, because only the 75% was checked (L-04) | Bare NUMBER entities and operator entities |
| B-28 | **S1** | Dograh audit (introduced and caught in this pass) | `935.490912` matched the new phone rule (dot as separator) and was reduced to digits, so a dropped decimal point was VERIFIED | A single dot is a decimal point, never a phone separator |
| B-29 | S1 | Dograh audit | "148 - 10 = 138" spoken without "minus" was verified | Operators must be heard, in order (OPERATOR_NOT_HEARD) |
| B-30 | S2 | Hyperbots clean | Table cells spoken as "twenty-one ten Australian dollars" were merged into 2,110 | Whitespace columns are rendered with ", " |
| B-31 | S2 | Hyperbots clean | "500mm, seven" and "18x12x10, three" were joined into one identifier | A written code and a spelled digit never join across a comma |
| B-32 | S2 | Dograh | "eighty one KRP" became identifier 1KRP; "26 HR" and "8746 LB" became identifiers | A digit word ending a compound number never starts an identifier; unit abbreviations never join one |
| B-33 | S2 | Dograh math | "705 minus 30" was parsed as 705 and -30 | A minus or hyphen right after a number is binary |
| B-34 | S2 | Dograh (Whisper) | "at 212 719 8201" and "at seven zero two seven…" were taken by the time rules | A time never runs on into more digits |

| B-35 | S2 | live notebook (inv-002) | STT wrote "$23.49. Debit November 4": a trailing direction after a full stop reads as the next line's label → 3 UNRESOLVED | the default style speaks the direction first ("debit of …"); DIGITS_WORD keeps it trailing as a repair alternative |
| B-36 | S2 | live notebook (bk-001) | "50 lb" heard as "50 pounds" (GBP) competed with the USD fare → BINDING_AMBIGUOUS | a different spoken currency counts against binding to a money field; every unlabelled entity gets lead-word labels |
| B-37 | S2 | live notebook (mixed-001) | lead words ("Toyota Camry") were matched anywhere in the 6-word context, so 4.93 and PIN 7719 claimed each other | lead-word labels count only when they immediately precede the value; "R 245 p.m." (digit run + meridiem) is read as a time |

| B-38 | S2 | live held-out (math) | "plus or minus 1" was parsed as -1 → SIGN_LOST on correct speech | "plus or minus" is never a sign |
| B-39 | S2 | live held-out (times) | our verbalization "a m" was heard as "a minute" (as "p m" was earlier heard as "pence meters") | meridiem spoken as written: "a.m." / "p.m." |
| B-40 | **S1** | mutation test | "one point zero" mutated to "one zero" was VERIFIED as 1.0 | "one zero" / "two oh" is a digit sequence (10, 20) |
| B-41 | **S1** | mutation test | "+44 …" heard as "minus four four …" was VERIFIED (phone numbers compare digits only) | SIGN_WRONG when a "+" number is heard with "minus" |
| B-42 | **S1** | mutation test | a dropped "equals" passed because "is" / "makes" / "gives" elsewhere counted as "=" | only "equals" / "equal" / "equalling" satisfy "=" |
| B-43 | S2 | live held-out (coordinates) | Gradium STT wrote "77.1,169" → MISSING | a comma inside a decimal is read in order and sent to review (STT_MALFORMED_NUMBER) |
| B-44 | S2 | mutation test (clean) | 14 false alarms: an unchecked ambiguous date competing for binding; a phone after "at" read as a clock time; a UPS code taken as a phone; "at nineteen forty-nine" read as a time | ambiguous fields absorb their own observation; a time never runs on past a comma into digits; no phone number right after an alphanumeric code; no year reading after a time cue |
| B-45 | S2 | live passages (bk-001) | "dep Nov 20, six fifteen a.m." was transcribed "November 26.15 a.m." in every attempt | repair style CUE_WORDS: "at six fifteen a.m." |
| B-46 | S3 | notebook runtime | the platform stops cells after 5 min, and a long session can end with a RunError that resets it | resumable 230 s run cells; live runners release audio after saving |

| B-47 | S2 | live dev probe | long decimals in WORDS, SPELLED or DIGITS each failed on different numbers (STT wrote 51.342.5, 935.4-90912, 88.7,120); the pause style failed 8/9 | number repair styles WORDS -> SPELLED -> DIGITS; DIGITS only for decimals; repair never re-speaks identical words |
| B-48 | S2 | live dev probe | STT digit formatting inside a decimal ("51.342.5", "935.4-90912") counted as MISMATCH | read in order and sent to review (STT_MALFORMED_NUMBER); dotted dates excluded |
| B-49 | S2 | mutation test per style | "degrees S, one zero four" joined into S104; "180°C" into 180C; "PIN 7719" into PIN7719; "500mm, 21" and "30 km/h" joined; 13.0408 / 88.7120 skipped as version-like | compass-letter, symbol-glue, label-caps, unit-suffix rules; only 2-digit version-like fractions are skipped |
| B-50 | S2 | round-2 mock (raw text) | "$2.3B", "two point three billion", "1.5 million units" and "at 404 Walnut Pl" failed on correct text | magnitude suffix and spoken decimal + scale; scale words fold into bare numbers; no clock time before a capitalised name |
| B-51 | S3 | notebook | native memory leak of ~14 MB per live sentence (1 GiB limit) reset the kernel during long runs | one forked child process per hard sentence; memory stays flat |

## Open limitations (documented, not fixed)

| ID | Sev | Description | Evidence |
|---|---|---|---|
| L-01 | S2 | Colloquial pair readings ("fourteen ninety five dollars" for $1,495) go to human review (by design since B-22) | Nova-3, 16 of 85 correct-labelled currency records |
| L-02 | S2 | Times transcribed as digit runs without a separator ("704", "118", "352") cannot be separated from numbers by an answer-blind parser; flagged | Whisper, 49 of 98 correct-labelled time records |
| L-03 | S2 | SROIE receipts: 33 % of totals not captured; 13 % of captured "totals" are a different total line (tax-summary column, pre-rounding amount) | 157 dev+val receipts |
| L-04 | S2 | Still not checked: ordinals, fractions, unit words, ISBNs, URLs, versions, ranges, legal citations, street and compass words. Cardinals, decimals, phone numbers and operators are checked since B-27 | Dograh coverage 0 for those categories |
| L-05 | S1-risk | Non-English text with English-looking numbers is still extracted and spoken with an English voice; only decimal-comma/grouping forms abstain | hard sentences DE/ES/FR/PT |
| L-06 | S2 | Dr/Cr with a full stop from the STT stays DIRECTION_LOST (kept conservative); avoided since B-35 by speaking the direction first | notebook inv-002 |
| L-07 | — | All speech-correctness numbers are verifier-estimated; no listening audit has been done | — |
| L-09 | S2 | `$0.07` spoken/heard as "seven cents" (no major unit) is not parsed as money; flagged | live arm A, 1 entity |
| L-10 | S2 | Gradium STT returns 24-hour times as digit runs ("1430", "1800") — flagged in raw arms, repaired by arm D | live, 5 of 42 entities |
| L-08 | — | Dograh labels are automatic and noisy; agreement tables are leads, audited by reading text only | doc 20 |
| L-11 | S2 | Phone numbers read as group cardinals ("five hundred three, eight hundred four, …") are flagged; reassembling them would need the expected value | Nova-3, ~30 phone records |
| L-12 | S2 | 3-digit STT time runs ("at 704") and colloquial pairs go to human review even when the audio was right | Whisper: 11 time records; Nova-3: 32 unit records |
| L-13 | S2 | Raw forms '4.2 million U.S. dollars' and '2.3b dollars' are not parsed as money (found in round 2, after the freeze). **Fixed 18 Dec** (commit a0d8b29) | round-2 raw arm, 2 values |
| L-14 | S2 | STT dropping a zero thousands group ('$4,4,789.85' for $4,004,789.85) cannot be recovered answer-blind. **Mitigated 18 Dec**: zero-padded candidate sends it to review, and repair then tries a SPELLED money style | round-2 pipeline arm, 1 value |
| L-15 | S2 | STT attaches an identifier's last spelled digit to the next number ('L-2208-K, seven 1,200' for 'L-2208-K7, 1,200 units'): the number goes to review | round-3 pipeline arm, 1 value |
| L-16 | S2 | STT puts a comma inside a coordinate decimal in every attempt ('81.6,861' for 81.6861): review, never a pass | round-3 pipeline arm, 1 value |
