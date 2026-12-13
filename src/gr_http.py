"""Gradium REST client (documented endpoints only), with guard, ledger, retries and session-id tracking.

Endpoints (docs.gradium.ai, verified 2026-12-13):
  POST /api/speech/tts   body: text, voice_id, output_format, only_audio, model_name, pronunciation_id, json_config
  POST /api/speech/asr   query: json_config (JSON string; language required); body: audio; NDJSON response
  GET  /api/usages/credits
  POST/DELETE /api/pronunciations/
"""
from __future__ import annotations

import json
import os
import random
import time
from dataclasses import dataclass, field
from typing import Optional

import requests

from gr_audio import fix_wav_header, validate_tts_wav, wav_info
from gr_budget import BudgetGuard, Ledger, est_stt_credits, est_tts_credits
from gr_core import ApiError, BudgetExceeded, RunConfig

API = "https://api.gradium.ai/api"
FREE_PLAN_TTS_CHAR_CAP = 1500
SESSION_HEADER = "X-Gradium-Session-Id"


def load_api_key(env_path: Optional[str] = None) -> str:
    """Read the key from the environment or a .env file. The value is never printed or logged."""
    for name in ("GRADIUM_API_KEY", "GRADIUM_KEY"):
        v = os.environ.get(name)
        if v:
            return v.strip()
    candidates = [env_path] if env_path else [".env", os.path.join(os.getcwd(), ".env"), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")]
    for p in candidates:
        if p and os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if "=" in line and not line.startswith("#"):
                        k, v = line.split("=", 1)
                        if k.strip() in ("GRADIUM_API_KEY", "GRADIUM_KEY") and v.strip():
                            return v.strip().strip('"').strip("'")
    raise ApiError("Gradium API key not found (set GRADIUM_API_KEY in the notebook's Gradium tab or in .env)")


@dataclass
class TtsResult:
    audio: bytes
    session_id: Optional[str]
    latency_s: float
    chars: int
    duration_s: float
    problems: list
    attempts: int
    params: dict
    credits_est: int


@dataclass
class SttResult:
    text: str
    messages: list
    session_id: Optional[str]
    latency_s: float
    audio_s: float
    attempts: int
    config: dict
    credits_est: int


class GradiumClient:
    def __init__(self, api_key: str, ledger: Ledger, guard: BudgetGuard, cfg: Optional[RunConfig] = None,
                 session=None, sleep=time.sleep, base: str = API):
        self._key = api_key
        self.ledger = ledger
        self.guard = guard
        self.cfg = cfg or RunConfig()
        self.http = session or requests.Session()
        self.sleep = sleep
        self.base = base

    @property
    def _headers(self) -> dict:
        return {"x-api-key": self._key}

    def _detail(self, resp) -> str:
        try:
            return str(resp.json().get("detail", ""))[:300]
        except Exception:
            try:
                return resp.text[:300]
            except Exception:
                return ""

    def _call(self, op: str, phase: str, tag: str, est: int, send, handle, chars=0, audio_s=0.0):
        last_err = None
        for attempt in range(1, self.cfg.max_retries + 2):
            self.guard.authorize(phase, est, op)
            t0 = time.perf_counter()
            resp = None
            try:
                resp = send()
                status = resp.status_code
                if status == 200:
                    result = handle(resp)
                    lat = time.perf_counter() - t0
                    sid = resp.headers.get(SESSION_HEADER)
                    self.ledger.add(phase=phase, op=op, tag=tag, attempt=attempt, ok=True, http_status=200, error=None,
                                    session_id=sid, chars=chars, audio_s=audio_s, credits_est=est, latency_s=round(lat, 3))
                    return result, attempt, lat, sid
                lat = time.perf_counter() - t0
                detail = self._detail(resp)
                retryable = status == 429 or status >= 500
                billed = status >= 500
                self.ledger.add(phase=phase, op=op, tag=tag, attempt=attempt, ok=False, http_status=status, error=detail,
                                session_id=resp.headers.get(SESSION_HEADER), chars=chars, audio_s=audio_s,
                                credits_est=est if billed else 0, possibly_billed=billed, latency_s=round(lat, 3))
                last_err = ApiError(f"{op} HTTP {status}: {detail}", status, retryable)
                if not retryable:
                    raise last_err
            except (requests.Timeout, requests.ConnectionError) as e:
                lat = time.perf_counter() - t0
                self.ledger.add(phase=phase, op=op, tag=tag, attempt=attempt, ok=False, http_status=None,
                                error=type(e).__name__, session_id=None, chars=chars, audio_s=audio_s,
                                credits_est=est, possibly_billed=True, latency_s=round(lat, 3))
                last_err = ApiError(f"{op} network error {type(e).__name__}", None, True)
            except ApiError as e:
                if not e.retryable:
                    raise
                last_err = e
            if attempt <= self.cfg.max_retries:
                self.sleep(0.5 * (2 ** (attempt - 1)) + random.random() * 0.25)
        raise last_err

    def tts(self, text: str, *, phase: str, tag: str = "", voice_id: Optional[str] = None,
            rewrite_rules: Optional[str] = None, temp: Optional[float] = None, padding_bonus: Optional[float] = None,
            pronunciation_id: Optional[str] = None, expected_chars: Optional[int] = None) -> TtsResult:
        if not text or not text.strip():
            raise ValueError("empty text")
        if len(text) > FREE_PLAN_TTS_CHAR_CAP:
            raise ValueError(f"text of {len(text)} chars exceeds the {FREE_PLAN_TTS_CHAR_CAP}-char free-plan session cap; chunk it")
        body = {"text": text, "voice_id": voice_id or self.cfg.voice_id, "output_format": "wav", "only_audio": True}
        if self.cfg.model_name:
            body["model_name"] = self.cfg.model_name
        if pronunciation_id:
            body["pronunciation_id"] = pronunciation_id
        jc = {}
        t = temp if temp is not None else self.cfg.tts_temp
        if t is not None:
            jc["temp"] = t
        if padding_bonus is not None:
            jc["padding_bonus"] = padding_bonus
        if rewrite_rules is not None:
            jc["rewrite_rules"] = rewrite_rules
        if jc:
            body["json_config"] = jc
        est = est_tts_credits(len(text))
        timeout = (self.cfg.request_timeout_connect, self.cfg.request_timeout_read_tts)

        def send():
            return self.http.post(f"{self.base}/speech/tts", json=body, headers=self._headers, timeout=timeout)

        def handle(resp):
            data = resp.content
            if not data:
                raise ApiError("tts returned empty body", 200, True)
            return data

        data, attempts, lat, sid = self._call("tts", phase, tag, est, send, handle, chars=len(text))
        data, patched = fix_wav_header(data)
        try:
            dur = wav_info(data).duration_s
        except ValueError:
            dur = 0.0
        problems = validate_tts_wav(data, len(text))
        return TtsResult(data, sid, lat, len(text), dur, problems, attempts, {**{k: v for k, v in body.items() if k != "text"}, "header_patched": patched}, est)

    def stt(self, wav: bytes, *, phase: str, tag: str = "", keywords: Optional[list] = None, boost: float = 3,
            delay_in_frames: Optional[int] = None, language: Optional[str] = None) -> SttResult:
        wav, _ = fix_wav_header(wav)
        info = wav_info(wav)
        cfg = {"language": language or self.cfg.stt_language}
        d = delay_in_frames if delay_in_frames is not None else self.cfg.stt_delay_in_frames
        if d is not None:
            cfg["delay_in_frames"] = d
        if keywords:
            cfg["keywords"] = {"words": list(keywords), "boost": boost}
        est = est_stt_credits(info.duration_s)
        timeout = (self.cfg.request_timeout_connect, self.cfg.request_timeout_read_stt)

        def send():
            return self.http.post(f"{self.base}/speech/asr", params={"json_config": json.dumps(cfg)}, data=wav,
                                  headers={**self._headers, "Content-Type": "audio/wav"}, stream=True, timeout=timeout)

        def handle(resp):
            msgs = []
            for line in resp.iter_lines(decode_unicode=True):
                if line:
                    m = json.loads(line)
                    if m.get("type") == "error":
                        raise ApiError(f"stt stream error: {str(m)[:200]}", 200, True)
                    msgs.append(m)
            return msgs

        msgs, attempts, lat, sid = self._call("stt", phase, tag, est, send, handle, audio_s=info.duration_s)
        text = " ".join(m.get("text", "") for m in msgs if m.get("type") == "text").strip()
        return SttResult(text, msgs, sid, lat, info.duration_s, attempts, cfg, est)

    def credits(self) -> dict:
        r = self.http.get(f"{self.base}/usages/credits", headers=self._headers, timeout=(10, 30))
        if r.status_code != 200:
            raise ApiError(f"credits HTTP {r.status_code}", r.status_code)
        return r.json()

    def create_pronunciation(self, name: str, language: str, rules: list) -> dict:
        r = self.http.post(f"{self.base}/pronunciations/", headers=self._headers, timeout=(10, 30),
                           json={"name": name, "language": language, "rules": rules})
        if r.status_code not in (200, 201):
            raise ApiError(f"create_pronunciation HTTP {r.status_code}: {self._detail(r)}", r.status_code)
        return r.json()

    def delete_pronunciation(self, uid: str) -> int:
        return self.http.delete(f"{self.base}/pronunciations/{uid}", headers=self._headers, timeout=(10, 30)).status_code
