# 14 Implementation roadmap

Calendar (IST): today is Sun 13 Dec 2026. **Registration and team formation close tonight, 13 Dec, 9:00 PM IST** (official contest page, read 2026-12-13; system clock showed 09:53 IST). Submissions close Sun 20 Dec, 9:00 PM IST. Earlier plans (08, 10) put registration on 14 Dec; that was wrong and is corrected here.

Capacity assumption: one builder, about 6 hours on weekdays and about 8 on the weekend (labeled assumption; adjust). AI-assisted coding is used for generation, test writing and review; generated code is accepted only after the tests run locally in the notebook and the human reads the diff. The sealed test files are never pasted into AI sessions.

## Step 0: tonight, 13 Dec (before 9:00 PM IST, target by 2 PM)

1. Create/confirm TensorTonic account; register for the contest; if teaming, add teammates **before** the deadline (teams lock).
2. Press Redeem credits in Gradium Studio (free account); create API key; save it in the notebook's Gradium tab (never in a cell).
3. Open the starter notebook, run it once (this is also S1/S2 smoke).
4. Post the compliance questions (15-spike-test.md S0) on the contest Discord.
5. Write the gold-corpus generator seed and the empty schema validator; generate the sealed test split to disk; record only its SHA-256.
Acceptance: registered (page shows registered), key works, starter cell prints a session id, hash recorded.

## Dependency graph

```
S0 compliance answers ----------------------------+
S1-S9 spike -> budget numbers -> doc 16 update ----+--> freeze check (Dec 14 night)
gold schema -> generator -> Level-1 corpus -> extractor -> verbalizer -> text-only metrics
mock transport -> parser -> aligner -> status engine ----+
HTTP clients + ledger + BudgetGuard -------------------+--> walking skeleton -> repair engine -> reader UI
audit tooling (blinded export) depends on audio from validation/test runs
```

## Priorities

**P0:** Gradium integration (REST, ledger, session ids); typed extraction; independent gold + generator; financial verbalization (money incl. Indian grouping, dates with locale policy, percent, times, identifiers, Dr/Cr, core abbreviations); answer-blind parser; field-aware aligner and status engine; targeted repair; audio assembly and playback; evaluation harness (arms A-D, D-RETRY, controls C3, C4, C5); credit ledger and guard; findings report.
**P1:** pronunciation dictionary (optional); name handling and advanced abbreviations; C1 twins, C2 human control, C6 cross-config STT; interactive highlighting; PDF extraction.
**P2:** multilingual (`hi`), Voice Design, optional LLM assist, complex layouts.

## Daily plan and acceptance criteria

Acceptance thresholds are **targets for deciding whether to continue**, not claims about results.

| Day | Work | Acceptance criteria | If it fails |
|---|---|---|---|
| Sun 13 | Step 0 above | as listed | No registration = stop; nothing else matters |
| Mon 14 | **Spike S1-S9** (about 8K credits, capped at 10K); walking skeleton: 1 invoice, 3 hard-coded entities, TTS -> STT -> parse -> verify, printing session ids; mock transport + first 20 unit tests; update doc 16 with measured costs | S2 session id captured; wav validates; STT returns text; skeleton verifies a correct clip and rejects a seeded wrong clip; credit reconciliation within 5% | See decision table in doc 15 |
| Tue 15 | Level-1 corpus (dev 100 docs, validation 50), extractor + handlers; text-only metrics (extraction F1, verbalization C4); parser v1 with labeled spoken-phrase set | extraction F1 on dev reported (target >= 0.90 on critical types, for planning only); C4 verbalization correctness reported; parser phrase accuracy reported | Narrow entity types; drop IDs to UNVERIFIABLE if parser cannot read letters/digits |
| Wed 16 | Aligner, status engine, locale/ambiguity policies; mock-transcript test suite (swaps, sign loss, drops, extras); first live dev run (C only, 40 chunks); chunk planner | all C5 mock cases classified as intended; swapped-total example yields SWAPPED_VALUES; live dev checkpoint 1 recorded | Fix aligner before building repair; do not proceed on a verifier that accepts swaps |
| Thu 17 | Repair engine + BudgetGuard enforcement; D and D-RETRY on dev; C3 seeded errors on validation; first audit tooling | repair loop terminates under limits in mock and live; no repeated transform key; regression rejection works; C3 FAR measured on validation | If FAR is high, restrict verified claims to types where C3 is clean; mark others UNVERIFIABLE |
| Fri 18 | Reader UI (native HTML first), exports; validation run (arms A-D); blinded audit of validation; decide freeze | UI shows preview, players, statuses, expected/observed, history, session ids; audit completes for validation sample; FAR/FRR on validation known | Cut interactive widgets; keep HTML |
| Sat 19 | **Freeze** (config, code, dataset hashes). Sealed test run once (arms A, B, C, D, D-RETRY, C3 seeded); C1 twins on failures; C2 recording; blinded audit of test; findings selection | Test metrics reproduced from raw logs; audit sample complete; hashes printed | If the audit cannot finish, report automated metrics only, labeled so |
| Sun 20 | Clean Save & Run All (live demo cells + small live benchmark slice, cached full results labeled); Feedback form; record <=3 min demo; X post tagging @TensorTonic and @GradiumAI; submit | Notebook runs top to bottom with no error; submission shows project name, summary, version selected; findings 1-5 entered in the captain's Findings tab; form sent | Submit by 3 PM IST; keep 6 hours of buffer |

Findings (20% of the score): collect candidates continuously into `findings_candidates.json` (what was sent, session id, expected, got, audit label). Choose up to 5 on Sat 19 after listening, include at least one "worked well", and only count TTS errors confirmed by audit.

## Scope-reduction ladder (apply in order, record the decision and date)

1. Drop interactive widgets, keep native HTML.
2. Drop C2 human control and C6, keep C1 on failures only.
3. Drop dictionary ablation and PDF input.
4. Reduce arms to A, C, D, D-RETRY (drop B) if credits run short; report that B was not run.
5. Restrict verified types to money, dates, percent; mark IDs and names UNVERIFIABLE.
6. Reduce audio subset sizes before reducing the sealed test (test n stays 40, or at least 30).
7. Never cut: ledger, BudgetGuard, sealed test freeze, blinded audit of at least the critical subset, honest status reporting.

## Rules for AI-assisted development

- Spec-first prompts: pass the schema and function contracts from doc 12, ask for tests first.
- No AI session sees the sealed test files or their contents; only the hash.
- Run all tests after every merge; no cell is considered done until its test cell passes.
- Review generated parsers and aligners by property checks (round-trip on generated numbers, idempotence) not only examples.
- Record code changes affecting metrics after the freeze as post-hoc.
