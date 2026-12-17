"""Field-aware alignment of expected entities to answer-blind observed entities, plus the per-entity status engine.

Binding is decided by label affinity and position. Value equality is a small capped tie-breaker and never makes a pass
on its own: a pass requires a binding that was established independently of the value and a typed comparison with no codes.
"""
from __future__ import annotations

import difflib
import re
from decimal import Decimal
from dataclasses import dataclass, field
from typing import Optional

from gr_compare import compare
from gr_core import (Binding, DateV, Entity, EntityResult, EntityType, Ident, Interp, Number, ObservedEntity, RunConfig, TimeV,
                     Status)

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
