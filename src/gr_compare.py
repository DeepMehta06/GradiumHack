"""Typed comparison of an expected canonical value against one observed value. Returns mismatch codes ([] means equal)."""
from __future__ import annotations

from decimal import Decimal

from gr_core import DateV, Direction, Ident, Money, Name, Number, Percent, TimeV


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
