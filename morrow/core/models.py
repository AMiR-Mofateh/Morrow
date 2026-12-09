"""Plain data objects passed between the store and the UI."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

PRIORITY_LABELS = {0: "None", 1: "Low", 2: "Medium", 3: "High"}

# Curated palette that harmonises with the near-black UI.
PALETTE = [
    "#2F62FF",  # electric blue
    "#5B6CFF",  # indigo
    "#8A63F0",  # violet
    "#C25CD6",  # orchid
    "#E5577A",  # rose
    "#EE6A4C",  # coral
    "#E8A13A",  # amber
    "#C9C04A",  # citron
    "#4FBF7A",  # green
    "#2FB5A6",  # teal
    "#3AA7E0",  # sky
    "#8C93A3",  # graphite
]


@dataclass(slots=True)
class Project:
    id: int
    name: str
    color: str
    notes: str = ""
    goal_id: int | None = None
    archived: bool = False
    sort_order: float = 0.0
    created_at: datetime | None = None
    open_count: int = 0
    done_count: int = 0
    focus_seconds: int = 0


@dataclass(slots=True)
class Task:
    id: int
    title: str
    notes: str = ""
    project_id: int | None = None
    priority: int = 0
    when_date: date | None = None
    due_date: date | None = None
    estimate_min: int | None = None
    repeat_rule: str | None = None
    repeat_interval: int = 1
    done: bool = False
    completed_at: datetime | None = None
    sort_order: float = 0.0
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted: bool = False
    tags: list[str] = field(default_factory=list)
    checklist_total: int = 0
    checklist_done: int = 0
    focus_seconds: int = 0
    project_name: str | None = None
    project_color: str | None = None

    def is_overdue(self, today: date) -> bool:
        return not self.done and self.due_date is not None and self.due_date < today

    @property
    def effective_date(self) -> date | None:
        if self.when_date and self.due_date:
            return min(self.when_date, self.due_date)
        return self.when_date or self.due_date


@dataclass(slots=True)
class ChecklistItem:
    id: int
    task_id: int
    title: str
    done: bool = False
    sort_order: float = 0.0


@dataclass(slots=True)
class FocusSession:
    id: int
    task_id: int | None
    project_id: int | None
    started_at: datetime
    ended_at: datetime
    seconds: int
    source: str = "timer"
    note: str = ""
    task_title: str | None = None
    project_name: str | None = None
    project_color: str | None = None


@dataclass(slots=True)
class Habit:
    id: int
    name: str
    color: str
    cadence: str = "daily"          # 'daily' (on selected weekdays) or 'weekly' (N times/week)
    weekdays: int = 127             # bit 0 = Monday ... bit 6 = Sunday
    weekly_target: int = 3
    start_date: date | None = None
    archived: bool = False
    sort_order: float = 0.0

    def scheduled_on(self, d: date) -> bool:
        if self.cadence == "weekly":
            return True
        return bool(self.weekdays & (1 << d.weekday()))


@dataclass(slots=True)
class Milestone:
    id: int
    goal_id: int
    title: str
    done: bool = False
    done_at: datetime | None = None
    sort_order: float = 0.0


@dataclass(slots=True)
class GoalEntry:
    id: int
    goal_id: int
    amount: float
    note: str
    day: date
    created_at: datetime | None = None


@dataclass(slots=True)
class Goal:
    id: int
    title: str
    why: str = ""
    kind: str = "milestones"        # 'milestones' | 'numeric' | 'focus'
    target_value: float | None = None
    unit: str = ""
    start_date: date | None = None
    target_date: date | None = None
    status: str = "active"          # 'active' | 'achieved' | 'archived'
    color: str = "#2F62FF"
    sort_order: float = 0.0
    created_at: datetime | None = None
    achieved_at: datetime | None = None
    # computed
    current_value: float = 0.0
    milestones_total: int = 0
    milestones_done: int = 0

    @property
    def progress(self) -> float:
        if self.status == "achieved":
            return 1.0
        if self.kind == "milestones":
            return self.milestones_done / self.milestones_total if self.milestones_total else 0.0
        target = self.target_value or 0
        if target <= 0:
            return 0.0
        return max(0.0, min(1.0, self.current_value / target))

    def expected_progress(self, today: date) -> float | None:
        """Share of the timeline elapsed, or None without a target date."""
        if not self.target_date or not self.start_date:
            return None
        total = (self.target_date - self.start_date).days
        if total <= 0:
            return 1.0
        return max(0.0, min(1.0, (today - self.start_date).days / total))

    def pace(self, today: date) -> str | None:
        """'ahead' | 'on_track' | 'behind' | 'overdue' | None."""
        if self.status != "active":
            return None
        expected = self.expected_progress(today)
        if expected is None:
            return None
        if self.target_date and today > self.target_date and self.progress < 1:
            return "overdue"
        diff = self.progress - expected
        if diff >= 0.08:
            return "ahead"
        if diff >= -0.08:
            return "on_track"
        return "behind"


@dataclass(slots=True)
class DailyNote:
    day: date
    intention: str = ""
    reflection: str = ""
    top_tasks: list[int] = field(default_factory=list)
    planned_at: datetime | None = None
