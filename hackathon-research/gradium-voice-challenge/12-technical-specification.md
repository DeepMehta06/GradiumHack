# 12 Technical specification

Pure Python 3, standard library plus `requests`. Everything lives in the TensorTonic notebook (rule 4). Money uses `decimal.Decimal` only; floats are banned in any financial path (enforced by a unit test that scans schemas for `float`).

## 1. Modules and contracts

| Module | Responsibility | Inputs -> Outputs |
|---|---|---|
| `config` | Frozen, hashable `RunConfig` and `DocumentConfig` | defaults -> config + `config_hash` |
| `schemas` | Dataclasses, enums, validation | n/a |
| `locale` | Number/date/currency conventions, ambiguity detection | text + `DocumentConfig` -> `LocaleEvidence` |
| `understand` | Blocks, field roles, criticality | text -> `Document` |
| `extract` | Entity extraction with candidates | `Document` -> entities (may be AMBIGUOUS) |
| `verbalize` | Handlers + styles; text-only self-check | entity + style -> `Verbalization` |
| `plan` | Reading chunks | `Document` -> `Chunk[]` |
| `gradium_http` | TTS/STT/credits clients, retries, timeouts, session ids | requests -> `TtsResult`, `SttResult` |
| `audio` | WAV validation and safe assembly | bytes -> `AudioInfo`, concatenated WAV |
| `spoken` | Answer-blind spoken-form parser | transcript -> `ObservedEntity[]` |
| `align` | Field-aware one-to-one alignment | expected + observed -> `Binding[]` |
| `status` | Status engine and evidence | bindings -> `EntityResult[]`, `ChunkResult` |
| `repair` | Transform registry, attempt history, selection | failing chunk -> new attempt or stop |
| `budget` | Ledger + `BudgetGuard` | planned call -> authorize/deny |
| `report` | HTML/JSON/Markdown outputs | results -> artifacts |
| `eval` | Gold loader, metrics, audit tools | gold + results -> metrics |
| `tests` | Deterministic tests, `FakeGradium` transport | n/a |

## 2. Data schemas (typed)

```python
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Optional, Union

class EntityType(str, Enum):
    MONEY="money"; NUMBER="number"; DATE="date"; TIME="time"; PERCENT="percent"
    IDENT="ident"; NAME="name"; ABBREV="abbrev"; QUANTITY="quantity"

class Direction(str, Enum): DEBIT="debit"; CREDIT="credit"; NONE="none"

@dataclass(frozen=True)
class Money:
    amount: Decimal              # always non-negative magnitude
    currency: Optional[str]      # ISO code or None if unresolved (then AMBIGUOUS)
    negative: bool
    direction: Direction
    scale: int                   # decimal places as written (2 for "1,250.50"), kept for precision checks

@dataclass(frozen=True)
class Percent: value: Decimal; scale: int
@dataclass(frozen=True)
class DateV: year: int; month: int; day: int            # only constructed when interpretation is RESOLVED
@dataclass(frozen=True)
class TimeV: hour: int; minute: int; tz: Optional[str]
@dataclass(frozen=True)
class Ident: value: str                                  # exact character string, leading zeros kept
@dataclass(frozen=True)
class Number: value: Decimal; scale: int
@dataclass(frozen=True)
class Quantity: value: Decimal; unit: str
@dataclass(frozen=True)
class Name: value: str
Canonical = Union[Money, Percent, DateV, TimeV, Ident, Number, Quantity, Name]

class Interp(str, Enum): RESOLVED="resolved"; ASSUMED_FROM_CONFIG="assumed_from_config"; AMBIGUOUS="ambiguous"

@dataclass
class Entity:
    id: str; chunk_id: str; type: EntityType
    span: tuple[int, int]                  # character offsets in source text
    surface: str
    canonical: Optional[Canonical]         # None when AMBIGUOUS
    candidates: list[Canonical]            # >1 only when AMBIGUOUS
    interp: Interp
    interp_evidence: list[str]             # e.g. ["config.date_order=DMY"], ["unambiguous day 25"]
    role: str                              # "invoice_total", "amount_paid", "due_date", ...
    role_labels: list[str]                 # spoken label phrases, e.g. ["invoice total", "total"]
    critical: bool
    order: int                             # index within chunk, spoken order

@dataclass
class Chunk: id: str; doc_id: str; text: str; entities: list[Entity]; block_ids: list[str]

@dataclass(frozen=True)
class Verbalization:
    entity_id: str; style: str; text: str
    self_check_value: Optional[Canonical]  # value recovered by the TEXT-ONLY spoken parser; must equal canonical
    emits_tags: bool                       # contains <break> etc.

@dataclass
class ObservedEntity:
    type: EntityType; values: list[Canonical]   # >1 value means parse-ambiguous
    token_span: tuple[int, int]; context: list[str]   # up to 6 preceding tokens
    flags: set[str]                              # {"sign_word","currency_word","decimal_spoken","digit_token"}

@dataclass
class Binding:
    expected_id: Optional[str]; observed_idx: Optional[int]
    basis: str                       # "LABEL", "LABEL+POSITION", "POSITION_ONLY", "VALUE_ONLY", "NONE"
    confidence: float; margin: float; label_affinity: float

class Status(str, Enum):
    VERIFIED="VERIFIED"; CORRECTED_AND_VERIFIED="CORRECTED_AND_VERIFIED"; MISMATCH="MISMATCH"
    AMBIGUOUS="AMBIGUOUS"; UNVERIFIABLE="UNVERIFIABLE"; UNRESOLVED="UNRESOLVED"; NEEDS_HUMAN_REVIEW="NEEDS_HUMAN_REVIEW"

@dataclass
class EntityResult:
    entity_id: str; status: Status; codes: list[str]      # e.g. ["SWAPPED_VALUES"], ["SIGN_LOST"]
    expected: Optional[Canonical]; observed: list[Canonical]
    binding: Optional[Binding]; evidence: list[str]       # human-readable evidence list

@dataclass
class Attempt:
    n: int; transform_key: str; verbalization_text: str
    tts: "TtsResult"; stt: "SttResult"; results: list[EntityResult]
    credits: int; selected: bool; rejected_reason: Optional[str]

@dataclass
class ChunkResult: chunk_id: str; attempts: list[Attempt]; final: list[EntityResult]; stop_reason: str
```

Gold-corpus schema is in 13-evaluation-protocol.md and shares `EntityType`, canonical classes and `Interp`.

## 3. Locale and ambiguity

`DocumentConfig`: `date_order` in {DMY, MDY, YMD, UNKNOWN}; `number_style` in {INDIAN, INTERNATIONAL, EUROPEAN, UNKNOWN}; `decimal_sep` in {".", ",", UNKNOWN}; `default_currency` (optional); `ambiguity_policy` in {BLOCK, ASSUME_CONFIG}; `lang` ("en").
Rules (all deterministic; every inference writes evidence strings):
- **Dates.** All-numeric `a/b/yyyy` with both a,b <= 12 is AMBIGUOUS unless `date_order` is set. A component > 12 resolves the order for that entity only; it may also be recorded as *evidence for the document* but does not set the document order unless at least two unambiguous dates agree and none contradict (otherwise stays UNKNOWN). Month names resolve unconditionally. Two-digit years are AMBIGUOUS unless config sets a pivot. Policy `BLOCK` (default in the UI): entity is not spoken as an interpreted date; chunk is held until the user chooses (status NEEDS_HUMAN_REVIEW if skipped). Policy `ASSUME_CONFIG` (benchmarks with a gold locale): interp = ASSUMED_FROM_CONFIG, reported as such.
- **Number grouping.** `1,25,000` implies INDIAN; `1,250,000` implies INTERNATIONAL; `1,250` is the same value under both (no ambiguity). `1.250` is AMBIGUOUS between 1250 (EUROPEAN thousands) and 1.25 unless `decimal_sep` is set or three-digit groups repeat (`1.250.000`).
- **Currency.** `INR`/`₹` resolve; `Rs`/`Rs.` resolves to INR only if `default_currency` or document evidence (`₹`/INR elsewhere) says so; `$` never resolves without config (USD vs others). No currency evidence -> currency=None -> AMBIGUOUS for critical money (spoken without a currency word is itself a flagged choice).
- **Negative / direction.** `-500`, `(500)`, `500-` set `negative`. `Dr`/`Cr` set `direction` (not sign) because their meaning depends on account perspective; both are spoken words ("debit", "credit") and both are required in the verifier.
- **Lakh/crore.** Spoken-parser multipliers: lakh=10^5, crore=10^7; verbalization style INDIAN_WORDS exists; never auto-selected without INDIAN number style evidence.
- **Leading zeros / identifiers.** IDENT never passes through numeric parsing. `0012345678` stays a string; verbalized digit-by-digit in groups.
- **Decimals.** Parse with `Decimal(str)`; `scale` preserved; equality of value plus a precision check: `1,250.50` spoken as "one thousand two hundred fifty" fails with PRECISION_LOST; `1,250.00` spoken without fractional part passes (documented acceptable form).
- **Financial abbreviations.** Table: Dr/Cr, A/c, a/c no., No., Ltd, Pvt, GST, GSTIN, PAN, IFSC, UPI, NEFT, RTGS, IMPS, EMI, TDS, p.a., Rs. Each has an expansion and a `spell_letters` flag (IFSC, GSTIN, PAN, UPI, NEFT, RTGS, IMPS, TDS: letter-by-letter; EMI: letter-by-letter; GST: letter-by-letter). How Gradium reads each is unverified; S5 measures.

## 4. Verbalization

Each handler: `parse(surface, ctx) -> Entity`, `verbalize(entity, style) -> Verbalization`, `text_parse(verbalization.text) -> Canonical` (a text-only inverse used as a zero-credit self-check; if the self-check does not equal the canonical, the style is rejected before any API call: error E_VERBAL).

Styles per type (ordered; the first is the default, the rest are repair transforms):
- MONEY: `NUMERIC_WITH_WORD` (default: digits plus an explicit currency word, e.g. "1,25,000.50 rupees", relying on Gradium's own rewriting so that Arm C isolates our context handling and not number-to-words conversion); `INDIAN_WORDS`; `INTL_WORDS`; `GROUPED_WITH_BREAK` (pause before the currency word).
- DATE: `MONTH_ORDINAL` ("September 14th, 2026"); `DAY_OF_MONTH` ("the 14th of September 2026"); `SPELLED_DIGITS` (year as "twenty twenty six").
- TIME: `AMPM_WORDS` ("3 p.m."); `SPOKEN_WORDS`.
- PERCENT: `WORD_PERCENT` ("8.75 percent"); `SPELLED` ("eight point seven five percent").
- IDENT: `GROUPS_4_3_2`; `CHAR_BY_CHAR_COMMAS`; `CHAR_BY_CHAR_BREAKS` (`<break time="0.2s" />` between groups, spaces around tags per docs).
- NAME: `AS_WRITTEN`; `ALIAS_RESPELL` (from an explicit alias table, never automatic); pronunciation dictionary optional P1.
- ABBREV: `EXPAND_WORDS`; `SPELL_LETTERS`.

Defaults for Arm C vs Arm A/B are defined so the delta is attributable: Arm A and B send the *source text unchanged*; Arm C replaces only entity spans by their default verbalization (non-entity text unchanged) and adds the required label/currency/direction words.

## 5. Spoken-form parser (answer-blind)

Input: transcript tokens only. It does not receive expected values. Output: `ObservedEntity[]` in transcript order.
Grammar (deterministic, table-driven):
- Digit tokens with optional separators and currency symbols; number words 0-99, hundred, thousand, lakh, crore, million, billion, "point", "and", "double/triple", "oh/zero"; decimals; ordinals; fractions out of scope.
- Dates: month names, ordinals, 4-digit years, "twenty twenty six" forms; `a/b/y` digit forms returned as AMBIGUOUS candidates (never resolved without config).
- Time: "3 p m", "fifteen thirty", "half past".
- Percent: "percent", "per cent", "%".
- Currency words: rupees, paise, dollars, cents, euros, pounds; sign words: minus, negative, debit, credit, "in brackets"; units out of a fixed list.
- Idents: runs of single letters/digits (including NATO-less letter names "A B C") joined; "double five" expands.
- Ambiguity: when several parses exist ("one fifty" = 150 or 1.50; "twenty five hundred" = 2500), emit `values` with all candidates; downstream rule: pass only if the candidate set is a singleton equal to canonical.
- Never dedupes, never drops unexpected entities.
Parser correctness is tested on a separate human-labeled spoken-phrase set (13 §6), independent of the verbalizer.

## 6. Field-aware alignment

**Inputs.** Expected entities `E_1..E_n` (spoken order; `role_labels`, type, canonical) and observed `O_1..O_m` (transcript order; `context` window of 6 tokens).

**Costs** (weights are config constants, frozen before the test run):
- `compat(E,O)`: infinite if types differ, except NUMBER-vs-MONEY where a missing currency is flagged CURRENCY_NOT_SPOKEN rather than forbidden.
- `label_affinity(E,O) in [0,1]`: best token-overlap (Jaccard on lowercase stemmed tokens, plus a small synonym table: total/grand total, due/payable, paid/received) between any `E.role_labels` phrase and `O.context`.
- `pos_cost(E,O)`: `|rank_same_type(E)/n_same_type(E) - rank_same_type(O)/n_same_type(O)|`.
- `value_hint(E,O)`: 1 if `O.values == {E.canonical}` else 0. **Weight is capped at 0.15, label weight 1.0, position weight 0.5**, so value equality alone can never outweigh a conflicting label.
- `match_cost = 1.0*(1-label_affinity) + 0.5*pos_cost - 0.15*value_hint`.
- Gaps: missing-expected 1.2 (critical 1.5); unexpected-observed 0.9.

**Algorithm.** Monotone global alignment by dynamic programming (Needleman-Wunsch form, O(nm)); chunks are small (n,m <= ~10). Monotone because speech preserves spoken order; an out-of-order transcript is itself flagged `ORDER_VIOLATION` (evidence for STT or TTS reordering) and falls back to Hungarian-style assignment without the monotone constraint, with every binding marked low-confidence. No SciPy dependency; both routines are ~40 lines.

```
def align(E, O):
    cost = matrix(n+1, m+1); back = ...
    for i,j: cost[i][j] = min(cost[i-1][j-1] + match_cost(E[i],O[j]) if compat else INF,
                              cost[i-1][j] + gap_missing(E[i]),
                              cost[i][j-1] + gap_unexpected(O[j]))
    return traceback
def margin(E_i, O_j): re-run align with pair (i,j) forbidden; margin = alt_total - best_total
```

**Binding confidence.** `confidence = label_affinity` when label evidence exists, else a function of position only (`POSITION_ONLY`, capped at 0.6). `VALUE_ONLY` is never a basis for a pass.
**Ambiguous alignment** is declared when `margin < 0.25`, or when a critical entity has `label_affinity < 0.3` and its chunk contains another entity of the same type with a different canonical value. Result: status AMBIGUOUS (not VERIFIED).

**Decision per expected entity** (after alignment):
1. No bound observed entity: MISSING -> MISMATCH (code MISSING), unless the transcript is empty or STT errored -> UNVERIFIABLE (code STT_EMPTY).
2. Bound, observed has multiple candidate values -> AMBIGUOUS (code PARSE_AMBIGUOUS).
3. Bound, singleton value: compare typed fields. All equal (value, sign, currency, direction, scale-compatible) and binding confident -> VERIFIED. Else MISMATCH with the first applicable code in this order: `SWAPPED_VALUES`, `SIGN_LOST`, `DIRECTION_LOST`, `CURRENCY_MISMATCH`, `CURRENCY_NOT_SPOKEN`, `PRECISION_LOST`, `UNIT_MISMATCH`, `VALUE_MISMATCH`.
4. Entity type without a reliable parser (names, some abbreviations): VERIFIED only on exact case-insensitive token equality; otherwise UNVERIFIABLE (never "VERIFIED by fuzzy similarity"). Fuzzy similarity is shown as advisory evidence only.
5. Unexpected observed entities of a type that can carry critical information (money, date, time, percent, ident): chunk-level code `UNEXPECTED_ENTITY`; the chunk cannot be fully VERIFIED, affected entities adjacent in alignment move to NEEDS_HUMAN_REVIEW if binding is not confident.

**Swap detection.** After binding, for any pair of expected entities (a,b) of the same type: if `observed(a) == canonical(b)` and `observed(b) == canonical(a)` and the canonicals differ, both receive MISMATCH code SWAPPED_VALUES. Two equal canonicals swapped are indistinguishable and have no semantic effect (documented, not hidden).
**Duplicates.** Multiset accounting: if canonical value v occurs k times in expected and r times observed, then `min(k,r)` can be matched by label/position and `k-r` become MISSING (or `r-k` UNEXPECTED). Same-value duplicates bound by POSITION_ONLY are reported with that basis.
**Worked example.** Expected [total=15000 label "invoice total", paid=10000 label "amount paid"]; observed [10000 ctx "invoice total", 15000 ctx "amount paid"]. Labels bind (total,O1) and (paid,O2); values differ -> pair swap detected -> both MISMATCH SWAPPED_VALUES. A value-only matcher would have passed both.

## 7. Status engine

| Status | Meaning | Emitted when |
|---|---|---|
| VERIFIED | Automated pass on the first attempt, not independently audited | rule 3 above, no chunk-level blockers |
| CORRECTED_AND_VERIFIED | Automated pass after at least one repair attempt, full chunk re-verified, no regression | repair engine final |
| MISMATCH | Determinate disagreement between expected and observed | rules 1, 3 |
| AMBIGUOUS | Evidence insufficient to decide (parse or alignment) | rules 2, ambiguity |
| UNVERIFIABLE | The verifier cannot judge this entity/type or STT produced nothing | rules 1, 4 |
| UNRESOLVED | MISMATCH persists after the attempt/credit limit | repair engine |
| NEEDS_HUMAN_REVIEW | Conflicting or insufficient evidence after extra diagnostics, or ambiguous input held for a decision | policy |

Hard rules: only `VERIFIED` and `CORRECTED_AND_VERIFIED` render as passed; anything uncertain is never rendered as verified; UI wording for those two statuses always includes "automatic". AMBIGUOUS does not trigger TTS repair (the doubt is on the listening side); it triggers at most one diagnostic **STT-only** re-run with a different unboosted `delay_in_frames`; two configs agreeing on a determinate result upgrades the status, disagreement gives NEEDS_HUMAN_REVIEW.

## 8. Evaluation bias controls (in code)

- Primary STT config: `{"language":"en"}` plus a pinned `delay_in_frames`; no `keywords`.
- Diagnostic configs are separate `SttResult`s tagged `diagnostic=True`. A boosted pass over an unboosted MISMATCH produces NEEDS_HUMAN_REVIEW, never VERIFIED. Keywords contain only name tokens; numerals/idents are never boosted.
- The verifier receives expected entities only after the parser has produced observations (separate function signatures prevent the parser from seeing answers; a test asserts the parser module imports no schema containing expected values).
- Thresholds and weights are read from the frozen config; a test fails if config hash differs from the recorded freeze hash on the sealed-test run.
- Other leakage sources checked: label words in the spoken text (allowed: they come from the source, not the answer); same voice and TTS settings in dev/test (declared); STT language prior pulling toward plausible numbers (measured by C2/C3); auditor seeing predictions (blinded); tuning on validation (counted runs); AI assistant seeing test gold (withheld); reusing test data for repair-order selection (forbidden, enforced by the freeze).

## 9. Repair engine

**Transform registry.** Per entity type, an ordered list of transforms `T(spec) -> spec'` acting on the *verbalization spec* (styles, tags, `json_config` knobs), never on source text. Chunk-level knobs: `rewrite_rules` in {default, "none"}, `padding_bonus` in {0, +1.0} for IDs, `<break>` insertion.

**Loop** (per failing chunk):
```
state: history[], tried=set(), best=attempt_1
while stop_reason is None:
    targets = entities with status MISMATCH (not AMBIGUOUS/UNVERIFIABLE)
    if not targets: stop("clean")
    if attempts >= RUN.max_attempts_per_chunk (default 3): stop("attempt_limit")
    plan = first untried (entity, transform) for the highest-priority failing critical entity
           (priority: critical first, then document order), combining transforms for several
           failing entities in the same chunk into ONE attempt only if they act on different spans
    if plan is None: stop("no_untried_transform")
    key = hash(chunk_id, sorted(entity->transform_id), sorted(chunk_knobs)); if key in tried: skip
    cost = estimate(plan); if not BudgetGuard.authorize(cost, phase): stop("budget")
    pre-check: text-only self-check of the new verbalization for ALL entities; if any canonical changes -> reject without spending credits
    attempt = run TTS + STT (unboosted) on the whole chunk, verify the whole chunk
    reject if any previously VERIFIED entity is not VERIFIED now (regression)
    score = (critical_mismatches, total_mismatches, unexpected, abstentions, n_tags_inserted, attempt_n)  # lexicographic, lower better
    best = min(best, attempt, key=score); tried.add(key)
final = best; if best has MISMATCH -> UNRESOLVED else CORRECTED_AND_VERIFIED if best is not attempt_1 else VERIFIED
```
- Deterministic: transform order is fixed by the registry; no randomness except TTS sampling, which is recorded.
- Transient API failures are retried by the HTTP layer and are not "repair attempts".
- Regenerates the whole chunk (TTS is chunk-level); preservation of correct entities is enforced by regression rejection, not by splicing audio.
- Semantics preserved because transforms cannot edit non-entity source text and every verbalization passes the zero-credit text-only self-check first.
- Full history: every attempt, transform key, text sent, session ids, results, credits, reasons rejected.
- Arm D-RETRY: identical to the loop except the "transform" is a no-op (same text, new sample) and the same limits apply.
- Optional LLM (P2 only): not in the runtime path.

## 10. Engineering requirements

- **HTTP layer.** `requests.Session`; timeouts `(connect 10 s, read 60 s TTS / 120 s STT)` (starting values, tune from S2); retry on connection errors, timeouts, 429, 5xx with exponential backoff `0.5 * 2^k` s plus jitter, max 3; no retry on other 4xx; free-plan session cap (error text "Session is too long ... [1008]") surfaces as a typed error; each retry that returns billable audio is ledgered.
- **Session ids.** Header `X-Gradium-Session-Id` copied to every result and log line; missing header is logged as `session_id=None` (and S2 determines whether this is expected for STT).
- **Structured logging.** JSON lines to the working folder: `ts, run_id, experiment_id, call_id, op, chunk_id, attempt, session_id, chars, audio_s, credits_est, latency_ms, http_status, error`. No API keys, no document text beyond the chunk id unless `LOG_TEXT=True`.
- **Config.** Frozen dataclass; `config_hash = sha256(canonical_json)`; `experiment_id = sha256(dataset_hash + config_hash + code_hash + date)[:12]`; `code_hash` is the hash of the concatenated notebook code cells.
- **Audio validation.** `wave.open` on the returned bytes; require PCM, 1 channel, 2-byte samples, 48,000 Hz; duration > 0.3 s; chars-per-second within a configurable band (0.5x to 2x of the measured median) else flag `AUDIO_SUSPECT` (possible truncation or silence); RMS above a silence floor.
- **Safe assembly.** Validate identical parameters, concatenate frames with fixed 250 ms silence joins, write to a new file, never mutate source chunk audio, verify output duration equals sum of parts plus joins.
- **Input validation.** UTF-8 only, size cap, chunk length <= 1,500 chars (free-plan limit), refusal of text with unresolved BLOCK ambiguities in automatic mode.
- **Graceful failure.** Chunk-level failures are recorded as UNVERIFIABLE with cause; one failed chunk never aborts the document run; all state is checkpointed per chunk so a rerun resumes.
- **Tests.** (a) Deterministic unit tests for handlers, parsers, aligner, status engine, locale, config hashing, ledger arithmetic (`Decimal`/int only). (b) `FakeGradium` transport with scripted transcripts and audio bytes (synthesized sine WAVs) to test the pipeline and repair loop with zero credits, including fault injection: swapped values, sign lost, dropped entity, extra entity, empty transcript, 429 then success, truncated WAV. (c) Mutation-style tests: wrong extraction, wrong verbalization, wrong verification each must be caught by the intended layer. (d) Live integration tests, 3 tiny calls, guarded and opt-in (`RUN_LIVE_TESTS`). A `run_all_tests()` cell prints pass/fail counts so Save & Run All shows evidence in text.

## 11. Error taxonomy

| Code | Stage | Definitive evidence | Probable evidence (not definitive) |
|---|---|---|---|
| E_EXTRACT | extraction | gold vs extractor output differs (type, span, canonical, role, interp) | none needed |
| E_VERBAL | verbalization | text-only parse of the verbalization differs from gold canonical, or acceptable-forms list excludes it | none needed |
| E_AMBIG_INPUT | input | gold marks the entity ambiguous; pipeline guessed or held | n/a |
| E_TTS_SEM | TTS | blinded audit: audible value differs from gold (different number/word spoken) | original fails, spelled twin passes; STT configs agree on wrong value |
| E_TTS_PRON | TTS | blinded audit: right words, wrong sound/stress/letter reading (e.g., abbreviation) | transcript differs only in near-homophone forms |
| E_STT | STT | audit says audio correct, transcript wrong or missing | twin also fails; human-recorded control shows similar STT errors; other unboosted config hears it right |
| E_PARSE | parser | audit says audio correct, transcript text correct, parser output wrong (reproduced by calling the parser on the transcript text) | n/a |
| E_ALIGN | aligner | audit ok, transcript ok, parse ok, binding wrong (reproduced offline) | n/a |
| E_UNATTRIB | any | none of the above can be established | default for unaudited disagreements |

Attribution ladder (first match wins): E_EXTRACT -> E_VERBAL -> E_AMBIG_INPUT -> audited audio (TTS vs not) -> if audio fine: transcript (E_STT) -> parse (E_PARSE) -> binding (E_ALIGN) -> else E_UNATTRIB. Spelled twins, multi-config STT and the human-recorded control are listed under "probable" only; reports print definitive and probable counts separately.
