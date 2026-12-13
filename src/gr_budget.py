"""Credit ledger and budget guard.

Every billable call (TTS, STT, dictionary-assisted TTS) must pass BudgetGuard.authorize() before it is sent.
Failed requests that may have been billed (timeouts, 5xx, mid-stream errors) are counted conservatively.
"""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass, field, asdict
from typing import Optional

from gr_core import BudgetExceeded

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
