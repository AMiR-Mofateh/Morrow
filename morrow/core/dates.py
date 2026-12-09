"""Date/time helpers. Dates are stored as ISO strings in local time."""
from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta

WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WEEKDAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August",
               "September", "October", "November", "December"]
MONTH_SHORT = [m[:3] for m in MONTH_NAMES]


def today() -> date:
    return date.today()


def now() -> datetime:
    return datetime.now().replace(microsecond=0)


def iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def iso_dt(dt: datetime | None) -> str | None:
    return dt.replace(microsecond=0).isoformat(timespec="seconds") if dt else None


def parse_date(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def parse_dt(value) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


def week_start(d: date, first_weekday: int = 0) -> date:
    """First day of the week containing ``d`` (first_weekday: 0=Mon ... 6=Sun)."""
    return d - timedelta(days=(d.weekday() - first_weekday) % 7)


def add_months(d: date, months: int) -> date:
    idx = d.month - 1 + months
    year, month = d.year + idx // 12, idx % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def next_weekday(d: date, weekday: int, include_today: bool = False) -> date:
    delta = (weekday - d.weekday()) % 7
    if delta == 0 and not include_today:
        delta = 7
    return d + timedelta(days=delta)


def this_weekend(d: date) -> date:
    """Upcoming Saturday (today if it is Saturday)."""
    return next_weekday(d, 5, include_today=True)


def next_week(d: date, first_weekday: int = 0) -> date:
    return week_start(d, first_weekday) + timedelta(days=7)


def month_day(d: date) -> str:
    return f"{MONTH_SHORT[d.month - 1]} {d.day}"


def short_date(d: date, ref: date | None = None) -> str:
    ref = ref or today()
    text = f"{WEEKDAY_SHORT[d.weekday()]}, {month_day(d)}"
    return text if d.year == ref.year else f"{text}, {d.year}"


def long_date(d: date) -> str:
    return f"{WEEKDAY_NAMES[d.weekday()]}, {MONTH_NAMES[d.month - 1]} {d.day}"


def humanize_date(d: date | None, ref: date | None = None) -> str:
    if d is None:
        return ""
    ref = ref or today()
    delta = (d - ref).days
    if delta == 0:
        return "Today"
    if delta == 1:
        return "Tomorrow"
    if delta == -1:
        return "Yesterday"
    if 1 < delta < 7:
        return WEEKDAY_NAMES[d.weekday()]
    if d.year == ref.year:
        return month_day(d)
    return f"{month_day(d)}, {d.year}"


def format_duration(seconds: float | int | None, zero: str = "0m") -> str:
    seconds = int(round(seconds or 0))
    if seconds <= 0:
        return zero
    minutes = seconds // 60
    if minutes == 0:
        return "<1m"
    hours, mins = divmod(minutes, 60)
    if hours and mins:
        return f"{hours}h {mins}m"
    if hours:
        return f"{hours}h"
    return f"{mins}m"


def format_hours(seconds: float | int) -> str:
    """Compact decimal hours for chart axes (e.g. 1.5h)."""
    hours = (seconds or 0) / 3600
    if hours >= 10 or abs(hours - round(hours)) < 0.05:
        return f"{round(hours):g}h"
    return f"{hours:.1f}h"


def format_clock(seconds: float | int) -> str:
    seconds = max(0, int(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def relative_time(dt: datetime | None, ref: datetime | None = None) -> str:
    if dt is None:
        return ""
    ref = ref or now()
    secs = (ref - dt).total_seconds()
    if secs < 60:
        return "just now"
    if secs < 3600:
        return f"{int(secs // 60)} min ago"
    if dt.date() == ref.date():
        return f"{int(secs // 3600)} h ago"
    if dt.date() == ref.date() - timedelta(days=1):
        return "yesterday"
    return humanize_date(dt.date(), ref.date())


def hour_label(hour: int) -> str:
    hour %= 24
    suffix = "AM" if hour < 12 else "PM"
    h = hour % 12 or 12
    return f"{h} {suffix}"


def daterange(start: date, end: date):
    """Inclusive range of dates."""
    for i in range((end - start).days + 1):
        yield start + timedelta(days=i)


def greeting(at: datetime | None = None) -> str:
    hour = (at or now()).hour
    if hour < 5:
        return "Good night"
    if hour < 12:
        return "Good morning"
    if hour < 18:
        return "Good afternoon"
    return "Good evening"
