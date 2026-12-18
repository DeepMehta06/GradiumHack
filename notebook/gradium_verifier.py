from __future__ import annotations
# ===== gr_core (1/1) =====
"""Core types: enums, canonical value classes, entities, results, configuration and hashing.

Money and all financial quantities use Decimal; floats are never used for amounts.
"""

import dataclasses
import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Any, Optional, Union


class EntityType(str, Enum):
    MONEY = "money"
    NUMBER = "number"
    DATE = "date"
    TIME = "time"
    PERCENT = "percent"
    IDENT = "ident"
    NAME = "name"
    ABBREV = "abbrev"


class Direction(str, Enum):
    DEBIT = "debit"
    CREDIT = "credit"
    NONE = "none"


class Interp(str, Enum):
    RESOLVED = "resolved"
    ASSUMED_FROM_CONFIG = "assumed_from_config"
    AMBIGUOUS = "ambiguous"


class Status(str, Enum):
    VERIFIED = "VERIFIED"
    CORRECTED_AND_VERIFIED = "CORRECTED_AND_VERIFIED"
    MISMATCH = "MISMATCH"
    AMBIGUOUS = "AMBIGUOUS"
    UNVERIFIABLE = "UNVERIFIABLE"
    UNRESOLVED = "UNRESOLVED"
    NEEDS_HUMAN_REVIEW = "NEEDS_HUMAN_REVIEW"


PASS_STATUSES = frozenset({Status.VERIFIED, Status.CORRECTED_AND_VERIFIED})
DETERMINATE_STATUSES = frozenset({Status.VERIFIED, Status.CORRECTED_AND_VERIFIED, Status.MISMATCH, Status.UNRESOLVED})
ABSTAIN_STATUSES = frozenset({Status.AMBIGUOUS, Status.UNVERIFIABLE, Status.NEEDS_HUMAN_REVIEW})


@dataclass(frozen=True)
class Money:
    amount: Decimal
    currency: Optional[str]
    negative: bool = False
    direction: Direction = Direction.NONE
    scale: int = 0


@dataclass(frozen=True)
class Percent:
    value: Decimal
    scale: int = 0


@dataclass(frozen=True)
class DateV:
    year: int
    month: int
    day: int


@dataclass(frozen=True)
class TimeV:
    hour: int
    minute: int


@dataclass(frozen=True)
class Ident:
    value: str


@dataclass(frozen=True)
class Number:
    value: Decimal
    scale: int = 0


@dataclass(frozen=True)
class Name:
    value: str


Canonical = Union[Money, Percent, DateV, TimeV, Ident, Number, Name]


@dataclass
class Entity:
    id: str
    type: EntityType
    span: tuple
    surface: str
    canonical: Optional[Canonical]
    interp: Interp = Interp.RESOLVED
    candidates: list = field(default_factory=list)
    interp_evidence: list = field(default_factory=list)
    role: str = "unknown"
    role_labels: list = field(default_factory=list)
    critical: bool = False
    order: int = 0
    chunk_id: str = ""


@dataclass
class Chunk:
    id: str
    text: str
    start: int
    end: int
    entities: list = field(default_factory=list)


@dataclass(frozen=True)
class Verbalization:
    entity_id: str
    style: str
    text: str
    self_check_ok: bool
    self_check_value: Optional[Canonical] = None


@dataclass
class ObservedEntity:
    type: EntityType
    values: list
    token_span: tuple
    context: list
    flags: set = field(default_factory=set)
    raw: str = ""


@dataclass
class Binding:
    expected_id: Optional[str]
    observed_idx: Optional[int]
    basis: str
    confidence: float
    margin: float
    label_affinity: float


@dataclass
class EntityResult:
    entity_id: str
    status: Status
    codes: list = field(default_factory=list)
    expected: Optional[Canonical] = None
    observed: list = field(default_factory=list)
    binding: Optional[Binding] = None
    evidence: list = field(default_factory=list)


@dataclass
class DocumentConfig:
    date_order: str = "UNKNOWN"
    number_style: str = "UNKNOWN"
    decimal_sep: str = "."
    default_currency: Optional[str] = None
    ambiguity_policy: str = "BLOCK"
    lang: str = "en"
    century_pivot: Optional[int] = None


@dataclass(frozen=True)
class RunConfig:
    voice_id: str = "Bla6SbVMczYnOhfK"
    model_name: Optional[str] = None
    tts_temp: Optional[float] = None
    tts_rewrite_rules: Optional[str] = None
    stt_language: str = "en"
    stt_delay_in_frames: Optional[int] = None
    chunk_max_chars: int = 300
    max_attempts_per_chunk: int = 4
    silence_join_ms: int = 250
    w_label: float = 1.0
    w_pos: float = 0.5
    w_value: float = 0.15
    gap_missing: float = 1.2
    gap_missing_critical: float = 1.5
    gap_unexpected: float = 0.9
    margin_threshold: float = 0.25
    min_label_affinity: float = 0.3
    request_timeout_connect: float = 10.0
    request_timeout_read_tts: float = 60.0
    request_timeout_read_stt: float = 120.0
    max_retries: int = 3


class GradiumError(Exception):
    pass


class BudgetExceeded(GradiumError):
    pass


class ApiError(GradiumError):
    def __init__(self, message, status=None, retryable=False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


def _jsonable(o: Any):
    if isinstance(o, Decimal):
        return {"__dec__": str(o)}
    if isinstance(o, Enum):
        return o.value
    if dataclasses.is_dataclass(o) and not isinstance(o, type):
        return {"__cls__": type(o).__name__, **{f.name: getattr(o, f.name) for f in dataclasses.fields(o)}}
    if isinstance(o, (set, frozenset)):
        return sorted(o, key=str)
    if isinstance(o, tuple):
        return list(o)
    if isinstance(o, bytes):
        return {"__bytes_sha256__": hashlib.sha256(o).hexdigest()}
    raise TypeError(f"not serializable: {type(o)}")


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, default=_jsonable, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def stable_hash(obj: Any, n: int = 16) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()[:n]


def experiment_id(dataset_hash: str, config_hash: str, code_hash: str, date: str) -> str:
    return stable_hash([dataset_hash, config_hash, code_hash, date], 12)


# ===== gr_numwords (1/1) =====
"""Number-to-words utilities (international and Indian grouping) and the word-to-number tables used by the spoken parser."""

from decimal import Decimal

ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
        "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
ORD_IRREG = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth",
             "twelve": "twelfth"}
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
MONTH_ABBR = {m[:3]: i + 1 for i, m in enumerate(MONTHS)}
MONTH_ABBR["sept"] = 9

WORD_VALUES = {w: i for i, w in enumerate(ONES)}
WORD_VALUES.update({"oh": 0, "o": 0})
for i, t in enumerate(TENS):
    if t:
        WORD_VALUES[t] = i * 10
SCALES = {"hundred": 100, "thousand": 1000, "lakh": 100000, "lakhs": 100000, "lac": 100000, "crore": 10000000,
          "crores": 10000000, "million": 1000000, "billion": 1000000000}
DIGIT_WORDS = {w: i for i, w in enumerate(ONES[:10])}
DIGIT_WORDS["oh"] = 0
ORD_WORDS = {}
for _w, _v in list(WORD_VALUES.items()):
    if _v and _w not in ("o", "oh"):
        _o = ORD_IRREG.get(_w) or (_w[:-1] + "ieth" if _w.endswith("y") else _w + "th")
        ORD_WORDS[_o] = _v
ORD_WORDS["thirtieth"] = 30
ORD_WORDS["thirty first"] = 31


def _below_100(n: int) -> str:
    if n < 20:
        return ONES[n]
    t, o = divmod(n, 10)
    return TENS[t] + ("-" + ONES[o] if o else "")


def _below_1000(n: int) -> str:
    h, r = divmod(n, 100)
    parts = []
    if h:
        parts.append(ONES[h] + " hundred")
    if r:
        parts.append(_below_100(r))
    return " ".join(parts)


def int_words_intl(n: int) -> str:
    if n < 0:
        raise ValueError("negative")
    if n == 0:
        return "zero"
    parts = []
    for scale, name in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        q, n = divmod(n, scale)
        if q:
            parts.append(int_words_intl(q) + " " + name)
    if n:
        parts.append(_below_1000(n))
    return " ".join(parts)


def int_words_indian(n: int) -> str:
    if n < 0:
        raise ValueError("negative")
    if n == 0:
        return "zero"
    parts = []
    q, n = divmod(n, 10 ** 7)
    if q:
        parts.append(int_words_indian(q) + " crore")
    q, n = divmod(n, 10 ** 5)
    if q:
        parts.append(_below_100(q) + " lakh")
    q, n = divmod(n, 1000)
    if q:
        parts.append(_below_100(q) + " thousand")
    if n:
        parts.append(_below_1000(n))
    return " ".join(parts)


def digits_words(s: str) -> str:
    return " ".join(ONES[int(c)] for c in s if c.isdigit())


def decimal_fraction_words(frac_digits: str) -> str:
    return "point " + digits_words(frac_digits)


def ordinal_words(n: int) -> str:
    base = int_words_intl(n)
    if "-" in base:
        a, b = base.rsplit("-", 1)
        return a + "-" + _ord_word(b)
    if " " in base:
        a, b = base.rsplit(" ", 1)
        return a + " " + _ord_word(b)
    return _ord_word(base)


def _ord_word(w: str) -> str:
    return ORD_IRREG.get(w) or (w[:-1] + "ieth" if w.endswith("y") else w + "th")


def year_words(y: int) -> str:
    if 2000 <= y <= 2009:
        return "two thousand" + (" " + ONES[y - 2000] if y > 2000 else "")
    if 1100 <= y <= 2099 and y % 100 != 0:
        a, b = divmod(y, 100)
        return _below_100(a) + " " + (("oh " + ONES[b]) if b < 10 else _below_100(b))
    return int_words_intl(y)


def decimal_to_words(value: Decimal, indian: bool) -> str:
    """Whole number part only; fraction handled by callers."""
    n = int(value)
    return int_words_indian(n) if indian else int_words_intl(n)


# ===== gr_budget (1/1) =====
"""Credit ledger and budget guard.

Every billable call (TTS, STT, dictionary-assisted TTS) must pass BudgetGuard.authorize() before it is sent.
Failed requests that may have been billed (timeouts, 5xx, mid-stream errors) are counted conservatively.
"""

import json
import os
import threading
import time
from dataclasses import dataclass, field, asdict
from typing import Optional


CHARS_PER_S = 12.5
STT_CREDITS_PER_S = 2.5


def est_tts_credits(chars: int) -> int:
    return int(chars)


def est_stt_credits(audio_s: float, rate: float = STT_CREDITS_PER_S) -> int:
    return int(audio_s * rate) + 1


@dataclass
class LedgerEntry:
    ts: float
    run_id: str
    phase: str
    op: str
    tag: str
    attempt: int
    ok: bool
    http_status: Optional[int]
    error: Optional[str]
    session_id: Optional[str]
    chars: int = 0
    audio_s: float = 0.0
    credits_est: int = 0
    possibly_billed: bool = False
    latency_s: float = 0.0
    extra: dict = field(default_factory=dict)


class Ledger:
    def __init__(self, path: Optional[str] = None, run_id: str = "run"):
        self.entries: list = []
        self.path = path
        self.run_id = run_id
        self._lock = threading.Lock()
        if path:
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)

    def add(self, **kw) -> LedgerEntry:
        e = LedgerEntry(ts=time.time(), run_id=self.run_id, **kw)
        with self._lock:
            self.entries.append(e)
            if self.path:
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(asdict(e), ensure_ascii=False) + "\n")
        return e

    def spent(self, phase: Optional[str] = None) -> int:
        return sum(e.credits_est for e in self.entries if (phase is None or e.phase == phase))

    def summary(self) -> dict:
        out = {"calls": len(self.entries), "failed": sum(1 for e in self.entries if not e.ok),
               "credits_est": self.spent(), "by_phase": {}, "by_op": {}}
        for e in self.entries:
            out["by_phase"][e.phase] = out["by_phase"].get(e.phase, 0) + e.credits_est
            out["by_op"][e.op] = out["by_op"].get(e.op, 0) + e.credits_est
        return out


DEFAULT_BUDGET = dict(
    balance_start=None,
    reserve_emergency=10_000,
    reserve_submission=15_000,
    phase_caps=dict(spike=10_000, dev=34_000, val=16_000, test=36_000, final=14_000, scratch=2_000),
    max_credits_per_call=1_200,
    repair_share_cap=0.35,
    reconcile_tolerance=0.05,
)


def budget_for_balance(balance: int) -> dict:
    """Scale reserves and phase caps to the real account balance (reserves 5% emergency + 15% submission)."""
    emergency, submission = max(500, int(balance * 0.05)), int(balance * 0.15)
    usable = max(0, balance - emergency - submission)
    caps = dict(spike=0, dev=int(usable * 0.45), val=0, test=int(usable * 0.40), final=0, scratch=int(usable * 0.15))
    return dict(balance_start=int(balance), reserve_emergency=emergency, reserve_submission=submission, phase_caps=caps)


class BudgetGuard:
    """Per-account budget. Never assumes teammates' credits are pooled."""

    def __init__(self, ledger: Ledger, budget: Optional[dict] = None, balance_start: Optional[int] = None):
        self.ledger = ledger
        self.cfg = {**DEFAULT_BUDGET, **(budget or {})}
        if balance_start is not None:
            self.cfg["balance_start"] = int(balance_start)
        self.confirm = True

    @property
    def balance_start(self) -> Optional[int]:
        return self.cfg["balance_start"]

    def balance_est(self) -> Optional[int]:
        if self.balance_start is None:
            return None
        return self.balance_start - self.ledger.spent()

    def authorize(self, phase: str, est: int, op: str = "") -> None:
        caps = self.cfg["phase_caps"]
        if phase not in caps:
            raise BudgetExceeded(f"unknown phase '{phase}'")
        if est > self.cfg["max_credits_per_call"]:
            raise BudgetExceeded(f"{op} estimate {est} exceeds per-call limit {self.cfg['max_credits_per_call']}")
        if self.ledger.spent(phase) + est > caps[phase]:
            raise BudgetExceeded(f"phase '{phase}' cap {caps[phase]} would be exceeded "
                                 f"(spent {self.ledger.spent(phase)} + {est})")
        bal = self.balance_est()
        if bal is not None:
            reserve = self.cfg["reserve_emergency"] + (0 if phase == "final" else self.cfg["reserve_submission"])
            if bal - est < reserve:
                raise BudgetExceeded(f"balance {bal} - {est} would fall below reserve {reserve} (phase {phase})")

    def remaining_in_phase(self, phase: str) -> int:
        return self.cfg["phase_caps"][phase] - self.ledger.spent(phase)

    def can_afford(self, phase: str, est: int) -> bool:
        try:
            self.authorize(phase, est)
            return True
        except BudgetExceeded:
            return False

    def reconcile(self, remaining_credits_now: int) -> dict:
        if self.balance_start is None:
            return {"ok": None, "note": "no balance_start"}
        used = self.balance_start - remaining_credits_now
        est = self.ledger.spent()
        diff = used - est
        tol = max(50, self.cfg["reconcile_tolerance"] * max(used, 1))
        return {"endpoint_used": used, "ledger_est": est, "diff": diff, "ok": abs(diff) <= tol}


# ===== gr_audio (1/1) =====
"""WAV validation and safe assembly (stdlib only)."""

import io
import math
import struct
import wave
from dataclasses import dataclass


@dataclass(frozen=True)
class AudioInfo:
    channels: int
    width: int
    rate: int
    frames: int
    duration_s: float
    rms: float


def fix_wav_header(data: bytes) -> tuple:
    """Gradium REST WAV uses streaming placeholders (RIFF and data sizes of 0xFFFFFFFF), observed live on 2026-12-13.
    Rewrite the sizes from the real byte count. Returns (wav_bytes, was_patched)."""
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return data, False
    i = 12
    while i + 8 <= len(data):
        cid, sz = struct.unpack("<4sI", data[i:i + 8])
        if cid == b"data":
            actual = len(data) - (i + 8)
            if sz == 0xFFFFFFFF or sz > actual:
                actual -= actual % 2
                out = bytearray(data[: i + 8 + actual])
                struct.pack_into("<I", out, 4, len(out) - 8)
                struct.pack_into("<I", out, i + 4, actual)
                return bytes(out), True
            return data, False
        i += 8 + sz + (sz % 2)
    return data, False


def wav_info(data: bytes) -> AudioInfo:
    data, _ = fix_wav_header(data)
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            raw = w.readframes(min(n, rate * 30))
    except (wave.Error, EOFError) as e:
        raise ValueError(f"invalid WAV: {e}") from e
    rms = 0.0
    if width == 2 and raw:
        cnt = len(raw) // 2
        samples = struct.unpack("<" + "h" * cnt, raw[: cnt * 2])
        rms = math.sqrt(sum(s * s for s in samples) / cnt) if cnt else 0.0
    return AudioInfo(ch, width, rate, n, n / rate if rate else 0.0, rms)


def validate_tts_wav(data: bytes, chars: int, chars_per_s_band=(4.0, 40.0), min_duration=0.25) -> list:
    """Return a list of problem codes (empty means plausible)."""
    problems = []
    try:
        info = wav_info(data)
    except ValueError:
        return ["INVALID_WAV"]
    if info.channels != 1 or info.width != 2:
        problems.append("UNEXPECTED_FORMAT")
    if info.rate != 48000:
        problems.append(f"UNEXPECTED_RATE_{info.rate}")
    if info.duration_s < min_duration:
        problems.append("TOO_SHORT")
    if info.rms < 20:
        problems.append("SILENT")
    if info.duration_s > 0 and chars > 15:
        cps = chars / info.duration_s
        if not (chars_per_s_band[0] <= cps <= chars_per_s_band[1]):
            problems.append("AUDIO_SUSPECT_DURATION")
    return problems


def silence_wav(duration_ms: int, rate: int = 48000) -> bytes:
    return _pack(rate, b"\x00\x00" * int(rate * duration_ms / 1000))


def _pack(rate: int, frames: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    return buf.getvalue()


def tone_wav(duration_s: float = 1.0, freq: float = 440.0, rate: int = 48000, amp: int = 8000) -> bytes:
    """Synthetic WAV for unit tests only (labelled mock audio)."""
    n = int(duration_s * rate)
    frames = b"".join(struct.pack("<h", int(amp * math.sin(2 * math.pi * freq * i / rate))) for i in range(n))
    return _pack(rate, frames)


def assemble(wavs: list, silence_ms: int = 250) -> bytes:
    """Concatenate WAVs of identical format with silence joins; inputs are never modified."""
    if not wavs:
        raise ValueError("nothing to assemble")
    first = wav_info(wavs[0])
    out = []
    for i, w in enumerate(wavs):
        info = wav_info(w)
        if (info.channels, info.width, info.rate) != (first.channels, first.width, first.rate):
            raise ValueError(f"chunk {i} format differs from chunk 0")
        with wave.open(io.BytesIO(w), "rb") as r:
            out.append(r.readframes(r.getnframes()))
        if i < len(wavs) - 1 and silence_ms > 0:
            out.append(b"\x00\x00" * int(first.rate * silence_ms / 1000))
    return _pack(first.rate, b"".join(out))


# ===== gr_http (1/2) =====
"""Gradium REST client (documented endpoints only), with guard, ledger, retries and session-id tracking.

Endpoints (docs.gradium.ai, verified 2026-12-13):
  POST /api/speech/tts   body: text, voice_id, output_format, only_audio, model_name, pronunciation_id, json_config
  POST /api/speech/asr   query: json_config (JSON string; language required); body: audio; NDJSON response
  GET  /api/usages/credits
  POST/DELETE /api/pronunciations/
"""

import json
import os
import random
import time
from dataclasses import dataclass, field
from typing import Optional

import requests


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


# ===== gr_http (2/2) =====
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


# ===== gr_spoken (1/3) =====
"""Answer-blind spoken-form parser.

Input: a transcript string only (no expected values). Output: ObservedEntity list in transcript order.
It reads the forms Gradium STT was observed to produce (digits with commas, '12 lakh 50,000', '8.75%', 'March 4th, 2026',
'3.30 p.m.', letter/digit runs such as 'A, B, C, 1, 3, 2') as well as spelled number words used by our verbalizer.
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Optional


CURRENCY_WORDS = {"rupees": "INR", "rupee": "INR", "rs": "INR", "inr": "INR", "dollars": "USD", "dollar": "USD", "usd": "USD",
                  "euros": "EUR", "euro": "EUR", "eur": "EUR", "pounds": "GBP", "pound": "GBP", "gbp": "GBP"}
CURRENCY_SYMS = {"₹": "INR", "$": "USD", "€": "EUR", "£": "GBP"}
CURRENCY_ADJ = {"australian": "AUD", "canadian": "CAD", "us": "USD"}
_DOLLAR_WORDS = {"dollar", "dollars"}
MINOR_WORDS = {"paise", "paisa", "paisi", "paisas", "cents", "cent", "pence", "penny", "paisai", "pays", "pace", "pies", "pise", "paisay", "pyse", "pacey", "pacy", "paisey"}
MINOR_ONLY = {"cents": None, "cent": None, "paise": "INR", "paisa": "INR", "pence": "GBP", "penny": "GBP"}
LABEL_CAPS = frozenset({"pin", "otp", "id", "ref", "no", "acct", "order", "ticket", "code"})
UNIT_ABBR = frozenset({"hr", "hrs", "lb", "lbs", "ml", "kg", "km", "ft", "mg", "oz", "gb", "mb", "tb", "kb", "cm", "mm", "kw", "kwh", "hz",
                       "ghz", "mhz", "mph", "kph", "yd", "mi", "sec", "min", "mins", "pcs", "qty"})
_SYM_WORDS = {"+": "plus", "=": "equals", "×": "times", "÷": "divided"}
_MAG = {"b": "billion", "bn": "billion", "m": "million", "mn": "million", "k": "thousand"}
NEG_WORDS = {"minus", "negative"}
DIR_WORDS = {"debit": Direction.DEBIT, "dr": Direction.DEBIT, "credit": Direction.CREDIT, "cr": Direction.CREDIT}
MONTH_WORDS = {m: i + 1 for i, m in enumerate(MONTHS)}
MONTH_WORDS.update(MONTH_ABBR)
WORD_NUMS = {w: v for w, v in WORD_VALUES.items() if w not in ("o", "oh")}

TOKEN_RE = re.compile(r"""
 (?P<ord>\d+(?:st|nd|rd|th)\b)
|(?P<phone>(?:\+\d{1,3}[ .-]?)?\(\d{2,5}\)[ .-]?\d{2,8}(?:[ .-]\d{2,8}){0,3}(?![\w-]))
|(?P<commadec>(?!\d{1,2}\.\d{1,2}\.\d{2,4}\b)\d+\.\d+(?:[.,-]\d+)+(?![\d,.]\d|[\w-]))
|(?P<badnum>\d{1,3}(?:,\d{1,3}){2,}(?:\.\d+)?(?!\d|,\d))
|(?P<numdate>\d{1,4}[-/]\d{1,2}[-/]\d{2,4}\b)
|(?P<alnum>[A-Za-z0-9]+(?:[-/][A-Za-z0-9]+)+)
|(?P<mix>(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]+)
|(?P<time>\d{1,2}:\d{2})
|(?P<num>\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!,?\d)|\d{1,2}(?:,\d{2})*,\d{3}(?:\.\d+)?(?!,?\d)|\d+(?:\.\d+)?)
|(?P<word>[A-Za-z]+(?:'[A-Za-z]+)?)
|(?P<sym>[₹$€£%@=+×÷])
|(?P<punct>[,.;:()\-/!?])
""", re.X)


@dataclass
class Tok:
    kind: str
    text: str
    low: str
    start: int
    value: Optional[Decimal] = None


def normalize(text: str) -> str:
    t = text.replace("’", "'")
    t = re.sub(r"(?<=\b\d)(?=[apAP]\.?[mM]\b)|(?<=\b\d\d)(?=[apAP]\.?[mM]\b)", " ", t)
    t = re.sub(r"\b([apAP])\.\s?[mM]\b\.?", lambda m: m.group(1).lower() + "m", t)
    t = re.sub(r"(?<=[A-Za-z])-(?=[a-z])", " ", t)
    t = re.sub(r"\b([apAP]) ?[mM]\b", lambda m: m.group(1).lower() + "m", t)
    t = re.sub(r"\bper\s+cent\b", "percent", t, flags=re.I)
    t = re.sub(r"\bRs\.", "Rs", t)
    # '$2.3B', '€1.95bn': a magnitude suffix glued to an amount after a currency sign
    t = re.sub(r"(?<=[$€£₹])(\d+(?:\.\d+)?)\s?(bn|mn|[BMK])\b", lambda m: m.group(1) + " " + _MAG[m.group(2).lower()], t)
    # raw STT forms: '2.3b dollars' (a magnitude letter before a currency word) and '4.2 million U.S. dollars'
    t = re.sub(r"\b(\d+(?:\.\d+)?)\s?(bn|mn|[bBmMkK])\b(?=\s+(?:(?:U\.\s?S\.|US)\s+)?(?:dollars?|euros?|pounds?|rupees?)\b)",
               lambda m: m.group(1) + " " + _MAG[m.group(2).lower()], t)
    t = re.sub(r"\bU\.\s?S\.(?=\s+dollars?\b)", "US", t)
    return t


def tokenize(text: str) -> list:
    toks = []
    for m in TOKEN_RE.finditer(normalize(text)):
        kind = m.lastgroup
        s = m.group(0)
        v = None
        if kind == "badnum":
            if _WELL_FORMED.fullmatch(s):
                kind = "num"
            else:
                kind = "badnum"
        if kind == "num":
            v = Decimal(s.replace(",", ""))
        toks.append(Tok(kind, s, s.lower(), m.start(), v))
    return toks


_WELL_FORMED = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,2}(?:,\d{2})*,\d{3}(?:\.\d+)?")


def _badnum_candidates(s: str) -> list:
    whole, _, frac = s.partition(".")
    groups = whole.split(",")
    plain = "".join(groups)
    padded = groups[0] + "".join(g.zfill(2) for g in groups[1:-1]) + groups[-1].zfill(3)
    # STT wrote '$4,4,789.85' for 'four million four thousand ...': a dropped zero group, padded in international grouping
    padded_intl = groups[0] + "".join(g.zfill(3) for g in groups[1:])
    out = []
    for c in (plain, padded, padded_intl):
        v = Decimal(c + ("." + frac if frac else ""))
        if v not in out:
            out.append(v)
    return out


def _dec_places(s: str) -> int:
    return len(s.split(".")[1]) if "." in s else 0


# ===== gr_spoken (2/3) =====
class _Parser:
    def __init__(self, text: str):
        self.t = tokenize(text)
        self.src = normalize(text)
        self.n = len(self.t)
        self.used = [False] * self.n
        self.out = []
        self._prev_word_val = 0
        self._alts = None

    def tk(self, i):
        return self.t[i] if 0 <= i < self.n else None

    def is_word(self, i, vocab=None):
        k = self.tk(i)
        return k is not None and k.kind == "word" and (vocab is None or k.low in vocab)

    def free(self, i):
        return 0 <= i < self.n and not self.used[i]

    def read_number(self, i, allow_point=True):
        """Read a number phrase at i. Returns (value, scale_places, j, flags) or None."""
        total = Decimal(0)
        cur = Decimal(0)
        j = i
        prev = None
        seen = False
        places = 0
        flags = set()
        last_scale = None
        while j < self.n and self.free(j):
            k = self.t[j]
            if k.kind == "punct" and k.text == "," and prev == "scale":
                nx = self.tk(j + 1)
                if nx is not None and self.free(j + 1) and (nx.kind == "num" or (nx.kind == "word" and nx.low in WORD_NUMS)):
                    j += 1
                    continue
                break
            if k.kind == "commadec":
                # Gradium STT wrote '77.1,169' for 'seventy-seven point one one six nine': a comma inside the decimal part is never
                # valid grouping, so the digits are read in order and the value is sent to human review, never certified
                if seen:
                    break
                whole, _, rest = k.text.partition(".")
                digits = re.sub(r"\D", "", rest)
                cur = Decimal(whole + "." + digits)
                self._alts = [cur]
                places = len(digits)
                flags.add("malformed_grouping")
                seen = True
                j += 1
                break
            if k.kind == "badnum":
                if seen:
                    break
                alts = _badnum_candidates(k.text)
                self._alts = alts
                cur = alts[0]
                places = _dec_places(k.text)
                flags.add("malformed_grouping")
                seen = True
                j += 1
                break
            if k.kind == "num":
                if prev in ("num", "word"):
                    break
                cur += k.value
                places = max(places, _dec_places(k.text))
                flags.add("digit_token")
                prev = "num"
                seen = True
                j += 1
                continue
            if k.kind == "word":
                w = k.low
                if w in SCALES:
                    if not seen and w != "hundred":
                        break
                    sc = Decimal(SCALES[w])
                    if w == "hundred":
                        cur = (cur or Decimal(1)) * 100
                        prev = "hundred"
                    else:
                        if last_scale is not None and sc >= last_scale:
                            flags.add("nonmonotone_scale")
                        last_scale = sc
                        total += (cur or Decimal(1)) * sc
                        cur = Decimal(0)
                        prev = "scale"
                    seen = True
                    flags.add("scale_word")
                    j += 1
                    continue
                if w in WORD_NUMS:
                    v = WORD_NUMS[w]
                    if prev == "num":
                        break
                    if prev == "word":
                        pv = self._prev_word_val
                        if not (pv >= 20 and pv % 10 == 0 and 0 < v < 10):
                            break
                    cur += v
                    self._prev_word_val = v
                    prev = "word"
                    seen = True
                    flags.add("word_numeral")
                    j += 1
                    continue
                if w == "and" and prev in ("scale", "hundred"):
                    nxt, nxt2 = self.tk(j + 1), self.tk(j + 2)
                    if nxt is not None and (nxt.kind == "num" or nxt.low in WORD_NUMS) and not (nxt2 is not None and nxt2.low in MINOR_WORDS):
                        j += 1
                        prev = "and"
                        continue
                break
            break
        if not seen:
            return None
        value = total + cur
        if allow_point and self.is_word(j, {"point"}) and self.free(j):
            digs = ""
            q = j + 1
            while q < self.n and self.free(q):
                k = self.t[q]
                if k.kind == "word" and k.low in DIGIT_WORDS:
                    digs += str(DIGIT_WORDS[k.low])
                    q += 1
                elif k.kind == "num" and "," not in k.text and "." not in k.text and not digs:
                    digs = k.text
                    q += 1
                    break
                else:
                    break
            if digs:
                value = value + Decimal("0." + digs)
                places = max(places, len(digs))
                j = q
                flags.add("decimal_spoken")
                if self.is_word(j, SCALES) and self.free(j) and self.t[j].low != "hundred" and total == 0:
                    # 'two point three billion' = 2,300,000,000
                    sc = Decimal(SCALES[self.t[j].low])
                    value, places, j = value * sc, max(0, places - len(str(sc)) + 1), j + 1
                    flags.add("scale_word")
        return value, places, j, flags

    def mark(self, a, b):
        for q in range(a, b):
            self.used[q] = True

    def context(self, start):
        ctx = []
        q = start - 1
        while q >= 0 and len(ctx) < 6:
            k = self.t[q]
            if k.kind == "word":
                ctx.append(k.low)
            elif k.kind == "sym" and k.text in _SYM_WORDS:
                ctx.append(_SYM_WORDS[k.text])  # '35 + 273 = 308' carries the same binding cues as 'plus' / 'equals'
            elif k.kind == "punct" and k.text in ".;":
                prev = self.t[q - 1] if q >= 1 else None
                if k.text == "." and prev is not None and prev.kind == "word" and len(prev.text) <= 3 and ctx == []:
                    q -= 1
                    continue
                break
            q -= 1
        return list(reversed(ctx))

    def emit(self, etype, values, a, b, flags, raw=""):
        self.mark(a, b)
        self.out.append(ObservedEntity(etype, values, (a, b), self.context(a), set(flags), raw))

    def month_day_year(self):
        i = 0
        while i < self.n:
            k = self.t[i]
            if k.kind == "word" and k.low in MONTH_WORDS and self.free(i):
                a, b = i, i + 1
                month = MONTH_WORDS[k.low]
                day = None
                p = i - 1
                if self.free(p) and self.tk(p) is not None and self.t[p].low == "of":
                    p -= 1
                elif self.free(p) and self.tk(p) is not None and self.t[p].text == "," and self.tk(p - 1) is not None and self.t[p - 1].kind == "ord":
                    p -= 1
                if self.free(p) and self.t[p].kind in ("ord", "num") and self._day_ok(self.t[p]):
                    day = self._day_val(self.t[p])
                    a = p
                elif self.free(p) and self.t[p].kind == "word" and self.t[p].low in ORD_WORDS:
                    day = ORD_WORDS[self.t[p].low]
                    a = p
                    if p - 1 >= 0 and self.free(p - 1) and self.t[p - 1].low in ("twenty", "thirty"):
                        day += WORD_NUMS[self.t[p - 1].low]
                        a = p - 1
                if day is None:
                    q = i + 1
                    if self.free(q) and self.t[q].kind in ("ord", "num") and self._day_ok(self.t[q]):
                        day = self._day_val(self.t[q])
                        b = q + 1
                    elif self.free(q) and self.t[q].kind == "word" and self.t[q].low in ORD_WORDS:
                        day = ORD_WORDS[self.t[q].low]
                        b = q + 1
                    elif self.free(q) and self.t[q].kind == "word" and self.t[q].low in ("twenty", "thirty") and self.is_word(q + 1, ORD_WORDS):
                        day = WORD_NUMS[self.t[q].low] + ORD_WORDS[self.t[q + 1].low]
                        b = q + 2
                q = b
                if self.tk(q) is not None and self.t[q].low == "," and self.free(q):
                    q2 = q + 1
                else:
                    q2 = q
                yr = self.read_year(q2)
                year = 0
                flags = {"date_words"}
                if yr is not None:
                    year, jj = yr
                    b = jj
                else:
                    flags.add("year_missing")
                if day is not None:
                    self.emit(EntityType.DATE, [DateV(year, month, day)], a, b, flags)
                    i = b
                    continue
            i += 1

    def _day_ok(self, k):
        try:
            v = int(re.match(r"\d+", k.text).group(0))
        except Exception:
            return False
        return 1 <= v <= 31 and ("," not in k.text) and ("." not in k.text)

    def _day_val(self, k):
        return int(re.match(r"\d+", k.text).group(0))

    def read_year(self, i):
        if not self.free(i):
            return None
        k = self.t[i]
        if k.kind == "num" and re.fullmatch(r"(19|20)\d\d", k.text):
            return int(k.text), i + 1
        r = self.read_number(i, allow_point=False)
        if r is None:
            return None
        v, _, j, fl = r
        if "word_numeral" in fl and v in (19, 20):
            r2 = self.read_number(j, allow_point=False)
            if r2 is not None and 0 <= r2[0] < 100:
                return int(v) * 100 + int(r2[0]), r2[2]
        if "word_numeral" in fl and 2000 <= v <= 2099:
            return int(v), j
        return None

    def numeric_dates(self):
        for i, k in enumerate(self.t):
            if k.kind == "numdate" and self.free(i):
                parts = re.split(r"[-/]", k.text)
                vals = [int(p) for p in parts]
                cands = []
                if len(parts[0]) == 4:
                    y, m, d = vals
                    if 1 <= m <= 12 and 1 <= d <= 31:
                        cands.append(DateV(y, m, d))
                else:
                    a, b, y = vals
                    if len(parts[2]) == 2:
                        ys = [2000 + y, 1900 + y]
                    else:
                        ys = [y]
                    for yy in ys:
                        if 1 <= b <= 12 and 1 <= a <= 31:
                            cands.append(DateV(yy, b, a))
                        if 1 <= a <= 12 and 1 <= b <= 31 and a != b:
                            cands.append(DateV(yy, a, b))
                if cands:
                    self.emit(EntityType.DATE, cands, i, i + 1, {"numeric_date"}, k.text)

    TIME_CUES = frozenset({"at", "by", "until", "till", "before", "after", "around", "from"})

    def _small(self, i, lo, hi):
        k = self.tk(i)
        if k is None or k.kind != "word" or not self.free(i):
            return None
        v = WORD_NUMS.get(k.low)
        if v is None or k.low in ("oh", "o") or not (lo <= v <= hi):
            return None
        return int(v)

    def _clock_word_time(self, i):
        prev = self.tk(i - 1)
        if prev is None or prev.kind != "word" or prev.low not in self.TIME_CUES:
            return False
        h = self._small(i, 1, 19)
        j = i + 1
        if h is not None and h == 20:
            h = None
        if h is None:
            if self.is_word(i, {"twenty"}) and self.free(i):
                low = self._small(i + 1, 1, 3)
                if low is None:
                    return False
                h, j = 20 + low, i + 2
            else:
                return False
        if h > 23:
            return False
        if self.is_word(j, {"oh", "zero", "o"}) and self.free(j):
            d = self._small(j + 1, 1, 9)
            if d is None:
                return False
            m, end = d, j + 2
        else:
            t = self._small(j, 10, 19)
            if t is not None:
                m, end = t, j + 1
            else:
                tens = self._small(j, 20, 50)
                if tens is None or tens % 10:
                    return False
                m, end = tens, j + 1
                u = self._small(j + 1, 1, 9)
                if u is not None:
                    m, end = tens + u, j + 2
        nxt = self.tk(end)
        if nxt is not None and nxt.kind == "word" and nxt.low in ("am", "pm", "o'clock", "oclock"):
            return False
        if nxt is not None and nxt.kind == "punct" and nxt.text == ",":
            nxt = self.tk(end + 1)  # 'at seven zero two, four two zero, ...' is a phone number, not 7:02
        if nxt is not None and (nxt.kind == "num" or (nxt.kind == "word" and (nxt.low in WORD_NUMS or nxt.low in ("oh", "point")))):
            return False
        if nxt is not None and nxt.kind == "word" and (nxt.low in SCALES or nxt.low in CURRENCY_WORDS or nxt.low in CURRENCY_ADJ or nxt.low in MINOR_WORDS or nxt.low == "percent"):
            return False
        if nxt is not None and nxt.kind == "sym":
            return False
        self._emit_time(h, m, None, i, end)
        return True

    def times(self):
        for i, k in enumerate(self.t):
            if not self.free(i):
                continue
            if k.kind == "word" and self._clock_word_time(i):
                continue
            if k.kind == "time":
                h, m = map(int, k.text.split(":"))
                mer = self.t[i + 1].low if self.is_word(i + 1, {"am", "pm"}) else None
                b = i + (2 if mer else 1)
                self._emit_time(h, m, mer, i, b)
            elif k.kind == "num" and re.fullmatch(r"\d{1,2}\.\d{2}", k.text):
                h, m = map(int, k.text.split("."))
                mer = self.t[i + 1].low if self.is_word(i + 1, {"am", "pm"}) else None
                pq = i - 1
                while pq >= 0 and self.t[pq].kind == "punct" and self.t[pq].text in ",:":
                    pq -= 1
                prevw = self.t[pq].low if pq >= 0 and self.t[pq].kind == "word" else ""
                nextw = self.t[i + 1].low if self.is_word(i + 1) else ""
                if h <= 23 and m <= 59 and (mer or prevw in ("at", "time", "by", "before", "after") or nextw in ("ist", "hours", "utc")):
                    self._emit_time(h, m, mer, i, i + (2 if mer else 1))
            elif k.kind == "num" and re.fullmatch(r"\d{1,2}", k.text) and self.is_word(i + 1, {"o'clock", "oclock"}) and self.is_word(i + 2, {"am", "pm"}) and 1 <= int(k.text) <= 12:
                self._emit_time(int(k.text), 0, self.t[i + 2].low, i, i + 3)
            elif k.kind == "num" and re.fullmatch(r"\d{1,2}", k.text) and self.is_word(i + 1, {"am", "pm"}) and 1 <= int(k.text) <= 12:
                self._emit_time(int(k.text), 0, self.t[i + 1].low, i, i + 2)
            elif k.kind == "num" and re.fullmatch(r"\d{3,4}", k.text):
                self._digit_run_time(i, k)
            elif k.kind == "num" and re.fullmatch(r"\d{1,2}", k.text) and self._split_digit_time(i, k):
                continue
            elif k.kind == "word" and k.low in WORD_NUMS and k.low not in ("oh", "o"):
                r = self.read_number(i, allow_point=False)
                if r is None:
                    continue
                h, _, j, _f = r
                if 1 <= h <= 12 and self.is_word(j, {"o'clock", "oclock"}) and self.free(j):
                    j += 1
                    if self.is_word(j, {"am", "pm"}) and self.free(j):
                        self._emit_time(int(h), 0, self.t[j].low, i, j + 1)
                elif 1 <= h <= 12 and self.is_word(j, {"am", "pm"}) and self.free(j):
                    self._emit_time(int(h), 0, self.t[j].low, i, j + 1)
                elif 1 <= h <= 12 and self.free(j):
                    if self.is_word(j, {"oh"}):
                        j += 1
                    r2 = self.read_number(j, allow_point=False)
                    if r2 is not None and 0 < r2[0] < 60 and self.is_word(r2[2], {"am", "pm"}):
                        self._emit_time(int(h), int(r2[0]), self.t[r2[2]].low, i, r2[2] + 1)

    def _digit_run_time(self, i, k):
        """STT writes spoken clock times without a separator ("at 1430", "1800 hours", "at 704"). Only read as a time after a
        time cue or before "hours"; a 3-digit run is flagged because "seven hundred four" is transcribed the same way."""
        prev = self.tk(i - 1)
        nxt = self.tk(i + 1)
        if nxt is not None and nxt.kind == "word" and nxt.low in ("am", "pm") and self.free(i + 1):
            h, m = int(k.text[:-2]), int(k.text[-2:])
            if 1 <= h <= 12 and m <= 59:  # 'R 245 p.m.': a digit run with a meridiem is a clock time
                self._emit_time(h, m, nxt.low, i, i + 2)
            return
        hours_after = nxt is not None and nxt.kind == "word" and nxt.low in ("hours", "hrs")
        cue_before = prev is not None and prev.kind == "word" and prev.low in self.TIME_CUES
        if not (hours_after or cue_before):
            return
        if not hours_after and nxt is not None and nxt.kind == "word" and nxt.text[:1].isupper() and nxt.low not in ("am", "pm"):
            return  # 'at 404 Walnut Pl': a house number before a name, not a clock time
        if nxt is not None and (nxt.kind == "num" or (nxt.kind == "punct" and nxt.text == "-" and self.tk(i + 2) is not None and self.t[i + 2].kind == "num")):
            return
        if nxt is not None and not hours_after and (nxt.kind == "sym" or (nxt.kind == "word" and (nxt.low in SCALES or nxt.low in CURRENCY_WORDS
                                                    or nxt.low in CURRENCY_ADJ or nxt.low in MINOR_WORDS or nxt.low in ("percent", "am", "pm")))):
            return
        h, m = int(k.text[:-2]), int(k.text[-2:])
        if h > 23 or m > 59 or (len(k.text) == 4 and not hours_after and k.text[:2] in ("19", "20")):
            return
        end = i + 2 if hours_after else i + 1
        self._emit_time(h, m, None, i, end)
        self.out[-1].flags.add("digit_run" if len(k.text) == 3 else "digit_run4")
        self.out[-1].raw = k.text

    def _split_digit_time(self, i, k):
        """'at 3, 52' / 'at 4 52': STT split an hour and a two-digit minute after a time cue (the digit form of 'three fifty two')."""
        prev = self.tk(i - 1)
        if prev is None or prev.kind != "word" or prev.low not in self.TIME_CUES:
            return False
        j = i + 1
        if self.tk(j) is not None and self.t[j].text == "," and self.free(j):
            j += 1
        mk = self.tk(j)
        if mk is None or mk.kind != "num" or not re.fullmatch(r"\d\d", mk.text) or not self.free(j):
            return False
        h, m = int(k.text), int(mk.text)
        if h > 23 or m > 59:
            return False
        nxt = self.tk(j + 1)
        if len(mk.text) == 2 and nxt is not None and nxt.kind == "punct" and nxt.text == "-":
            return False
        if nxt is not None and (nxt.kind in ("num", "sym") or (nxt.kind == "punct" and nxt.text in ",.:" and self.tk(j + 2) is not None
                                                             and self.t[j + 2].kind == "num" and self.t[j + 2].start == nxt.start + 1)):
            return False
        if nxt is not None and nxt.kind == "word" and (nxt.low in SCALES or nxt.low in CURRENCY_WORDS or nxt.low in CURRENCY_ADJ
                                                       or nxt.low in MINOR_WORDS or nxt.low == "percent"):
            return False
        mer = nxt.low if nxt is not None and nxt.kind == "word" and nxt.low in ("am", "pm") else None
        self._emit_time(h, m, mer, i, j + (2 if mer else 1))
        self.out[-1].flags.add("split_digits")
        return True

    def _emit_time(self, h, m, mer, a, b):
        if m > 59 or h > 23:
            return
        flags = {"time"}
        if mer:
            hh = h % 12 + (12 if mer == "pm" else 0)
            self.emit(EntityType.TIME, [TimeV(hh, m)], a, b, flags | {"meridiem"})
        elif h <= 12:
            self.emit(EntityType.TIME, [TimeV(h, m), TimeV((h % 12) + 12, m)] if h != 0 else [TimeV(0, m)], a, b, flags | {"no_meridiem"})
        else:
            self.emit(EntityType.TIME, [TimeV(h, m)], a, b, flags)

    def idents(self):
        i = 0
        while i < self.n:
            if not self.free(i) or not self._ident_ok(i):
                i += 1
                continue
            j = i
            parts = []
            last_end_ok = i
            while j < self.n and self.free(j):
                k = self.t[j]
                if len(parts) >= 3 and all(p.isdigit() for p in parts) and all(len(p) == 1 for p in parts[:3]) and k.kind == "word" and 10 <= WORD_NUMS.get(k.low, 0) <= 99:
                    # phone-style pairs after spelled digits: "eight oh four, thirty six twenty four"
                    r = self.read_number(j, allow_point=False)
                    if r is not None and r[3] == {"word_numeral"} and 10 <= r[0] <= 99:
                        parts.append(str(int(r[0])))
                        j = last_end_ok = r[2]
                        continue
                if parts and j > 0 and self._glued_by_symbol(j):
                    break  # '180°C' is a number and a unit, not the identifier 180C
                if self._ident_ok(j) or (parts and k.kind == "word" and k.text.isupper() and 2 <= len(k.text) <= 4 and k.low not in UNIT_ABBR
                                         and k.low not in ("ist", "inr", "usd", "eur", "gbp", "tds", "emi", "upi", "pa", "am", "pm") and k.low not in LABEL_CAPS):
                    parts.append(self._ident_text(k))
                    j += 1
                    last_end_ok = j
                    continue
                if k.kind == "punct" and k.text in ",-/()" and j + 1 < self.n and self.free(j + 1) and self._ident_ok(j + 1) \
                        and not (k.text == "," and self._written_vs_spelled(j - 1, j + 1)) \
                        and not (k.text == "-" and not (self.t[j - 1].start + len(self.t[j - 1].text) == k.start == self.t[j + 1].start - 1)):
                    j += 1
                    continue
                break
            text = "".join(parts)
            has_digit = any(c.isdigit() for c in text)
            has_alpha = any(c.isalpha() for c in text)
            multi_tokens = len(parts) >= 2
            ok = False
            if has_digit and has_alpha and len(text) >= 4:
                ok = True
            elif has_digit and not has_alpha and (len(text) >= 5 or (text.startswith("0") and len(text) >= 3) or (multi_tokens and len(text) >= 4)):
                ok = True
            elif has_alpha and not has_digit and multi_tokens and len(text) >= 3 and all(len(p) == 1 for p in parts):
                ok = True
            if ok and text.isdigit() and self._currency_after_run(last_end_ok):
                # 'four zero zero four seven eight nine dollars' or '4004789 dollars': an amount read digit by digit, left to numbers()
                i = last_end_ok
            elif ok:
                self.emit(EntityType.IDENT, [Ident(text.upper())], i, last_end_ok, {"ident_run"}, text)
                i = last_end_ok
            else:
                i += 1

    def _ident_ok(self, i):
        k = self.t[i]
        if k.kind in ("alnum", "mix", "phone"):
            return k.kind != "alnum" or any(c.isdigit() for c in k.text)
        if k.kind == "num":
            return "," not in k.text and "." not in k.text
        if k.kind == "word":
            if k.low in DIGIT_WORDS and k.low != "oh":
                prv = self.tk(i - 1)
                if prv is not None and prv.kind == "word" and (prv.low in SCALES or prv.low == "and" or (
                        prv.low in WORD_NUMS and WORD_NUMS[prv.low] >= 20 and WORD_NUMS[prv.low] % 10 == 0)):
                    return False
                nxt = self.tk(i + 1)
                if nxt is not None and nxt.kind == "word" and (nxt.low in SCALES or nxt.low in CURRENCY_WORDS or nxt.low in CURRENCY_ADJ
                                                               or nxt.low in MINOR_WORDS or nxt.low == "percent"):
                    return False
                return not self._after_point(i)
            if len(k.text) == 1 and k.text.isupper():
                prv = self.tk(i - 1)
                if k.text in "NSEW" and prv is not None and (prv.low in ("degrees", "degree") or "°" in self.src[prv.start + len(prv.text):k.start]):
                    return False  # '48.47 degrees S, one zero four ...': a compass direction, not part of an identifier
                return True
            if k.text.isupper() and 2 <= len(k.text) <= 6 and k.low not in ("ist", "inr", "usd", "eur", "gbp", "tds", "emi", "upi", "pa") and k.low not in LABEL_CAPS:
                nxt = self.tk(i + 1)
                return nxt is not None and nxt.kind in ("num", "mix", "alnum") and "," not in nxt.text
        return False

    def _currency_after_run(self, q):
        if self.is_word(q, DIGIT_WORDS) and self.t[q].low != "oh":
            q += 1  # the last spelled digit is refused by _ident_ok because a currency word follows it
        return self.is_word(q, set(CURRENCY_WORDS)) or (self.is_word(q, set(CURRENCY_ADJ)) and self.is_word(q + 1, _DOLLAR_WORDS))

    def _glued_by_symbol(self, j):
        a, b = self.t[j - 1], self.t[j]
        gap = self.src[a.start + len(a.text):b.start]
        return bool(gap.strip())

    def _written_vs_spelled(self, p, q):
        """'500mm, seven' or '18x12x10, three': a written code and a spelled digit word are two values, not one identifier."""
        a, b = self.tk(p), self.tk(q)
        if a is None or b is None:
            return False
        if a.kind in ("mix", "alnum") and b.kind == "num" and a.text[-1:].isalpha() and a.text[:1].isdigit():
            return True  # '500mm, 21': a measurement and the next table cell
        return (a.kind in ("mix", "alnum") and b.kind == "word") or (a.kind == "word" and b.kind in ("mix", "alnum"))

    def _after_point(self, i):
        q = i - 1
        while q >= 0 and self.t[q].kind == "word" and self.t[q].low in DIGIT_WORDS:
            q -= 1
        return q >= 0 and self.t[q].kind == "word" and self.t[q].low == "point"

    def _ident_text(self, k):
        if k.kind == "word" and k.low in DIGIT_WORDS:
            return str(DIGIT_WORDS[k.low])
        return re.sub(r"[^A-Za-z0-9]", "", k.text)

    def numbers(self):
        i = 0
        while i < self.n:
            if not self.free(i):
                i += 1
                continue
            k = self.t[i]
            starts_number = k.kind in ("num", "badnum", "commadec") or (k.kind == "word" and (k.low in WORD_NUMS or k.low in SCALES))
            sym_before = k.kind == "sym" and k.text in CURRENCY_SYMS
            cur_before = k.kind == "word" and k.low in CURRENCY_WORDS
            if not (starts_number or sym_before or cur_before):
                i += 1
                continue
            a = i
            cur_code = None
            flags = set()
            j = i
            if sym_before:
                cur_code = CURRENCY_SYMS[k.text]
                j = i + 1
                flags.add("currency_symbol")
            elif cur_before:
                if not (self.free(i + 1) and self.tk(i + 1) is not None and (self.t[i + 1].kind == "num" or self.t[i + 1].low in WORD_NUMS)):
                    i += 1
                    continue
                cur_code = CURRENCY_WORDS[k.low]
                j = i + 1
                flags.add("currency_word")
            self._alts = None
            r = self.read_number(j)
            if r is None:
                i += 1
                continue
            value, places, e, nf = r
            alts = self._alts
            pair = None
            if cur_code is None and nf == {"word_numeral"} and 1 <= value <= 99 and not alts:
                pr = self._pair_tail(e)
                if pr is not None:
                    pair = (value, pr[0])
                    value, e = value * 100 + pr[0], pr[1]
                    nf = nf | {"pair_reading"}
            if cur_code is None and pair is None and nf == {"word_numeral"} and not alts:
                special = False
                if 0 <= value <= 9 and self.is_word(e, DIGIT_WORDS) and self.free(e):
                    q, digs = e, str(int(value))
                    while q < self.n and self.free(q) and self.is_word(q, DIGIT_WORDS) and not (self.is_word(q + 1, SCALES)):
                        digs += str(DIGIT_WORDS[self.t[q].low])
                        q += 1
                    if q >= e + 2 or (q == e + 1 and (self.t[e].low in ("zero", "oh", "o") or self.is_word(q, {"point"}))):
                        value, e, special = Decimal(digs), q, True
                        nf = nf | {"digit_sequence"}
                if not special and 1 <= value <= 99:
                    yr = self._year_tail(e)
                    if yr is not None:
                        # 'nineteen ninety eight' is a year reading; 'forty six thirty seven' or 'four eighty six' is a colloquial pair,
                        # which is never a silent pass (the aligner sends a match to human review)
                        nf = nf | {"year_reading" if value in (19, 20) else "colloquial_pair"}
                        value, e, special = value * 100 + yr[0], yr[1], True
                if special and self.is_word(e, {"point"}) and self.free(e) and self.is_word(e + 1, DIGIT_WORDS):
                    q, frac = e + 1, ""
                    while q < self.n and self.free(q) and self.is_word(q, DIGIT_WORDS):
                        frac += str(DIGIT_WORDS[self.t[q].low])
                        q += 1
                    value, places, e = value + Decimal("0." + frac), len(frac), q
            if cur_code is None and nf <= {"word_numeral", "digit_token"} and places == 0 and 0 < value < 100 and not alts \
                    and self.is_word(e, set(MINOR_ONLY)) and self.free(e):
                self.emit(EntityType.MONEY, [Money(value / Decimal(100), MINOR_ONLY[self.t[e].low], False, Direction.NONE, 2)], a, e + 1,
                          flags | nf | {"minor_only"})
                i = e + 1
                continue
            flags |= nf
            if self.is_word(e, {"percent"}) and self.free(e) or (self.tk(e) is not None and self.t[e].kind == "sym" and self.t[e].text == "%" and self.free(e)):
                self.emit(EntityType.PERCENT, [Percent(value, places)], a, e + 1, flags | {"percent"})
                i = e + 1
                continue
            if cur_code is None and self.is_word(e, set(CURRENCY_ADJ)) and self.free(e) and self.is_word(e + 1, _DOLLAR_WORDS) and self.free(e + 1):
                cur_code = CURRENCY_ADJ[self.t[e].low]
                e += 2
                flags.add("currency_word")
                r2 = self._minor(e)
                if r2:
                    frac, e = r2
                    value += frac
                    places = max(places, 2)
                    flags.add("minor_unit")
            elif cur_code is None and self.is_word(e, set(CURRENCY_WORDS)) and self.free(e):
                cur_code = CURRENCY_WORDS[self.t[e].low]
                e += 1
                flags.add("currency_word")
                r2 = self._minor(e)
                if r2:
                    frac, e = r2
                    value += frac
                    places = max(places, 2)
                    flags.add("minor_unit")
            elif cur_code is not None:
                r2 = self._minor(e)
                if r2:
                    frac, e = r2
                    value += frac
                    places = max(places, 2)
                    flags.add("minor_unit")
            neg = False
            q = a - 1
            binary = q >= 2 and self.t[q].low == "minus" and self.t[q - 1].low == "or" and self.t[q - 2].low == "plus"
            binary = binary or q >= 1 and ((self.t[q].kind == "word" and self.t[q].low == "minus") or (self.t[q].kind == "punct" and self.t[q].text == "-")) and (
                self.t[q - 1].kind == "num" or self.t[q - 1].low in WORD_NUMS or self.t[q - 1].low in SCALES)
            if q >= 0 and self.free(q) and not binary and ((self.t[q].kind == "word" and self.t[q].low in NEG_WORDS) or (self.t[q].kind == "punct" and self.t[q].text == "-" and not (q >= 1 and self.t[q - 1].kind in ("num", "word") and (self.t[q - 1].kind == "num" or self.t[q - 1].low in WORD_NUMS) and self.t[q].start == self.t[q - 1].start + len(self.t[q - 1].text)))):
                neg = True
                a = q
                flags.add("sign_word")
            direction = Direction.NONE
            q = e
            if self.tk(q) is not None and self.t[q].kind == "punct" and self.t[q].text == "," and self.free(q):
                q += 1
            if self.is_word(q, set(DIR_WORDS)) and self.free(q):
                direction = DIR_WORDS[self.t[q].low]
                e = q + 1
                flags.add("direction_word")
            elif a - 2 >= 0 and self.is_word(a - 1, {"of"}) and self.is_word(a - 2, {"debit", "credit"}) and self.free(a - 2) and cur_code:
                direction = DIR_WORDS[self.t[a - 2].low]
                a = a - 2
                flags.add("direction_word")
            if pair is not None and "minor_unit" not in flags:
                # "fourteen ninety five dollars" is heard as 1495 or as 14.95: both readings are kept, so it is never a silent pass
                alts = [value, pair[0] + pair[1] / Decimal(100)]
            vals = alts if alts else [value]
            if cur_code:
                self.emit(EntityType.MONEY, [Money(v, cur_code, neg, direction, places) for v in vals], a, e, flags)
            else:
                self.emit(EntityType.NUMBER, [Number(-v if neg else v, places) for v in vals], a, e, flags)
            i = e

    def _year_tail(self, e):
        """'nineteen ninety eight' = 1998, 'twenty twenty five' = 2025, 'nineteen oh five' = 1905 (no currency word follows)."""
        if self.is_word(e, {"oh", "o", "zero"}) and self.free(e):
            d = self._small(e + 1, 1, 9)
            return (Decimal(d), e + 2) if d is not None and not self.is_word(e + 2, WORD_NUMS) else None
        r2 = self.read_number(e, allow_point=False)
        if r2 is None or r2[3] != {"word_numeral"} or not 10 <= r2[0] <= 99:
            return None
        return r2[0], r2[2]

    def _pair_tail(self, e):
        """Colloquial pair reading before a currency word: 'fourteen ninety five dollars' (1495 or 14.95), 'twelve oh one dollars'."""
        if self.is_word(e, {"oh", "o"}) and self.free(e):
            d = self._small(e + 1, 1, 9)
            end = e + 2
            if d is None or (self.is_word(end, WORD_NUMS) and self.free(end)):
                return None
            v2 = d
        else:
            r2 = self.read_number(e, allow_point=False)
            if r2 is None or r2[3] != {"word_numeral"} or not 10 <= r2[0] <= 99:
                return None
            v2, end = r2[0], r2[2]
        nxt = self.tk(end)
        if nxt is None or not self.free(end) or nxt.kind != "word":
            return None
        if nxt.low in CURRENCY_WORDS or (nxt.low in CURRENCY_ADJ and self.is_word(end + 1, _DOLLAR_WORDS)):
            return Decimal(v2), end
        return None

    def _minor(self, e):
        k = self.tk(e)
        skip = 0
        if k is not None and k.kind == "punct" and k.text == ",":
            skip = 1
        if self.is_word(e + skip, {"and"}):
            skip += 1
        r = self.read_number(e + skip, allow_point=False)
        if r is None:
            return None
        v, _, j, _f = r
        if self.is_word(j, MINOR_WORDS) and 0 <= v < 100:
            return v / Decimal(100), j + 1
        return None

    def run(self):
        self.numeric_dates()
        self.month_day_year()
        self.times()
        self.idents()
        self.numbers()
        self.out.sort(key=lambda o: o.token_span[0])
        return self.out


# ===== gr_spoken (3/3) =====
def parse_spoken(text: str) -> list:
    return _Parser(text).run()


# ===== gr_compare (1/1) =====
"""Typed comparison of an expected canonical value against one observed value. Returns mismatch codes ([] means equal)."""

from decimal import Decimal



def norm_ident(s: str) -> str:
    return "".join(ch for ch in s if ch.isalnum()).upper()


def _dropped_fraction(exp_val: Decimal, obs_val: Decimal) -> bool:
    if exp_val == exp_val.to_integral_value():
        return False
    return obs_val in (exp_val.to_integral_value(), Decimal(int(exp_val)))


def compare(exp, obs) -> list:
    codes = []
    if isinstance(exp, Money):
        if isinstance(obs, Number):
            obs_amount, obs_neg, obs_dir, obs_cur = abs(obs.value), obs.value < 0, Direction.NONE, None
            codes.append("CURRENCY_NOT_SPOKEN")
        elif isinstance(obs, Money):
            obs_amount, obs_neg, obs_dir, obs_cur = obs.amount, obs.negative, obs.direction, obs.currency
        else:
            return ["TYPE_MISMATCH"]
        if obs_amount != exp.amount:
            if _dropped_fraction(exp.amount, obs_amount):
                codes.append("PRECISION_LOST")
            else:
                codes.append("VALUE_MISMATCH")
        if obs_cur is not None and exp.currency is not None and obs_cur != exp.currency:
            codes.append("CURRENCY_MISMATCH")
        if exp.negative and not obs_neg:
            codes.append("SIGN_LOST")
        elif obs_neg and not exp.negative:
            codes.append("SIGN_ADDED")
        if exp.direction != obs_dir:
            codes.append("DIRECTION_LOST" if obs_dir == Direction.NONE else "DIRECTION_WRONG")
        return codes
    if isinstance(exp, Percent):
        if not isinstance(obs, Percent):
            return ["TYPE_MISMATCH"]
        if obs.value != exp.value:
            if _dropped_fraction(exp.value, obs.value):
                return ["PRECISION_LOST"]
            return ["VALUE_MISMATCH"]
        return []
    if isinstance(exp, DateV):
        if not isinstance(obs, DateV):
            return ["TYPE_MISMATCH"]
        if obs.year == 0:
            codes.append("YEAR_MISSING")
        if (obs.year, obs.month, obs.day) != (exp.year, exp.month, exp.day) and obs.year != 0:
            codes.append("DATE_MISMATCH")
        elif obs.year == 0 and (obs.month, obs.day) != (exp.month, exp.day):
            codes.append("DATE_MISMATCH")
        return codes
    if isinstance(exp, TimeV):
        if not isinstance(obs, TimeV):
            return ["TYPE_MISMATCH"]
        return [] if (obs.hour, obs.minute) == (exp.hour, exp.minute) else ["TIME_MISMATCH"]
    if isinstance(exp, Ident):
        if not isinstance(obs, Ident):
            return ["TYPE_MISMATCH"]
        a, b = norm_ident(exp.value), norm_ident(obs.value)
        if a == b:
            return []
        if a.lstrip("0") == b.lstrip("0") and a != b:
            return ["LEADING_ZERO_LOST"]
        return ["IDENT_MISMATCH"]
    if isinstance(exp, Number):
        if isinstance(obs, Money):
            got = -obs.amount if obs.negative else obs.amount
        elif isinstance(obs, (Number, Percent)):
            got = obs.value
        else:
            return ["TYPE_MISMATCH"]
        if got == exp.value:
            return []
        return ["SIGN_LOST"] if got == -exp.value else ["VALUE_MISMATCH"]
    if isinstance(exp, Name):
        return [] if isinstance(obs, Name) and obs.value.casefold() == exp.value.casefold() else ["NAME_MISMATCH"]
    return ["UNSUPPORTED_TYPE"]


# ===== gr_extract (1/5) =====
"""Rule-based document understanding and typed entity extraction.

Ambiguous dates and currencies are never resolved silently: they become Interp.AMBIGUOUS (with candidates) unless the
DocumentConfig supplies the missing convention, in which case Interp.ASSUMED_FROM_CONFIG records the assumption.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Optional


# ===== gr_extract (2/5) =====
# label phrase -> (role, critical, expected type or None, spoken label variants)
LABELS = [
    ("invoice total", "invoice_total", True, "money", ["invoice total", "total"]),
    ("grand total", "invoice_total", True, "money", ["grand total", "total"]),
    ("total amount", "invoice_total", True, "money", ["total amount", "total"]),
    ("amount paid", "amount_paid", True, "money", ["amount paid", "paid"]),
    ("paid amount", "amount_paid", True, "money", ["paid amount", "paid"]),
    ("amount due", "amount_due", True, "money", ["amount due", "due"]),
    ("balance due", "amount_due", True, "money", ["balance due", "due"]),
    ("outstanding balance", "outstanding_balance", True, "money", ["outstanding balance", "balance"]),
    ("closing balance", "closing_balance", True, "money", ["closing balance", "balance"]),
    ("opening balance", "opening_balance", True, "money", ["opening balance", "balance"]),
    ("balance", "balance", True, "money", ["balance"]),
    ("subtotal", "subtotal", True, "money", ["subtotal", "sub total"]),
    ("tax", "tax", True, "money", ["tax"]),
    ("gst", "tax", True, "money", ["gst", "tax"]),
    ("discount", "discount", True, "money", ["discount"]),
    ("debit", "debit", True, "money", ["debit"]),
    ("credit", "credit", True, "money", ["credit"]),
    ("emi", "emi", True, "money", ["emi"]),
    ("interest rate", "interest_rate", True, "percent", ["interest rate", "rate", "interest"]),
    ("rate of interest", "interest_rate", True, "percent", ["rate of interest", "rate", "interest"]),
    ("invoice no", "invoice_number", True, "ident", ["invoice number", "invoice"]),
    ("invoice number", "invoice_number", True, "ident", ["invoice number", "invoice"]),
    ("invoice id", "invoice_number", True, "ident", ["invoice number", "invoice"]),
    ("bill no", "invoice_number", True, "ident", ["bill number", "bill"]),
    ("bill number", "invoice_number", True, "ident", ["bill number", "bill"]),
    ("po number", "po_number", True, "ident", ["purchase order number", "purchase order"]),
    ("po no", "po_number", True, "ident", ["purchase order number", "purchase order"]),
    ("purchase order", "po_number", True, "ident", ["purchase order number", "purchase order"]),
    ("order number", "order_number", True, "ident", ["order number", "order"]),
    ("order no", "order_number", True, "ident", ["order number", "order"]),
    ("receipt no", "receipt_number", True, "ident", ["receipt number", "receipt"]),
    ("total due", "invoice_total", True, "money", ["total due", "total"]),
    ("total", "invoice_total", True, "money", ["total"]),
    ("sales tax", "tax", True, "money", ["sales tax", "tax"]),
    ("vat", "tax", True, "money", ["vat", "tax"]),
    ("date of issue", "issue_date", True, "date", ["date of issue", "issued"]),
    ("issued", "issue_date", True, "date", ["issued"]),
    ("due", "due_date", True, "date", ["due date", "due"]),
    ("account no", "account_number", True, "ident", ["account number", "account"]),
    ("account number", "account_number", True, "ident", ["account number", "account"]),
    ("a/c no", "account_number", True, "ident", ["account number", "account"]),
    ("ifsc", "ifsc", True, "ident", ["ifsc"]),
    ("gstin", "gstin", True, "ident", ["gstin"]),
    ("pan", "pan", True, "ident", ["pan"]),
    ("reference", "reference", True, "ident", ["reference", "ref"]),
    ("ref", "reference", True, "ident", ["reference", "ref"]),
    ("issue date", "issue_date", True, "date", ["issue date", "issued"]),
    ("invoice date", "issue_date", True, "date", ["invoice date", "issued"]),
    ("due date", "due_date", True, "date", ["due date", "due"]),
    ("payment date", "payment_date", True, "date", ["payment date", "paid"]),
    ("date", "date", True, "date", ["date"]),
    ("time", "time", True, "time", ["time"]),
    ("bill to", "bill_to", False, "name", ["bill to", "billed to"]),
    ("payee", "payee", False, "name", ["payee", "pay to"]),
    ("customer", "customer", False, "name", ["customer"]),
    ("vendor", "vendor", False, "name", ["vendor"]),
    ("name", "name", False, "name", ["name"]),
]
LABELS.sort(key=lambda r: -len(r[0]))

CUR_SYM = {"₹": "INR", "rs": "INR", "inr": "INR", "$": "USD", "usd": "USD", "us$": "USD", "€": "EUR", "eur": "EUR", "£": "GBP", "gbp": "GBP",
           "euro": "EUR", "euros": "EUR", "a$": "AUD", "au$": "AUD", "aud": "AUD", "c$": "CAD", "ca$": "CAD", "cad": "CAD"}
NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!,?\d)|\d{1,2}(?:,\d{2})*,\d{3}(?:\.\d+)?(?!,?\d)|\d+(?:\.\d+)?"
CUR = r"(?:₹|\$|€|£|(?<![A-Za-z$])(?:Rs\.?|INR|AU\$|CA\$|US\$|A\$|C\$|USD|AUD|CAD|EUR|GBP|euros?)(?![A-Za-z]))"
MULT_WORDS = {"thousand": 3, "million": 6, "mn": 6, "billion": 9, "bn": 9, "lakh": 5, "lakhs": 5, "lac": 5, "lacs": 5, "crore": 7, "crores": 7}
MULT_LETTERS = {"k": 3, "m": 6, "b": 9}
MONEY_RE = re.compile(rf"(?P<lp>\()?\s*(?P<sign>[-−–])?\s*(?:(?P<c1>{CUR})\s*)?(?P<n>{NUM})(?:\s*(?P<mw>billion|bn|million|mn|thousand|crores?|lakhs?|lacs?)\b|(?P<ms>[BMK])\b)?(?:\s*(?P<c2>{CUR}))?\s*(?P<rp>\))?(?:\s*(?P<dir>Dr|Cr|DR|CR)\b\.?)?", re.I)
FOREIGN_NUM_RE = re.compile(r"(?<![\w.,=\[])(?:\d{1,3}(?:[.\u00a0\u202f' ]\d{3})+,\d+|\d+,\d{1,2})(?!\d|,\d)")
PCT_RE = re.compile(r"(?P<n>\d+(?:\.\d+)?)\s*(?:%|percent\b|per\s+cent\b)", re.I)
TIME_RE = re.compile(r"(?<![\d:])\b(?P<h>\d{1,2}):(?P<m>\d{2})(?![\d:]|[,.]\d)\s*(?P<mer>am|pm|a\.m\.|p\.m\.)?", re.I)
TIME_HOUR_RE = re.compile(r"(?<![\d:.,/-])\b(?P<h>\d{1,2})\s*(?P<mer>am|pm|a\.m\.|p\.m\.)(?![\w])", re.I)
DATE_NUM_RE = re.compile(r"(?<![\w./-])(?P<a>\d{1,2})[/\-.](?P<b>\d{1,2})[/\-.](?P<y>\d{4}|\d{2})(?![\w]|[./-]\d)")
DATE_ISO_RE = re.compile(r"\b(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})\b")
_MON = "|".join(sorted(set(MONTHS) | set(MONTH_ABBR), key=len, reverse=True))
DATE_DMY_TXT = re.compile(rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<mon>{_MON})[a-z]*\.?,?\s+(?P<y>\d{{4}})\b", re.I)
DATE_MDY_TXT = re.compile(rf"\b(?P<mon>{_MON})[a-z]*\.?\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y>\d{{4}})\b", re.I)
_money_phrases = sorted({p for p, _r, _c, t, _s in LABELS if t == "money"}, key=len, reverse=True)
PROSE_MONEY_LABEL = re.compile(r"\b(" + "|".join(re.escape(p) for p in _money_phrases) + r")\s*[:\-]?\s*$", re.I)
PROSE_ID_RE = re.compile(
    r"\b(?P<lab>invoice(?:\s+(?:no\.?|number))?|account(?:\s+(?:no\.?|number|ending(?:\s+in)?))?|acct(?:\s+no\.?)?|ref(?:erence|\.)?(?:\s+(?:no\.?|number|code))?"
    r"|confirmation(?:\s+(?:code|no\.?|number))?|ticket(?:\s+id)?|order(?:\s+(?:no\.?|number|id))?|member\s+id|group\s*#|pin)"
    r"\s*[:#]?\s*#?(?P<id>[A-Za-z0-9][A-Za-z0-9\-/]{3,}(?:[ ]\d{2,4}(?![\w%:]|\.\d|\s*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|am|pm|st|nd|rd|th|units?|items?|pcs|kg|mg)))*)", re.I)
PROSE_OTP_RE = re.compile(r"\b(?P<lab>otp)\s*[:#]?\s*(?P<id>\d{3}\s?\d{3})\b", re.I)
ID_ROLES = {"invoice": ("invoice_number", ["invoice number", "invoice"]), "account": ("account_number", ["account number", "account"]),
            "acct": ("account_number", ["account number", "account"]), "ref": ("reference", ["reference", "ref"]),
            "confirmation": ("confirmation_code", ["confirmation code", "confirmation"]), "ticket": ("ticket_id", ["ticket id", "ticket"]),
            "order": ("order_number", ["order number", "order"]), "member": ("member_id", ["member id", "member"]),
            "group": ("group_id", ["group number", "group"]), "pin": ("pin", ["pin"]), "otp": ("otp", ["otp", "code"])}
DIGIT_TOKEN_RE = re.compile(r"\S*\d\S*")
MIDLINE_LABEL_RE = re.compile(r"\s{2,}([A-Za-z][A-Za-z0-9 /.&#-]{0,38}?)\s*(?:(?<!\d):|:(?!\d))\s*(.*)$")
_NUMCELL = r"\d[\d,]*(?:\.\d+)?"
WS_ROW_RE = re.compile(rf"\s{{2,}}(?P<q>{_NUMCELL})\s{{2,}}(?P<u>{_NUMCELL})\s{{2,}}(?P<a>{_NUMCELL})\s*$")
WS_HEADER_RE = re.compile(r"(?i)^(?=.*\b(?:qty|quantity)\b)(?=.*\b(?:unit\s*price|price|rate)\b)(?=.*\b(?:amount|total)\b)")
DOC_CURRENCY_MARKERS = (("INR", r"₹|\bINR\b|\bRs\.?(?=\s*\d)"), ("EUR", r"€|\bEUR\b"), ("GBP", r"£|\bGBP\b"), ("USD", r"\bUSD\b"))
BARE_NUM_RE = re.compile(r"(?<![\w.,/:#@+$€£₹°½\-−–=\[])(?<![A-Za-z_]\()(?P<sign>[-−](?=\d))?(?P<n>(?!0\d)(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3}|\d+)(?:\.\d+)?)"
                         r"(?![\w/:@½%,.]\d|[\w/:@½%]|[-–]\d|\.\w|,\d)")
_NUM_BLOCK_PREV = frozenset({"version", "v", "ver", "python", "ios", "android", "ubuntu", "windows", "macos", "release", "build", "page", "pp", "p",
                             "no", "nr", "flight", "platform", "gate", "seat", "isbn", "tel", "phone", "fax", "mobile", "ext", "zip", "pin"})
_TIME_CUE_WORDS = frozenset({"at", "by", "until", "till", "before", "after", "around", "from"})
_SECTION_WORDS = frozenset({"part", "section", "sec", "article", "art", "clause", "chapter", "ch", "rule", "paragraph", "para", "item", "step", "figure", "fig", "table"})
_UNIT_CAPS = frozenset({"gb", "mb", "tb", "kb", "ghz", "mhz", "khz", "hz", "kg", "km", "cm", "mm", "ml", "kw", "kwh", "mw", "hp", "rpm", "mph", "kph", "dpi", "fps"})
_SYMBOL_WORDS = {"=": "equals", "+": "plus", "×": "times", "x": "times", "÷": "divided", "*": "times", "-": "minus", "−": "minus", "/": "over"}
OPERATOR_RE = re.compile(r"(?<=[\d%])\s*(?P<op>[+=×÷−]|(?<=\s)[-*x](?=\s))\s*(?=\d)")
OPERATOR_WORDS = {"+": "plus", "=": "equals", "×": "times", "x": "times", "*": "times", "÷": "divided by", "−": "minus", "-": "minus"}
PHONE_RE = re.compile(r"(?<![\w+.,/-])(?:\+\d{1,3}[\s.-]?)?(?:\(\d{2,5}\)[\s.-]?\d{2,8}|0|\d{2,8})(?:[ .-]\d{1,8}){1,4}(?![\w-]|[.,]\d)")


# ===== gr_extract (3/5) =====
def _lead_words(before: str) -> list:
    """The one or two words written just before a value, used as an answer-blind binding label (operators are named as spoken)."""
    out = []
    for m in reversed(list(re.finditer(r"[A-Za-z]+|[=+×÷*/−-]|[.;:!?\d]", before[-40:]))):
        tok = m.group(0)
        if len(out) == 2 or re.fullmatch(r"[.;:!?\d]", tok):
            break
        if tok in _SYMBOL_WORDS:
            if not out:
                out.insert(0, _SYMBOL_WORDS[tok])
            break
        out.insert(0, tok.lower())
    return ["^" + " ".join(out)] if out else []  # '^': must be the words heard immediately before the value
ABBREVS = {r"\bA/c\b": ("account", "A/c"), r"\bLtd\.?": ("limited", "Ltd"), r"\bPvt\.?": ("private", "Pvt"), r"\bp\.a\.": ("per annum", "p.a.")}


class _Cell:
    """Minimal match-like wrapper so table cells reuse the money handler."""

    def __init__(self, n: str):
        self._n = n

    def group(self, name: str):
        return self._n if name == "n" else None


@dataclass
class Block:
    idx: int
    start: int
    end: int
    text: str
    label: Optional[str] = None
    label_span: Optional[tuple] = None
    value_start: int = 0
    role: str = "unknown"
    role_labels: list = field(default_factory=list)
    expected_type: Optional[str] = None
    critical_hint: Optional[bool] = None


@dataclass
class Document:
    text: str
    config: DocumentConfig
    blocks: list
    entities: list
    evidence: dict = field(default_factory=dict)


def _norm_label(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z/ ]", "", s.lower().replace("#", " no"))).strip()


LABEL_BLOCKERS = frozenset({"qty", "quantity", "items", "item", "count", "pcs", "units", "unit", "id", "no", "number", "card", "rate", "percent", "points", "pax",
                            "tel", "phone", "fax", "code", "type", "mode", "method", "terms", "days", "period", "ref", "reference"})
PRE_TAX_WORDS = frozenset({"excl", "excluding", "exclusive", "ex", "before", "pre"})
LABEL_ONLY_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 /.&#()-]{0,38}?)\s*:?\s*$")
_VAL_NUM = r"(?:RM|Rs\.?|\$|€|£|₹|USD|INR|EUR|GBP|AUD|CAD)?\s*[-(]?\d[\d,]*(?:\.\d+)?\)?\s*(?:%|SR|CR|DR|Cr|Dr)?"
VALUE_LINE_RE = {
    "money": re.compile(rf"^\s*:?\s*{_VAL_NUM}\s*$", re.I),
    "percent": re.compile(rf"^\s*:?\s*{_VAL_NUM}\s*$", re.I),
    "date": re.compile(r"^\s*:?\s*(?:\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]{3,9}\.?,?\s+\d{4}|[A-Za-z]{3,9}\.?\s+\d{1,2},?\s+\d{4})(?:\s+[\d:]+\s*(?:AM|PM)?)?\s*$", re.I),
    "ident": re.compile(r"^\s*:?\s*[A-Za-z0-9][A-Za-z0-9\-/]{3,29}\s*$"),
}


def match_label(label: str):
    n = _norm_label(label)
    for phrase, role, crit, etype, spoken in LABELS:
        extra = set(n.split()) - set(phrase.split())
        if extra & LABEL_BLOCKERS:
            continue
        if n == phrase or n.endswith(" " + phrase) or n.startswith(phrase + " ") or phrase in n.split("/") or n == phrase.replace("/", ""):
            if role == "invoice_total" and extra & PRE_TAX_WORDS:
                return "subtotal", crit, etype, [n] + spoken
            return role, crit, etype, spoken
    return None


def split_blocks(text: str) -> list:
    blocks = []
    pos = 0
    header = None
    ws_table = False
    pending = None
    for line in text.split("\n"):
        start, end = pos, pos + len(line)
        pos = end + 1
        if not line.strip():
            ws_table = False
            pending = None
            continue
        prev, pending = pending, None
        b = Block(len(blocks), start, end, line)
        if ws_table and WS_ROW_RE.search(line):
            b.role = "ws_table_row"
            blocks.append(b)
            continue
        ws_table = False
        if ":" not in line and WS_HEADER_RE.search(line):
            b.role = "table_header"
            ws_table = True
            blocks.append(b)
            continue
        if "|" in line and line.count("|") >= 2:
            cols = [c.strip() for c in line.split("|")]
            if header is None:
                header = cols
                b.label = None
                b.role = "table_header"
                blocks.append(b)
                continue
            b.role = "table_row"
            blocks.append(b)
            continue
        header = None
        if prev is not None and prev[2][2] in VALUE_LINE_RE and VALUE_LINE_RE[prev[2][2]].match(line):
            lab_text, lab_start, hit = prev
            b.label = lab_text.strip()
            b.label_span = (lab_start, lab_start + len(lab_text))
            colon = re.match(r"\s*:?\s*", line)
            b.value_start = colon.end()
            b.role, b.critical_hint, b.expected_type, b.role_labels = hit[0], hit[1], hit[2], list(hit[3])
            if b.label.lower() not in b.role_labels:
                b.role_labels = [b.label.lower()] + b.role_labels
            blocks.append(b)
            continue
        lo = LABEL_ONLY_RE.match(line)
        hit_lo = match_label(lo.group(1)) if lo and not re.search(r"\d", line) else None
        pending = (line.strip(), start + len(line) - len(line.lstrip()), hit_lo) if hit_lo else None
        m = re.match(r"^\s*([A-Za-z][A-Za-z0-9 /.&#-]{0,38}?)\s*(?:(?<!\d):|:(?!\d))\s*(.*)$", line)
        if m and re.search(r"[.!?]\s+\S", m.group(1)):
            m = None
        if not (m and m.group(2).strip() and match_label(m.group(1))):
            m2 = MIDLINE_LABEL_RE.search(line)
            if m2 and m2.group(2).strip() and match_label(m2.group(1)):
                m = m2
        if m and m.group(2).strip():
            b.label = m.group(1).strip()
            b.label_span = (start + m.start(1), start + m.end(1))
            b.value_start = m.start(2)
            hit = match_label(b.label)
            if hit:
                b.role, b.critical_hint, b.expected_type, b.role_labels = hit[0], hit[1], hit[2], list(hit[3])
            if b.label.lower() not in b.role_labels:
                b.role_labels = [b.label.lower()] + b.role_labels
        blocks.append(b)
    return blocks


def _dec(s: str) -> Decimal:
    return Decimal(s.replace(",", ""))


def _scale(s: str) -> int:
    return len(s.split(".")[1]) if "." in s else 0


def _month(w: str) -> int:
    w = w.lower()
    for i, m in enumerate(MONTHS):
        if m.startswith(w[:3]):
            return i + 1
    return MONTH_ABBR.get(w[:3], 0)


# ===== gr_extract (4/5) =====
class Extractor:
    def __init__(self, text: str, config: DocumentConfig):
        self.text = text
        self.cfg = config
        codes = [c for c, rx in DOC_CURRENCY_MARKERS if re.search(rx, text)]
        self.ev = {"inr_evidence": bool(re.search(r"₹|\bINR\b", text)), "dates_day_gt12": 0,
                   "doc_currency": codes[0] if len(codes) == 1 and "$" not in text else None}
        self.blocks = split_blocks(text)
        self.entities: list = []
        self._n = 0

    def _new(self, etype, span, surface, canonical, blk, interp=Interp.RESOLVED, cands=None, evid=None, crit=None, labels=None, role=None):
        self._n += 1
        crit = crit if crit is not None else (blk.critical_hint if blk.critical_hint is not None else etype in (EntityType.MONEY, EntityType.DATE, EntityType.PERCENT, EntityType.IDENT, EntityType.TIME))
        if not labels and not blk.role_labels and etype not in (EntityType.NAME, EntityType.ABBREV):
            labels = _lead_words(self.text[blk.start:span[0]])
        e = Entity(id=f"e{self._n}", type=etype, span=span, surface=surface, canonical=canonical, interp=interp,
                   candidates=cands or [], interp_evidence=evid or [], role=role or blk.role, role_labels=list(labels or blk.role_labels),
                   critical=bool(crit), order=self._n)
        self.entities.append(e)
        return e

    def run(self) -> Document:
        for b in self.blocks:
            if b.role == "table_header":
                continue
            self._block(b)
        self.entities.sort(key=lambda e: e.span[0])
        for i, e in enumerate(self.entities):
            e.order = i
        return Document(self.text, self.cfg, self.blocks, self.entities, self.ev)

    def _block(self, b: Block):
        line = b.text
        base = b.start
        masked = list(line)
        vstart = b.value_start if b.label else 0
        taken = []

        def free(a, z):
            return all(not (a < t1 and t0 < z) for t0, t1 in taken)

        def take(a, z):
            taken.append((a, z))

        if b.role == "ws_table_row":
            m = WS_ROW_RE.search(line)
            q = m.group("q")
            if re.fullmatch(r"[1-9]\d{0,3}", q):
                take(m.start("q"), m.end("q"))
                self._new(EntityType.NUMBER, (base + m.start("q"), base + m.end("q")), q, Number(_dec(q)), b, crit=True, role="quantity",
                          labels=["quantity", "qty"])
            for grp, role, labels in (("u", "line_unit_price", ["unit price", "price"]), ("a", "line_amount", ["amount", "total"])):
                a_, z_ = m.start(grp), m.end(grp)
                take(a_, z_)
                self._money(b, base, a_, z_, _Cell(m.group(grp)), "", None, (role, True, "money", labels))
            self._numbers(b, base, line, free, take)
            return
        if b.expected_type in ("ident", "name"):
            value = line[vstart:].strip()
            va = vstart + (len(line[vstart:]) - len(line[vstart:].lstrip()))
            if b.expected_type == "ident":
                canon = Ident(re.sub(r"[\s\-/]", "", value).upper())
                self._new(EntityType.IDENT, (base + va, base + va + len(value)), value, canon, b)
            else:
                self._new(EntityType.NAME, (base + va, base + va + len(value)), value, Name(value), b, crit=False)
            return
        sect = line[vstart:]
        off = vstart
        for rx, kind in ((DATE_ISO_RE, "iso"), (DATE_DMY_TXT, "dmytxt"), (DATE_MDY_TXT, "mdytxt"), (DATE_NUM_RE, "num")):
            for m in rx.finditer(sect):
                a, z = off + m.start(), off + m.end()
                if free(a, z):
                    take(a, z)
                    self._date(b, base, a, z, m, kind)
        self._phones(b, base, line, free, take)
        for m in FOREIGN_NUM_RE.finditer(sect):
            a, z = off + m.start(), off + m.end()
            if free(a, z):
                take(a, z)
                self._new(EntityType.NUMBER, (base + a, base + z), line[a:z], None, b, Interp.AMBIGUOUS, [],
                          ["decimal comma or non-English digit grouping: the value is not interpreted and not verified"], crit=True)
        for m in PCT_RE.finditer(sect):
            a, z = off + m.start(), off + m.end()
            if free(a, z):
                take(a, z)
                self._new(EntityType.PERCENT, (base + a, base + z), line[a:z], Percent(_dec(m.group("n")), _scale(m.group("n"))), b)
        for m in TIME_RE.finditer(sect):
            a, z = off + m.start(), off + m.end()
            while z > a and line[z - 1].isspace():
                z -= 1
            if free(a, z) and int(m.group("m")) < 60 and int(m.group("h")) < 24:
                take(a, z)
                self._time(b, base, a, z, m)
        for m in TIME_HOUR_RE.finditer(sect):
            a, z = off + m.start(), off + m.end()
            if free(a, z) and 1 <= int(m.group("h")) <= 12:
                take(a, z)
                self._time(b, base, a, z, m)
        for m in MONEY_RE.finditer(sect):
            a, z = off + m.start(), off + m.end()
            while a < z and line[a].isspace():
                a += 1
            while z > a and line[z - 1].isspace():
                z -= 1
            neg_override = None
            if m.group("sign"):
                before = line[:off + m.start("sign")].rstrip()[-1:]
                if before and (before.isalnum() or before in ")%"):
                    a = off + m.end("sign")
                    while a < z and line[a].isspace():
                        a += 1
                    neg_override = False
            if not free(a, z):
                continue
            n0 = off + m.start("n")
            if not m.group("c1") and n0 > 0 and line[n0 - 1].isalnum():
                continue
            c = (m.group("c1") or m.group("c2") or "")
            monetary_role = b.expected_type == "money" or b.role in ("table_row",)
            prose = None
            if not monetary_role:
                ph = PROSE_MONEY_LABEL.search(line[max(0, a - 40):a])
                prose = match_label(ph.group(1)) if ph else None
            if not c and not monetary_role and not m.group("dir") and prose is None:
                continue
            if not c and re.fullmatch(r"\d{4}", m.group("n")) and not monetary_role and not m.group("dir"):
                continue
            take(a, z)
            self._money(b, base, a, z, m, c, neg_override, prose)
        self._prose_idents(b, base, line, free, take)
        self._numbers(b, base, line, free, take)
        self._operators(b, base, line, free, take)
        self._abbrevs(b, base, line, taken)

    def _operators(self, b, base, line, free, take):
        """'705 - 30 = 675': the operators carry meaning, so each one between two checked numbers must be heard too."""
        if self.cfg.lang != "en":
            return
        for m in OPERATOR_RE.finditer(line):
            a, z = m.start("op"), m.end("op")
            near = [e for e in self.entities if e.type in (EntityType.NUMBER, EntityType.PERCENT) and e.span[1] - base <= a and a - (e.span[1] - base) <= 3]
            after = [e for e in self.entities if e.type == EntityType.NUMBER and e.span[0] - base >= z and (e.span[0] - base) - z <= 3]
            if not (near and after) or not free(a, z):
                continue
            take(a, z)
            word = OPERATOR_WORDS[m.group("op")]
            self._new(EntityType.ABBREV, (base + a, base + z), m.group("op"), Name(word), b, crit=True, role="operator", labels=[word])

    def _numbers(self, b, base, line, free, take):
        """Bare cardinals and decimals (quantities, measurements, operands). Anything that looks like part of a code, range,
        ratio, version, phone number, year-less date or clock time is left to the not-checked list instead."""
        if self.cfg.lang != "en":
            return
        for m in BARE_NUM_RE.finditer(line):
            a, z = m.start(), m.end()
            n = m.group("n")
            if not free(a, z):
                continue
            if "," not in n and "." not in n and len(n) >= 5:
                continue
            frac = n.partition(".")[2]
            if len(frac) == 2 and (frac.endswith("0") or frac.startswith("0")):
                continue
            before = line[:a].rstrip()
            after = line[z:].lstrip()
            prev_word = re.search(r"([A-Za-z]+)\.?$", before)
            next_word = re.match(r"([A-Za-z]+)", after)
            if prev_word and prev_word.group(1).lower() in _NUM_BLOCK_PREV:
                continue
            if len(frac) == 2 and int(frac) < 60 and prev_word and prev_word.group(1).lower() in _TIME_CUE_WORDS:
                continue
            if any(w and (w.group(1).lower() in MONTHS or w.group(1).lower() in MONTH_ABBR) for w in (prev_word, next_word)):
                continue
            if re.search(r"\d[ .-]?$", line[:a]) or re.match(r"[ .-]?\d", line[z:]):
                continue
            if re.match(r"-[A-Za-z]", line[z:]):
                continue
            if frac and prev_word and prev_word.group(1).lower() in _SECTION_WORDS:
                continue
            if re.match(r"\s?h\b", line[z:]) or re.search(r"\d\s?h\s*$", line[:a]):
                continue  # '9 h-17 h', '2h 15': clock/duration notation, left in the not-checked list
            if re.match(r"\s*[A-Z]\.(?:[A-Z]\.)+", line[z:]) or re.search(r"(?:[A-Z]\.){2,}$|§$", before):
                continue
            caps = [w.group(1) for w in (prev_word, next_word) if w and re.fullmatch(r"[A-Z]{2,4}", w.group(1))]
            if any(c.lower() not in _UNIT_CAPS for c in caps):
                continue
            sc = re.match(r"\s+(thousand|million|billion|lakhs?|crores?)\b", line[z:], re.I)
            mult = Decimal(1)
            if sc:  # '1.5 million units' is 1,500,000, as spoken
                mult = Decimal(10) ** MULT_WORDS[sc.group(1).lower()]
                z += sc.end()
            take(a, z)
            value = _dec(n) * mult * (-1 if m.group("sign") else 1)
            if sc and value == value.to_integral_value():
                value = value.quantize(Decimal(1))
            self._new(EntityType.NUMBER, (base + a, base + z), line[a:z], Number(value, max(0, _scale(n) - (MULT_WORDS[sc.group(1).lower()] if sc else 0))), b, crit=True,
                      role=b.role if b.role != "unknown" else "number", labels=list(b.role_labels) + _lead_words(before))

    def _phones(self, b, base, line, free, take):
        for m in PHONE_RE.finditer(line):
            digits = re.sub(r"\D", "", m.group(0))
            if not 9 <= len(digits) <= 13:
                continue
            seps = re.findall(r"(?<=\d)[ .-](?=\d)", m.group(0))
            if "." in seps and (len(seps) < 2 or len(set(seps)) > 1):
                continue  # '935.490912' is a decimal, not a phone number; dotted phones use dots throughout (415.555.0132)
            a, z = m.start(), m.end()
            if not free(a, z) or re.search(r"\b[A-Z]{1,3}\s?$|\b(?=\w*[A-Z])(?=\w*\d)\w+\s$", line[:a]) or re.search(r"isbn(?:-?1[03])?[\s:-]*$", line[:a], re.I) or re.match(r"\s?[A-Z]{1,3}\b", line[z:]):
                continue
            take(a, z)
            self._new(EntityType.IDENT, (base + a, base + z), m.group(0), Ident(digits), b, crit=True, role="phone",
                      labels=list(b.role_labels) + ["phone", "call", "number"] + _lead_words(line[:a]))

    def _prose_idents(self, b, base, line, free, take):
        if b.expected_type in ("money", "percent", "date", "time"):
            return
        for rx in (PROSE_ID_RE, PROSE_OTP_RE):
            for m in rx.finditer(line):
                value = m.group("id").rstrip("-/")
                if not re.search(r"\d", value) or len(value) < 4:
                    continue
                a, z = m.start("id"), m.start("id") + len(value)
                if a > 0 and line[a - 1] == "#":
                    a -= 1
                if not free(a, z):
                    continue
                take(a, z)
                first = re.split(r"[\s.#]+", m.group("lab").strip().lower())[0]
                role, labels = next((v for k, v in ID_ROLES.items() if first.startswith(k)), ("identifier", [first]))
                canon = Ident(re.sub(r"[\s\-/]", "", value).upper())
                self._new(EntityType.IDENT, (base + a, base + z), value, canon, b, crit=True, labels=labels, role=role)

    def _money(self, b, base, a, z, m, cur_text, neg_override=None, prose=None):
        n = m.group("n")
        neg = bool(m.group("sign")) or bool(m.group("lp") and m.group("rp"))
        if neg_override is not None:
            neg = neg_override
        mult_key = (m.group("mw") or m.group("ms") or "").lower()
        exp = MULT_WORDS.get(mult_key) if m.group("mw") else MULT_LETTERS.get(mult_key, 0)
        amount = _dec(n) * (Decimal(10) ** (exp or 0))
        places = max(0, _scale(n) - (exp or 0))
        d = m.group("dir")
        direction = Direction.NONE if not d else (Direction.DEBIT if d.lower() == "dr" else Direction.CREDIT)
        key = cur_text.lower().rstrip(".") if cur_text else ""
        code = CUR_SYM.get(key)
        interp, evid, cands = Interp.RESOLVED, [], []
        if key in ("rs",):
            if self.cfg.default_currency == "INR" or self.ev["inr_evidence"]:
                evid.append("Rs resolved to INR by config/document evidence")
            else:
                code = None
        if key == "$":
            if self.cfg.default_currency:
                code = self.cfg.default_currency
                interp = Interp.ASSUMED_FROM_CONFIG
                evid.append(f"'$' mapped to {code} by config.default_currency")
            else:
                code = None
        if not cur_text:
            if self.cfg.default_currency:
                code = self.cfg.default_currency
                interp = Interp.ASSUMED_FROM_CONFIG
                evid.append(f"no currency marker; config.default_currency={code}")
            elif self.ev["doc_currency"]:
                code = self.ev["doc_currency"]
                evid.append(f"no marker on this amount; every currency marker in the document is {code}")
            else:
                code = None
        if d and d.lower() == "cr" and "," not in n and _scale(n) != 2:
            code = None
            evid.append("'Cr' after a short amount may mean crore or credit; not interpreted")
        if neg_override is False and not any(0 <= (base + a) - e.span[1] <= 3 for e in self.entities):
            code = None
            evid.append("one end of a range has no currency marker; the range is not interpreted")
        if code is None:
            interp = Interp.AMBIGUOUS
            evid.append("currency not established by marker, document evidence or config")
            cands = []
        canon = None if interp is Interp.AMBIGUOUS else Money(amount, code, neg, direction, places)
        if interp is Interp.AMBIGUOUS:
            canon = None
            cands = [Money(amount, None, neg, direction, places)]
        if neg_override is False and m.group("sign"):
            evid.append("dash between two amounts read as a range, not a minus sign")
        if prose is not None:
            self._new(EntityType.MONEY, (base + a, base + z), self.text[base + a:base + z], canon, b, interp, cands, evid,
                      labels=list(prose[3]), role=prose[0])
        else:
            self._new(EntityType.MONEY, (base + a, base + z), self.text[base + a:base + z], canon, b, interp, cands, evid)

    def _date(self, b, base, a, z, m, kind):
        evid, interp, cands, canon = [], Interp.RESOLVED, [], None
        if kind == "iso":
            canon = DateV(int(m.group("y")), int(m.group("m")), int(m.group("d")))
        elif kind in ("dmytxt", "mdytxt"):
            canon = DateV(int(m.group("y")), _month(m.group("mon")), int(m.group("d")))
        else:
            x, y_, yy = int(m.group("a")), int(m.group("b")), m.group("y")
            years = []
            if len(yy) == 2:
                if self.cfg.century_pivot is None:
                    years = [2000 + int(yy), 1900 + int(yy)]
                    evid.append("2-digit year with no century_pivot")
                else:
                    years = [2000 + int(yy) if int(yy) <= self.cfg.century_pivot else 1900 + int(yy)]
                    interp = Interp.ASSUMED_FROM_CONFIG
            else:
                years = [int(yy)]
            order = self.cfg.date_order
            orders = []
            if order in ("DMY", "MDY"):
                orders = [order]
                interp = Interp.ASSUMED_FROM_CONFIG
                evid.append(f"config.date_order={order}")
            elif x > 12 and y_ <= 12:
                orders = ["DMY"]
                evid.append("first field >12 so day-first")
            elif y_ > 12 and x <= 12:
                orders = ["MDY"]
                evid.append("second field >12 so month-first")
            elif x == y_:
                orders = ["DMY"]
                evid.append("day equals month; order immaterial")
            else:
                orders = ["DMY", "MDY"]
            cs = []
            for yv in years:
                for o in orders:
                    d, mo = (x, y_) if o == "DMY" else (y_, x)
                    if 1 <= mo <= 12 and 1 <= d <= 31:
                        cs.append(DateV(yv, mo, d))
            if len(cs) == 1:
                canon = cs[0]
            else:
                interp = Interp.AMBIGUOUS
                cands = cs
                evid.append("date interpretation not established; configure date_order")
        self._new(EntityType.DATE, (base + a, base + z), self.text[base + a:base + z], canon, b, interp, cands, evid)

    def _time(self, b, base, a, z, m):
        h, mi = int(m.group("h")), int(m.groupdict().get("m") or 0)
        mer = (m.group("mer") or "").lower().replace(".", "")
        if mer:
            h = h % 12 + (12 if mer == "pm" else 0)
        self._new(EntityType.TIME, (base + a, base + z), self.text[base + a:base + z], TimeV(h, mi), b)

    def _abbrevs(self, b, base, line, taken):
        for rx, (word, surf) in ABBREVS.items():
            for m in re.finditer(rx, line):
                if all(not (m.start() < t1 and t0 < m.end()) for t0, t1 in taken):
                    self._new(EntityType.ABBREV, (base + m.start(), base + m.end()), m.group(0), Name(word), b, crit=False)


# ===== gr_extract (5/5) =====
def extract(text: str, config: Optional[DocumentConfig] = None) -> Document:
    return Extractor(text, config or DocumentConfig()).run()


def uncovered_tokens(doc: Document) -> list:
    """Digit-bearing tokens that no entity covers: text the verifier will not check, reported so absence is never read as success."""
    spans = [e.span for e in doc.entities]
    out = []
    for m in DIGIT_TOKEN_RE.finditer(doc.text):
        digits = [i for i in range(m.start(), m.end()) if doc.text[i].isdigit()]
        if all(any(s0 <= i < s1 for s0, s1 in spans) for i in digits):
            continue
        tok = m.group().strip(".,;:()[]{}\"'`")
        if tok:
            out.append({"text": tok, "start": m.start()})
    return out


def plan_chunks(doc: Document, run_cfg: Optional[RunConfig] = None, max_entities: int = 6) -> list:
    """Reading chunks: consecutive blocks up to chunk_max_chars and max_entities; entities are never split."""
    cfg = run_cfg or RunConfig()
    chunks, cur_blocks, cur_len, cur_ents = [], [], 0, 0

    def flush():
        nonlocal cur_blocks, cur_len, cur_ents
        if not cur_blocks:
            return
        s, e = cur_blocks[0].start, cur_blocks[-1].end
        c = Chunk(f"c{len(chunks) + 1}", doc.text[s:e], s, e)
        c.entities = [x for x in doc.entities if s <= x.span[0] < e]
        for x in c.entities:
            x.chunk_id = c.id
        chunks.append(c)
        cur_blocks, cur_len, cur_ents = [], 0, 0

    for b in doc.blocks:
        if b.role == "table_header":
            continue
        n_ent = sum(1 for x in doc.entities if b.start <= x.span[0] < b.end)
        if cur_blocks and (cur_len + len(b.text) > cfg.chunk_max_chars or cur_ents + n_ent > max_entities):
            flush()
        cur_blocks.append(b)
        cur_len += len(b.text) + 1
        cur_ents += n_ent
    flush()
    return chunks


# ===== gr_verbalize (1/2) =====
"""Deterministic typed verbalization with alternative styles (used by repair) and a zero-credit text-only self-check.

Only entity spans are rewritten; all other document text is left as written (abbreviation entities excepted).
"""

import math
import re
from decimal import Decimal
from typing import Optional


CURRENCY_NAMES = {"INR": ("rupee", "rupees", "paisa", "paise"), "USD": ("dollar", "dollars", "cent", "cents"),
                  "EUR": ("euro", "euros", "cent", "cents"), "GBP": ("pound", "pounds", "penny", "pence"),
                  "AUD": ("Australian dollar", "Australian dollars", "cent", "cents"), "CAD": ("Canadian dollar", "Canadian dollars", "cent", "cents")}

STYLES = {
    EntityType.MONEY: ["WORDS", "DIGITS_WORD", "WORDS_INTL", "WORDS_BREAK", "SPELLED"],
    EntityType.PERCENT: ["WORDS", "DIGITS_WORD"],
    EntityType.DATE: ["MONTH_ORDINAL", "DAY_OF_MONTH", "DIGITS_MONTH"],
    EntityType.TIME: ["AMPM_WORDS", "DIGITS_AMPM", "CUE_WORDS"],
    EntityType.IDENT: ["CHAR_COMMAS", "CHAR_BREAKS", "CHAR_SPACED_DIGITS"],
    EntityType.NAME: ["AS_WRITTEN"],
    EntityType.ABBREV: ["EXPAND"],
    EntityType.NUMBER: ["WORDS", "SPELLED", "DIGITS"],  # order from the 17 Dec live probe (dev split)
}

_TIME_CUES = frozenset({"at", "by", "until", "till", "before", "after", "around", "from"})


def styles_for(etype: EntityType) -> list:
    return list(STYLES[etype])


def _indian(entity: Entity, cfg: DocumentConfig) -> bool:
    return cfg.number_style == "INDIAN" or bool(re.search(r",\d{2},\d{3}|\b(?:lakhs?|lacs?|crores?)\b", entity.surface, re.I))


def _canon(entity: Entity):
    if entity.canonical is None:
        raise ValueError(f"entity {entity.id} has no resolved canonical value (ambiguous input must be resolved first)")
    return entity.canonical


def _money_words(m: Money, indian: bool, style: str) -> str:
    major = int(m.amount)
    minor = int((m.amount - major) * 100)
    names = CURRENCY_NAMES.get(m.currency or "", ("unit", "units", "subunit", "subunits"))
    parts = []
    if m.negative:
        parts.append("minus")
    if style == "DIGITS_WORD":
        whole = f"{major:,}" if not indian else _indian_digits(major)
        txt = whole
        if m.amount != m.amount.to_integral_value():
            txt += "." + f"{minor:02d}"
        parts.append(txt)
        parts.append(names[0] if m.amount == 1 else names[1])
    else:
        if style == "SPELLED" and major >= 1000:
            # last resort: STT wrote 'four million four thousand ...' as '$4,4,789.85' in every attempt; spelled digits come back as a
            # plain digit run
            words = digits_words(str(major))
        else:
            words = int_words_indian(major) if (indian and style != "WORDS_INTL") else int_words_intl(major)
        parts.append(words)
        if style == "WORDS_BREAK":
            parts.append('<break time="0.3s" />')
        parts.append(names[0] if major == 1 else names[1])
        if minor:
            parts.append("and " + int_words_intl(minor))
            if m.currency == "GBP":
                parts.append(names[2] if minor == 1 else names[3])
            else:
                parts.append(names[2] if minor == 1 else names[3])
    out = " ".join(parts)
    word = {Direction.DEBIT: "debit", Direction.CREDIT: "credit"}.get(m.direction)
    if word and style == "DIGITS_WORD":
        out += ", " + word
    elif word:
        # 'debit of ...': STT inserted full stops between an amount and a trailing 'Debit', making it read as the next line's label
        out = word + " of " + out
    return out


def _indian_digits(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups + [tail])


def _ident_groups(digits: str) -> list:
    if len(digits) <= 6:
        return [digits]
    n = min(math.ceil(len(digits) / 4), len(digits) // 3)
    size, extra = divmod(len(digits), n)
    out, pos = [], 0
    for i in range(n):
        step = size + (1 if i < extra else 0)
        out.append(digits[pos:pos + step])
        pos += step
    return out


def _ident_runs(value: str) -> list:
    return re.findall(r"[A-Za-z]+|\d+", norm_ident(value))


def _ident_text(canon: Ident, style: str) -> str:
    sep = ", " if style != "CHAR_BREAKS" else ' <break time="0.3s" /> '
    segs = []
    for run in _ident_runs(canon.value):
        if run.isdigit():
            if style == "CHAR_SPACED_DIGITS":
                segs.append(" ".join(run))
            else:
                segs.append(sep.join(digits_words(g) for g in _ident_groups(run)))
        else:
            segs.append(" ".join(run.upper()))
    return sep.join(segs)


def _date_text(d: DateV, style: str) -> str:
    month = MONTHS[d.month - 1].capitalize()
    if style == "DIGITS_MONTH":
        return f"{month} {d.day}, {d.year}"
    day = ordinal_words(d.day)
    yr = year_words(d.year)
    if style == "DAY_OF_MONTH":
        return f"the {day} of {month}, {yr}"
    return f"{month} {day}, {yr}"


def _time_text(t: TimeV, style: str) -> str:
    h12 = t.hour % 12 or 12
    mer = "p.m." if t.hour >= 12 else "a.m."
    if style == "DIGITS_AMPM":
        return f"{h12}:{t.minute:02d} {mer}"
    mins = "" if t.minute == 0 else (" oh " + int_words_intl(t.minute) if t.minute < 10 else " " + int_words_intl(t.minute))
    return int_words_intl(h12) + (" o'clock" if t.minute == 0 else mins) + " " + mer


def _percent_text(p: Percent, style: str) -> str:
    if style == "DIGITS_WORD":
        return f"{p.value} percent"
    ip, _, fp = str(p.value).partition(".")
    txt = int_words_intl(int(ip))
    if fp:
        txt += " " + decimal_fraction_words(fp)
    return txt + " percent"


def _number_text(n: Number, indian: bool, style: str, after_time_cue: bool = False) -> str:
    sign = "minus " if n.value < 0 else ""
    ip, _, fp = str(abs(n.value)).partition(".")
    if style == "DIGITS" and fp:  # digits only help long decimals; whole numbers in digits merged with table cells
        whole = _indian_digits(int(ip)) if indian else f"{int(ip):,}"
        return sign + whole + ("." + fp if fp else "")
    if style == "SPELLED" and fp:
        # every digit on its own: 'seven seven point one one six nine' (repair style for long decimals)
        return sign + digits_words(ip) + " " + decimal_fraction_words(fp)
    if not fp and 1900 <= int(ip) <= 2099 and style == "WORDS" and not after_time_cue:
        return sign + year_words(int(ip))  # '2023' in prose is a year: 'twenty twenty-three', which the parser reads back exactly
    txt = int_words_indian(int(ip)) if indian else int_words_intl(int(ip))
    if fp:
        txt += " " + decimal_fraction_words(fp)
    return sign + txt


# ===== gr_verbalize (2/2) =====
def verbalize(entity: Entity, style: Optional[str] = None, cfg: Optional[DocumentConfig] = None, aliases: Optional[dict] = None) -> Verbalization:
    cfg = cfg or DocumentConfig()
    style = style or STYLES[entity.type][0]
    c = _canon(entity)
    if entity.type == EntityType.MONEY:
        text = _money_words(c, _indian(entity, cfg), style)
    elif entity.type == EntityType.PERCENT:
        text = _percent_text(c, style)
    elif entity.type == EntityType.DATE:
        text = _date_text(c, style)
    elif entity.type == EntityType.TIME:
        text = _time_text(c, style)
        if style == "CUE_WORDS" and not any(l.startswith("^") and l.split()[-1] in _TIME_CUES for l in entity.role_labels):
            # repair style: 'dep Nov 20, six fifteen a.m.' was transcribed as 'November 26.15 a.m.'; a leading cue keeps
            # the time from fusing with a number spoken just before it
            text = "at " + text
    elif entity.type == EntityType.IDENT and entity.role == "phone" and style != "CHAR_SPACED_DIGITS":
        sep = ", " if style != "CHAR_BREAKS" else ' <break time="0.3s" /> '
        text = sep.join(digits_words(g) for g in re.findall(r"\d+", entity.surface))  # keep the written grouping: 415, 555, 0132
        if entity.surface.lstrip().startswith("+"):
            text = "plus " + text
    elif entity.type == EntityType.IDENT:
        text = _ident_text(c, style)
    elif entity.type == EntityType.NAME:
        text = (aliases or {}).get(c.value, entity.surface)
    elif entity.type == EntityType.ABBREV:
        text = c.value
    elif entity.type == EntityType.NUMBER:
        # 'at nineteen forty-nine' would be heard as a clock time, so a year-like number after a time cue is read as a cardinal
        cue = any(l.startswith("^") and l.split()[-1] in _TIME_CUES for l in entity.role_labels)
        text = _number_text(c, _indian(entity, cfg), style, cue)
    else:
        raise ValueError(entity.type)
    ok, val = self_check(entity, text)
    return Verbalization(entity.id, style, text, ok, val)


def self_check(entity: Entity, text: str) -> tuple:
    """Text-only: parse the verbalization with the (answer-blind) spoken parser and compare with the canonical value.
    Costs zero credits. NAME and ABBREV are not machine-checkable and pass only when unchanged/known."""
    if entity.type in (EntityType.NAME, EntityType.ABBREV):
        return True, None
    clean = re.sub(r"<break[^>]*/>", " ", text)
    obs = [o for o in parse_spoken(clean) if o.type == entity.type or (entity.type == EntityType.MONEY and o.type == EntityType.NUMBER)]
    if len(obs) != 1 or len(obs[0].values) != 1:
        return False, None
    val = obs[0].values[0]
    return compare(entity.canonical, val) == [], val


def render_chunk(chunk: Chunk, verbs: dict, doc_text: str) -> str:
    """Replace entity spans in the chunk with their verbalizations and make line ends sentence-like."""
    text = chunk.text
    for e in sorted(chunk.entities, key=lambda x: -x.span[0]):
        v = verbs.get(e.id)
        if v is None:
            continue
        a, z = e.span[0] - chunk.start, e.span[1] - chunk.start
        text = text[:a] + v.text + text[z:]
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    lines = [ln if re.search(r"[.!?]$", ln) else ln + "." for ln in lines]
    out = " ".join(lines)
    out = re.sub(r"\s*\|\s*", ", ", out)
    out = re.sub(r"(?<=\S) {2,}(?=\S)", ", ", out)
    return out


# ===== gr_align (1/3) =====
"""Field-aware alignment of expected entities to answer-blind observed entities, plus the per-entity status engine.

Binding is decided by label affinity and position. Value equality is a small capped tie-breaker and never makes a pass
on its own: a pass requires a binding that was established independently of the value and a typed comparison with no codes.
"""

import difflib
import re
from decimal import Decimal
from dataclasses import dataclass, field
from typing import Optional


NON_MACHINE = (EntityType.NAME, EntityType.ABBREV)
COMPAT = {
    EntityType.MONEY: (EntityType.MONEY, EntityType.NUMBER),
    EntityType.PERCENT: (EntityType.PERCENT, EntityType.NUMBER),
    EntityType.NUMBER: (EntityType.NUMBER, EntityType.IDENT, EntityType.MONEY, EntityType.PERCENT, EntityType.TIME),
    EntityType.DATE: (EntityType.DATE,),
    EntityType.TIME: (EntityType.TIME,),
    EntityType.IDENT: (EntityType.IDENT, EntityType.NUMBER),
}
BENIGN_CODES = frozenset()


@dataclass
class AlignmentResult:
    results: list
    unexpected: list = field(default_factory=list)
    swap_flags: list = field(default_factory=list)
    observed: list = field(default_factory=list)


def label_affinity(entity: Entity, obs: ObservedEntity) -> float:
    lead = [l[1:].lower().split() for l in entity.role_labels if l.startswith("^")]
    labels = [l.lower().split() for l in entity.role_labels if l.strip() and not l.startswith("^")]
    if not obs.context:
        return 0.0
    if any(t and obs.context[-len(t):] == t for t in lead):
        return 1.0
    if not labels:
        return 0.0
    longest = max(len(l) for l in labels)
    ctx = obs.context
    best = 0.0
    for toks in labels:
        near = ctx[-(len(toks) + 1):]
        hit = 0.0
        for t in toks:
            if t in near:
                hit += 1.0
            elif t in ctx:
                hit += 0.5
        frac = hit / len(toks)
        weight = 0.4 + 0.6 * len(toks) / longest
        best = max(best, frac * weight)
    return best


def _ranks(types: list):
    seen, ranks = {}, []
    for t in types:
        ranks.append(seen.get(t, 0))
        seen[t] = seen.get(t, 0) + 1
    return ranks, seen


def _compatible(e: Entity, o: ObservedEntity) -> bool:
    return o.type in COMPAT.get(e.type, ())


def _value_tiebreak(e: Entity, o: ObservedEntity) -> float:
    for v in o.values:
        if _coerce_compare(e, v) == []:
            return 1.0
    return 0.0


def _coerce(e: Entity, v):
    if e.type == EntityType.IDENT and isinstance(v, Number):
        digits = str(int(v.value)) if v.value == v.value.to_integral_value() else str(v.value)
        return Ident(digits)
    if e.type == EntityType.NUMBER and isinstance(v, Ident) and v.value.isdigit():
        return Number(Decimal(v.value))
    if e.type == EntityType.NUMBER and isinstance(v, TimeV):
        return Number(Decimal(v.hour * 100 + v.minute))
    return v


def _coerce_compare(e: Entity, v) -> list:
    return compare(e.canonical, _coerce(e, v))


# ===== gr_align (2/3) =====
class Aligner:
    def __init__(self, cfg: Optional[RunConfig] = None):
        self.cfg = cfg or RunConfig()
        self._siblings = []

    def _pair_score(self, e, o, k, n, j, m):
        if not _compatible(e, o):
            return None
        aff = label_affinity(e, o)
        if aff > 0 and self._claimed_by_longer_label(e, o):
            aff *= 0.5
        # a bare number may come back as a digit run ("five five nine nine"), or with a unit/percent word attached
        loose = e.type == EntityType.NUMBER and (o.type != EntityType.IDENT or all(v.value.isdigit() for v in o.values))
        if o.type != e.type and not loose and aff < self.cfg.min_label_affinity:
            return None
        kn = k / max(n - 1, 1) if n > 1 else 0.0
        jn = j / max(m - 1, 1) if m > 1 else 0.0
        pos = 1.0 if (n == 1 and m == 1) else 1.0 - abs(kn - jn)
        val = _value_tiebreak(e, o)
        s = self.cfg.w_label * aff + self.cfg.w_pos * pos + self.cfg.w_value * val
        if o.type == e.type:
            s += 0.2
        if (e.type == EntityType.MONEY and e.canonical is not None and e.canonical.currency and o.type == EntityType.MONEY
                and all(getattr(v, "currency", None) not in (None, e.canonical.currency) for v in o.values)):
            s -= 0.5  # a different spoken currency is evidence of another field ('50 lb' heard as '50 pounds'), not of this amount
        return s, aff, pos

    def _claimed_by_longer_label(self, e, o) -> bool:
        ctx = o.context
        mine = [l.lower().split() for l in e.role_labels if l.strip()]
        for f in self._siblings:
            if f.id == e.id or f.type != e.type:
                continue
            for fl in (l.lower().split() for l in f.role_labels if l.strip()):
                if len(ctx) >= len(fl) and ctx[-len(fl):] == fl and any(len(m) < len(fl) and fl[-len(m):] == m for m in mine) and fl not in mine:
                    return True
        return False

    def align(self, expected: list, observed: list) -> AlignmentResult:
        cfg = self.cfg
        self._siblings = list(expected)
        too_short = [e for e in expected if e.type == EntityType.IDENT and e.canonical is not None and len(e.canonical.value) < 4]
        short_ids = {e.id for e in too_short}
        checkable = [e for e in expected if e.type not in NON_MACHINE and e.canonical is not None and e.interp != Interp.AMBIGUOUS and e.id not in short_ids]
        n, m = len(checkable), len(observed)
        absorbed = self._absorb_ambiguous(expected, observed)
        e_rank, e_cnt = _ranks([e.type for e in checkable])
        o_rank, o_cnt = _ranks([o.type if j not in absorbed else None for j, o in enumerate(observed)])
        S = [[None if j in absorbed else self._pair_score(checkable[i], observed[j], e_rank[i], e_cnt[checkable[i].type], o_rank[j], o_cnt[observed[j].type])
              for j in range(m)] for i in range(n)]
        NEG = -1e9
        dp = [[0.0] * (m + 1) for _ in range(n + 1)]
        bt = [[None] * (m + 1) for _ in range(n + 1)]
        for i in range(n + 1):
            for j in range(m + 1):
                if i == 0 and j == 0:
                    continue
                best, move = NEG, None
                if i > 0:
                    g = cfg.gap_missing_critical if checkable[i - 1].critical else cfg.gap_missing
                    v = dp[i - 1][j] - g
                    if v > best:
                        best, move = v, "E"
                if j > 0:
                    v = dp[i][j - 1] - cfg.gap_unexpected
                    if v > best:
                        best, move = v, "O"
                if i > 0 and j > 0 and S[i - 1][j - 1] is not None:
                    v = dp[i - 1][j - 1] + S[i - 1][j - 1][0]
                    if v > best:
                        best, move = v, "P"
                dp[i][j], bt[i][j] = best, move
        pairs = {}
        i, j = n, m
        while i > 0 or j > 0:
            mv = bt[i][j]
            if mv == "P":
                pairs[i - 1] = j - 1
                i, j = i - 1, j - 1
            elif mv == "E":
                i -= 1
            else:
                j -= 1
        swap_flags = self._swap_check(checkable, observed, pairs)
        results = {}
        bound_obs = set()
        for idx, e in enumerate(checkable):
            if idx in pairs:
                bound_obs.add(pairs[idx])
        for idx, e in enumerate(checkable):
            j = pairs.get(idx)
            results[e.id] = self._judge(e, checkable, idx, j, observed, S, swap_flags, pairs, n, m)
        out = []
        for e in expected:
            if e.id in results:
                out.append(results[e.id])
            elif e.id in short_ids:
                out.append(EntityResult(e.id, Status.UNVERIFIABLE, ["IDENT_TOO_SHORT_FOR_BLIND_PARSE"], e.canonical, [], None, ["identifiers under 4 characters cannot be separated from ordinary numbers by an answer-blind parser"]))
            elif e.type in NON_MACHINE:
                out.append(EntityResult(e.id, Status.UNVERIFIABLE, ["NAME_CHECK_PENDING"], e.canonical, [], None, []))
            else:
                out.append(EntityResult(e.id, Status.AMBIGUOUS, ["INPUT_AMBIGUOUS"], e.canonical, [], None, list(e.interp_evidence)))
        unexpected = [j for j in range(m) if j not in bound_obs and j not in absorbed]
        return AlignmentResult(out, unexpected, swap_flags, observed)

    @staticmethod
    def _absorb_ambiguous(expected, observed) -> set:
        """An unchecked ambiguous field (e.g. '09/10/2025' with no date order) is still spoken; its observation is set aside so it
        cannot compete with checked fields. Only an exact match to one of its candidate readings is absorbed, one per field, in order;
        a misread checked value that happens to equal such a candidate can only become MISSING, never a pass."""
        out, start = set(), 0
        for e in expected:
            if e.interp != Interp.AMBIGUOUS or not e.candidates:
                continue
            for j in range(start, len(observed)):
                o = observed[j]
                if j in out or o.type not in COMPAT.get(e.type, ()):
                    continue
                if any(compare(c, v) in ([], ["CURRENCY_NOT_SPOKEN"]) for c in e.candidates for v in o.values):
                    out.add(j)
                    start = j + 1
                    break
        return out

    def _swap_check(self, checkable, observed, pairs) -> list:
        flags = []
        items = sorted(pairs.items())
        for a in range(len(items)):
            for b in range(a + 1, len(items)):
                (ia, ja), (ib, jb) = items[a], items[b]
                ea, eb = checkable[ia], checkable[ib]
                if ea.type != eb.type or observed[ja].type != observed[jb].type:
                    continue
                own = label_affinity(ea, observed[ja]) + label_affinity(eb, observed[jb])
                cross = label_affinity(ea, observed[jb]) + label_affinity(eb, observed[ja])
                if cross > own + 2 * self.cfg.margin_threshold:
                    flags.append((ea.id, eb.id))
        return flags

    def _margin(self, e, checkable, idx, j, observed, S, n, m, pairs):
        own = S[idx][j]
        if own is None:
            return 0.0, 0.0
        rivals_o = [S[idx][jj][0] for jj in range(m) if jj != j and S[idx][jj] is not None and observed[jj].values != observed[j].values]
        rivals_e = [S[ii][j][0] for ii in range(n) if ii != idx and S[ii][j] is not None]
        rivals = rivals_o + rivals_e
        if not rivals:
            return own[0], own[1]
        return own[0] - max(rivals), own[1]

    def _judge(self, e, checkable, idx, j, observed, S, swap_flags, pairs, n, m) -> EntityResult:
        cfg = self.cfg
        if j is None:
            return EntityResult(e.id, Status.MISMATCH, ["MISSING_IN_TRANSCRIPT"], e.canonical, [], None, ["no compatible observed entity bound"])
        o = observed[j]
        if (e.type == EntityType.TIME and "no_meridiem" in o.flags and len(o.values) > 1 and e.canonical is not None
                and e.canonical.hour <= 12 and not re.search(r"[ap]\.?\s?m\b", e.surface, re.I)):
            o = ObservedEntity(o.type, [o.values[0]], o.token_span, o.context, set(o.flags), o.raw)
        score, aff, pos = S[idx][j]
        margin, _ = self._margin(e, checkable, idx, j, observed, S, n, m, pairs)
        comparable_exp = sum(1 for x in checkable if x.type == e.type)
        comparable_obs = sum(1 for x in observed if x.type == e.type)
        bijection = comparable_exp == comparable_obs and comparable_exp == len([1 for i2, j2 in pairs.items() if checkable[i2].type == e.type and observed[j2].type == e.type])
        basis = "label" if aff >= cfg.min_label_affinity else "position"
        same_type = [x for x in checkable if x.id != e.id and x.type == e.type]
        labels_uninformative = bool(same_type) and all(x.role_labels == e.role_labels for x in same_type)
        if (basis == "position" or labels_uninformative) and bijection:
            margin = max(margin, 1.0)
        conf = max(0.0, min(1.0, score / (cfg.w_label + cfg.w_pos + 0.2)))
        binding = Binding(e.id, j, basis, conf, margin, aff)
        cands = [(self_codes, v) for v in o.values for self_codes in [_coerce_compare(e, v)]]
        cands.sort(key=lambda t: len(t[0]))
        codes, val = cands[0]
        if e.type == EntityType.IDENT and e.surface.lstrip().startswith("+") and o.context[-1:] in (["minus"], ["negative"]):
            codes = codes + ["SIGN_WRONG"]  # '+44 ...' heard as 'minus four four ...'
        evid = []
        belongs = False
        for ex_other in checkable:
            if ex_other.id != e.id and ex_other.type == e.type and any(_coerce_compare(ex_other, v) == [] for v in o.values):
                evid.append(f"observed value equals expected value of {ex_other.id} ({ex_other.role})")
                belongs = True
        if e.interp == Interp.ASSUMED_FROM_CONFIG:
            evid.append("expected value rests on config assumption: " + "; ".join(e.interp_evidence))
        if (e.id, ) and any(e.id in f for f in swap_flags):
            return EntityResult(e.id, Status.NEEDS_HUMAN_REVIEW, ["SWAP_SUSPECTED"] + codes, e.canonical, [val], binding, evid)
        if margin < cfg.margin_threshold:
            return EntityResult(e.id, Status.NEEDS_HUMAN_REVIEW, ["BINDING_AMBIGUOUS"] + codes, e.canonical, [val], binding, evid)
        if not codes and ("colloquial_pair" in o.flags or (e.type == EntityType.NUMBER and o.type == EntityType.TIME)):
            return EntityResult(e.id, Status.NEEDS_HUMAN_REVIEW, ["COLLOQUIAL_PAIR_READING"], e.canonical, [val], binding,
                                evid + ["spoken as two pairs (e.g. 'forty six thirty seven'); a listener may hear two numbers"])
        if not codes and "digit_run" in o.flags:
            return EntityResult(e.id, Status.NEEDS_HUMAN_REVIEW, ["TIME_HEARD_AS_DIGIT_RUN"], e.canonical, [val], binding,
                                evid + [f"transcript wrote '{o.raw}' after a time cue; 'seven oh four' and 'seven hundred four' transcribe alike"])
        if not codes and len(o.values) > 1:
            return EntityResult(e.id, Status.NEEDS_HUMAN_REVIEW, ["OBSERVED_AMBIGUOUS"], e.canonical, list(o.values), binding, evid)
        if not codes and "malformed_grouping" in o.flags:
            return EntityResult(e.id, Status.NEEDS_HUMAN_REVIEW, ["STT_MALFORMED_NUMBER"], e.canonical, [val], binding,
                                evid + [f"transcript wrote '{o.raw or val}' with grouping that no number has"])
        if codes:
            if belongs:
                codes = codes + ["VALUE_BELONGS_TO_OTHER_ENTITY"]
            return EntityResult(e.id, Status.MISMATCH, codes, e.canonical, [val], binding, evid)
        return EntityResult(e.id, Status.VERIFIED, [], e.canonical, [val], binding, evid)


# ===== gr_align (3/3) =====
def _tokens(s: str) -> list:
    return re.findall(r"[a-z0-9]+", s.casefold())


OPERATOR_SYNONYMS = {"plus": {"plus", "add", "added"}, "minus": {"minus", "subtract", "subtracted", "less"},
                     "equals": {"equals", "equal", "equalling"}, "times": {"times", "multiplied", "x", "into"},
                     "divided by": {"divided", "over"}}
_OP_SPOKEN = {"+": "plus", "=": "equals", "×": "times", "÷": "divided", "−": "minus", "-": "minus"}
_OP_SYMBOLS_RE = re.compile(r"[+=×÷−]|(?<=\d)\s*-\s*(?=\d)|(?<=\s)-(?=\s)")


def check_names(expected: list, transcript: str, results: dict) -> None:
    """NAME/ABBREV: pass only when every expected token appears in order in the unboosted transcript; otherwise
    UNVERIFIABLE (STT name accuracy is not trustworthy enough to call a TTS error). Mutates `results` (id -> EntityResult)."""
    toks = _tokens(transcript)
    op_toks = _tokens(_OP_SYMBOLS_RE.sub(lambda m: " " + _OP_SPOKEN[m.group(0).strip()] + " ", transcript))
    op_pos = 0
    for e in expected:
        if e.type not in NON_MACHINE or e.canonical is None:
            continue
        if e.role == "operator":
            # operators are plain words STT transcribes reliably, so a missing one is a mismatch, checked in document order
            syn = OPERATOR_SYNONYMS.get(e.canonical.value, {e.canonical.value})
            hit = next((i for i in range(op_pos, len(op_toks)) if op_toks[i] in syn), None)
            if hit is None:
                results[e.id] = EntityResult(e.id, Status.MISMATCH, ["OPERATOR_NOT_HEARD"], e.canonical, [], None,
                                             [f"expected '{e.canonical.value}' ({e.surface}) after the previous operator"])
            else:
                op_pos = hit + 1
                results[e.id] = EntityResult(e.id, Status.VERIFIED, [], e.canonical, [], None, [f"heard '{op_toks[hit]}'"])
            continue
        want = _tokens(getattr(e.canonical, "value", ""))
        pos, ok = 0, True
        for w in want:
            try:
                pos = toks.index(w, pos) + 1
            except ValueError:
                ok = False
                break
        if ok and want:
            results[e.id] = EntityResult(e.id, Status.VERIFIED, [], e.canonical, [], None, ["all name tokens present in order"])
        else:
            sim = max((difflib.SequenceMatcher(None, " ".join(want), " ".join(toks[i:i + len(want)])).ratio() for i in range(max(1, len(toks) - len(want) + 1))), default=0.0)
            results[e.id] = EntityResult(e.id, Status.UNVERIFIABLE, ["NAME_NOT_CONFIRMED"], e.canonical, [], None, [f"best token-window similarity {sim:.2f}; STT name recognition is unreliable"])


# ===== gr_repair (1/2) =====
"""Bounded targeted repair of one chunk.

Each attempt synthesises the whole chunk, transcribes it, parses it answer-blind and re-verifies every entity in the chunk
(so a repair that breaks a neighbour is detected). Modes:
  "style"  - change the verbalization style of failing entities only (untried styles that pass the zero-credit self-check),
             falling back to a temperature change when no untried style exists;
  "retry"  - D-RETRY control: identical text, blind re-sampling.
A mismatch that becomes uncertainty (NEEDS_HUMAN_REVIEW etc.) is never reported as corrected.
"""

from dataclasses import dataclass, field
from typing import Optional, Protocol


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


# ===== gr_repair (2/2) =====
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


# ===== gr_pipeline (1/2) =====
"""End-to-end vertical slice: read_document(text=..., config=..., verify=True, repair=True).

document text -> typed extraction -> verbalization -> chunks -> live Gradium TTS -> live Gradium STT (unboosted)
-> answer-blind parse -> field-aware alignment -> status engine -> bounded targeted repair -> assembled audio + report.
"""

import json
import os
import time
from dataclasses import dataclass, field
from typing import Optional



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


# ===== gr_pipeline (2/2) =====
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


# ===== gr_ui (1/2) =====
"""Notebook UI: native HTML rendering plus IPython audio. ipywidgets is used only when importable (config_widget)."""

import csv
import html
import io
import json
import re
from decimal import Decimal
from typing import Optional


COLORS = {"VERIFIED": "#1a7f37", "CORRECTED_AND_VERIFIED": "#0969da", "MISMATCH": "#cf222e", "UNRESOLVED": "#a40e26",
          "AMBIGUOUS": "#9a6700", "UNVERIFIABLE": "#6e7781", "NEEDS_HUMAN_REVIEW": "#bc4c00"}
CSS = """<style>
.gr{font:13px/1.45 system-ui,Segoe UI,sans-serif;color:#1f2328}.gr h3{margin:14px 0 6px;font-size:14px}
.gr table{border-collapse:collapse;width:100%}.gr td,.gr th{border:1px solid #d0d7de;padding:4px 8px;vertical-align:top;text-align:left}
.gr th{background:#f6f8fa}.gr .b{display:inline-block;color:#fff;border-radius:10px;padding:1px 8px;font-size:11px;white-space:nowrap}
.gr .m{font-family:ui-monospace,Consolas,monospace;font-size:12px}.gr .k{display:inline-block;margin:0 14px 4px 0}
.gr .w{background:#fff8c5;border:1px solid #d4a72c;padding:6px 10px;margin:6px 0}
</style>"""


def fmt(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, Money):
        sign = "-" if v.negative else ""
        d = f" {v.direction.value}" if v.direction.value != "none" else ""
        return f"{sign}{v.currency or '??'} {v.amount:,}{d}"
    if isinstance(v, Percent):
        return f"{v.value}%"
    if isinstance(v, DateV):
        return f"{v.year or '????'}-{v.month:02d}-{v.day:02d}"
    if isinstance(v, TimeV):
        return f"{v.hour:02d}:{v.minute:02d}"
    if isinstance(v, (Ident, Name)):
        return v.value
    if isinstance(v, Number):
        return str(v.value)
    return str(v)


def badge(status: str) -> str:
    return f'<span class="b" style="background:{COLORS.get(status, "#6e7781")}">{html.escape(status)}</span>'


def coverage_html(doc, limit: int = 40) -> str:
    miss = uncovered_tokens(doc)
    if not miss:
        return ""
    shown = ", ".join(html.escape(t["text"]) for t in miss[:limit]) + (f" … (+{len(miss) - limit} more)" if len(miss) > limit else "")
    return (f"<div class='w'><b>Not checked: {len(miss)} digit-bearing token(s) were not recognised as a supported entity</b> "
            f"(money, percent, date, time, identifier). They are spoken but not verified: {shown}</div>")


def preview_html(text: str, config: Optional[DocumentConfig] = None) -> str:
    """Zero-credit preview: what was extracted, what is ambiguous, what will be spoken, and the credit estimate."""
    cfg = config or DocumentConfig()
    doc = extract(text, cfg)
    chunks = plan_chunks(doc)
    rows, spoken_chars = [], 0
    for e in doc.entities:
        if e.canonical is not None and e.interp != Interp.AMBIGUOUS:
            v = verbalize(e, None, cfg)
            say, chk = v.text, "ok" if v.self_check_ok else "FAILED"
        else:
            say, chk = "(not spoken until the convention is set)", "—"
        note = html.escape("; ".join(e.interp_evidence))
        rows.append(f"<tr><td>{html.escape(e.role)}</td><td class='m'>{html.escape(e.surface)}</td><td>{html.escape(fmt(e.canonical) if e.canonical is not None else ' / '.join(fmt(c) for c in e.candidates))}</td>"
                    f"<td>{e.interp.value}</td><td>{html.escape(say)}</td><td>{chk}</td><td>{note}</td></tr>")
    est = sum(len(c.text) for c in chunks) + 2 * int(sum(len(c.text) for c in chunks) / 11 + 1) * 1
    amb = [e for e in doc.entities if e.interp == Interp.AMBIGUOUS]
    warn = ""
    if amb:
        warn = f"<div class='w'><b>{len(amb)} entit{'y' if len(amb) == 1 else 'ies'} ambiguous.</b> They will not be spoken as verified values. Set date_order / default_currency in the configuration to resolve them.</div>"
    return (f"<div class='gr'>{CSS}<h3>Extraction preview — {len(doc.entities)} entities, {len(chunks)} chunk(s), ~{est} credits for one pass (TTS + STT, rough)</h3>{warn}{coverage_html(doc)}"
            f"<table><tr><th>role</th><th>as written</th><th>canonical</th><th>interpretation</th><th>will be spoken as</th><th>self-check</th><th>evidence</th></tr>{''.join(rows)}</table></div>")


def report_html(rep) -> str:
    d = rep.document
    ents = {e.id: e for e in d.entities}
    counts = rep.counts()
    summary = "".join(f'<span class="k">{badge(k)} {v}</span>' for k, v in counts.items() if v)
    ok = rep.all_critical_pass()
    n_crit = sum(1 for e in d.entities if e.critical)
    verdict = ("n/a, no critical entity was found" if n_crit == 0 else ("yes" if ok else "NO"))
    head = (f"<div class='gr'>{CSS}<h3>Verification report</h3>"
            f"<div>{summary}</div><div>All critical entities verified: <b>{verdict}</b> · credits ≈ {rep.credits} · audio {rep.audio_s:.1f}s · wall {rep.wall_s:.1f}s</div>")
    if n_crit == 0:
        head += "<div class='w'>Nothing in this text was recognised as a supported entity, so nothing was verified.</div>"
    elif not ok:
        head += "<div class='w'>Not every critical value could be verified. Review the flagged rows before relying on the audio.</div>"
    head += coverage_html(d)
    rows = []
    for e in d.entities:
        r = rep.results.get(e.id)
        st = r.status.value if r else "—"
        obs = ", ".join(fmt(x) for x in (r.observed if r else [])) or "—"
        codes = ", ".join(r.codes) if r and r.codes else ""
        ev = "; ".join(r.evidence) if r and r.evidence else ""
        rows.append(f"<tr><td>{html.escape(e.role)}{' *' if e.critical else ''}</td><td class='m'>{html.escape(e.surface)}</td><td>{html.escape(fmt(e.canonical))}</td>"
                    f"<td>{html.escape(obs)}</td><td>{badge(st)}</td><td class='m'>{html.escape(codes)}</td><td>{html.escape(ev)}</td></tr>")
    table = ("<h3>Entities (* critical)</h3><table><tr><th>role</th><th>as written</th><th>expected</th><th>heard (answer-blind)</th><th>status</th><th>codes</th><th>evidence</th></tr>"
             + "".join(rows) + "</table>")
    chunks = []
    for o in rep.outcomes:
        att = []
        for a in o.attempts:
            ch = ", ".join(a.changed) if a.changed else "—"
            att.append(f"<tr><td>{a.n}{' ✓' if a.selected else ''}</td><td class='m'>{html.escape(a.text)}</td><td class='m'>{html.escape(a.transcript)}</td>"
                       f"<td class='m'>{html.escape(str(a.tts_session))}<br>{html.escape(str(a.stt_session))}</td><td>{a.credits}</td><td>{a.tts_latency:.1f}s / {a.stt_latency:.1f}s</td><td>{html.escape(ch)}{' · regressed: ' + ', '.join(a.regressed) if a.regressed else ''}</td></tr>")
        chunks.append(f"<h3>Chunk {html.escape(o.chunk_id)} — stop: {html.escape(o.stop_reason)}</h3><table><tr><th>#</th><th>spoken text</th><th>STT transcript</th><th>TTS / STT session</th><th>credits</th><th>latency TTS/STT</th><th>repair</th></tr>{''.join(att)}</table>")
    return head + table + "".join(chunks) + "</div>"


# ===== gr_ui (2/2) =====
def html_to_text(h: str) -> str:
    t = re.sub(r"<style.*?</style>", "", h, flags=re.S)
    t = re.sub(r"</(tr|h3|div)>", "\n", t)
    t = re.sub(r"</(td|th)>", " | ", t)
    t = re.sub(r"<br\s*/?>", " / ", t)
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\n\s*\n+", "\n", html.unescape(t)).strip()


def _show_html(h: str) -> None:
    try:
        from IPython.display import HTML, display
        display(HTML(h))
    except Exception:
        print(html_to_text(h))


def _play(audio: bytes, label: str, path_hint: str) -> None:
    try:
        from IPython.display import Audio, display
        display(Audio(data=audio, autoplay=False))
    except Exception:
        import os
        os.makedirs(os.path.dirname(path_hint) or ".", exist_ok=True)
        with open(path_hint, "wb") as f:
            f.write(audio)
        print(f"[audio widget unavailable here] {label} saved to {path_hint} ({len(audio)} bytes)")


def show_preview(text: str, config: Optional[DocumentConfig] = None) -> None:
    _show_html(preview_html(text, config))


def show(rep, audio: bool = True):
    _show_html(report_html(rep))
    if audio:
        for o in rep.outcomes:
            if o.audio:
                _show_html(f"<div class='gr'>chunk {html.escape(o.chunk_id)} (selected attempt)</div>")
                _play(o.audio, f"chunk {o.chunk_id}", f"artifacts/audio/{o.chunk_id}.wav")
        if rep.audio:
            _show_html("<div class='gr'><b>Assembled document</b></div>")
            _play(rep.audio, "assembled document", "artifacts/audio/assembled.wav")


def to_csv(rep) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "type", "role", "surface", "critical", "interp", "expected", "status", "codes", "observed"])
    for e in rep.document.entities:
        r = rep.results.get(e.id)
        w.writerow([e.id, e.type.value, e.role, e.surface, e.critical, e.interp.value, fmt(e.canonical), r.status.value if r else "", "|".join(r.codes) if r else "",
                    "|".join(fmt(x) for x in r.observed) if r else ""])
    return buf.getvalue()


def to_json(rep) -> str:
    return json.dumps(json.loads(canonical_json(rep.to_dict())), indent=1, ensure_ascii=False)


def config_widget():
    """Locale controls. Returns (widgets_box, get_config) when ipywidgets is available, else (None, None)."""
    try:
        import ipywidgets as W
    except Exception:
        return None, None
    do = W.Dropdown(options=["UNKNOWN", "DMY", "MDY"], value="UNKNOWN", description="date order")
    ns = W.Dropdown(options=["UNKNOWN", "INDIAN", "INTERNATIONAL"], value="UNKNOWN", description="grouping")
    cu = W.Dropdown(options=["(none)", "INR", "USD", "EUR", "GBP"], value="(none)", description="currency")
    def get():
        return DocumentConfig(date_order=do.value, number_style=ns.value, default_currency=None if cu.value == "(none)" else cu.value)
    return W.VBox([do, ns, cu]), get


# ===== gr_data (1/2) =====
"""Records-first synthetic financial documents.

Gold records (typed canonical values) are generated first and the document text is rendered from them, so ground truth is
independent of the extractor. Splits are disjoint by template and by entity-value pools (names, ID prefixes, banks).
The sealed test split is written to disk with a hash and is never printed.
"""

import hashlib
import json
import os
import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Optional


INR = DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")
USD = DocumentConfig(date_order="MDY", number_style="INTERNATIONAL", default_currency="USD")

POOLS = {
    "dev": {"names": ["Priyanka Venkataraman", "Rohan Deshmukh", "Aditi Kulkarni", "Imran Sheikh", "Meera Iyer", "Karthik Subramanian"],
            "idp": ["INV", "BIL", "TAX"], "ifsc": ["SBIN", "HDFC", "ICIC"]},
    "val": {"names": ["Harshad Chaudhary", "Nandini Bhattacharya", "Gurpreet Sandhu", "Zoya Fernandes", "Tanmay Joshi"],
            "idp": ["REF", "LN", "ACC"], "ifsc": ["UTIB", "KKBK", "PUNB"]},
    "test": {"names": ["Vikram Raghunathan", "Sneha Pillai", "Arjun Malhotra", "Fatima Qureshi", "Devansh Trivedi", "Lakshmi Narayanan"],
            "idp": ["RCP", "ORD", "PO"], "ifsc": ["BARB", "CNRB", "IDIB"]},
}
TEMPLATE_SPLIT = {"INV_A": "dev", "STMT_A": "dev", "STMT_B": "val", "LOAN_A": "val", "INV_B": "test", "RCPT_A": "test", "INV_US": "test"}


def inr(v: Decimal) -> str:
    whole = int(v)
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        g = []
        while len(head) > 2:
            g.insert(0, head[-2:])
            head = head[:-2]
        if head:
            g.insert(0, head)
        s = ",".join(g + [tail])
    frac = v - whole
    return "₹" + s + (f".{int(frac * 100):02d}" if frac else "")


def usd(v: Decimal) -> str:
    return f"${int(v):,}" + (f".{int((v - int(v)) * 100):02d}" if v != int(v) else "")


@dataclass
class GoldEntity:
    role: str
    type: EntityType
    canonical: object
    surface: str
    critical: bool = True
    span: Optional[tuple] = None


@dataclass
class Record:
    id: str
    split: str
    template: str
    text: str
    config: DocumentConfig
    gold: list = field(default_factory=list)


class Gen:
    def __init__(self, seed: int):
        self.rng = random.Random(seed)

    def amount(self, lo_digits=4, hi_digits=7, paise=0.3) -> Decimal:
        n = self.rng.randint(lo_digits, hi_digits)
        v = self.rng.randint(10 ** (n - 1), 10 ** n - 1)
        v = max(1000, round(v, -2) if self.rng.random() < 0.5 else v)
        if self.rng.random() < paise:
            return Decimal(v) + Decimal(self.rng.randint(1, 99)) / 100
        return Decimal(v)

    def date_(self) -> date:
        return date(2026, 1, 1) + timedelta(days=self.rng.randint(0, 600))

    def rate(self) -> Decimal:
        return Decimal(self.rng.randint(100, 2400)) / 100

    def acct(self, split: str) -> str:
        n = self.rng.choice([8, 9, 12, 16])
        lead = self.rng.randint(0, 3)
        return "0" * lead + "".join(str(self.rng.randint(0, 9)) for _ in range(n - lead))

    def ident(self, split: str) -> str:
        return f"{self.rng.choice(POOLS[split]['idp'])}-{self.rng.randint(2025, 2027)}-{self.rng.randint(0, 99999):05d}"

    def ifsc(self, split: str) -> str:
        return self.rng.choice(POOLS[split]["ifsc"]) + "0" + "".join(self.rng.choice("0123456789ABCDEFGH") for _ in range(6))

    def name(self, split: str) -> str:
        return self.rng.choice(POOLS[split]["names"])


def _m(v: Decimal, cur="INR", neg=False, d=Direction.NONE) -> Money:
    return Money(v, cur, neg, d, 2 if v != int(v) else 0)


# ===== gr_data (2/2) =====
def make_record(template: str, rid: str, g: Gen) -> Record:
    split = TEMPLATE_SPLIT[template]
    lines, gold = [], []
    cfg = INR

    def add(label, role, etype, canon, surface, critical=True, tail=""):
        lines.append(f"{label}: {surface}{tail}")
        gold.append(GoldEntity(role, etype, canon, surface, critical))

    if template in ("INV_A", "INV_B"):
        total = g.amount()
        paid = (total * Decimal(g.rng.randint(5, 80)) / 100).quantize(Decimal("1")) if total == int(total) else (total * Decimal(g.rng.randint(5, 80)) / 100).quantize(Decimal("0.01"))
        due = total - paid
        ident = g.ident(split)
        L = {"INV_A": ("Invoice No", "Issue Date", "Due Date", "Invoice total", "Amount paid", "Amount due"),
             "INV_B": ("Invoice Number", "Invoice Date", "Payment Date", "Grand total", "Paid amount", "Balance due")}[template]
        add(L[0], "invoice_number", EntityType.IDENT, Ident(ident.replace("-", "")), ident)
        d1, d2 = g.date_(), g.date_()
        add(L[1], "issue_date", EntityType.DATE, DateV(d1.year, d1.month, d1.day), d1.strftime("%d/%m/%Y"))
        add(L[2], "due_date" if template == "INV_A" else "payment_date", EntityType.DATE, DateV(d2.year, d2.month, d2.day), d2.strftime("%d/%m/%Y"))
        add(L[3], "invoice_total", EntityType.MONEY, _m(total), inr(total))
        add(L[4], "amount_paid", EntityType.MONEY, _m(paid), inr(paid))
        add(L[5], "amount_due", EntityType.MONEY, _m(due), inr(due))
        r = g.rate()
        add("Interest rate", "interest_rate", EntityType.PERCENT, Percent(r, 2 if r * 10 != int(r * 10) else (1 if r != int(r) else 0)), f"{r.normalize():f}%".replace("E+", ""))
        a = g.acct(split)
        add("Account No", "account_number", EntityType.IDENT, Ident(a), a)
        n = g.name(split)
        lines.append(f"Bill To: {n}")
        gold.append(GoldEntity("bill_to", EntityType.NAME, Name(n), n, False))
    elif template in ("STMT_A", "STMT_B"):
        deb, cre = g.amount(3, 5), g.amount(3, 5)
        ob = g.amount(5, 7) + deb
        cb = ob - deb + cre
        add("Opening balance", "opening_balance", EntityType.MONEY, _m(ob), inr(ob))
        add("Debit", "debit", EntityType.MONEY, _m(deb, d=Direction.DEBIT), inr(deb), tail=" Dr")
        add("Credit", "credit", EntityType.MONEY, _m(cre, d=Direction.CREDIT), inr(cre), tail=" Cr")
        add("Closing balance", "closing_balance", EntityType.MONEY, _m(cb), inr(cb))
        ifs = g.ifsc(split)
        add("IFSC", "ifsc", EntityType.IDENT, Ident(ifs), ifs)
        h, mi = g.rng.randint(1, 12), g.rng.choice([0, 5, 15, 30, 45, 55])
        pm = g.rng.random() < 0.5
        add("Time", "time", EntityType.TIME, TimeV(h % 12 + (12 if pm else 0), mi), f"{h}:{mi:02d} {'pm' if pm else 'am'}")
    elif template == "LOAN_A":
        out = g.amount(5, 8)
        emi = g.amount(4, 5)
        ident = g.ident(split)
        add("Reference", "reference", EntityType.IDENT, Ident(ident.replace("-", "")), ident)
        add("Outstanding balance", "outstanding_balance", EntityType.MONEY, _m(out), inr(out))
        add("EMI", "emi", EntityType.MONEY, _m(emi), inr(emi))
        r = g.rate()
        add("Rate of interest", "interest_rate", EntityType.PERCENT, Percent(r, 2 if r * 10 != int(r * 10) else (1 if r != int(r) else 0)), f"{r.normalize():f}%")
        d1 = g.date_()
        add("Payment date", "payment_date", EntityType.DATE, DateV(d1.year, d1.month, d1.day), d1.strftime("%d/%m/%Y"))
    elif template == "RCPT_A":
        sub = g.amount(3, 6)
        tax = (sub * Decimal("0.18")).quantize(Decimal("0.01"))
        disc = (sub * Decimal(g.rng.randint(1, 10)) / 100).quantize(Decimal("0.01"))
        tot = sub + tax - disc
        add("Subtotal", "subtotal", EntityType.MONEY, _m(sub), inr(sub))
        add("GST", "tax", EntityType.MONEY, _m(tax), inr(tax))
        add("Discount", "discount", EntityType.MONEY, _m(disc), inr(disc))
        add("Total amount", "invoice_total", EntityType.MONEY, _m(tot), inr(tot))
        ident = g.ident(split)
        add("Ref", "reference", EntityType.IDENT, Ident(ident.replace("-", "")), ident)
    elif template == "INV_US":
        cfg = USD
        total = g.amount(4, 6)
        paid = (total * Decimal(g.rng.randint(5, 80)) / 100).quantize(Decimal("0.01"))
        due = total - paid
        d1 = g.date_()
        ident = g.ident(split)
        add("Invoice Number", "invoice_number", EntityType.IDENT, Ident(ident.replace("-", "")), ident)
        add("Invoice Date", "issue_date", EntityType.DATE, DateV(d1.year, d1.month, d1.day), d1.strftime("%m/%d/%Y"))
        add("Grand total", "invoice_total", EntityType.MONEY, _m(total, "USD"), usd(total))
        add("Paid amount", "amount_paid", EntityType.MONEY, _m(paid, "USD"), usd(paid))
        add("Balance due", "amount_due", EntityType.MONEY, _m(due, "USD"), usd(due))
    text = "\n".join(lines)
    pos = 0
    for ge in gold:
        i = text.find(ge.surface, pos)
        ge.span = (i, i + len(ge.surface))
        pos = i + len(ge.surface)
    return Record(rid, split, template, text, cfg, gold)


def generate(split: str, n: int, seed: int) -> list:
    templates = [t for t, s in TEMPLATE_SPLIT.items() if s == split]
    g = Gen(seed)
    return [make_record(templates[i % len(templates)], f"{split}-{i:04d}", g) for i in range(n)]


def to_jsonl(records: list) -> str:
    return "\n".join(canonical_json({"id": r.id, "split": r.split, "template": r.template, "text": r.text, "config": r.config,
                                     "gold": [{"role": e.role, "type": e.type, "canonical": e.canonical, "surface": e.surface, "critical": e.critical, "span": e.span} for e in r.gold]})
                     for r in records) + "\n"


def write_split(records: list, path: str) -> str:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    data = to_jsonl(records)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(data)
    h = hashlib.sha256(data.encode("utf-8")).hexdigest()
    with open(path + ".sha256", "w") as f:
        f.write(h + "\n")
    return h


def verify_hash(path: str) -> bool:
    with open(path, "rb") as f:
        h = hashlib.sha256(f.read()).hexdigest()
    with open(path + ".sha256") as f:
        return f.read().strip() == h


# ===== gr_eval (1/3) =====
"""Evaluation harness.

* extraction_score: gold entities missed / wrong / ambiguous after extraction (misses count as failures end-to-end).
* verifier_controls: zero-credit seeded-error controls on the verbalized text (detection rate by error kind, false alarms).
* run_arms: live arms A (raw text, default rewrite), B (raw text, rewrite none), C (verbalized, verify only),
  D (verbalized + targeted repair, attempt 1 reuses C audio), D-RETRY (verbalized + blind resample, attempt 1 reuses C audio).
* metrics: verifier-estimated entity outcomes, paired bootstrap CI, blinded audit sheet. Verifier agreement is a proxy;
  ground truth for TTS correctness requires the human audit.
"""

import csv
import json
import os
import random
import re
from collections import Counter, defaultdict
from decimal import Decimal
from typing import Optional



def extraction_score(records: list) -> dict:
    tot = missed = wrong = ambiguous = spurious = 0
    detail = []
    for r in records:
        d = extract(r.text, r.config)
        used = set()
        for ge in r.gold:
            if ge.type == EntityType.NAME:
                continue
            tot += 1
            hit = next((e for e in d.entities if e.id not in used and e.span[0] < ge.span[1] and ge.span[0] < e.span[1]), None)
            if hit is None:
                missed += 1
                detail.append((r.id, ge.role, "MISSED", ge.surface))
                continue
            used.add(hit.id)
            if hit.interp == Interp.AMBIGUOUS or hit.canonical is None:
                ambiguous += 1
                detail.append((r.id, ge.role, "AMBIGUOUS", ge.surface))
            elif compare(ge.canonical, hit.canonical) != [] or hit.type != ge.type:
                wrong += 1
                detail.append((r.id, ge.role, "WRONG", f"{ge.surface} -> {hit.canonical}"))
        spurious += sum(1 for e in d.entities if e.id not in used and e.type not in (EntityType.NAME, EntityType.ABBREV))
    return {"gold": tot, "missed": missed, "wrong": wrong, "ambiguous": ambiguous, "spurious": spurious,
            "recall": (tot - missed - wrong - ambiguous) / tot if tot else 0.0, "detail": detail}


def perturb(canon, kind: str, rng: random.Random):
    if isinstance(canon, Money):
        a = canon.amount
        if kind == "digit_change":
            s = str(int(a))
            i = rng.randrange(len(s))
            nd = str((int(s[i]) + rng.randint(1, 9)) % 10)
            if i == 0 and nd == "0":
                nd = "1"
            return Money(Decimal(s[:i] + nd + s[i + 1:]) + (a - int(a)), canon.currency, canon.negative, canon.direction, canon.scale)
        if kind == "magnitude":
            return Money(a * 10 if rng.random() < 0.5 else (a / 10).quantize(Decimal("0.01")), canon.currency, canon.negative, canon.direction, 2)
        if kind == "digit_transpose":
            s = str(int(a))
            if len(s) < 2:
                return None
            i = rng.randrange(len(s) - 1)
            if s[i] == s[i + 1]:
                return None
            t = s[:i] + s[i + 1] + s[i] + s[i + 2:]
            return Money(Decimal(t) + (a - int(a)), canon.currency, canon.negative, canon.direction, canon.scale)
        if kind == "paise_drop" and a != int(a):
            return Money(Decimal(int(a)), canon.currency, canon.negative, canon.direction, 0)
        if kind == "sign_flip":
            return Money(a, canon.currency, not canon.negative, canon.direction, canon.scale)
        if kind == "direction_swap" and canon.direction != Direction.NONE:
            return Money(a, canon.currency, canon.negative, Direction.CREDIT if canon.direction == Direction.DEBIT else Direction.DEBIT, canon.scale)
    if isinstance(canon, Percent):
        if kind == "digit_change":
            return Percent(canon.value + Decimal("0.5") if canon.value < 20 else canon.value - Decimal("0.5"), canon.scale)
        if kind == "paise_drop" and canon.value != int(canon.value):
            return Percent(Decimal(int(canon.value)), 0)
        if kind == "magnitude":
            return Percent(canon.value * 10 if canon.value < 10 else canon.value / 10, canon.scale)
    if isinstance(canon, DateV):
        if kind in ("digit_change", "date_dm_swap"):
            if kind == "date_dm_swap" and canon.day <= 12 and canon.day != canon.month:
                return DateV(canon.year, canon.day, canon.month)
            return DateV(canon.year, canon.month, canon.day + 1 if canon.day < 28 else canon.day - 1)
        if kind == "magnitude":
            return DateV(canon.year + 1, canon.month, canon.day)
    if isinstance(canon, TimeV) and kind in ("digit_change", "magnitude"):
        return TimeV((canon.hour + 12) % 24 if kind == "magnitude" else canon.hour, (canon.minute + 5) % 60 if kind == "digit_change" else canon.minute)
    if isinstance(canon, Ident):
        v = canon.value
        if kind == "leading_zero" and v.startswith("0"):
            return Ident(v.lstrip("0"))
        if kind in ("digit_change", "digit_transpose") and len(v) > 2:
            i = rng.randrange(len(v))
            ch = v[i]
            nc = str((int(ch) + 1) % 10) if ch.isdigit() else chr((ord(ch) - 65 + 1) % 26 + 65)
            return Ident(v[:i] + nc + v[i + 1:])
    return None


SEED_KINDS = ["digit_change", "magnitude", "digit_transpose", "paise_drop", "sign_flip", "direction_swap", "leading_zero", "date_dm_swap"]


def _render_with(chunk, doc, cfg, override: dict) -> str:
    verbs = {}
    for e in chunk.entities:
        if e.canonical is None or e.interp == Interp.AMBIGUOUS:
            continue
        ent = e
        if e.id in override:
            import copy
            ent = copy.copy(e)
            ent.canonical = override[e.id]
        verbs[e.id] = verbalize(ent, None, cfg)
    return render_chunk(chunk, verbs, doc.text)


# ===== gr_eval (2/3) =====
def verifier_controls(records: list, seed: int = 0) -> dict:
    """Zero-credit controls on the verbalized transcript (words, no STT). Clean controls must be all-VERIFIED;
    each seeded perturbation of one entity must be non-VERIFIED for that entity and must not damage the others."""
    rng = random.Random(seed)
    clean_total = clean_fp = 0
    by_kind = defaultdict(lambda: [0, 0])
    collateral = 0
    swaps = [0, 0]
    misses = []
    for r in records:
        d = extract(r.text, r.config)
        chunks = plan_chunks(d)
        al = Aligner()
        for ch in chunks:
            t = _render_with(ch, d, r.config, {})
            res = al.align(ch.entities, parse_spoken(t)).results
            for x in res:
                ent = next(e for e in ch.entities if e.id == x.entity_id)
                if ent.type in (EntityType.NAME, EntityType.ABBREV) or ent.canonical is None:
                    continue
                clean_total += 1
                if x.status != Status.VERIFIED:
                    clean_fp += 1
                    misses.append(("clean_false_alarm", r.id, ent.role, x.codes))
            for e in ch.entities:
                if e.type in (EntityType.NAME, EntityType.ABBREV) or e.canonical is None:
                    continue
                for kind in SEED_KINDS:
                    p = perturb(e.canonical, kind, rng)
                    if p is None or p == e.canonical:
                        continue
                    t = _render_with(ch, d, r.config, {e.id: p})
                    res = {x.entity_id: x for x in al.align(ch.entities, parse_spoken(t)).results}
                    by_kind[kind][1] += 1
                    if res[e.id].status != Status.VERIFIED:
                        by_kind[kind][0] += 1
                    else:
                        misses.append(("undetected", r.id, e.role, kind))
                    for o in ch.entities:
                        if o.id != e.id and o.type not in (EntityType.NAME, EntityType.ABBREV) and o.canonical is not None and res[o.id].status != Status.VERIFIED:
                            collateral += 1
            same = defaultdict(list)
            for e in ch.entities:
                if e.canonical is not None and e.type == EntityType.MONEY:
                    same[e.type].append(e)
            for ents in same.values():
                for i in range(len(ents)):
                    for j in range(i + 1, len(ents)):
                        a, b = ents[i], ents[j]
                        if a.canonical == b.canonical:
                            continue
                        t = _render_with(ch, d, r.config, {a.id: b.canonical, b.id: a.canonical})
                        res = {x.entity_id: x for x in al.align(ch.entities, parse_spoken(t)).results}
                        swaps[1] += 1
                        if res[a.id].status != Status.VERIFIED and res[b.id].status != Status.VERIFIED:
                            swaps[0] += 1
                        else:
                            misses.append(("swap_undetected", r.id, a.role, b.role))
    return {"clean_total": clean_total, "clean_false_alarms": clean_fp,
            "detection": {k: {"detected": v[0], "total": v[1], "rate": v[0] / v[1] if v[1] else None} for k, v in by_kind.items()},
            "collateral_flags": collateral, "swap": {"detected": swaps[0], "total": swaps[1]}, "problems": misses[:40]}


class CachedVoice:
    """Serves attempt 1 from a previous arm's recorded call (same text and temp) at zero credits; everything else goes live."""

    def __init__(self, live, cache: dict):
        self.live, self.cache = live, dict(cache)

    def can_afford(self, text):
        return any(k[0] == text for k in self.cache) or self.live.can_afford(text)

    def speak(self, text, *, tag, temp):
        k = (text, temp)
        if k in self.cache:
            out = dict(self.cache.pop(k))
            out["credits"] = 0
            out["cached"] = True
            return out
        return self.live.speak(text, tag=tag, temp=temp)

    def synthesize(self, text, *, tag, temp):
        return self.live.synthesize(text, tag=tag, temp=temp)


class _NoLive:
    def can_afford(self, text):
        return False

    def speak(self, text, *, tag, temp):
        raise RuntimeError("cached run expected; live call refused")


class RecordingVoice:
    def __init__(self, live):
        self.live, self.calls = live, {}

    def can_afford(self, text):
        return self.live.can_afford(text)

    def speak(self, text, *, tag, temp):
        out = self.live.speak(text, tag=tag, temp=temp)
        self.calls[(text, temp)] = out
        return out


def load_attempt_cache(arm_dir: str) -> dict:
    """Rebuild a CachedVoice cache from a previous real run's saved report.json and wav files (attempt 1 of every chunk)."""
    with open(os.path.join(arm_dir, "report.json"), encoding="utf-8") as f:
        rep = json.load(f)
    cache = {}
    for c in rep["chunks"]:
        a = c["attempts"][0]
        with open(os.path.join(arm_dir, f"{c['id']}.a1.wav"), "rb") as f:
            audio = f.read()
        cache[(a["text"], a["temp"])] = {"audio": audio, "transcript": a["transcript"], "tts_session": a["tts_session"],
                                         "stt_session": a["stt_session"], "credits": 0, "tts_latency": 0.0, "stt_latency": 0.0}
    return cache


ARMS = ["A", "B", "C", "D", "D-RETRY"]


# ===== gr_eval (3/3) =====
def run_arms(records: list, client, phase: str, run_dir: str, arms=("A", "B", "C", "D", "D-RETRY"), c_cache_dir: Optional[str] = None) -> dict:
    out = {a: [] for a in arms}
    for r in records:
        rc = RunConfig()
        reports = {}
        if "A" in arms:
            v = LiveVoice(client, phase, rc, os.path.join(run_dir, r.id, "A"))
            reports["A"] = read_document(r.text, r.config, voice=v, verify=True, repair=False, verbalize_text=False, run_cfg=rc, run_dir=os.path.join(run_dir, r.id, "A"))
        if "B" in arms:
            rcB = RunConfig(tts_rewrite_rules="none")
            v = LiveVoice(client, phase, rcB, os.path.join(run_dir, r.id, "B"))
            reports["B"] = read_document(r.text, r.config, voice=v, verify=True, repair=False, verbalize_text=False, run_cfg=rcB, run_dir=os.path.join(run_dir, r.id, "B"))
        need_c = any(a in arms for a in ("C", "D", "D-RETRY"))
        rec = None
        if need_c and c_cache_dir:
            rec = RecordingVoice(None)
            rec.calls = load_attempt_cache(os.path.join(c_cache_dir, r.id, "C"))
            reports["C"] = read_document(r.text, r.config, voice=CachedVoice(_NoLive(), rec.calls), verify=True, repair=False, run_cfg=rc)
        elif need_c:
            live = LiveVoice(client, phase, rc, os.path.join(run_dir, r.id, "C"))
            rec = RecordingVoice(live)
            reports["C"] = read_document(r.text, r.config, voice=rec, verify=True, repair=False, run_cfg=rc, run_dir=os.path.join(run_dir, r.id, "C"))
        if "D" in arms:
            live = LiveVoice(client, phase, rc, os.path.join(run_dir, r.id, "D"))
            reports["D"] = read_document(r.text, r.config, voice=CachedVoice(live, rec.calls), verify=True, repair=True, mode="style", run_cfg=rc, run_dir=os.path.join(run_dir, r.id, "D"))
        if "D-RETRY" in arms:
            live = LiveVoice(client, phase, rc, os.path.join(run_dir, r.id, "DR"))
            reports["D-RETRY"] = read_document(r.text, r.config, voice=CachedVoice(live, rec.calls), verify=True, repair=True, mode="retry", run_cfg=rc, run_dir=os.path.join(run_dir, r.id, "DR"))
        for a, rep in reports.items():
            out[a].append((r, rep))
    return out


def entity_outcomes(record, rep: DocumentReport) -> list:
    """One row per gold entity (critical or not, names excluded), including extraction misses as failures."""
    rows = []
    for ge in record.gold:
        if ge.type == EntityType.NAME:
            continue
        hit = next((e for e in rep.document.entities if e.span[0] < ge.span[1] and ge.span[0] < e.span[1]), None)
        if hit is None:
            rows.append({"rec": record.id, "role": ge.role, "type": ge.type.value, "status": "EXTRACTION_MISSED", "attempts": 0})
            continue
        res = rep.results.get(hit.id)
        att = 0
        for o in rep.outcomes:
            if any(x.entity_id == hit.id for x in o.final):
                att = len(o.attempts)
        rows.append({"rec": record.id, "role": ge.role, "type": ge.type.value, "status": res.status.value if res else "NONE", "codes": res.codes if res else [], "attempts": att})
    return rows


def summarize(arm_reports: dict) -> dict:
    s = {}
    for arm, items in arm_reports.items():
        rows = [row for r, rep in items for row in entity_outcomes(r, rep)]
        c = Counter(x["status"] for x in rows)
        n = len(rows)
        ok = sum(c[k] for k in ("VERIFIED", "CORRECTED_AND_VERIFIED"))
        s[arm] = {"entities": n, "verified_pass": ok, "pass_rate": ok / n if n else 0.0, "status_counts": dict(c),
                  "credits": sum(rep.credits for _, rep in items), "records": len(items),
                  "mismatch_codes": dict(Counter(code for x in rows if x["status"] in ("MISMATCH", "UNRESOLVED") for code in x.get("codes", [])))}
    return s


def bootstrap_diff(a_rows: list, b_rows: list, seed: int = 0, iters: int = 2000) -> dict:
    """Paired by record: per-record pass-rate difference mean and 95% percentile bootstrap CI."""
    by = defaultdict(lambda: [0, 0, 0, 0])
    for x in a_rows:
        by[x["rec"]][0] += x["status"] in ("VERIFIED", "CORRECTED_AND_VERIFIED")
        by[x["rec"]][1] += 1
    for x in b_rows:
        by[x["rec"]][2] += x["status"] in ("VERIFIED", "CORRECTED_AND_VERIFIED")
        by[x["rec"]][3] += 1
    recs = list(by)
    rng = random.Random(seed)

    def stat(sample):
        pa = sum(by[r][0] for r in sample) / max(1, sum(by[r][1] for r in sample))
        pb = sum(by[r][2] for r in sample) / max(1, sum(by[r][3] for r in sample))
        return pb - pa
    base = stat(recs)
    boots = sorted(stat([rng.choice(recs) for _ in recs]) for _ in range(iters))
    return {"diff": base, "ci95": (boots[int(0.025 * iters)], boots[int(0.975 * iters)]), "n_records": len(recs)}


def audit_sheet(arm_reports: dict, out_dir: str, n: int, seed: int = 0) -> tuple:
    """Blinded audit: the sheet shows only a masked id, the clip and the entity type/label (never the expected value, arm or status).
    The reviewer types the value they hear; the key file stays separate."""
    rng = random.Random(seed)
    pool = []
    for arm, items in arm_reports.items():
        for r, rep in items:
            for o in rep.outcomes:
                if o.best < 0:
                    continue
                a = o.attempts[o.best]
                for res in o.final:
                    e = next((x for x in rep.document.entities if x.id == res.entity_id), None)
                    if e is None or e.type in (EntityType.NAME, EntityType.ABBREV) or e.canonical is None:
                        continue
                    pool.append((arm, r.id, o.chunk_id, a.n, e, res))
    rng.shuffle(pool)
    os.makedirs(out_dir, exist_ok=True)
    sheet, key = [], []
    for i, (arm, rid, cid, an, e, res) in enumerate(pool[:n]):
        mid = f"AUD{rng.randrange(10**6):06d}"
        clip = os.path.join(out_dir, f"{mid}.wav")
        o = next(o for (a_, items) in arm_reports.items() if a_ == arm for (r, rep) in items if r.id == rid for o in rep.outcomes if o.chunk_id == cid)
        with open(clip, "wb") as f:
            f.write(o.attempts[o.best].audio)
        sheet.append({"masked_id": mid, "clip": os.path.basename(clip), "entity_label": e.role.replace("_", " "), "entity_type": e.type.value, "heard_value": ""})
        key.append({"masked_id": mid, "arm": arm, "record": rid, "chunk": cid, "entity_id": e.id, "expected": canonical_json(e.canonical), "verifier_status": res.status.value})
    with open(os.path.join(out_dir, "audit_sheet.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["masked_id", "clip", "entity_label", "entity_type", "heard_value"])
        w.writeheader()
        w.writerows(sheet)
    kp = os.path.join(out_dir, "audit_key.json")
    with open(kp, "w", encoding="utf-8") as f:
        json.dump(key, f, indent=1)
    return os.path.join(out_dir, "audit_sheet.csv"), kp


# ===== gr_demo (1/3) =====
"""One-call notebook entry points: offline self-test, verifier controls, contest-passage coverage and live runs, dev benchmark, findings reproduction, sealed-hash check."""

import dataclasses
import hashlib
import json
import os


INR_CFG = DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")
FINDING_INPUTS = {
    "F1 Indian grouping": "Opening balance: \u20b91,13,498.33\nClosing balance: \u20b952,27,374",
    "F2 Dr/Cr": "Debit: \u20b91,000 Dr\nCredit: \u20b944,700 Cr",
    "F3 day-first date": "Issue Date: 01/08/2027\nDue Date: 11/08/2026",
}


def controls(n: int = 10) -> dict:
    """Zero-credit logic check on the verbalized text. Detection near 100% is expected; it does not measure STT robustness."""
    vc = verifier_controls(generate("dev", n, 1001), 0)
    print("clean entities:", vc["clean_total"], "false alarms:", vc["clean_false_alarms"], "collateral flags:", vc["collateral_flags"])
    for k, v in sorted(vc["detection"].items()):
        print(f"  {k:<16} {v['detected']}/{v['total']}")
    return vc


def release_audio(rep) -> None:
    """Drop audio bytes from a finished report (every clip is already saved under its run_dir) so that one Save & Run All
    session does not accumulate audio from every live section."""
    import gc
    rep.audio = b""
    for o in rep.outcomes:
        o.audio = b""
        for a in o.attempts:
            a.audio = b""
    gc.collect()


def bench(client, n: int = 3, phase: str = "dev", arms=("A", "C", "D"), run_dir: str = "artifacts/bench") -> dict:
    """Live arms on the first n dev records. A raw text, C verbalized (verify only), D verbalized + targeted repair."""
    recs = generate("dev", 60, 1001)[:n]
    before = client.credits().get("remaining_credits")
    out = run_arms(recs, client, phase, run_dir, arms=arms)
    after = client.credits().get("remaining_credits")
    summ = summarize(out)
    print(f"{'arm':<8} {'entities':>8} {'verified':>9} {'pass':>7} {'credits':>8}")
    for a, v in summ.items():
        print(f"{a:<8} {v['entities']:>8} {v['verified_pass']:>9} {v['pass_rate']:>7.1%} {v['credits']:>8}")
        print("         statuses:", v["status_counts"], "codes:", v["mismatch_codes"])
    rows = {a: [x for r, rep in items for x in entity_outcomes(r, rep)] for a, items in out.items()}
    if "A" in rows and "C" in rows:
        print("A -> C paired bootstrap:", bootstrap_diff(rows["A"], rows["C"]))
    print("account credits before/after:", before, after)
    print("NOTE: verifier-estimated statuses, not human-confirmed; small n.")
    for items in out.values():
        for _r, rep in items:
            release_audio(rep)
    return out


def findings(client, phase: str = "scratch", path: str = "runs/findings.json") -> list:
    """Speak each finding input exactly as written (default Gradium settings), transcribe, verify, print session IDs."""
    found = []
    for name, doc_text in FINDING_INPUTS.items():
        tag = name.split()[0]
        r = read_document(doc_text, INR_CFG, client=client, phase=phase, verify=True, repair=False, verbalize_text=False,
                          run_dir=f"artifacts/findings/{tag}")
        att = r.outcomes[0].attempts[0]
        ents = [(e.role, fmt(e.canonical), r.results[e.id].status.value, r.results[e.id].codes, [fmt(o) for o in r.results[e.id].observed])
                for e in r.document.entities]
        found.append({"finding": name, "input": doc_text, "spoken_text": att.text, "stt_transcript": att.transcript,
                      "tts_session": att.tts_session, "stt_session": att.stt_session, "entities": ents})
        print("=" * 70)
        print(name)
        print("input      :", doc_text.replace("\n", " | "))
        print("STT heard  :", att.transcript)
        print("sessions   : tts", att.tts_session, "| stt", att.stt_session)
        for role, exp, st, codes, obs in ents:
            print(f"  {role:<18} expected {exp:<22} heard {obs} -> {st} {codes}")
        _play(att.audio, name, f"artifacts/audio/{tag}.wav")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(found, f, ensure_ascii=False, indent=1, default=str)
    print("saved", path)
    return found


def sealed_check(expected_prefix: str = "e750219e6eaf750a") -> bool:
    """Regenerates the sealed split from its seed and compares only its hash; contents are never printed or used."""
    h = hashlib.sha256(to_jsonl(generate("test", 60, 3003)).encode("utf-8")).hexdigest()
    print("sealed test hash prefix:", h[:16], "| expected", expected_prefix, "| match:", h.startswith(expected_prefix))
    return h.startswith(expected_prefix)


DEMO_DOC = """Invoice No: INV-2026-00457
Issue Date: 14/09/2026
Invoice total: \u20b912,50,000
Amount paid: \u20b910,000
Amount due: \u20b912,40,000
Interest rate: 8.75%
Account No: 001234
Bill To: Priyanka Venkataraman"""
PASSAGE_CFG = DocumentConfig(date_order="MDY", default_currency="USD")


def _clean_roundtrip(text: str, cfg: DocumentConfig) -> list:
    doc = extract(text, cfg)
    eng = RepairEngine(None, cfg)
    out = []
    for ch in plan_chunks(doc):
        sp = [e for e in ch.entities if e.canonical is not None and e.interp != Interp.AMBIGUOUS]
        spoken = render_chunk(ch, {e.id: verbalize(e, None, cfg) for e in sp}, doc.text)
        res, _ = eng._verify(ch, spoken)
        out += [r.status.value for e, r in zip(ch.entities, res) if e in sp]
    return out


class _FaultVoice:
    """MOCK voice for the offline self-test only. It never calls Gradium and its audio is a synthetic tone."""

    def __init__(self, mode):
        self.mode = mode

    def can_afford(self, text):
        return True

    def speak(self, text, *, tag, temp):
        if self.mode == "raise":
            raise RuntimeError("injected upstream failure")
        return {"audio": tone_wav(0.1), "transcript": {"none": None, "empty": ""}[self.mode], "tts_session": "mock", "stt_session": "mock",
                "credits": 0, "tts_latency": 0.0, "stt_latency": 0.0}


# ===== gr_demo (2/3) =====
def selftest() -> dict:
    """Offline regression checks (zero credits, no Gradium call). Each case encodes a defect found by a public benchmark."""
    usd = DocumentConfig(default_currency="USD")
    inr = DocumentConfig(date_order="DMY", number_style="INDIAN", default_currency="INR")

    def ents(text, cfg=None):
        return [(e.type, e.surface, e.interp) for e in extract(text, cfg or DocumentConfig()).entities]

    def fault(mode):
        doc = extract("Invoice total: \u20b915,000\nAmount paid: \u20b910,000", inr)
        out = RepairEngine(_FaultVoice(mode), inr, RunConfig()).run(plan_chunks(doc)[0], doc.text)
        return bool(out.final) and all(r.status not in (Status.VERIFIED, Status.CORRECTED_AND_VERIFIED) for r in out.final)

    cases = {
        "decimal comma is never read as its fraction": lambda: [e[2] for e in ents("Bezahlt: 19,99 \u20ac.", usd)] == [Interp.AMBIGUOUS],
        "currency code inside a word is not a currency": lambda: ents("Le conteneur 2210 4487 est au port.") == [],
        "'TOTAL QTY' is not an invoice total": lambda: not any(e.role == "invoice_total" for e in extract("TOTAL QTY : 8", usd).entities),
        "short amount with Cr is not silently a credit": lambda: [e[2] for e in ents("\u20b92 Cr", inr)] == [Interp.AMBIGUOUS],
        "version number is not a date": lambda: ents("Kernel 6.5.0-14 is installed.") == [],
        "grouped digits after an id label stay together": lambda: [e[1] for e in ents("Order 1183 492 matches.")] == ["1183 492"],
        "half a range is not silently verified": lambda: [e[2] for e in ents("The price is in the 40-60 euro range.")] == [Interp.AMBIGUOUS],
        "A$ and C$ carry their own currency": lambda: [e.canonical.currency for e in extract("A$10.00 and C$20.00", DocumentConfig()).entities] == ["AUD", "CAD"],
        "Indian grouping clean round trip": lambda: set(_clean_roundtrip("Opening balance: \u20b91,13,498.33\nClosing balance: \u20b952,27,374", inr)) == {"VERIFIED"},
        "24-hour time clean round trip": lambda: set(_clean_roundtrip("The last bus is at 23:50.", DocumentConfig())) == {"VERIFIED"},
        "invoice table clean round trip": lambda: set(_clean_roundtrip("Description    Qty    Unit Price    Amount\nBolt    2    3.00    6.00\n\nSubtotal    $6.00", usd)) == {"VERIFIED"},
        "spoken word time after a cue": lambda: [(o.values[0].hour, o.values[0].minute) for o in parse_spoken("meet at seven oh four") if o.type == EntityType.TIME] == [(7, 4)],
        "comma after a decimal amount keeps the decimals": lambda: [o.values[0].scale for o in parse_spoken("came to $1,814,342.28, including tax.") if o.type == EntityType.MONEY] == [2],
        "single wrong digit is never VERIFIED": lambda: "VERIFIED" not in _verify_against("Amount due: \u20b91,23,456", "Amount due: \u20b91,23,457", inr),
        "bare numbers and operators are checked (75% of 200 = 150)": lambda: [e[1] for e in ents("75% of 200 = 150", usd)] == ["75%", "200", "=", "150"],
        "garbled operand is caught ('two fifty' for 200 = 150)": lambda: "MISMATCH" in _heard("75% of 200 = 150.", "seventy five percent of two fifty.", usd),
        "dropped 'minus' is caught": lambda: "MISMATCH" in _heard("148 - 10 = 138.", "one hundred forty eight ten equals one hundred thirty eight.", usd),
        "dropped decimal point is caught": lambda: _heard("Reading: 935.490912 at noon.", "Reading: 935490912 at noon.", usd) == ["MISMATCH"],
        "'fourteen ninety five dollars' is never a silent pass": lambda: _heard("Sold for $1,495.", "sold for fourteen ninety five dollars", usd) == ["NEEDS_HUMAN_REVIEW"],
        "STT digit-run time '1430' after a cue": lambda: _heard("Lands at 14:30.", "lands at 1430", usd) == ["VERIFIED"],
        "phone read in pairs": lambda: _heard("Call (503) 804-3624.", "call five zero three eight zero four thirty six twenty four", usd) == ["VERIFIED"],
        "transcript None is contained": lambda: fault("none"),
        "empty transcript is never a pass": lambda: fault("empty"),
        "voice exception is contained": lambda: fault("raise"),
    }
    results = {}
    for name, fn in cases.items():
        try:
            results[name] = bool(fn())
        except Exception as exc:
            results[name] = False
            print("  ERROR", name, type(exc).__name__, exc)
    for name, ok in results.items():
        print(("PASS " if ok else "FAIL ") + name)
    print(f"{sum(results.values())}/{len(results)} offline self-test cases passed (voice used in fault cases is a labelled mock).")
    return results


def _heard(written: str, transcript: str, cfg: DocumentConfig) -> list:
    """Statuses for a written text judged against a fixed transcript (taken from public third-party STT output)."""
    chunks = plan_chunks(extract(written, cfg))
    ents = [e for c in chunks for e in c.entities]
    res, _ = RepairEngine(None, cfg)._verify(dataclasses.replace(chunks[0], entities=ents), transcript)
    return [r.status.value for r in res]


def _verify_against(written: str, spoken_source: str, cfg: DocumentConfig) -> list:
    base, alt = extract(written, cfg), extract(spoken_source, cfg)
    ch_b, ch_a = plan_chunks(base)[0], plan_chunks(alt)[0]
    spoken = render_chunk(ch_a, {e.id: verbalize(e, None, cfg) for e in ch_a.entities}, alt.text)
    res, _ = RepairEngine(None, cfg)._verify(ch_b, spoken)
    return [r.status.value for r in res]


def load_contest_files(passages: str = "passages.jsonl", conversations: str = "conversations.jsonl"):
    with open(passages, encoding="utf-8") as f:
        p = [json.loads(line) for line in f]
    with open(conversations, encoding="utf-8") as f:
        c = [json.loads(line) for line in f]
    print(len(p), "passages,", len(c), "conversations")
    return p, c


def passage_coverage(passages: list, cfg: DocumentConfig = None) -> list:
    """Zero-credit: what the extractor recognises in each passage and which digit tokens it does NOT check."""
    cfg = cfg or PASSAGE_CFG
    rows = []
    for p in passages:
        doc = extract(p["text"], cfg)
        rows.append((p["id"], len(doc.entities), sum(1 for e in doc.entities if e.interp == Interp.AMBIGUOUS), len(uncovered_tokens(doc))))
    print(f"{'passage':<14}{'entities':>9}{'abstained':>10}{'not checked':>12}")
    for r in rows:
        print(f"{r[0]:<14}{r[1]:>9}{r[2]:>10}{r[3]:>12}")
    print("passages:", len(rows), "| with no supported entity:", sum(1 for r in rows if r[1] == 0), "| entities:", sum(r[1] for r in rows),
          "| digit tokens not checked:", sum(r[3] for r in rows))
    return rows


# ===== gr_demo (3/3) =====
def summarize_report(label: str, rep) -> None:
    print("=====", label, rep.counts(), "critical_ok", rep.all_critical_pass(), "credits", rep.credits, "not_checked", len(uncovered_tokens(rep.document)))
    for e in rep.document.entities:
        x = rep.results.get(e.id)
        print("  ", e.role, "|", e.surface, "->", x.status.value if x else None, x.codes if x else "", [fmt(o) for o in (x.observed if x else [])])
    for o in rep.outcomes:
        for a in o.attempts:
            print("  chunk", o.chunk_id, "att", a.n, "selected", a.selected, "tts", a.tts_session, "stt", a.stt_session, "|", a.transcript[:300])


def run_passages(client, passages: list, ids=("bk-001", "mixed-001", "inv-001", "inv-002"), phase: str = "scratch", cfg: DocumentConfig = None) -> dict:
    """Live: read the chosen contest passages with verification and bounded repair."""
    cfg = cfg or PASSAGE_CFG
    out = {}
    for p in passages:
        if p["id"] in ids:
            out[p["id"]] = read_document(p["text"], cfg, client=client, phase=phase, verify=True, repair=True, run_dir="artifacts/passages/" + p["id"])
            summarize_report(p["id"], out[p["id"]])
            release_audio(out[p["id"]])
    return out
