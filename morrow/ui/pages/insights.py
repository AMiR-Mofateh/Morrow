"""Insights: analytics computed on a worker thread."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import icons, theme
from ...core import analytics
from ...core.dates import format_duration
from ..charts import BarChart, HBarList, Heatmap
from ..widgets import BulletDot, Card, EmptyState, ProgressBar, SegmentedControl, clear_layout, label, section_label
from .base import ScrollPage


class Kpi(Card):
    def __init__(self, title: str):
        super().__init__(padding=16, spacing=4)
        self.body.addWidget(section_label(title))
        self.value = label("—")
        self.value.setFont(theme.font(24, QFont.Weight.DemiBold, tabular=True))
        self.body.addWidget(self.value)
        self.delta = label("", tone="faint")
        self.body.addWidget(self.delta)

    def set(self, value: str, delta_text: str = "", delta_tone: str | None = None) -> None:
        self.value.setText(value)
        self.delta.setText(delta_text)
        color = {"up": theme.accent().lighter(130).name(), "down": theme.WARNING}.get(delta_tone or "", theme.TEXT_3)
        self.delta.setStyleSheet(f"color: {color};")


def _delta(cur: float, prev: float, kind: str = "time") -> tuple[str, str | None]:
    if prev <= 0:
        return ("vs. previous period: —" if cur <= 0 else "New this period"), None
    change = (cur - prev) / prev
    arrow = "↑" if change > 0 else ("↓" if change < 0 else "→")
    return f"{arrow} {abs(round(change * 100))}% vs. previous period", ("up" if change > 0.005 else
                                                                         "down" if change < -0.005 else None)


class InsightsPage(ScrollPage):
    route = "insights"
    TOPICS = {"sessions", "tasks", "habits", "settings", "projects"}

    def __init__(self, ctx):
        super().__init__(ctx, max_width=1240)
        head, _, self.subtitle = self.make_header("Insights", analytics.RANGES["week"])
        self.range = SegmentedControl([("week", "Week"), ("month", "Month"), ("quarter", "Quarter"),
                                       ("year", "Year")], ctx.settings["insights_range"], compact=True)
        self.range.changed.connect(self._range_changed)
        head.addWidget(self.range, 0, Qt.AlignmentFlag.AlignTop)

        self.loading = label("Crunching the numbers…", tone="faint")
        self.loading.hide()
        self.body.addWidget(self.loading)
        self.content = QWidget()
        c = QVBoxLayout(self.content)
        c.setContentsMargins(0, 0, 0, 0)
        c.setSpacing(16)
        self.body.addWidget(self.content)
        self.empty = EmptyState("insights", "Your insights will grow here",
                                "Complete tasks, run focus sessions and check in on habits — Morrow turns them "
                                "into trends, patterns and highlights.")
        self.empty.hide()
        self.body.addWidget(self.empty)
        self.body.addStretch(1)

        kpis = QGridLayout()
        kpis.setSpacing(14)
        self.k_focus = Kpi("Focus time")
        self.k_avg = Kpi("Daily average")
        self.k_tasks = Kpi("Tasks completed")
        self.k_habits = Kpi("Habit consistency")
        self.k_streak = Kpi("Focus streak")
        for i, k in enumerate((self.k_focus, self.k_avg, self.k_tasks, self.k_habits, self.k_streak)):
            kpis.addWidget(k, 0, i)
            kpis.setColumnStretch(i, 1)
        c.addLayout(kpis)

        self.focus_card = Card(padding=18, spacing=10)
        head2 = QHBoxLayout()
        head2.addWidget(section_label("Focus time"), 1)
        self.focus_legend = label("", tone="faint")
        head2.addWidget(self.focus_legend)
        self.focus_card.body.addLayout(head2)
        self.focus_chart = BarChart(height=230, kind="time")
        self.focus_card.body.addWidget(self.focus_chart)
        c.addWidget(self.focus_card)

        row = QHBoxLayout()
        row.setSpacing(16)
        self.high_card = Card(padding=18, spacing=10)
        self.high_card.body.addWidget(section_label("Highlights"))
        self.high_box = QVBoxLayout()
        self.high_box.setSpacing(10)
        self.high_card.body.addLayout(self.high_box)
        self.high_card.body.addStretch(1)
        row.addWidget(self.high_card, 1)
        self.proj_card = Card(padding=18, spacing=12)
        self.proj_card.body.addWidget(section_label("Focus by project"))
        self.proj_list = HBarList()
        self.proj_card.body.addWidget(self.proj_list)
        self.proj_empty = label("No focus sessions in this period.", tone="faint")
        self.proj_card.body.addWidget(self.proj_empty)
        self.proj_card.body.addStretch(1)
        row.addWidget(self.proj_card, 1)
        c.addLayout(row)

        self.heat_card = Card(padding=18, spacing=12)
        self.heat_card.body.addWidget(section_label("When you focus"))
        self.heat = Heatmap()
        self.heat_card.body.addWidget(self.heat)
        c.addWidget(self.heat_card)

        row2 = QHBoxLayout()
        row2.setSpacing(16)
        self.tasks_card = Card(padding=18, spacing=10)
        self.tasks_card.body.addWidget(section_label("Tasks completed"))
        self.tasks_chart = BarChart(height=180, kind="count")
        self.tasks_card.body.addWidget(self.tasks_chart)
        row2.addWidget(self.tasks_card, 1)
        self.habit_card = Card(padding=18, spacing=10)
        self.habit_card.body.addWidget(section_label("Habit consistency"))
        self.habit_box = QVBoxLayout()
        self.habit_box.setSpacing(10)
        self.habit_card.body.addLayout(self.habit_box)
        self.habit_card.body.addStretch(1)
        row2.addWidget(self.habit_card, 1)
        c.addLayout(row2)

        self._request = 0
        self.last_compute_ms = 0.0

    def _range_changed(self, key: str) -> None:
        self.ctx.settings.set("insights_range", key, notify=False)
        self.mark_dirty()

    def refresh(self) -> None:
        import time
        key = self.range.value()
        self._request += 1
        req = self._request
        today = self.ctx.today()
        fw = self.ctx.first_weekday
        goal = self.ctx.settings["daily_focus_goal_minutes"]
        self.loading.setVisible(self.content.isHidden() and self.empty.isHidden())
        started = time.perf_counter()

        def work(conn):
            return analytics.compute(conn, key, today, fw, goal)

        def done(ins):
            if req != self._request:
                return  # a newer request superseded this one
            self.last_compute_ms = (time.perf_counter() - started) * 1000
            self._show(ins)

        self.ctx.run_with_connection(work, done, lambda e: self.ctx.show_error(f"Couldn't compute insights: {e}"))

    def _show(self, ins: analytics.Insights) -> None:
        self.loading.hide()
        self.subtitle.setText(f"{analytics.RANGES[ins.range_key]} · "
                              f"{ins.start:%b} {ins.start.day} – {ins.end:%b} {ins.end.day}")
        if not ins.has_data:
            self.content.hide()
            self.empty.show()
            return
        self.empty.hide()
        self.content.show()
        t, tone = _delta(ins.total_focus, ins.prev_total_focus)
        self.k_focus.set(format_duration(ins.total_focus), t, tone)
        self.k_avg.set(format_duration(ins.daily_avg), f"{ins.active_days} active day"
                       f"{'s' if ins.active_days != 1 else ''} of {ins.days}")
        t, tone = _delta(ins.tasks_done, ins.prev_tasks_done)
        self.k_tasks.set(str(ins.tasks_done), t, tone)
        if ins.habit_overall is None:
            self.k_habits.set("—", "No habits tracked")
        else:
            self.k_habits.set(f"{round(ins.habit_overall * 100)}%", f"across {len(ins.habits)} habit"
                              f"{'s' if len(ins.habits) != 1 else ''}")
        self.k_streak.set(f"{ins.focus_streak} day{'s' if ins.focus_streak != 1 else ''}",
                          f"Best: {ins.best_focus_streak} days")

        labels = [b.label for b in ins.buckets]
        values = [b.focus_seconds for b in ins.buckets]
        tips = [b.tooltip_title for b in ins.buckets]
        goal = ins.goal_minutes * 60 if ins.granularity == "day" else None
        self.focus_chart.set_data(labels, values, tips, goal=goal, highlight=len(values) - 1)
        self.focus_legend.setText(f"{ins.sessions} sessions · avg {format_duration(ins.avg_session)}"
                                  if ins.sessions else "")
        self.tasks_chart.set_data(labels, [b.tasks_done for b in ins.buckets], tips,
                                  color=theme.mix(theme.accent(), "#FFFFFF", 0.35).name())

        clear_layout(self.high_box)
        if ins.highlights:
            for text in ins.highlights:
                r = QHBoxLayout()
                r.setSpacing(8)
                r.addWidget(BulletDot(), 0, Qt.AlignmentFlag.AlignTop)
                lab = label(text, wrap=True)
                r.addWidget(lab, 1, Qt.AlignmentFlag.AlignTop)
                self.high_box.addLayout(r)
        else:
            self.high_box.addWidget(label("Not enough activity yet for highlights.", tone="faint"))

        items = [(p.name, p.color, format_duration(p.seconds), p.share) for p in ins.by_project]
        self.proj_list.set_items(items)
        self.proj_list.setVisible(bool(items))
        self.proj_empty.setVisible(not items)

        self.heat.set_data(ins.heatmap, ins.heatmap_rows)

        clear_layout(self.habit_box)
        if not ins.habits:
            self.habit_box.addWidget(label("No habits tracked in this period.", tone="faint"))
        for h in sorted(ins.habits, key=lambda x: -x.rate):
            r = QHBoxLayout()
            r.setSpacing(10)
            name = label(h.name)
            name.setFixedWidth(170)
            r.addWidget(name)
            bar = ProgressBar(h.rate, h.color, 6)
            r.addWidget(bar, 1)
            pct = label(f"{round(h.rate * 100)}%", tone="muted")
            pct.setFixedWidth(40)
            pct.setAlignment(Qt.AlignmentFlag.AlignRight)
            r.addWidget(pct)
            self.habit_box.addLayout(r)
