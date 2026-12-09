"""Habit streaks and consistency.

Two schedule types:
  * daily  - due on selected weekdays. A streak counts consecutive *scheduled* days
             that were checked; unscheduled days neither count nor break it. Today
             never breaks a streak until it is over.
  * weekly - N check-ins per week. A streak counts consecutive weeks that met the
             target; the current week only counts once it is met.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from .dates import week_start as _week_start
from .models import Habit

MAX_SCAN_DAYS = 3650


@dataclass(slots=True)
class HabitStats:
    current_streak: int
    best_streak: int
    consistency: float      # 0..1 over the last 30 days (daily) / 4 weeks (weekly)
    total: int              # total check-ins
    unit: str               # 'day' or 'week'
    week_count: int = 0     # check-ins in the current week (weekly habits)
    done_today: bool = False


def _first_day(habit: Habit, checks: set[date], today: date) -> date:
    first = habit.start_date or today
    if checks:
        first = min(first, min(checks))
    return max(first, today - timedelta(days=MAX_SCAN_DAYS))


def _daily_runs(habit: Habit, checks: set[date], first: date, today: date) -> tuple[int, int]:
    best = run = 0
    d = first
    while d <= today:
        if habit.scheduled_on(d):
            if d in checks:
                run += 1
                best = max(best, run)
            elif d != today:
                run = 0
        d += timedelta(days=1)
    # current streak: walk backwards
    current = 0
    d = today
    if habit.scheduled_on(today) and today not in checks:
        d = today - timedelta(days=1)
    while d >= first:
        if habit.scheduled_on(d):
            if d in checks:
                current += 1
            else:
                break
        d -= timedelta(days=1)
    return current, max(best, current)


def _week_counts(checks: set[date], first_weekday: int) -> dict[date, int]:
    counts: dict[date, int] = {}
    for d in checks:
        ws = _week_start(d, first_weekday)
        counts[ws] = counts.get(ws, 0) + 1
    return counts


def compute(habit: Habit, checks: set[date], today: date, first_weekday: int = 0) -> HabitStats:
    first = _first_day(habit, checks, today)
    if habit.cadence == "weekly":
        target = max(1, habit.weekly_target)
        counts = _week_counts(checks, first_weekday)
        this_week = _week_start(today, first_weekday)
        # current streak
        current = 0
        w = this_week
        if counts.get(w, 0) < target:
            w -= timedelta(days=7)
        while w >= _week_start(first, first_weekday):
            if counts.get(w, 0) >= target:
                current += 1
                w -= timedelta(days=7)
            else:
                break
        # best streak
        best = run = 0
        w = _week_start(first, first_weekday)
        while w <= this_week:
            if counts.get(w, 0) >= target:
                run += 1
                best = max(best, run)
            elif w != this_week:
                run = 0
            w += timedelta(days=7)
        # consistency: last 4 full weeks + current week if already met
        weeks = [this_week - timedelta(days=7 * k) for k in range(1, 5)]
        weeks = [w for w in weeks if w + timedelta(days=6) >= first]
        if counts.get(this_week, 0) >= target:
            weeks.append(this_week)
        consistency = (sum(min(1.0, counts.get(w, 0) / target) for w in weeks) / len(weeks)) if weeks else (
            min(1.0, counts.get(this_week, 0) / target))
        return HabitStats(current, max(best, current), consistency, len(checks), "week",
                          week_count=counts.get(this_week, 0), done_today=today in checks)

    current, best = _daily_runs(habit, checks, first, today)
    consistency = daily_consistency(habit, checks, max(first, today - timedelta(days=29)), today, today)
    return HabitStats(current, best, consistency, len(checks), "day", done_today=today in checks)


def daily_consistency(habit: Habit, checks: set[date], start: date, end: date, today: date) -> float:
    """Checked scheduled days / scheduled days in [start, end]; today counts only once checked."""
    scheduled = hit = 0
    d = start
    while d <= end:
        if habit.scheduled_on(d):
            if d in checks:
                scheduled += 1
                hit += 1
            elif d < today:
                scheduled += 1
        d += timedelta(days=1)
    return hit / scheduled if scheduled else 0.0


def consistency_in_range(habit: Habit, checks: set[date], start: date, end: date, today: date,
                         first_weekday: int = 0) -> float | None:
    """Consistency for analytics ranges; None if the habit didn't exist in the range."""
    begin = max(start, habit.start_date or start)
    if checks:
        begin = min(begin, max(start, min(checks)))
    end = min(end, today)
    if begin > end:
        return None
    if habit.cadence == "weekly":
        target = max(1, habit.weekly_target)
        counts = _week_counts({d for d in checks if begin <= d <= end}, first_weekday)
        w = _week_start(begin, first_weekday)
        ratios = []
        this_week = _week_start(today, first_weekday)
        while w <= end:
            c = counts.get(w, 0)
            if w == this_week and c < target:
                w += timedelta(days=7)
                continue
            ratios.append(min(1.0, c / target))
            w += timedelta(days=7)
        return sum(ratios) / len(ratios) if ratios else None
    return daily_consistency(habit, checks, begin, end, today)


def is_due_today(habit: Habit, stats: HabitStats, today: date) -> bool:
    if habit.cadence == "weekly":
        return stats.week_count < habit.weekly_target or stats.done_today
    return habit.scheduled_on(today)


def schedule_label(habit: Habit) -> str:
    if habit.cadence == "weekly":
        n = habit.weekly_target
        return "Once a week" if n == 1 else f"{n}× a week"
    mask = habit.weekdays
    if mask == 127:
        return "Every day"
    if mask == 0b0011111:
        return "Weekdays"
    if mask == 0b1100000:
        return "Weekends"
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    return ", ".join(n for i, n in enumerate(names) if mask & (1 << i))
