"""Core types: enums, canonical value classes, entities, results, configuration and hashing.

Money and all financial quantities use Decimal; floats are never used for amounts.
"""
from __future__ import annotations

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
