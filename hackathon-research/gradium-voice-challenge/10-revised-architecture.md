> **SUPERSEDED** by 11-final-architecture.md and 12-17 (2026-12-13). Known problems fixed there: value-only verification (swap false passes), extractor-derived ground truth, boosted STT in the primary path, unreliable credit estimate (about 97K vs about 219K full / 110K lean), registration scheduled after the deadline.

# Revised plan: "Say It Right, Proven" (supersedes 08-build-and-demo.md)

Prepared 2026-12-13. Nothing here has been built or run. Everything marked VERIFIED was read in Gradium's docs today; everything marked UNVERIFIED must be settled in the Day-1 spike.

## 0. Gradium features: verified vs unverified

| Feature | Status | Source |
|---|---|---|
| TTS REST `POST https://api.gradium.ai/api/speech/tts`, body `text, voice_id, output_format, only_audio, model_name, pronunciation_id, json_config` | VERIFIED | /guides/text-to-speech-rest.md, /guides/text-to-speech.md |
| `only_audio:false` returns NDJSON with base64 `audio` and `text` segments with timestamps | VERIFIED | /guides/text-to-speech-rest.md |
| `json_config`: `temp` 0-1.4, `padding_bonus` -2..4, `rewrite_rules` (en, fr, fr-be, fr-ch, de, es, pt, ar, nl, fi, hi, it, ja, ko, no, pl, sv, none), `no_resampling_delay` | VERIFIED | /guides/voice-settings.md, /guides/text-rewriting.md |
| `rewrite_rules` defaults to the voice's language; expands numbers, currency, emails, URLs, alphanumeric codes, dashed digit sequences; "years and small numbers kept as written" | VERIFIED | /guides/text-rewriting.md |
| Pronunciation dictionary: API create/list/get/update/delete; rule = `original`, `rewrite`, `case_sensitive`; dictionary has `name`, `language`; used via top-level `pronunciation_id`; applied before rewrite rules | VERIFIED (schema from openapi.json) | openapi.json, /guides/text-rewriting.md |
| Dictionary matching semantics (whole word? multi-word? regex? how `language` filters) | UNVERIFIED | spike S3 |
| `<break time="0.5s" />` (max 2 s) and `<flush>` tags | VERIFIED | /guides/text-to-speech.md |
| Text with timestamps (TTS) | VERIFIED | /guides/text-to-speech.md |
| STT REST `POST /api/speech/asr`, `Content-Type` wav/pcm/opus, NDJSON out with `text` and `end_text` messages | VERIFIED | /guides/speech-to-text-rest.md |
| STT `json_config`: `language` REQUIRED (code or "any"), `temp`, `padding_bonus`, `delay_in_frames` 6-56, `keywords {words[], boost -6..6}` (single tokens, case/accent sensitive, max 500) | VERIFIED | /guides/transcription-settings.md |
| STT emits digits or number words? Per-word timestamps in REST? | UNVERIFIED | spike S2 |
| `X-Gradium-Session-Id` response header on every request | VERIFIED (FAQ on contest page) | contest FAQ |
| Whether the header is on STT REST responses too | UNVERIFIED | spike S1 |
| Credits endpoint `GET credits` exists | VERIFIED in doc index; response shape UNVERIFIED | llms.txt |
| Free plan: 1,500 chars per TTS session; 2 concurrent TTS, 3 STT | VERIFIED; whether contest credits change plan UNVERIFIED | /guides/limits.md |
| `pip install gradium` works in the TensorTonic notebook | UNVERIFIED. Decision: use `requests` REST only, which is documented and needs no async | |
| ipywidgets / file upload widget in the notebook | UNVERIFIED. Fallback: files placed in Files tab, loaded by path | |

Not usable: SSML `say-as` (not in Gradium docs), phoneme/IPA rules (not documented), any pronunciation-per-chunk API (dictionary is per session).

## 1. Architecture

```
Document (txt/md/csv; PDF text via pypdf only if installable)
  -> [A] Document Understanding   blocks, field roles, locale inference, critical flags
  -> [B] Entity Extraction        typed entities with canonical values
  -> [C] Verbalization Engine     per-type handlers -> spoken-form text + expected spoken form
  -> [D] Chunk Planner            one block per chunk, <=1,500 chars (aim <=300)
  -> [E] Gradium TTS (live REST)  per chunk WAV + session id + timing + char cost
  -> [F] Gradium STT (live REST)  per chunk transcript + session id + seconds cost
  -> [G] Semantic Verifier        spoken-number/date/time parser -> typed compare to canonical
  -> [H] Correction Ladder        only failed chunks; max 3 attempts; re-verify
  -> [I] Assembler                stitch chunk WAVs in order into one WAV
  -> [J] Reader UI + Report       text preview, player, highlighted results, findings candidates
  -> [K] Ledger                   every call: chars, seconds, credits, latency, session id
```

Principle: the verifier never compares raw strings. It converts what STT heard into typed values and compares values.

## 2. Component responsibilities

**A. Document understanding (rule-based, no ML).** Split into lines/blocks. Detect `Label: value` pairs, table rows (delimiter or fixed-width), line items, free sentences. A label dictionary maps labels ("Amount Due", "Total", "Invoice No", "A/c No", "Due Date", "IFSC", "GSTIN") to field roles and a `critical` flag. Infers document locale: day-first vs month-first from any unambiguous date (day >12); currency from symbols/codes; Indian grouping detected from `12,50,000` patterns. Output: list of Blocks with role, critical flag, entities.

**B/C. Typed handlers.** Each handler has `parse(text) -> Entity(canonical)`, `verbalize(entity, style) -> spoken text`, and `expected_values(entity)` for the verifier. Styles are the correction ladder's alternatives.
- Currency: symbols (Rs, INR, ₹, $, €, £), codes, negatives and brackets, Cr/Dr, decimals. Canonical = (Decimal, currency). Styles: A "1,250.50 rupees" w/ docs-recommended forms; B fully spelled "one thousand two hundred fifty rupees and fifty paise"; C Indian words "twelve lakh fifty thousand rupees".
- Indian number format: grouping 3-2-2, lakh/crore words. Canonical = int/Decimal. Do NOT assume Gradium misreads it; test.
- Dates: use inferred locale; docs say month-as-word + 4-digit year reads unambiguously ("September 14th, 2026"). Verbalize with month name. Canonical = ISO date.
- Times: 24h/12h -> "3 p.m." forms per docs. Canonical = HH:MM.
- Percent: write "percent" (docs). Canonical = Decimal.
- Abbreviations: context rules (St./Dr. before/after street numbers or names, Ltd., Pvt., a/c, No., Rs.). Table-driven with neighbor-token context. Unresolvable = leave and flag low-confidence.
- Names: glossary built from header fields ("Bill To", "Vendor", "Payee"); optional pronunciation dictionary entries; STT keywords list gets the name tokens (single tokens, case/accent variants, <=500).
- Alphanumeric IDs (invoice no, PAN, GSTIN, IFSC, account no): verbalized in groups with commas/`<break>`; canonical = exact character string. Verifier requires exact character sequence from heard letters/digits. Test which form (spaced, grouped, dashed, `rewrite_rules` alone) Gradium reads best; this is a finding source.

**D. Chunk planner.** One block per chunk, never splitting an entity, never above 1,500 chars (VERIFIED free-plan cap). Max concurrency 2 TTS (VERIFIED limit); run sequentially by default.

**E. TTS client.** `requests.post(.../api/speech/tts)` with `only_audio:false` so we get timestamps; record `X-Gradium-Session-Id`, wall time, chars. Output `wav` (stdlib `wave` can stitch; docs confirm 48 kHz 16-bit mono). Retries with backoff on 429/5xx; surface 1008 "session too long" as a clear error.

**F. STT client.** `requests.post(.../api/speech/asr)` with `json_config={"language":"en","keywords":{"words":[...],"boost":3},"delay_in_frames":<offline default>}`. `language` is mandatory. Records session id if present, seconds of audio, wall time.

**G. Semantic verifier.** Normalizes transcript tokens, then runs per-type *spoken-form parsers*: number-words (incl. lakh/crore, "double five", "oh"), digits, ordinals, month names, am/pm, "percent", currency words. For each expected entity, searches the chunk transcript for a parse that matches the canonical value. Outcomes per entity: `match`, `mismatch` (heard different value), `missing`, `ambiguous` (STT unclear), `unverifiable` (type the parser can't judge). Also checks neighbor words (label preserved) so "amount due" isn't swapped with "total". Per chunk we know what we sent, so no document-level alignment problem.

**H. Correction ladder (targeted).** For a failed chunk only: attempt 1 alternate verbalization style (e.g. spelled words); attempt 2 rule change (`rewrite_rules: "none"` vs language, or `padding_bonus`, or insert `<break>` around the entity); attempt 3 new session with a pronunciation dictionary rule (names/acronyms only). Re-run TTS+STT on that chunk only. Stop on first pass. Anything still failing = `unresolved`, shown red, never hidden. Record whether a "fix" is itself an STT artifact via control C2.

**I/J. Product layer.** Extracted-text preview (editable before reading), document player (stitched WAV), per-chunk players, HTML highlighting: green verified, amber corrected after N attempts, red unresolved, grey unverifiable; tooltip shows expected value, heard value, attempts, session id. Findings candidate list ranked by severity with the four fields the contest needs (what you sent, session id, expected, got). You choose and paste the final 1-5 into the Findings tab by hand after listening; include 1-2 "worked well".

**K. Ledger.** Per call: type, chars, audio seconds, credits (1/char TTS, 3/s STT, VERIFIED FAQ), latency. Cross-check against the credits endpoint before and after benchmark runs.

## 3. Separating TTS errors from STT errors

1. **Spelled twin (control C1).** For every test item, also synthesize a fully spelled-out twin ("twelve lakh fifty thousand rupees") with our verbalizer. Twin speech is easy for TTS, so a failed twin round-trip estimates the STT + verifier noise floor. Attribution table:
   - original fails, twin passes -> attributed to TTS/verbalization (candidate finding).
   - original fails, twin fails -> STT/verifier suspect; goes to manual queue, never counted as a Gradium TTS error automatically.
   - original passes -> counted as pass (small risk of STT forgiving a TTS slip; checked by manual audit).
2. **Human-recorded control (C2, optional P1).** You read ~20 items aloud and upload as input audio (input audio is allowed by rule 6). STT error rate on real speech for the same entity types bounds STT noise independent of Gradium TTS.
3. **Manual audit.** You listen to: every disagreement, every unresolved, plus 20 random verified chunks across the test set; label each `correct / wrong / unclear`. Report verifier precision and recall against your labels. Findings are only claimed from manually confirmed errors.
4. Report STT noise floor and verifier precision beside every headline number.

## 4. Evaluation methodology

Data is synthetic, written by us (invented names/amounts), so no real personal data. Split by *template and entity values*, not by random items, to prevent leakage:
- **Dev** (about 60 chunks): iterate freely. The organizers' hard sample texts go here (we will read them during the spike, so they cannot be a clean test).
- **Validation** (about 40 chunks): new templates/values; used only to choose among variants (style order, thresholds). Cap at 3 runs.
- **Sealed test** (about 40 chunks, plus one held-out category such as a bank statement layout never used in dev). Written on Day 1, hash recorded in the notebook (SHA-256 of the file), not run until Day 6, run once with the frozen code version; report results as-is even if poor.

Experimental arms on the same inputs: (1) raw text, `rewrite_rules` default; (2) raw text, `rewrite_rules: "none"`; (3) our verbalizer, `rewrite_rules` default; (4) our verbalizer + verification + correction ladder. Ablation: pronunciation dictionary on/off for names/IDs. This shows what each layer contributes without claiming anything unmeasured.

Metrics:
| Metric | Definition |
|---|---|
| Semantic accuracy | entities with `match` / all judged entities, by type and overall |
| Critical-field accuracy | same restricted to critical entities (amounts, dates, IDs); plus document-level "all critical fields right" rate |
| Correction success rate | of chunks failing at first attempt, fraction passing within 3 attempts; also false-regression rate (passed -> failed after change) |
| Verifier quality | precision/recall of "error detected" vs manual labels; STT noise floor from C1 |
| Latency | per-chunk TTS and STT time, per-document total including corrections; p50 and p95 |
| Credits | ledger TTS chars + 3 x STT seconds, per arm and per document; checked against credits balance delta |
With n around 40 per set, report counts with Wilson 95% intervals, not bare percentages. No claim beyond what the counts support.

Credit budget (estimate, UNVERIFIED): the contest says 145K credits is about 3 hours of speech, about 13.4 chars/s, so STT adds about 0.22 credits per char, about 1.22 credits/char for one TTS+STT pass. At about 120 chars/chunk: dev pass (60 chunks) about 8.8K, val pass (40) about 5.9K, test pass with twins and corrections (40 x about 2.5) about 14.6K. Plan about 5 dev passes (44K), 3 val (18K), 1 test (15K), demo and reruns (20K) = about 97K of 145K, leaving a reserve. Teammates each get their own 145K, but findings/submission must live in the captain's notebook.

## 5. TensorTonic notebook constraints and design response

- Audio is not saved in a saved version (only code and printed text), so judges reading the frozen version see text. Make printed output carry the evidence: per-chunk table with session IDs, durations, expected/heard, attempts, ledger, metrics. The demo video (5%) and the live notebook carry the audio.
- Variables and installs vanish after about 30 idle minutes: first cell installs and loads everything, results cached as JSON in the working folder (kept up to 1 GB / 1,000 files).
- "Save & Run All" reruns everything and spends credits: the reader demo cells always call Gradium live on a small document (about 600 chars). Benchmark cells default to loading cached results (clearly labeled, with their original session IDs) and re-run live when `RERUN_BENCHMARK = True`. Cached metrics are not speech output, so rule 6 is respected; confirm with organizers on Discord if unsure.
- No microphone: all inputs are text or audio files.
- Everything lives in the notebook (rule 4). Pure-logic code may be drafted locally, but treat only what is in the notebook as the submission, and ask on the Discord whether locally drafted code is acceptable; safest is to write it in the notebook.
- API key: only via the Gradium tab (`GRADIUM_API_KEY` env); never printed.

## 6. Notebook structure

0. Title, summary, how to run, rerun flags
1. Setup: installs, config, key check, ledger, retry helper
2. Gradium clients: `tts_chunk`, `stt_chunk`, session-id capture, credits check
3. Document model and understanding (blocks, labels, locale inference)
4. Entity handlers (currency, Indian numbers, dates, times, percent, abbreviations, names, IDs) with inline asserts as lightweight tests
5. Verbalization engine and styles
6. Spoken-form parsers and semantic verifier
7. Correction ladder
8. Assembler and reader UI (preview, player, highlight HTML)
9. Datasets: dev / validation / sealed-test (hash) and controls
10. Benchmarks and metrics, plots, tables
11. Findings candidates and manual-audit sheet
12. Demo run (live) and limitations

## 7. Seven-day priorities (Dec 14-20; the 20th ends 9 PM IST)

- **Day 1 (Dec 14):** register/join; spike S1-S5 (below); write sealed test file and hash; decide go/no-go.
- **Day 2:** clients + ledger; document understanding; currency/Indian/date/time/percent handlers; dev set; raw-vs-rewrite baseline arms.
- **Day 3:** spoken-form parsers and verifier; C1 twins; first manual audit; abbreviation/name/ID handlers.
- **Day 4:** correction ladder; pronunciation-dictionary ablation (only if spike S3 supports it); validation runs.
- **Day 5:** UI/highlighting/player; findings candidates; manual audit of validation.
- **Day 6:** freeze code; run sealed test once; metrics; pick 5 findings by listening.
- **Day 7 (Dec 20 until 9 PM IST):** clean top-to-bottom Save & Run All; Feedback form; X video post; submit by midday IST at the latest.
Priorities: P0 = typed handlers for currency/dates/numbers/IDs, verifier, targeted correction, ledger, metrics, UI preview + highlights. P1 = abbreviations/names glossary, C2 human control, dictionary ablation, STT keywords. P2 = Hindi (`hi`), PDF input, Voice Design.

Spike (Day 1, 60-90 min, about 3K credits):
- S1: one TTS call and one STT call; confirm session-id header on both.
- S2: STT of 20 numeric/date/ID strings: digits or words? timestamps? sets verifier parser scope.
- S3: create a dictionary via API; test single word, multi-word, case; confirm it takes effect and how.
- S4: Indian amounts (Rs 12,50,000; 1,25,000.50), dates 03/04/2026, IDs: do raw reads fail? If there are too few failures to drive findings, widen to harder categories; the verifier+correction story still stands with whatever error rate exists, but state it honestly.
- S5: confirm notebook can import ipywidgets/pypdf, write files, and reads the sample texts.
Go if: S1-S3 work and verifier handles S2 outputs. No-go does not mean switching ideas; it means narrowing entity types.

## 8. Final demo workflow (3 min)

1. (0:20) Pain: a plain reader on a sample invoice, one wrong amount or date audible.
2. (0:30) Upload document, show extracted-text preview and typed entities (critical fields marked).
3. (0:50) Press Read: chunks speak live, rows turn green as each is verified; one chunk fails red, correction ladder runs on that chunk only, turns amber.
4. (0:30) Highlighted document with tooltip (expected vs heard vs session id).
5. (0:30) Metrics: the four arms, STT noise floor, credit and latency totals (measured, from the sealed test).
6. (0:20) Honest limits and one Gradium finding (worked well + went wrong).

## 9. Risks and fallbacks

| Risk | Fallback |
|---|---|
| STT output unparseable or noisy | More entity types marked `unverifiable`, rely on manual-audit sample; narrow to critical fields only |
| Gradium reads nearly everything correctly | Broaden stress set (IDs, mixed units, abbreviations); report high baseline honestly; value shifts to verification and measurement |
| Dictionary semantics unsupported or weak | Use deterministic text rewriting as the correction (already P0); drop dictionary ablation |
| Notebook lacks upload widget | Load from Files-tab path; preview and highlights are plain HTML |
| Credits run low | Reduce twins, cap retries, rerun flags off, ask Gradium Discord about extra credits |
| Free-plan 1,500 char cap / 2 concurrent | Chunking already below; sequential calls |
| Judges can't hear audio in frozen version | Printed evidence tables + video; keep live demo cells fast and small |
| Time | Cut P1/P2 first; never cut the sealed test, ledger, or manual audit |
