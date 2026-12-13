# Submission checklist, findings candidates, demo script

## Findings candidates (from real runs; every row is STT-transcript evidence until a human has listened)
Rule: submit a finding only after the blinded audit confirms it (or scope it explicitly as "STT transcript of the TTS audio"). Input is the raw document text spoken with default settings (arm A, dev set, run `devbench2`). Session IDs are real, from `runs/devbench2_ledger.jsonl`.

| # | Input (raw text) | Expected | Got (STT of Gradium audio) | TTS session / STT session |
|---|---|---|---|---|
| F1 | `Opening balance: ₹1,13,498.33` | one lakh thirteen thousand four hundred ninety-eight rupees thirty-three paise | "1,013,498 rupees 33 cents" | lw6FHLW4Cc8 / 9ld4fe_bgaQ |
| F1b | `Invoice total: ₹52,27,374` | 52,27,374 | "52,027,374 rupees" | Vww5CZiSjbI / SFdbUmaSg9k |
| F2 | `Debit: ₹1,000 Dr. Credit: ₹44,700 Cr.` | debit / credit | "1,000 rupees doctor credit, 44,700 rupees crime" | jkbnW8QBR4g / hGt3_oQeC_w |
| F3 | `Issue Date: 01/08/2027` in a day-first (DMY) document | 1 August 2027 | "January 8th, 2027" (also 11/08/2026 → "November 8th") | Q4dcBCBFD9Y / jblzXHg6rpA |
| F4 | `Invoice No: INV-2027-46258` | INV202746258 | "I N V dash two zero two seven dash four six two five eight" (wrong segmentation vs. other runs) | ycf1vFjuUPI / bFptOKMciFU |
| F5 | same text, same parameters, repeated | identical audio | different bytes every call, also at `temp=0.0` (spike S3); transcripts identical | spike ledger |
| F6 | `only_audio:true` WAV | valid header | RIFF/data sizes 0xFFFFFFFF; stdlib `wave` fails until patched (deterministic) | any TTS session |

Measured dev numbers (6 records, 42 entities, verifier-estimated, not human-confirmed): raw text 61.9 % (A) / 59.5 % (B, rewrite none) fully verified; verbalized single pass 97.6 % (C); with repair 100 % (D) and blind resampling 100 % (D-RETRY). Paired bootstrap A→C diff +0.357, 95 % CI (0.227, 0.500) over 6 records. n is far too small to separate D from D-RETRY (one entity needed repair).

Integrity notes to keep in the write-up:
- My first A/B arms accidentally ran the verbalized text (harness bug, found by reading transcripts); those results were discarded and A/B were rerun on raw text.
- The first parser mis-flagged valid transcripts ("49 pays", trailing IFSC letters, "52 lakhs, 27,374"), which made the first D look like a large repair gain. After calibrating the parser on those real transcripts, C rose from 81 % to 97.6 %. Parser calibration used dev data only.
- The comparison A vs C measures "verbalize first" with a verifier that is itself unaudited; the audit sheet (`artifacts/audit1`) exists to measure verifier-vs-human agreement.

## Submission checklist
- [ ] Answer S0 compliance questions (cached results, pasted code, teammates' credits) — questions in doc 15.
- [ ] Run `notebook/gradium_voice_verifier.ipynb` in the TensorTonic notebook; confirm setup cell output (packages, key prompt, file persistence).
- [ ] Re-run S1 environment probe in the notebook; confirm audio widget plays.
- [ ] Do the blinded audit (`artifacts/audit1/audit_sheet.csv`, 40 clips; key stays unopened by the reviewer), then score against `audit_key.json`.
- [ ] Freeze code + config; record code hash; run the sealed test **once**; record result whatever it is.
- [ ] Captain's notebook contains: pipeline run with real session IDs, findings table (1–5), benchmark summary, limitations.
- [ ] Feedback form submitted.
- [ ] X post ≤ 3 min video tagging @TensorTonic and @GradiumAI. Deadline 20 Dec 2026 9 PM IST.

## Demo script (≈ 2:30)
1. (0:00) Problem: a voice that reads an invoice must not silently change "12,50,000". One slide of the failure from F1/F2 with the real clip.
2. (0:20) Paste the sample invoice; show the zero-credit **preview**: extracted entities, the ambiguous date flagged and not spoken until the locale is set.
3. (0:50) Set locale; run `read_document`; play the audio.
4. (1:10) Report: every entity with expected vs heard, status badges, session IDs, credits, latency.
5. (1:30) Show a failure caught: a mismatch status on a real entity, the targeted repair attempt, regression check, CORRECTED_AND_VERIFIED (only if it occurred in a real run; otherwise show an honest UNRESOLVED/NEEDS_HUMAN_REVIEW).
6. (2:00) Numbers: dev benchmark arms A/B/C/D/D-RETRY with CI and the audit agreement rate. State limits: verifier is a proxy, one voice, English, synthetic documents.
7. (2:25) Close: what is verified is what the audio says, not what the screen says.

## Live run inside the TensorTonic notebook (13 Dec 2026, notebook account, 120,000 credits)

All numbers below were printed by the notebook itself; statuses are verifier-estimated, not human-confirmed.

- Demo document, `read_document(..., phase="scratch")`: VERIFIED 6, CORRECTED_AND_VERIFIED 1 (invoice_total), UNVERIFIABLE 1 (bill_to name). Attempt 1 heard "12,050,000 rupees" (TTS g_BPWZY22WE / STT _W_b_s4KwVo); attempt 2 with style "12,50,000 rupees" heard "1,250,000" (TTS VSiW4Ngr7GI / STT CmTztUq4zuw). ~764 credits.
- `findings(client)` (scratch phase, ~190 credits), saved to `runs/findings.json`:
  - F1 Indian grouping: Rs 1,13,498.33 heard "1,013,498 ... 33 cents"; Rs 52,27,374 heard "52,027,374" (TTS UJSNQL3m5LI / STT e_qUGbE9_ZU).
  - F2 Dr/Cr: "doctor", "kroner"; direction lost on both fields (TTS vrQ01CpDRR4 / STT I53WxtturAQ).
  - F3 01/08/2027 heard "January 8th, 2027"; 11/08/2026 heard "November 8th, 2026" (TTS 02DTmDUW0Ps / STT 5j_GNrWK6tU).
- `bench(client, 3)` (dev phase, 3 records, 22 entities): A raw 16/22 = 72.7%; C verbalized verify-only 20/22 = 90.9% (2 PRECISION_LOST, 1 DIRECTION_LOST); D with repair 22/22 = 100% (2 corrected). A to C paired bootstrap diff +0.18, CI (0.125, 0.25), n_records=3 (too small to be meaningful). Credits A 809, C 1636, D 339 (reuses C audio).
- `controls()`: 70 clean entities, 0 false alarms, 0 collateral flags; per-kind detection 100% (text-level only).
- `sealed_check()`: hash prefix e750219e6eaf750a, match True (contents never opened).

## Contest passages run live (notebook account, scratch phase, 4 passages, ~4,022 credits, verifier-estimated)

Config: date_order MDY, default_currency USD. Audio in `artifacts/passages/<id>/` in the notebook.

- bk-001 (booking): 4/4 VERIFIED, first attempt, 365 credits (confirmation code 6XK9QZ, 06:15, 14:45, USD 436.20). TTS FPE389OHxcM / STT beB31avVEgc.
- mixed-001 (ride): 3/3 VERIFIED, first attempt, 293 credits ($41.12, $7.50, PIN 7719). TTS KSK77uosDgQ / STT yvRXv9OMOhU.
- inv-001 (invoice): 8 VERIFIED, 1 NEEDS_HUMAN_REVIEW (invoice number INV-2026-00417), 3 attempts, 2,077 credits. STT heard the spelled "I N V" as "in voice" / "hashtag inv" in every attempt, so the prefix was never confirmed; the verifier refused to certify it. The "#" in the source was read aloud as "hashtag" (fixed locally by absorbing "#" into the identifier span; not yet re-run live). Sessions: att1 TTS MccmBiPVb9E / STT rDV1cSWGGzQ; att2 9C5cyNTxI60 / 5tM2tZPd2xY; att3 FBRycwAut50 / 7nTBCOXrH-E.
- inv-002 (statement): 4 VERIFIED, 3 UNRESOLVED (DIRECTION_LOST on the three Dr/Cr amounts), 3 attempts, 1,415 credits. STT did say "Debit"/"Credit" but after a full stop and before the next date ("$23.49. Debit November 4"), so the direction could belong to the next line; the verifier does not guess. Not confirmed by ear whether this is a false alarm. Sessions: att1 CeIy-KsNfNE / c9sjY-r3VoI; att2 w9qDps6nQ9U / -AyyfqzMvh4; att3 nt5rvx7QX58 / 1nc5dAcURtk.
- Not checked by design: year-less dates (Nov 20), flight/train numbers, plate numbers, phone numbers, drug doses, equations, code. They appear in each report's not-checked list.

### inv-001 re-run after the "#" fix (notebook, ~2,074 credits)
"hashtag" is no longer spoken. The invoice number was still NEEDS_HUMAN_REVIEW because the answer-blind parser dropped the INV prefix when STT wrote "INV 202-600-417" (the hyphenated digit group is tokenised as alnum, and an uppercase word before it was not joined). Fixed in gr_spoken (uppercase prefix may now precede an alnum token); test added (121 passing). Replaying the saved real-STT dev transcripts with the fix: arm B (raw, rewrite none) moves 25/42 to 26/42 (59.5% to 61.9%) because one IDENT_MISMATCH was a verifier false alarm; arms A and C unchanged (61.9%, 97.6%). The fix is not yet re-run live in the notebook. Sessions of this re-run: att1 PFkq2EIqg9k / i4ftnfGj0Ek; att2 dgXIO0sSec8 / 0howm060Z8s; att3 -6Nqf6Q-oYA / uyE3rUrY0jk.
