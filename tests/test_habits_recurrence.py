from datetime import date, timedelta

from morrow.core import habits, recurrence
from morrow.core.models import Habit

TODAY = date(2026, 12, 9)  # Wednesday


def days(*offsets):
    return {TODAY - timedelta(days=o) for o in offsets}


def test_daily_streak_today_does_not_break():
    h = Habit(1, "h", "#fff", start_date=TODAY - timedelta(days=30))
    stats = habits.compute(h, days(1, 2, 3), TODAY)
    assert stats.current_streak == 3
    stats = habits.compute(h, days(0, 1, 2, 3), TODAY)
    assert stats.current_streak == 4 and stats.done_today


def test_daily_streak_breaks_on_missed_day():
    h = Habit(1, "h", "#fff", start_date=TODAY - timedelta(days=30))
    stats = habits.compute(h, days(1, 2, 4, 5, 6, 7), TODAY)
    assert stats.current_streak == 2
    assert stats.best_streak == 4


def test_weekday_schedule_skips_unscheduled_days():
    # Weekdays only (Mon-Fri). Today is Wednesday; checks Mon, Tue and the previous Fri.
    h = Habit(1, "h", "#fff", weekdays=0b0011111, start_date=TODAY - timedelta(days=30))
    stats = habits.compute(h, days(1, 2, 5), TODAY)
    assert stats.current_streak == 3


def test_weekly_target_streak():
    h = Habit(1, "h", "#fff", cadence="weekly", weekly_target=2, start_date=TODAY - timedelta(days=60))
    # This week (Mon Dec 7 - Sun Dec 13): one check so far (not yet met) -> doesn't break.
    checks = days(0) | {date(2026, 11, 30), date(2026, 12, 2)} | {date(2026, 11, 24), date(2026, 11, 26)}
    stats = habits.compute(h, checks, TODAY)
    assert stats.current_streak == 2 and stats.week_count == 1
    checks |= days(1)
    assert habits.compute(h, checks, TODAY).current_streak == 3


def test_consistency():
    h = Habit(1, "h", "#fff", start_date=TODAY - timedelta(days=9))
    stats = habits.compute(h, days(*range(1, 6)), TODAY)
    # 9 past scheduled days since start (today not counted until checked), 5 hits
    assert abs(stats.consistency - 5 / 9) < 1e-9


def test_schedule_label():
    assert habits.schedule_label(Habit(1, "h", "#fff")) == "Every day"
    assert habits.schedule_label(Habit(1, "h", "#fff", weekdays=0b0011111)) == "Weekdays"
    assert habits.schedule_label(Habit(1, "h", "#fff", cadence="weekly", weekly_target=3)) == "3× a week"


def test_recurrence_next_occurrence():
    assert recurrence.next_occurrence(TODAY, "daily", 1, TODAY) == TODAY + timedelta(days=1)
    # overdue weekly task jumps to the next date in its series after today
    assert recurrence.next_occurrence(date(2026, 11, 30), "weekly", 1, TODAY) == date(2026, 12, 14)
    # month-end anchors are kept where possible
    assert recurrence.next_occurrence(date(2026, 1, 31), "monthly", 1, date(2026, 1, 31)) == date(2026, 2, 28)
    assert recurrence.next_occurrence(date(2026, 1, 31), "monthly", 1, date(2026, 3, 1)) == date(2026, 3, 31)
    # weekdays skip the weekend
    assert recurrence.next_occurrence(date(2026, 12, 11), "weekdays", 1, date(2026, 12, 11)) == date(2026, 12, 14)
    assert recurrence.describe("weekly", 1, TODAY) == "Every Wednesday"
    assert recurrence.describe("daily", 3) == "Every 3 days"
