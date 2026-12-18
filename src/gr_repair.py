"""Bounded targeted repair of one chunk.

Each attempt synthesises the whole chunk, transcribes it, parses it answer-blind and re-verifies every entity in the chunk
(so a repair that breaks a neighbour is detected). Modes:
  "style"  - change the verbalization style of failing entities only (untried styles that pass the zero-credit self-check),
             falling back to a temperature change when no untried style exists;
  "retry"  - D-RETRY control: identical text, blind re-sampling.
A mismatch that becomes uncertainty (NEEDS_HUMAN_REVIEW etc.) is never reported as corrected.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional, Protocol

from gr_align import Aligner, check_names
from gr_core import (Chunk, DocumentConfig, Entity, EntityResult, EntityType, Interp, RunConfig, Status, Verbalization,
                     PASS_STATUSES, stable_hash)
from gr_spoken import parse_spoken
from gr_verbalize import render_chunk, styles_for, verbalize

TEMP_LADDER = [None, 0.0, 0.4, 1.0]
REPAIRABLE = frozenset({Status.MISMATCH, Status.NEEDS_HUMAN_REVIEW})


class Voice(Protocol):
    def speak(self, text: str, *, tag: str, temp: Optional[float]) -> dict:
        """Returns {audio, transcript, tts_session, stt_session, tts_chars, stt_audio_s, credits, tts_latency, stt_latency}."""

    def can_afford(self, text: str) -> bool: ...


@dataclass
class AttemptRecord:
    n: int
    text: str
    styles: dict
    temp: Optional[float]
    transcript: str
    results: list
    unexpected: int
    audio: bytes
    tts_session: Optional[str]
    stt_session: Optional[str]
    credits: int
    tts_latency: float
    stt_latency: float
    key: str
    regressed: list = field(default_factory=list)
    selected: bool = False
    changed: list = field(default_factory=list)


@dataclass
class ChunkOutcome:
    chunk_id: str
    attempts: list
    best: int
    final: list
    stop_reason: str
    spoken_text: str
    audio: bytes
    skipped_unresolved_input: list = field(default_factory=list)

    @property
    def credits(self) -> int:
        return sum(a.credits for a in self.attempts)


def score(results: list) -> tuple:
    ver = [r for r in results if r.status in PASS_STATUSES]
    return (len(ver), -sum(1 for r in results if r.status == Status.MISMATCH), -sum(1 for r in results if r.status == Status.NEEDS_HUMAN_REVIEW))


class RepairEngine:
    def __init__(self, voice: Voice, doc_cfg: DocumentConfig, run_cfg: Optional[RunConfig] = None, aligner: Optional[Aligner] = None):
        self.voice = voice
        self.doc_cfg = doc_cfg
        self.cfg = run_cfg or RunConfig()
        self.aligner = aligner or Aligner(self.cfg)

    def _pick_styles(self, ents, current, tried, only=None, results=None):
        styles = dict(current)
        changed = []
        res = {r.entity_id: r for r in results or []}
        for e in ents:
            if only is not None and e.id not in only:
                continue
            spoken = {verbalize(e, t, self.doc_cfg).text for t in tried[e.id]}
            order = styles_for(e.type)
            r = res.get(e.id)
            if e.type == EntityType.MONEY and r is not None and {"OBSERVED_AMBIGUOUS", "STT_MALFORMED_NUMBER"} & set(r.codes):
                # STT garbled the digit grouping ('$4,4,789.85' for 4,004,789.85 in all 3 round-2 attempts): rewording the same number
                # words does not change what STT writes, so spelled digits go next
                order = ["SPELLED"] + [s for s in order if s != "SPELLED"]
            for s in order:
                if s in tried[e.id]:
                    continue
                v = verbalize(e, s, self.doc_cfg)
                if v.text in spoken:
                    tried[e.id].add(s)  # same words as a style already spoken: no new information, no credits
                    continue
                if v.self_check_ok:
                    styles[e.id] = s
                    changed.append(e.id)
                    break
        return styles, changed

    def _initial_styles(self, ents, tried):
        styles, flagged = {}, []
        for e in ents:
            chosen = None
            for s in styles_for(e.type):
                v = verbalize(e, s, self.doc_cfg)
                if v.self_check_ok:
                    chosen = s
                    break
                tried[e.id].add(s)
            if chosen is None:
                flagged.append(e.id)
                chosen = styles_for(e.type)[0]
            styles[e.id] = chosen
        return styles, flagged

    def _verify(self, chunk: Chunk, transcript: str) -> tuple:
        transcript = transcript if isinstance(transcript, str) else ""
        obs = parse_spoken(transcript)
        al = self.aligner.align(chunk.entities, obs)
        by_id = {r.entity_id: r for r in al.results}
        check_names(chunk.entities, transcript, by_id)
        return [by_id[e.id] for e in chunk.entities], len(al.unexpected)

    def run(self, chunk: Chunk, doc_text: str, *, max_attempts: Optional[int] = None, repair: bool = True, mode: str = "style",
            verbalize_text: bool = True) -> ChunkOutcome:
        cfg = self.cfg
        max_attempts = max_attempts if max_attempts is not None else cfg.max_attempts_per_chunk
        speakable = [e for e in chunk.entities if e.canonical is not None and e.interp != Interp.AMBIGUOUS]
        skipped = [e.id for e in chunk.entities if e not in speakable]
        tried = {e.id: set() for e in speakable}
        if verbalize_text:
            styles, bad_selfcheck = self._initial_styles(speakable, tried)
        else:
            styles, bad_selfcheck, repair = {e.id: "RAW" for e in speakable}, [], False
        attempts = []
        tried_keys = set()
        temp_idx = 0
        stop = "all_determinate"
        best_idx = -1
        pending_changed = []
        voice_error = None
        while True:
            temp = TEMP_LADDER[temp_idx]
            verbs = {e.id: verbalize(e, styles[e.id], self.doc_cfg) for e in speakable} if verbalize_text else {}
            text = render_chunk(chunk, verbs, doc_text)
            key = stable_hash([sorted(styles.items()), temp, text])
            if key in tried_keys:
                stop = "no_untried_variant"
                break
            if not self.voice.can_afford(text):
                stop = "budget"
                break
            tried_keys.add(key)
            for e in speakable:
                tried[e.id].add(styles[e.id])
            try:
                out = self.voice.speak(text, tag=f"{chunk.id}.a{len(attempts) + 1}", temp=temp)
            except Exception as exc:
                stop = f"voice_error:{type(exc).__name__}"
                voice_error = type(exc).__name__
                break
            results, unexpected = self._verify(chunk, out["transcript"])
            rec = AttemptRecord(len(attempts) + 1, text, dict(styles), temp, out["transcript"], results, unexpected, out["audio"],
                                out.get("tts_session"), out.get("stt_session"), int(out.get("credits", 0)), out.get("tts_latency", 0.0),
                                out.get("stt_latency", 0.0), key, changed=list(pending_changed))
            if best_idx >= 0:
                prev = {r.entity_id: r for r in attempts[best_idx].results}
                rec.regressed = [r.entity_id for r in results if prev[r.entity_id].status in PASS_STATUSES and r.status not in PASS_STATUSES]
            attempts.append(rec)
            if best_idx < 0 or (not rec.regressed and score(results) > score(attempts[best_idx].results)):
                best_idx = len(attempts) - 1
            best = attempts[best_idx]
            failing = [r.entity_id for r in best.results if r.status in REPAIRABLE and r.entity_id in tried]
            if not failing:
                stop = "all_determinate"
                break
            if not repair:
                stop = "repair_disabled"
                break
            if len(attempts) >= max_attempts:
                stop = "max_attempts"
                break
            if mode == "retry":
                pending_changed = []
                temp_idx += 1
                if temp_idx >= len(TEMP_LADDER):
                    stop = "no_untried_variant"
                    break
                continue
            ents_failing = [e for e in speakable if e.id in failing]
            new_styles, changed = self._pick_styles(ents_failing, best.styles, tried, only=set(failing), results=best.results)
            pending_changed = list(changed)
            if changed:
                styles = {**best.styles, **{k: new_styles[k] for k in changed}}
            else:
                styles = dict(best.styles)
                temp_idx += 1
                if temp_idx >= len(TEMP_LADDER):
                    stop = "no_untried_variant"
                    break
        for i, a in enumerate(attempts):
            a.selected = i == best_idx
        if best_idx < 0:
            code = ["VOICE_ERROR", voice_error] if voice_error else ["NOT_ATTEMPTED", stop.upper()]
            unattempted = [EntityResult(e.id, Status.NEEDS_HUMAN_REVIEW, list(code), e.canonical, [], None, []) for e in speakable]
            unattempted += [EntityResult(e.id, Status.AMBIGUOUS, ["INPUT_AMBIGUOUS"], e.canonical, [], None, list(e.interp_evidence)) for e in chunk.entities if e in [x for x in chunk.entities if x.id in skipped]]
            return ChunkOutcome(chunk.id, attempts, -1, unattempted, stop, "", b"", skipped)
        best = attempts[best_idx]
        first = {r.entity_id: r for r in attempts[0].results}
        final = []
        for r in best.results:
            st = r.status
            f0 = first[r.entity_id].status
            codes = list(r.codes)
            if st == Status.VERIFIED and f0 not in PASS_STATUSES and best_idx > 0:
                st = Status.CORRECTED_AND_VERIFIED
            elif st == Status.MISMATCH and (len(attempts) > 1 or stop in ("max_attempts", "no_untried_variant")):
                st = Status.UNRESOLVED
            final.append(EntityResult(r.entity_id, st, codes, r.expected, r.observed, r.binding, r.evidence))
        for eid in skipped:
            ent = next(x for x in chunk.entities if x.id == eid)
            final.append(EntityResult(eid, Status.AMBIGUOUS, ["INPUT_AMBIGUOUS"], ent.canonical, [], None, list(ent.interp_evidence)))
        for eid in bad_selfcheck:
            for i, r in enumerate(final):
                if r.entity_id == eid and r.status in PASS_STATUSES:
                    final[i] = EntityResult(eid, Status.NEEDS_HUMAN_REVIEW, ["VERBALIZATION_SELF_CHECK_FAILED"], r.expected, r.observed, r.binding, r.evidence)
        return ChunkOutcome(chunk.id, attempts, best_idx, final, stop, best.text, best.audio, skipped)
