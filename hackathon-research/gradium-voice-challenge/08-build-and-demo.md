> **SUPERSEDED** by 10, then by 11-17 (2026-12-13). Kept for history. Its Day-1 registration step was wrong: entry closes 13 Dec 9 PM IST.

# Build and demo (A). Proposed, nothing built or tested.
Team assumed: you solo, 7 days (~25-30h available; assumption).
Architecture (all in the TensorTonic notebook): sample docs -> extractor (regex, no OCR) -> verbalizer (rules: dates month-as-word, 'percent', no dotted acronyms per docs S3) -> Gradium TTS (pronunciation_id, json_config rewrite_rules) chunked <=1,500 chars -> Gradium STT REST with keywords boost 3 -> normalizer -> diff -> repair loop (max 2 retries) -> findings log with X-Gradium-Session-Id.
Milestones: D1 spike + starter notebook + key; D2 verbalizer + TTS baseline (rewrite_rules none vs on); D3 STT verify + diff; D4 pronunciation dictionary + repair loop; D5 Hindi/Indian formats; D6 findings (5 best, session IDs), error handling, Save & Run All; D7 video, form, submit.
Metrics: item-level correctness on N test strings for three arms: naive, rewrite_rules, full pipeline. Report only measured values. Include a control for STT noise.
Demo (3 min): problem 0:20; naive reading of an invoice 0:40; pipeline with red->green table 1:20; findings and limits 0:40.
Watch: credits (3 credits/s STT) - budget ~145K; keep tests short. Never use pre-recorded output as project audio (rule 6). Do not paste the API key in cells.
