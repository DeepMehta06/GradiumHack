# 17 Risk register

L = likelihood, I = impact (H/M/L), my judgment, not measured.

| ID | Risk | Type | L | I | Mitigation | Trigger / fallback |
|---|---|---|---|---|---|---|
| R1 | Miss registration/team lock (13 Dec, 9 PM IST) | Contest | M | H | Register this morning; add teammates before the lock | If missed: no entry. Nothing else mitigates |
| R2 | Cached benchmark results not allowed in the submitted notebook | Contest | M | M | Ask S0 Q1; keep live demo cells and a small live benchmark slice; label cached material | If disallowed: Save & Run All runs the 20-30 chunk slice live; full results described in markdown with session ids |
| R3 | Code drafted outside the notebook is not judged | Contest | M | M | Ask S0 Q2; write in the notebook | If unclear: develop in the notebook only |
| R4 | Teammate credits cannot be used in the captain's notebook | Contest | M | M | Plan on one account's balance | If team: split work, not credits |
| R5 | Judges see only text outputs, not audio | Contest | H | M | Printed evidence tables, session ids, durations; 3-minute video carries audio | If audio matters: leave generated WAV files in the working folder and describe them |
| R6 | Speech not from live Gradium calls (rule 6) | Contest | L | H | Demo cells always call the API; no recordings as output; human recordings only as STT input controls | Disqualification risk: audit notebook for any pre-made audio output before submission |
| R7 | Credit overrun | Budget | M | H | Lean plan, BudgetGuard, reuse, caps, reserves | Ladder in doc 14; drop B, twins, ablations |
| R8 | STT/TTS credit rates differ from assumptions (2 vs 3, chars/s) | Budget | M | L | S8 measurement; rerun model | Update caps once |
| R9 | Free-plan 1,500-char cap or 2-session concurrency bites | Technical | M | M | Chunks <= 300 chars; sequential calls | Split further; strict mode |
| R10 | Verifier false acceptance (STT and TTS err the same way) | Experimental | M | H | C3 seeded errors, blinded audit, report FAR; statuses say "automatic" | If FAR high on a type: mark type UNVERIFIABLE |
| R11 | STT cannot reliably transcribe IDs/abbreviations | Technical | H | M | Report coverage honestly; IDs only VERIFIED on exact match | Restrict verified types |
| R12 | Gradium reads almost everything correctly (ceiling effect) | Experimental | M | M | Harder stress set; report high baseline; value is measurement and coverage | Do not invent failures; findings from naturalness/abbreviation behavior |
| R13 | Repair gains are just re-sampling | Experimental | M | M | D-RETRY arm | Report honestly; if D = D-RETRY, say so |
| R14 | Circular evaluation / benchmark leakage | Experimental | M | H | Records-first gold, human wild docs, sealed test hashed, AI never sees test files, answer-blind parser, frozen config | Report post-hoc changes separately |
| R15 | Independent annotation not truly independent (single author + AI) | Experimental | H | M | Stated in report; second annotator for 15% if available | Print limitation |
| R16 | Small n, wide intervals, no significant differences | Experimental | H | M | Wilson/bootstrap intervals, paired tests, no overclaiming | Report as exploratory |
| R17 | Gradium `default` TTS alias changes during the experiment | Technical | M | M | Record date and `model_name`; run test within one day | Rerun affected arm |
| R18 | TTS stochasticity makes runs non-reproducible | Technical | H | L | Log session ids; store transcripts; paired design; S3 measurement | Pin `temp` if needed and state it |
| R19 | Locale ambiguity handled wrongly (e.g., 03/04/2026) | Product | M | H | BLOCK policy; ambiguity test cases; config-driven | Hold chunk; NEEDS_HUMAN_REVIEW |
| R20 | Overbuilt scope, no end-to-end slice | Schedule | M | H | Walking skeleton on 14 Dec; P0/P1/P2; ladder | Cut P1/P2 first |
| R21 | AI-generated code is subtly wrong (parsers, aligner) | Engineering | M | H | Tests first, mock-transcript suite, property tests, human review, live tests | Don't proceed past a failing C5 suite |
| R22 | Notebook limits (session idle 30 min, no persistent installs, no widgets) | Technical | H | M | Setup cell, checkpoints in working folder, HTML fallback | Resume from checkpoints |
| R23 | Reviewer fatigue/bias in the audit | Experimental | M | M | Blinding, typed values, duplicate clips, time limit | Report kappa/intra-rater agreement |
| R24 | Natural speech degraded by chunking, pauses, spelled forms | Product | M | M | Reading chunks, neutral default verbalization, repair only on failure, naturalness rating in audit | Strict mode off by default |
| R25 | Privacy: real invoices uploaded | Product/Security | L | H | Synthetic data only in benchmarks; Gradium receives audio/text; note zero-data-retention option exists but needs verification; never print API key | Warn in UI |
| R26 | Overclaiming ("guaranteed correct") | Integrity | M | H | Wording rules in doc 11; statuses; limits section | Review final README and video script |
| R27 | X post/video requirements missed (5%) | Contest | M | L | Script and record Sat; tag both accounts; paste link at submission | Submit without if time runs out |
| R28 | Submit step forgotten or wrong version frozen | Contest | M | H | Submit Sat/Sun midday; verify frozen version page; captain's notebook holds findings | Re-submit newer version until deadline |
| R29 | Feedback form not sent (required) | Contest | L | H | Calendar item Sun morning | Send before final submit |
| R30 | Pronunciation dictionary semantics undocumented | Technical | M | L | P1 optional; text-rewrite is primary | Drop ablation |
