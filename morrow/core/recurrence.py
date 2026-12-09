"""Repeating tasks.

When a repeating task is completed, Morrow creates its next occurrence: the first
date in the series (anchored on the task's own date) that falls after today.
"""
from __future__ import annotations

from datetime import date, timedelta

from .dates import WEEKDAY_NAMES, add_months

RULES = ("daily", "weekdays", "weekly", "monthly", "yearly")

_LABELS = {
    "daily": ("Every day", "Every {n} days"),
    "weekdays": ("Every weekday", "Every weekday"),
    "weekly": ("Every week", "Every {n} weeks"),
    "monthly": ("Every month", "Every {n} months"),
    "yearly": ("Every year", "Every {n} years"),
}


def is_valid(rule: str | None) -> bool:
    return rule is None or rule in RULES


def advance(d: date, rule: str, interval: int = 1) -> date:
    interval = max(1, int(interval or 1))
    if rule == "daily":
        return d + timedelta(days=interval)
    if rule == "weekdays":
        nxt = d + timedelta(days=1)
        while nxt.weekday() >= 5:
            nxt += timedelta(days=1)
        return nxt
    if rule == "weekly":
        return d + timedelta(weeks=interval)
    if rule == "monthly":
        return add_months(d, interval)
    if rule == "yearly":
        return add_months(d, 12 * interval)
    raise ValueError(f"Unknown repeat rule: {rule}")


def _months_between(base: date, n_months: int, anchor_day: int) -> date:
    """Monthly advance that keeps the original day-of-month where possible."""
    shifted = add_months(base.replace(day=1), n_months)
    import calendar
    last = calendar.monthrange(shifted.year, shifted.month)[1]
    return shifted.replace(day=min(anchor_day, last))


def next_occurrence(base: date, rule: str, interval: int, today: date) -> date:
    """First date in the series after ``today`` (always at least one step after base)."""
    interval = max(1, int(interval or 1))
    if rule in ("monthly", "yearly"):
        step = interval if rule == "monthly" else 12 * interval
        k = 1
        while True:
            candidate = _months_between(base, step * k, base.day)
            if candidate > today:
                return candidate
            k += 1
    nxt = advance(base, rule, interval)
    while nxt <= today:
        nxt = advance(nxt, rule, interval)
    return nxt


def describe(rule: str | None, interval: int = 1, anchor: date | None = None) -> str:
    if not rule:
        return "Does not repeat"
    one, many = _LABELS.get(rule, ("Repeats", "Repeats"))
    interval = max(1, int(interval or 1))
    if rule == "weekly" and anchor is not None and interval == 1:
        return f"Every {WEEKDAY_NAMES[anchor.weekday()]}"
    return one if interval == 1 else many.format(n=interval)
