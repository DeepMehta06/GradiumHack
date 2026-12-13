# 16 Credit budget

Model: `tools/budget_model.py` (run with `python -I tools/budget_model.py`). All inputs are assumptions until the spike (S8) replaces them. Totals below come from that script, not from hand arithmetic.

## 1. Documented rates and conflicts

| Item | Value | Source | Status |
|---|---|---|---|
| TTS | 1 credit per character; about 750 chars per minute (12.5 chars/s) | docs /guides/credits | documented |
| STT | contest FAQ: 3 credits per second; docs /guides/credits: 2 credits per second (3 for translation) | both | **conflict**; budget uses 3, S8 measures |
| Contest credits | 145K per participant, "about three hours" of speech (implies 13.4 chars/s) | contest page | documented |
| Free-plan TTS session cap | 1,500 chars | docs /guides/limits | documented; plan under contest coupon unknown |
| Credits balance | `GET /api/usages/credits` -> `remaining_credits`, `allocated_credits`, `plan_name` | OpenAPI | documented |
| Pooling across teammates | not stated | contest rules | **do not assume**; plan as if only one account's 145K is available |

## 2. Formulas

```
unit(chars)        = chars * (1 + STT_RATE / CHARS_PER_S)          # one TTS call + STT of its audio
raw chunk          = 110 chars                                      # assumption
verbalized chunk   = 110 * 1.35 chars                               # inflation assumption
spelled twin       = 110 * 2.0 chars * 0.8 (entity-bearing share)   # assumption
repair per chunk   = p_fail * attempts * unit(verbalized)           # p_fail 0.25, attempts 1.8 assumed
STT-only diagnostic= audio_seconds * STT_RATE                       # audio_seconds = chars / CHARS_PER_S
credits_total      = sum(phase costs) * (1 + retry_overhead 5%)
```
Per-chunk unit costs (base): raw 136.4, verbalized 184.1, twin 218.2, repair 82.9.

## 3. Why the earlier figure (about 97K) was wrong

It counted one baseline arm instead of two, no D-RETRY, no seeded-error clips, no human control, no boosted diagnostic, no retry overhead, no rerun cost, and used 1.22 credits per character without separating character inflation from verbalization. The full factorial design (every arm on every split, four dev passes) costs about **218,962** credits against 145,000, so it is infeasible.

## 4. Lean plan (what we run) - base assumptions

| Item | Credits |
|---|---:|
| Spike (capped) | 10,000 |
| Dev: A,B on a 20-chunk subset | 5,456 |
| Dev: C live checkpoints x2 on 40 chunks (parser/aligner iteration uses recorded transcripts and mock STT: 0 credits) | 14,731 |
| Dev: D repairs x2 | 6,629 |
| Dev: twins on 20 chunks | 4,365 |
| Val: C x1 (30 chunks) + A,B on 15-chunk subset | 9,616 |
| Val: D repairs x1 | 2,486 |
| Val: seeded-error clips (15) | 2,762 |
| Test: A x1 (40) | 5,456 |
| Test: B x1 (40) | 5,456 |
| Test: C x1 (40) | 7,366 |
| Test: D repairs | 3,315 |
| Test: D-RETRY control | 3,315 |
| Test: twins (failing + 10 passing chunks) | 4,365 |
| Test: seeded-error clips (20) | 3,683 |
| Test: human-recorded STT control (20 clips x 8 s, STT only) | 480 |
| Test: boosted-STT diagnostic (20 chunks, STT only on stored audio) | 713 |
| Demo rehearsals x4 | 5,223 |
| Findings reproduction (5 findings x 3 calls) | 2,790 |
| Final submission reruns x2 (live demo + 10-chunk slice) | 6,294 |
| Retry overhead (5%) | 5,225 |
| **Total** | **109,726** |
| Remaining of 145,000 | 35,274 |

Sensitivity (same script): pessimistic (p_fail 0.50, 2.5 attempts, inflation 1.6) = **158,911** (over budget by 13,911, so the scope-reduction ladder applies); STT at 2 credits/s = **102,986**.

Optional P1 dictionary ablation (20 chunks x 2 arms) adds about 7,366 and runs only if S9 passes and credits allow after the sealed test.

## 5. Reuse (valid and contest-compliant)

- Arm D and D-RETRY reuse Arm C's attempt-1 audio and transcripts (identical text, voice, config); original session ids retained. Saves about 14.7K credits at 40 chunks each.
- Seeded-error clips are generated once and reused for verifier evaluation and for the audit.
- Twins only on failing chunks plus a small passing sample.
- Boosted/second-config STT re-runs use stored audio: STT credits only, no TTS.
- Development iteration on parser/aligner/status logic replays **stored transcripts** and mock transports; no credits. Replay data is development material; the live demo cells never replay cached speech. (Confirm S0 question 1.)
- Not reusable: Arm A vs B vs C audio (different text or config); anything after a model-alias change.

## 6. Budget guard (configurable, enforced in code)

```python
BUDGET = dict(
    reserve_emergency=10_000,
    reserve_submission=15_000,      # only the 'final' phase may spend this
    phase_caps=dict(spike=10_000, dev=34_000, val=16_000, test=36_000, final=14_000),
    max_attempts_per_chunk=3,
    max_repair_credit_share=0.35,   # repair credits <= 35% of the phase's first-pass credits
    max_credits_per_call=1_200,
    reconcile_every_n_calls=25, reconcile_tolerance=0.05,
    dry_run_default=True,           # batches print an estimate and need confirm=True
)
```
Behavior:
1. At notebook start, read `remaining_credits` from the endpoint and store it as `balance_start`; never trust a hard-coded 145,000.
2. `authorize(phase, est_credits)` denies if `phase_spent + est > phase_cap`, or `balance_est - est < reserves` (reserves apply to every phase except `final` for the submission reserve and an explicit emergency override for the emergency reserve).
3. Every batch has a dry-run estimate `n_chunks * unit(chars)` printed before spending; running requires `confirm=True`.
4. Every call is ledgered with estimated credits and session id; every 25 calls the endpoint balance delta is compared with the ledger; mismatch beyond 5% blocks further spending until acknowledged.
5. Experiments are resumable and checkpointed per chunk, so a stop at the cap does not discard finished work and a rerun does not repay completed chunks.
6. On denial the repair engine stops with `stop_reason="budget"`, entities stay MISMATCH -> UNRESOLVED.
Phase caps equal the lean base spend plus about 10-15% headroom (`34+16+36+14+10 = 110K`, reserves 25K, unassigned slack 10K).

## 7. Updating after the spike

Replace `chars_per_sec`, `stt_credits_per_sec`, `verbal_factor`, `raw_chars`, and, from the dev run, `p_fail`, `attempts`; rerun the script; update this file and the guard caps once, before Tuesday. If the pessimistic total exceeds the balance by more than 10%, apply the ladder in 14-implementation-roadmap.md before spending on validation.
