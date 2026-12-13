# Ideas (8) and gates
All pass hard gates unless stated. Scores in 00-decision.md.
1. **A Verified Reader** (winner): TTS -> STT round trip with repair loop on invoices/statements. Delta vs substitutes: ElevenLabs/Azure give dictionaries or say-as but no built-in loop (S4 search, vendor docs). Failure hypothesis: STT errors masquerade as TTS errors.
2. **B Cast Consistency** (backup): audiobook chapter, Voice Design cast, per-line STT check plus voice-similarity check. Failure: no reliable consistency metric in-notebook.
3. **C Talk-back desk**: caller clips made with Gradium TTS, agent answers by STT+LLM+TTS. Generic; differentiate only with eval.
4. Prescription reader: same mechanism as A, adds medical risk. Rejected as primary.
5. Code/paper reader (identifiers, LaTeX, citations): niche, hard to verify by ear; low usefulness evidence.
6. Quiz-show host game with voiced contestants: fun, weak on correctness criteria.
7. Pronunciation-dictionary auto-generator: LLM proposes rules from failures, tested by round trip. Strong as a feature of A (P1), weak standalone.
8. Telephony-format accessibility reader (ulaw 8k) for call-in statement lines: derivative of A.
Red team of A: (a) theme crowded -> mitigate with Indian formats and measured loop; (b) judges can't see 'proof' in 90s -> demo shows a red/green table; (c) organizer could trivially ship it -> yes, which is fine for a contest; (d) STT round-trip circular -> report the STT's own error rate on a clean control set.
