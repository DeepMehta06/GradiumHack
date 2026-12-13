"""End-to-end vertical slice: read_document(text=..., config=..., verify=True, repair=True).

document text -> typed extraction -> verbalization -> chunks -> live Gradium TTS -> live Gradium STT (unboosted)
-> answer-blind parse -> field-aware alignment -> status engine -> bounded targeted repair -> assembled audio + report.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Optional

from gr_audio import assemble, wav_info
from gr_budget import BudgetGuard, Ledger, budget_for_balance, est_stt_credits
from gr_core import (DocumentConfig, EntityResult, RunConfig, Status, PASS_STATUSES, canonical_json, stable_hash)
from gr_extract import Document, extract, plan_chunks, uncovered_tokens
from gr_http import GradiumClient, load_api_key
from gr_repair import AttemptRecord, ChunkOutcome, RepairEngine
from gr_verbalize import render_chunk, verbalize


class LiveVoice:
    """Adapter: one TTS call then one STT call on its audio. All calls pass through the client's budget guard and ledger."""

    def __init__(self, client: GradiumClient, phase: str, cfg: RunConfig, run_dir: Optional[str] = None):
        self.client, self.phase, self.cfg, self.run_dir = client, phase, cfg, run_dir

    def can_afford(self, text: str) -> bool:
        est = len(text) + est_stt_credits(len(text) / 11.0)
        return self.client.guard.can_afford(self.phase, est)

    def synthesize(self, text: str, *, tag: str, temp: Optional[float]) -> dict:
        t = self.client.tts(text, phase=self.phase, tag=tag, temp=temp if temp is not None else self.cfg.tts_temp, rewrite_rules=self.cfg.tts_rewrite_rules)
        if self.run_dir:
            os.makedirs(self.run_dir, exist_ok=True)
            with open(os.path.join(self.run_dir, f"{tag}.wav"), "wb") as f:
                f.write(t.audio)
        return {"audio": t.audio, "tts_session": t.session_id, "credits": t.credits_est, "tts_latency": t.latency_s}

    def speak(self, text: str, *, tag: str, temp: Optional[float]) -> dict:
        t = self.client.tts(text, phase=self.phase, tag=tag, temp=temp if temp is not None else self.cfg.tts_temp, rewrite_rules=self.cfg.tts_rewrite_rules)
        s = self.client.stt(t.audio, phase=self.phase, tag=tag)
        if self.run_dir:
            os.makedirs(self.run_dir, exist_ok=True)
            with open(os.path.join(self.run_dir, f"{tag}.wav"), "wb") as f:
                f.write(t.audio)
        return {"audio": t.audio, "transcript": s.text, "tts_session": t.session_id, "stt_session": s.session_id,
                "credits": t.credits_est + s.credits_est, "tts_latency": t.latency_s, "stt_latency": s.latency_s}


@dataclass
class DocumentReport:
    document: Document
    outcomes: list
    results: dict
    audio: bytes
    audio_s: float
    credits: int
    wall_s: float
    config: DocumentConfig
    run_cfg: RunConfig
    flags: dict = field(default_factory=dict)

    def counts(self) -> dict:
        c = {s.value: 0 for s in Status}
        for r in self.results.values():
            c[r.status.value] += 1
        return c

    def all_critical_pass(self) -> bool:
        crit = {e.id for e in self.document.entities if e.critical}
        return all(self.results[i].status in PASS_STATUSES for i in crit if i in self.results)

    def sessions(self) -> list:
        out = []
        for o in self.outcomes:
            for a in o.attempts:
                out.append({"chunk": o.chunk_id, "attempt": a.n, "tts_session": a.tts_session, "stt_session": a.stt_session, "selected": a.selected})
        return out

    def to_dict(self) -> dict:
        ents = {e.id: e for e in self.document.entities}
        rows = []
        for e in self.document.entities:
            r = self.results.get(e.id)
            rows.append({"id": e.id, "type": e.type.value, "role": e.role, "surface": e.surface, "critical": e.critical,
                         "interp": e.interp.value, "expected": e.canonical, "status": r.status.value if r else None,
                         "codes": r.codes if r else [], "observed": r.observed if r else [], "evidence": r.evidence if r else [],
                         "binding": r.binding if r else None})
        chunks = [{"id": o.chunk_id, "stop": o.stop_reason, "spoken_text": o.spoken_text, "credits": o.credits,
                   "attempts": [{"n": a.n, "styles": a.styles, "temp": a.temp, "text": a.text, "transcript": a.transcript,
                                 "tts_session": a.tts_session, "stt_session": a.stt_session, "regressed": a.regressed, "selected": a.selected,
                                 "changed": a.changed, "credits": a.credits, "statuses": {r.entity_id: r.status.value for r in a.results}}
                                for a in o.attempts]} for o in self.outcomes]
        return {"counts": self.counts(), "credits": self.credits, "audio_s": self.audio_s, "wall_s": self.wall_s,
                "config": self.config, "entities": rows, "chunks": chunks, "flags": self.flags,
                "not_checked": uncovered_tokens(self.document)}

    def save(self, directory: str) -> None:
        os.makedirs(directory, exist_ok=True)
        with open(os.path.join(directory, "report.json"), "w", encoding="utf-8") as f:
            f.write(canonical_json(self.to_dict()))
        if self.audio:
            with open(os.path.join(directory, "assembled.wav"), "wb") as f:
                f.write(self.audio)


def build_client(phase_ledger_path: str = "runs/ledger.jsonl", run_id: str = "run", run_cfg: Optional[RunConfig] = None,
                 balance_start: Optional[int] = None, session=None, budget: Optional[dict] = None, auto_budget: bool = False) -> GradiumClient:
    """auto_budget=True reads the live balance (a free GET) and scales reserves and phase caps to it."""
    ledger = Ledger(phase_ledger_path, run_id)
    guard = BudgetGuard(ledger, budget, balance_start)
    client = GradiumClient(load_api_key(), ledger, guard, run_cfg, session=session)
    if auto_budget:
        guard.cfg.update(budget_for_balance(int(client.credits()["remaining_credits"])))
    return client


def read_document(text: str, config: Optional[DocumentConfig] = None, *, verify: bool = True, repair: bool = True,
                  voice=None, client: Optional[GradiumClient] = None, phase: str = "dev", mode: str = "style",
                  run_cfg: Optional[RunConfig] = None, run_dir: Optional[str] = None, verbalize_text: bool = True) -> DocumentReport:
    cfg = config or DocumentConfig()
    rcfg = run_cfg or RunConfig()
    t0 = time.time()
    doc = extract(text, cfg)
    chunks = plan_chunks(doc, rcfg)
    if voice is None:
        if client is None:
            client = build_client(run_cfg=rcfg)
        voice = LiveVoice(client, phase, rcfg, run_dir)
    engine = RepairEngine(voice, cfg, rcfg)
    outcomes, results = [], {}
    for ch in chunks:
        if not verify:
            out = _speak_only(ch, doc, voice, cfg, verbalize_text)
        else:
            out = engine.run(ch, doc.text, repair=repair, mode=mode, verbalize_text=verbalize_text)
        outcomes.append(out)
        for r in out.final:
            results[r.entity_id] = r
    wavs = [o.audio for o in outcomes if o.audio]
    audio = assemble(wavs, rcfg.silence_join_ms) if wavs else b""
    audio_s = wav_info(audio).duration_s if audio else 0.0
    rep = DocumentReport(doc, outcomes, results, audio, audio_s, sum(o.credits for o in outcomes), time.time() - t0, cfg, rcfg,
                         {"verify": verify, "repair": repair, "mode": mode, "verbalize": verbalize_text, "phase": phase})
    if run_dir:
        rep.save(run_dir)
    return rep


def _speak_only(ch, doc, voice, cfg, verbalize_text) -> ChunkOutcome:
    verbs = {}
    if verbalize_text:
        for e in ch.entities:
            if e.canonical is not None and e.interp.value != "ambiguous":
                verbs[e.id] = verbalize(e, None, cfg)
    text = render_chunk(ch, verbs, doc.text)
    if not voice.can_afford(text):
        return ChunkOutcome(ch.id, [], -1, _unverified(ch), "budget", text, b"")
    out = voice.synthesize(text, tag=f"{ch.id}.a1", temp=None)
    rec = AttemptRecord(1, text, {}, None, "", [], 0, out["audio"], out.get("tts_session"), None, int(out.get("credits", 0)),
                        out.get("tts_latency", 0.0), 0.0, "tts_only", selected=True)
    return ChunkOutcome(ch.id, [rec], 0, _unverified(ch), "verify_disabled", text, out["audio"])


def _unverified(ch) -> list:
    return [EntityResult(e.id, Status.UNVERIFIABLE, ["NOT_VERIFIED"], e.canonical, [], None, []) for e in ch.entities]
