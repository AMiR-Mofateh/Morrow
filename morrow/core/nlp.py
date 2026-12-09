"""Natural-language quick add.

Examples::

    Draft proposal tomorrow #Atlas !high ~45m
    Pay rent every month due dec 28 @home
    Review notes on friday p2

Recognised tokens:
  dates       today, tonight, tomorrow/tmr, monday..sunday (``on mon``), this weekend,
              next week, next month, in 3 days / in 2 weeks, dec 24, 24 december,
              2026-12-24, someday
  deadline    due <date> / by <date> / deadline <date>
  repeat      every day/weekday/week/month/year, daily, weekly, monthly, yearly,
              every monday, every 2 weeks
  project     #name  (matched against existing projects, ignoring spaces/case)
  tags        @tag
  priority    !high !med !low, !!!, !!, !1-!3, p1-p3
  estimate    ~30m, ~1h, ~1h30m, ~1.5h, ~90
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from .dates import MONTH_NAMES, add_months, next_week, next_weekday, this_weekend

_WEEKDAYS = {
    "monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "friday": 4, "fri": 4,
    "saturday": 5, "sat": 5, "sunday": 6, "sun": 6,
}
_FULL_WEEKDAYS = {k for k in _WEEKDAYS if len(k) > 4}
_MONTHS = {}
for _i, _name in enumerate(MONTH_NAMES):
    _MONTHS[_name.lower()] = _i + 1
    _MONTHS[_name[:3].lower()] = _i + 1
_MONTHS["sept"] = 9

_WD = "|".join(sorted(_WEEKDAYS, key=len, reverse=True))
_MON = "|".join(sorted(_MONTHS, key=len, reverse=True))

# A date expression (used standalone and after due/by/every).
_DATE_EXPR = (
    rf"(?:today|tonight|tomorrow|tmrw|tmr|this\s+weekend|weekend|next\s+week|next\s+month"
    rf"|in\s+(?:a|an|\d{{1,3}})\s+(?:days?|weeks?|months?)"
    rf"|(?:next\s+|on\s+|this\s+)?(?:{_WD})"
    rf"|\d{{4}}-\d{{2}}-\d{{2}}"
    rf"|(?:{_MON})\.?\s+\d{{1,2}}(?:st|nd|rd|th)?(?:,?\s+\d{{4}})?"
    rf"|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{_MON})(?:\s+\d{{4}})?)"
)

_PRIORITY_WORDS = {
    "!!!": 3, "!3": 3, "!high": 3, "!h": 3, "p1": 3,
    "!!": 2, "!2": 2, "!med": 2, "!medium": 2, "!m": 2, "p2": 2,
    "!1": 1, "!low": 1, "!l": 1, "p3": 1,
}


@dataclass
class ParsedTask:
    title: str
    when_date: date | None = None
    due_date: date | None = None
    priority: int | None = None
    project_id: int | None = None
    project_name: str | None = None
    unknown_project: str | None = None
    tags: list[str] = field(default_factory=list)
    estimate_min: int | None = None
    repeat_rule: str | None = None
    repeat_interval: int = 1
    someday: bool = False

    def chips(self, ref: date | None = None) -> list[tuple[str, str]]:
        """(kind, label) pairs describing everything that was understood."""
        from .dates import humanize_date
        from .recurrence import describe

        out: list[tuple[str, str]] = []
        if self.when_date:
            out.append(("when", humanize_date(self.when_date, ref)))
        if self.someday:
            out.append(("when", "Someday"))
        if self.due_date:
            out.append(("due", "Due " + humanize_date(self.due_date, ref)))
        if self.repeat_rule:
            out.append(("repeat", describe(self.repeat_rule, self.repeat_interval,
                                           self.when_date or self.due_date)))
        if self.project_name:
            out.append(("project", self.project_name))
        if self.unknown_project:
            out.append(("warning", f"No project “{self.unknown_project}”"))
        if self.priority:
            out.append(("priority", {3: "High", 2: "Medium", 1: "Low"}[self.priority] + " priority"))
        for tag in self.tags:
            out.append(("tag", "@" + tag))
        if self.estimate_min:
            from .dates import format_duration
            out.append(("estimate", format_duration(self.estimate_min * 60)))
        return out


def _norm(name: str) -> str:
    return re.sub(r"[\s\-_]+", "", name).casefold()


def resolve_date(expr: str, today: date, first_weekday: int = 0) -> date | None:
    """Turn a date expression (see ``_DATE_EXPR``) into a date."""
    e = re.sub(r"\s+", " ", expr.strip().lower().rstrip("."))
    if e in ("today", "tonight"):
        return today
    if e in ("tomorrow", "tmrw", "tmr"):
        return today + timedelta(days=1)
    if e in ("this weekend", "weekend"):
        return this_weekend(today)
    if e == "next week":
        return next_week(today, first_weekday)
    if e == "next month":
        return add_months(today.replace(day=1), 1)
    m = re.fullmatch(r"in (a|an|\d{1,3}) (day|days|week|weeks|month|months)", e)
    if m:
        n = 1 if m.group(1) in ("a", "an") else int(m.group(1))
        unit = m.group(2)
        if unit.startswith("day"):
            return today + timedelta(days=n)
        if unit.startswith("week"):
            return today + timedelta(weeks=n)
        return add_months(today, n)
    m = re.fullmatch(rf"(next |on |this )?({_WD})", e)
    if m:
        wd = _WEEKDAYS[m.group(2)]
        prefix = (m.group(1) or "").strip()
        d = next_weekday(today, wd, include_today=prefix == "this")
        if prefix == "next" and (d - today).days < 7:
            # "next friday" means the one in the following week when this week's is still ahead
            if d.weekday() > today.weekday():
                d += timedelta(days=7)
        return d
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", e)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = re.fullmatch(rf"({_MON})\.? (\d{{1,2}})(?:st|nd|rd|th)?(?:,? (\d{{4}}))?", e) or None
    day_first = False
    if not m:
        m = re.fullmatch(rf"(\d{{1,2}})(?:st|nd|rd|th)? ({_MON})(?: (\d{{4}}))?", e)
        day_first = True
    if m:
        if day_first:
            day, month = int(m.group(1)), _MONTHS[m.group(2)]
        else:
            month, day = _MONTHS[m.group(1)], int(m.group(2))
        year = int(m.group(3)) if m.group(3) else today.year
        try:
            d = date(year, month, day)
        except ValueError:
            return None
        if not m.group(3) and d < today - timedelta(days=30):
            try:
                d = date(year + 1, month, day)
            except ValueError:
                return None
        return d
    return None


def parse(text: str, today: date, projects: list[tuple[int, str]] | None = None,
          first_weekday: int = 0) -> ParsedTask:
    """Parse quick-add text. ``projects`` is a list of (id, name) to match ``#tokens``."""
    work = " " + text + " "
    result = ParsedTask(title="")

    def blank(m: re.Match) -> None:
        nonlocal work
        a, b = m.span()
        work = work[:a] + " " * (b - a) + work[b:]

    flags = re.IGNORECASE

    # Repeat rules.
    rep = re.compile(
        rf"(?<=\s)(?:every\s+(?:(\d{{1,2}})\s+)?(day|days|weekday|weekdays|week|weeks|month|months|year|years|{_WD})"
        rf"|(daily|weekly|monthly|yearly|annually))(?=\s)", flags)
    m = rep.search(work)
    if m:
        n = int(m.group(1)) if m.group(1) else 1
        word = (m.group(2) or m.group(3) or "").lower()
        if word in ("day", "days", "daily"):
            result.repeat_rule = "daily"
        elif word in ("weekday", "weekdays"):
            result.repeat_rule = "weekdays"
        elif word in ("week", "weeks", "weekly"):
            result.repeat_rule = "weekly"
        elif word in ("month", "months", "monthly"):
            result.repeat_rule = "monthly"
        elif word in ("year", "years", "yearly", "annually"):
            result.repeat_rule = "yearly"
        elif word in _WEEKDAYS:
            result.repeat_rule = "weekly"
            result.when_date = next_weekday(today, _WEEKDAYS[word], include_today=True)
        result.repeat_interval = max(1, min(n, 99))
        blank(m)

    # Deadlines: "due friday", "by dec 24", "deadline next week".
    due = re.compile(rf"(?<=\s)(?:due|by|deadline)\s+(?:on\s+)?({_DATE_EXPR})(?=[\s,.;!?])", flags)
    m = due.search(work)
    if m:
        d = resolve_date(m.group(1), today, first_weekday)
        if d:
            result.due_date = d
            blank(m)

    # Someday clears dates.
    m = re.compile(r"(?<=\s)someday(?=\s)", flags).search(work)
    if m:
        result.someday = True
        blank(m)

    # Plain date expressions (first one wins). Short weekday names need "on/next/this".
    for m in re.compile(rf"(?<=\s)({_DATE_EXPR})(?=[\s,.;!?])", flags).finditer(work):
        expr = m.group(1).lower().strip()
        bare = re.fullmatch(rf"({_WD})", expr)
        if bare and expr not in _FULL_WEEKDAYS:
            continue  # "sat exam", "sun cream": ignore bare abbreviations
        d = resolve_date(expr, today, first_weekday)
        if d and not result.when_date and not result.someday:
            result.when_date = d
            blank(m)
            break

    # Project, tags, priority, estimate.
    m = re.compile(r"(?<=\s)#([^\s#@!~]+)(?=\s)").search(work)
    if m and not m.group(1).isdigit():
        token = m.group(1)
        match = None
        if projects:
            key = _norm(token)
            exact = [(pid, name) for pid, name in projects if _norm(name) == key]
            prefix = [(pid, name) for pid, name in projects if _norm(name).startswith(key)]
            if exact:
                match = exact[0]
            elif len(prefix) >= 1:
                match = sorted(prefix, key=lambda p: len(p[1]))[0]
        if match:
            result.project_id, result.project_name = match
            blank(m)
        else:
            result.unknown_project = token

    for m in list(re.compile(r"(?<=\s)@([\w\-]{1,40})(?=\s)", re.UNICODE).finditer(work)):
        tag = m.group(1)
        if tag.lower() not in (t.lower() for t in result.tags):
            result.tags.append(tag)
        blank(m)

    pr = re.compile(r"(?<=\s)(!!!|!!|![123]|!high|!medium|!med|!low|![hml]|p[123])(?=\s)", flags)
    m = pr.search(work)
    if m:
        result.priority = _PRIORITY_WORDS[m.group(1).lower()]
        blank(m)

    est = re.compile(r"(?<=\s)~(?:(\d+(?:\.\d+)?)h(?:\s*(\d{1,2})m)?|(\d{1,4})m?|(\d+(?:\.\d+)?)\s*hours?)(?=\s)", flags)
    m = est.search(work)
    if m:
        if m.group(1):
            minutes = float(m.group(1)) * 60 + (int(m.group(2)) if m.group(2) else 0)
        elif m.group(3):
            minutes = int(m.group(3))
        else:
            minutes = float(m.group(4)) * 60
        if 0 < minutes <= 24 * 60:
            result.estimate_min = int(round(minutes))
        blank(m)

    if result.repeat_rule and not result.when_date and not result.due_date:
        result.when_date = today

    title = re.sub(r"\s+", " ", work).strip(" ,;")
    result.title = title
    return result
