# Decision: Gradium × TensorTonic Voice Challenge

Prepared 2026-12-13. Mode: deep research, compressed by time. Scores are subjective comparative estimates, not win probabilities.

## URGENT
Entry deadline is **13 Dec 2026, 9:00 PM IST (today)**. Teams lock then. You need a TensorTonic account and registration before that. Submissions close 20 Dec 2026, 9:00 PM IST, so you get at most 7 days. Registering is an account action; I did not do it.

## Recommendation
**Primary: "Say It Right, Proven"**, a closed-loop verified reader for invoices and bank statements. English plus Hindi/Indian-format amounts.
Pipeline: messy document text -> deterministic verbalizer -> Gradium TTS (pronunciation dictionary + rewrite_rules) -> Gradium STT (keyword boosting) -> compare spoken numbers, dates and names against the source -> auto-repair (rewrite, retry) -> report per-item pass/fail with session IDs.
One-sentence pitch: a reader that doesn't just speak your invoice, it listens back to itself and proves every amount and date was said correctly.

Why it fits the official rubric (source: Evaluation tab, accessed 2026-12-13):
- Use of Gradium 30%: the rubric asks whether the voice says names, numbers and dates correctly, and whether you use pronunciation dictionaries, streaming and voice settings. This build exercises exactly those, plus STT keyword boosting.
- Findings 20%: the harness produces reproducible failures (input, session ID, expected, got) as a byproduct. This is the cheapest high-quality findings source.
- Build quality 15%: the pipeline has retries, chunking and bad-input handling by design.
- Usefulness/originality 30%: the weakest part. Theme 1 will be crowded (1,614 registered, unknown share). The verification loop and Indian numbering are the differentiators.

Backup: **Cast Consistency** (audiobook with Voice Design cast, STT round-trip and voice-drift checks). Switch if the spike below fails.

## Ranked shortlist (official weights U30/G30/F20/B15/D5, 0-5 each)
| Rank | Concept | U | G | F | B | D | Score /100 | Gate | Biggest risk |
|---|---|---|---|---|---|---|---|---|---|
| 1 | A. Verified reader (invoices/statements, EN+HI) | 3.5 | 4.5 | 4.5 | 4 | 3.5 | 81.5 | pass | crowded theme; STT may fail on its own heard digits |
| 2 | B. Cast Consistency audiobook | 3.5 | 4 | 3 | 3.5 | 4.5 | 72 | pass | consistency hard to measure objectively |
| 3 | C. Talk-back support desk from clips | 3 | 3.5 | 3 | 3 | 4 | 64 | pass | generic agent pattern, many will build it |
Not finalists: prescription reader (safety and medical-claim risk, similar mechanism to A), code/paper reader, multilingual live-translation demo (translation limited to 5 languages), quiz-host game.

## Biggest blocker and first experiment (60 min)
Run 30 hard strings (from the contest's sample texts in the notebook Files tab, plus lakh/crore amounts like Rs 12,50,000) through TTS then STT. Pass: STT transcript reproduces at least 80% of numbers/dates, and you find at least 5 genuine failures worth findings. If STT round-trip is too noisy to be a verifier, fall back to B. Latest switch point: end of 15 Dec.

## Unverified (do not claim)
- That Gradium misreads Indian digit grouping. Not tested. Only the test tells you.
- Any accuracy figure. None measured.
See 01-event-and-rules.md, 05-ideas.md, 08-build-and-demo.md, 09-evidence.md.
