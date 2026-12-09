"""Productivity analytics. Pure functions over a SQLite connection.

Designed to run on a worker thread with its own read-only connection so the UI
never waits on aggregation.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from . import habits as habit_logic
from .dates import (MONTH_SHORT, WEEKDAY_NAMES, WEEKDAY_SHORT, add_months, format_duration, hour_label,
                    iso, month_day, parse_date, week_start)
from .models import Habit

RANGES = {
    "week": "Last 7 days",
    "month": "Last 30 days",
    "quarter": "Last 12 weeks",
    "year": "Last 12 months",
}


@dataclass(slots=True)
class Bucket:
    label: str
    start: date
    end: date
    focus_seconds: int = 0
    tasks_done: int = 0

    @property
    def tooltip_title(self) -> str:
        if self.start == self.end:
            return f"{WEEKDAY_SHORT[self.start.weekday()]}, {month_day(self.start)}"
        if self.start.day == 1 and (self.end + timedelta(days=1)).day == 1:
            return f"{MONTH_SHORT[self.start.month - 1]} {self.start.year}"
        return f"{month_day(self.start)} – {month_day(self.end)}"


@dataclass(slots=True)
class ProjectShare:
    name: str
    color: str
    seconds: int
    share: float


@dataclass(slots=True)
class HabitRate:
    name: str
    color: str
    rate: float


@dataclass
class Insights:
    range_key: str
    start: date
    end: date
    granularity: str
    buckets: list[Bucket] = field(default_factory=list)
    total_focus: int = 0
    prev_total_focus: int = 0
    sessions: int = 0
    avg_session: int = 0
    tasks_done: int = 0
    prev_tasks_done: int = 0
    days: int = 0
    active_days: int = 0
    daily_avg: int = 0
    goal_minutes: int = 0
    goal_days: int = 0
    by_project: list[ProjectShare] = field(default_factory=list)
    heatmap: list[list[int]] = field(default_factory=list)
    heatmap_rows: list[str] = field(default_factory=list)
    habits: list[HabitRate] = field(default_factory=list)
    habit_overall: float | None = None
    focus_streak: int = 0
    best_focus_streak: int = 0
    highlights: list[str] = field(default_factory=list)

    @property
    def has_data(self) -> bool:
        return self.total_focus > 0 or self.tasks_done > 0 or bool(self.habits)


def date_range(range_key: str, today: date, first_weekday: int = 0) -> tuple[date, date, str]:
    if range_key == "month":
        return today - timedelta(days=29), today, "day"
    if range_key == "quarter":
        return week_start(today, first_weekday) - timedelta(weeks=11), today, "week"
    if range_key == "year":
        return add_months(today.replace(day=1), -11), today, "month"
    return today - timedelta(days=6), today, "day"


def _buckets(start: date, end: date, granularity: str, first_weekday: int) -> list[Bucket]:
    out: list[Bucket] = []
    if granularity == "day":
        d = start
        span = (end - start).days + 1
        while d <= end:
            label = WEEKDAY_SHORT[d.weekday()] if span <= 7 else str(d.day)
            out.append(Bucket(label, d, d))
            d += timedelta(days=1)
    elif granularity == "week":
        d = week_start(start, first_weekday)
        while d <= end:
            out.append(Bucket(month_day(d), d, min(end, d + timedelta(days=6))))
            d += timedelta(days=7)
    else:
        d = start.replace(day=1)
        while d <= end:
            nxt = add_months(d, 1)
            out.append(Bucket(MONTH_SHORT[d.month - 1], d, min(end, nxt - timedelta(days=1))))
            d = nxt
    return out


def _bucket_index(buckets: list[Bucket], granularity: str, first_weekday: int):
    if granularity == "day":
        lookup = {b.start: i for i, b in enumerate(buckets)}
        return lambda d: lookup.get(d)
    if granularity == "week":
        lookup = {b.start: i for i, b in enumerate(buckets)}
        return lambda d: lookup.get(week_start(d, first_weekday))
    lookup = {(b.start.year, b.start.month): i for i, b in enumerate(buckets)}
    return lambda d: lookup.get((d.year, d.month))


def _streaks(days: set[date], today: date) -> tuple[int, int]:
    current = 0
    d = today if today in days else today - timedelta(days=1)
    while d in days:
        current += 1
        d -= timedelta(days=1)
    best = run = 0
    prev = None
    for d in sorted(days):
        run = run + 1 if prev is not None and (d - prev).days == 1 else 1
        best = max(best, run)
        prev = d
    return current, max(best, current)


def compute(conn: sqlite3.Connection, range_key: str, today: date, first_weekday: int = 0,
            daily_goal_minutes: int = 240) -> Insights:
    start, end, granularity = date_range(range_key, today, first_weekday)
    ins = Insights(range_key=range_key, start=start, end=end, granularity=granularity)
    ins.buckets = _buckets(start, end, granularity, first_weekday)
    index_of = _bucket_index(ins.buckets, granularity, first_weekday)
    ins.days = (end - start).days + 1
    ins.goal_minutes = daily_goal_minutes
    lo, hi = iso(start), iso(end + timedelta(days=1))

    # ---- focus sessions
    order = [(first_weekday + i) % 7 for i in range(7)]
    row_of = {wd: i for i, wd in enumerate(order)}
    ins.heatmap = [[0] * 24 for _ in range(7)]
    ins.heatmap_rows = [WEEKDAY_SHORT[wd] for wd in order]
    per_day: dict[date, int] = {}
    per_project: dict[int | None, list] = {}
    rows = conn.execute(
        "SELECT s.started_at, s.seconds, s.project_id, p.name, p.color FROM focus_sessions s "
        "LEFT JOIN projects p ON p.id = s.project_id WHERE s.started_at >= ? AND s.started_at < ?",
        (lo, hi)).fetchall()
    for started_at, seconds, project_id, pname, pcolor in rows:
        try:
            t = datetime.fromisoformat(started_at)
        except (TypeError, ValueError):
            continue
        seconds = int(seconds)
        d = t.date()
        per_day[d] = per_day.get(d, 0) + seconds
        idx = index_of(d)
        if idx is not None:
            ins.buckets[idx].focus_seconds += seconds
        entry = per_project.setdefault(project_id, [pname, pcolor, 0])
        entry[2] += seconds
        remaining = seconds
        cursor = t
        guard = 0
        while remaining > 0 and guard < 48:
            hour_end = cursor.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
            chunk = min(remaining, int((hour_end - cursor).total_seconds()) or 3600)
            ins.heatmap[row_of[cursor.weekday()]][cursor.hour] += chunk
            remaining -= chunk
            cursor = hour_end
            guard += 1
    ins.sessions = len(rows)
    ins.total_focus = sum(per_day.values())
    ins.avg_session = ins.total_focus // ins.sessions if ins.sessions else 0
    ins.active_days = sum(1 for v in per_day.values() if v >= 60)
    ins.daily_avg = ins.total_focus // ins.days if ins.days else 0
    goal_seconds = daily_goal_minutes * 60
    ins.goal_days = sum(1 for v in per_day.values() if v >= goal_seconds)

    total = ins.total_focus or 1
    shares = []
    for project_id, (name, color, secs) in per_project.items():
        shares.append(ProjectShare(name or "No project", color or "#5C5F6B", secs, secs / total))
    shares.sort(key=lambda s: s.seconds, reverse=True)
    if len(shares) > 7:
        rest = shares[6:]
        other = sum(s.seconds for s in rest)
        shares = shares[:6] + [ProjectShare("Other projects", "#5C5F6B", other, other / total)]
    ins.by_project = shares

    length = ins.days
    p_lo, p_hi = iso(start - timedelta(days=length)), lo
    ins.prev_total_focus = int(conn.execute(
        "SELECT COALESCE(SUM(seconds), 0) FROM focus_sessions WHERE started_at >= ? AND started_at < ?",
        (p_lo, p_hi)).fetchone()[0])

    # ---- tasks
    for d_str, n in conn.execute(
            "SELECT substr(completed_at, 1, 10) AS d, COUNT(*) FROM tasks WHERE done = 1 AND deleted_at IS NULL "
            "AND completed_at >= ? AND completed_at < ? GROUP BY d", (lo, hi)):
        d = parse_date(d_str)
        if d is None:
            continue
        ins.tasks_done += n
        idx = index_of(d)
        if idx is not None:
            ins.buckets[idx].tasks_done += n
    ins.prev_tasks_done = int(conn.execute(
        "SELECT COUNT(*) FROM tasks WHERE done = 1 AND deleted_at IS NULL AND completed_at >= ? "
        "AND completed_at < ?", (p_lo, p_hi)).fetchone()[0])

    # ---- focus streaks
    days_with_focus = {parse_date(r[0]) for r in conn.execute(
        "SELECT substr(started_at, 1, 10) FROM focus_sessions WHERE started_at >= ? "
        "GROUP BY substr(started_at, 1, 10) HAVING SUM(seconds) >= 60",
        (iso(today - timedelta(days=730)),))}
    days_with_focus.discard(None)
    ins.focus_streak, ins.best_focus_streak = _streaks(days_with_focus, today)

    # ---- habits
    habit_rows = conn.execute("SELECT * FROM habits WHERE archived = 0 ORDER BY sort_order, id").fetchall()
    checks: dict[int, set[date]] = {}
    for hid, d_str in conn.execute("SELECT habit_id, day FROM habit_checks WHERE day >= ? AND day <= ?",
                                   (iso(start - timedelta(days=7)), iso(end))):
        d = parse_date(d_str)
        if d:
            checks.setdefault(hid, set()).add(d)
    rates = []
    for r in habit_rows:
        h = Habit(id=r["id"], name=r["name"], color=r["color"], cadence=r["cadence"], weekdays=r["weekdays"],
                  weekly_target=r["weekly_target"], start_date=parse_date(r["start_date"]))
        rate = habit_logic.consistency_in_range(h, checks.get(h.id, set()), start, end, today, first_weekday)
        if rate is not None:
            rates.append(HabitRate(h.name, h.color, rate))
    ins.habits = rates
    ins.habit_overall = sum(r.rate for r in rates) / len(rates) if rates else None

    ins.highlights = _highlights(ins, per_day, today)
    return ins


def _pct_change(cur: float, prev: float) -> float | None:
    if prev <= 0:
        return None
    return (cur - prev) / prev


def _highlights(ins: Insights, per_day: dict[date, int], today: date) -> list[str]:
    out: list[str] = []
    if ins.total_focus >= 3600:
        hours = [sum(ins.heatmap[r][h] for r in range(7)) for h in range(24)]
        best_h = max(range(23), key=lambda h: hours[h] + hours[h + 1])
        out.append(f"Your focus peaks between {hour_label(best_h)} and {hour_label(best_h + 2)}.")
    if ins.total_focus > 0:
        if ins.days <= 7:
            best_day = max(per_day, key=per_day.get)
            out.append(f"Your strongest day was {WEEKDAY_NAMES[best_day.weekday()]} with "
                       f"{format_duration(per_day[best_day])} of focus.")
        else:
            totals = [0] * 7
            occurrences = [0] * 7
            d = ins.start
            while d <= min(ins.end, today):
                occurrences[d.weekday()] += 1
                totals[d.weekday()] += per_day.get(d, 0)
                d += timedelta(days=1)
            avgs = [totals[i] / occurrences[i] if occurrences[i] else 0 for i in range(7)]
            best = max(range(7), key=lambda i: avgs[i])
            if avgs[best] >= 600:
                out.append(f"{WEEKDAY_NAMES[best]}s are your strongest days — "
                           f"{format_duration(avgs[best])} of focus on average.")
    if ins.by_project and ins.by_project[0].share >= 0.25 and ins.by_project[0].name not in (
            "No project", "Other projects") and len(ins.by_project) > 1:
        top = ins.by_project[0]
        out.append(f"{top.name} took {round(top.share * 100)}% of your focus time.")
    change = _pct_change(ins.total_focus, ins.prev_total_focus)
    if change is not None and abs(change) >= 0.1:
        word = "up" if change > 0 else "down"
        out.append(f"Focus time is {word} {abs(round(change * 100))}% compared with the previous period.")
    if ins.total_focus > 0 and ins.days >= 7:
        elapsed = (min(ins.end, today) - ins.start).days + 1
        out.append(f"You reached your daily focus goal on {ins.goal_days} of {elapsed} days.")
    if ins.tasks_done:
        per = ins.tasks_done / max(1, ins.days)
        rate = f"{per:.1f}".rstrip("0").rstrip(".")
        out.append(f"You completed {ins.tasks_done} task{'s' if ins.tasks_done != 1 else ''} "
                   f"— about {rate} per day.")
    return out[:5]
