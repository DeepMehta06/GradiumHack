# 11 Final architecture (supersedes 10-revised-architecture.md)

Frozen 2026-12-13 pending the spike. After the spike, change the design only when an experiment (15-spike-test.md) forces it. Companion docs: 12 technical spec, 13 evaluation protocol, 14 roadmap, 15 spike, 16 credit budget, 17 risk register.

## 1. Positioning

**A closed-loop semantic speech generation and verification engine for precision-critical information.** Financial document reading is the first application, not the concept.

- **Problem.** When speech carries amounts, dates, account numbers or doses, one wrong token is not a quality defect, it is a wrong fact. Listeners cannot cross-check audio the way they can re-read a page.
- **Why plain TTS is not enough.** A TTS system produces audio and returns no evidence that the audio says what the source says. Gradium documents that some written forms "can be read more than one way" and recommends rewriting dates, percents and abbreviations before sending (docs: /guides/writing-input-text). That helps, but it is open-loop: nothing tells you which sentences still came out wrong.
- **What Gradium's native rewriting already does** (documented): expands numbers, currency amounts, emails, URLs, alphanumeric codes and dashed digit sequences by language rules, and applies a pronunciation dictionary first. It does not know the document's locale beyond the voice language, does not know which fields are critical, and does not check its own output.
- **What we add.** (1) Document-aware extraction with explicit locale and ambiguity handling. (2) Typed, field-aware verbalization. (3) A listen-back verifier that parses what STT heard into typed values and binds them to expected fields. (4) Bounded, deterministic repair of only the chunks that fail, with full history. (5) Honest status reporting that separates automated verification from independently audited correctness. Whether (3)+(4) measurably help is the research question, tested in 13-evaluation-protocol.md, not assumed.
- **Future extension (not built).** Any precision-critical spoken output: medication instructions, utility and transit announcements, call-center confirmations. The verifier core is domain-neutral; handlers and field-role dictionaries are domain-specific.
- **What the prototype cannot guarantee.** Correctness. A passing status means "our STT heard the expected value bound to the expected field", which can be wrong when STT and TTS err in the same direction. Audited rates are reported separately and cover only the audited subset. Languages other than English, noisy input, scanned PDFs and unlisted formats are out of scope.

## 2. Architecture

```
Source text (txt/md/csv; PDF via pypdf only if the notebook allows) + DocumentConfig(locale, currency, ambiguity_policy)
  -> [1] Document Understanding   blocks, field roles, criticality, locale evidence
  -> [2] Entity Extraction        typed entities, Decimal canonicals, ambiguity flags
  -> [3] Verbalization            per-type handlers + styles; text-only self-check
  -> [4] Chunk Planner            reading chunks (natural prosody), entities kept whole
  -> [5] Gradium TTS (live REST)  WAV + session id + latency + credits
  -> [6] Gradium STT (live REST)  UNBOOSTED primary; optional diagnostic configs
  -> [7] Spoken-Form Parser       answer-blind: transcript -> observed typed entities
  -> [8] Field-Aware Aligner      one-to-one monotone alignment, binding confidence, swap detection
  -> [9] Status Engine            7 statuses, evidence list, never-verified-if-uncertain
  -> [10] Repair Engine           entity-specific transforms, budget-aware, history, best-valid selection
  -> [11] Assembler               validated WAV concat, silence joins
  -> [12] Reader UI + Reports     preview, players, highlights, findings, JSON/WAV export
  -> [13] Ledger + BudgetGuard    every call: chars, seconds, credits, latency, session id
Evaluation harness (separate path): gold corpus -> same pipeline -> metrics (never reads extractor output as truth)
```

Rule that prevents circularity: ground truth enters only through the gold corpus (13-evaluation-protocol.md). The pipeline never grades itself against its own extraction.

## 3. Design decisions (and where I pushed back on the brief)

| # | Decision | Reason / challenge |
|---|---|---|
| D1 | REST via `requests`, no `gradium` SDK, no asyncio | SDK install in the notebook is unverified; REST is documented. |
| D2 | TTS with `only_audio:true`, `output_format:"wav"` | Earlier plan used `only_audio:false` for timestamps; timestamps are not needed for chunk-level verification, and the raw WAV path is simpler to validate. Session id read from the response header (documented in contest FAQ; confirm in S2). |
| D3 | Primary STT is unboosted. Keywords only as a diagnostic arm, names only, never numerals | Prevents evaluator bias (point 3). |
| D4 | Alignment binds by role/label and position; value equality is a capped tie-breaker and can never create a pass by itself | Defeats the swapped-total/paid example (point 1). |
| D5 | Ground truth is generated from structured records and human-written documents, not from the extractor | Point 2. Limit stated below: I (and the AI assistant) wrote both generator and extractor, so format-level circularity remains; mitigations in doc 13. |
| D6 | Seeded-error audio (deliberately wrong text spoken by live Gradium) measures verifier false acceptance directly | Does not depend on Gradium making errors; cheap and decisive. |
| D7 | Add arm D-RETRY (verify, then blind re-sample of the same text) | Without it, "repair works" could just mean "re-rolling the dice works" (TTS is stochastic at default `temp` 0.7, documented). |
| D8 | Reading chunks up to ~300 chars / ~6 entities, not one chunk per field | Fragmenting speech to ease verification harms the product; strict mode (smaller chunks) is a fallback. |
| D9 | No runtime LLM. Optional P2 LLM only as a constrained chooser among enumerated interpretations | Cannot silently alter source meaning. |
| D10 | Pronunciation dictionary demoted to P1 optional; not a go/no-go | Matching semantics undocumented. Deterministic text rewriting is the primary repair. |
| D11 | Lean evaluation: audio subsets are small; text-only metrics run on a larger corpus at zero credits | The full factorial design costs about 219K credits against 145K (16-credit-budget.md). My earlier 97K estimate was wrong: it omitted twins, controls, repeated arms and rerun costs. |
| D12 | Challenge to the brief: a truly independent annotator is not available | Single author plus AI assistant. Mitigation: records-first generation, human "wild" documents, test files withheld from AI context until the freeze, blinded audit by a human, and explicit reporting of the limitation. |
| D13 | Challenge: human-recorded controls are a single-speaker, single-accent sample | Used to bound STT noise, never as a population estimate. |

## 4. Facts, decisions, assumptions, unknowns

| Class | Items |
|---|---|
| Verified in docs (2026-12-13) | TTS REST fields `text, voice_id, output_format, only_audio, model_name, pronunciation_id, json_config`; `json_config`: `temp` 0-1.4 default 0.7, `padding_bonus`, `rewrite_rules` incl. `none`, `en`, `hi`; WAV 48 kHz 16-bit mono; STT REST `POST /api/speech/asr`, NDJSON `text`/`end_text`, `json_config` as query param, `language` required, `keywords` {words (single tokens, case/accent sensitive, up to 500), boost -6..6}; `delay_in_frames` 6-56; credits `GET /api/usages/credits` returns `remaining_credits, allocated_credits, billing_period, next_rollover_date, plan_name`; free plan 1,500 chars per TTS session, concurrency 2 TTS / 3 STT; `<break time="Xs" />` 0.1-2.0 s, must be space-delimited; pronunciation dictionary schema (`original`, `rewrite`, `case_sensitive`) |
| Documented but conflicting | STT credit rate: contest FAQ says 3 credits/s; /guides/credits says 2 credits/s (3 only for translation). Budget uses 3 (conservative); S7 measures it. TTS rate: docs say about 750 chars/min (12.5 chars/s); contest says 145K is "about three hours" (13.4 chars/s). Budget uses 12.5. |
| Contest rules (S1 page) | Speech must come from live Gradium calls; audio inputs allowed; any package/model allowed; whole project built in the notebook; pre-contest code allowed but the voice product built in the window; one submission per team; findings counted from the captain's notebook |
| Unknown, ask organizers | Are cached benchmark results (non-speech) acceptable in the submitted notebook? Is drafting code locally and pasting into the notebook acceptable? Can a teammate's credits or key be used in the captain's notebook? Does the saved version expose audio or only text? |
| Unverified API behavior (spike) | Session-id header on STT responses; STT numeral format; TTS run-to-run variance; dictionary matching; real credit rates; whether `only_audio:true` WAV is a single valid file; notebook packages and widgets; per-cell time limits |
| Design decisions | D1-D13 above |
| Assumptions (replace with measurements) | 110 raw chars per chunk, 1.35 verbalization inflation, 25% first-pass failure, 1.8 attempts per failing chunk |

## 5. Product experience (summary; component spec in doc 12)

Notebook-compatible reader, built on native HTML + `IPython.display.Audio`, with ipywidgets used only if the spike shows they work.
- Input: file in Files tab or pasted text; locale selector (`DocumentConfig`); ambiguity prompts list each ambiguous entity with its candidate interpretations and require a choice (or leave it NEEDS_HUMAN_REVIEW).
- Editable extracted-text preview with detected entities and a critical flag; the user can correct an extraction before reading (the edit is logged).
- Per-chunk audio players available immediately and labeled "not yet verified" until verification finishes; progressive updates, one status per entity, status shown as text plus icon (never colour alone).
- Highlighted document: expected vs observed value, binding basis, attempts, correction history, session ids, unresolved warnings.
- Exports: stitched WAV, per-chunk WAV, JSON verification report, Markdown findings report, written to the working folder (kept between sessions) with `FileLink` when supported.
- Benchmark summary view reading cached experiment records, labelled with experiment id and date.
- Wording: the headline says "Automatically verified (not independently audited)" next to the audited-correctness figure for the audited subset.

## 6. Cross-check for contradictions found while writing the set

- 10-revised-architecture.md put session-id capture on `only_audio:false`; now D2.
- 08 and 10 scheduled registration for Day 1 (Dec 14). Wrong: the official page says entry closes 13 Dec 2026, 9:00 PM IST. The system clock at writing read 09:53 IST on 13 Dec. Register today (14-implementation-roadmap.md, step 0).
- 10's verifier searched for expected values in the transcript, which allows swapped-value false passes and leaks the answer to the verifier. Replaced by answer-blind parsing plus aligned binding (doc 12).
- 10's credit estimate (about 97K) is superseded by the model in doc 16.
- "Boost 3 recommended" (Gradium) vs our unboosted primary: Gradium's advice is for production accuracy, ours is for unbiased evaluation. Both can be true; production reading may enable name boosting as a separate, reported configuration.
