"""Today: intention, today's tasks, focus progress and habits at a glance."""
from __future__ import annotations

from datetime import datetime, timedelta

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QSizePolicy, QVBoxLayout, QWidget)

from .. import icons, theme
from ...core import habits as habit_logic
from ...core.dates import format_clock, format_duration, greeting, long_date
from ..tasks_ui import Header, ListOptions, QuickAddLine, TaskListView
from ..widgets import Button, Card, CheckCircle, ElidedLabel, EmptyState, IconButton, Ring, clear_layout, label, \
    section_label
from .base import Page


class _Banner(QFrame):
    def __init__(self, icon: str, text: str, action_text: str, action, secondary=None):
        super().__init__()
        self.setObjectName("Banner")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 8, 8)
        lay.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(icons.icon(icon, theme.accent().lighter(125)).pixmap(QSize(16, 16), self.devicePixelRatioF()))
        lay.addWidget(ic)
        lay.addWidget(label(text, tone="muted"), 1)
        if secondary:
            b2 = Button(secondary[0], None, "ghost", "sm")
            b2.clicked.connect(secondary[1])
            lay.addWidget(b2)
        b = Button(action_text, None, "secondary", "sm")
        b.clicked.connect(action)
        lay.addWidget(b)


class TodayPage(Page):
    route = "today"
    TOPICS = {"tasks", "projects", "sessions", "habits", "notes", "settings"}

    def __init__(self, ctx):
        super().__init__(ctx)
        self._done_collapsed = False
        head, self.title_label, self.subtitle = self.make_header("Today", "")
        self.plan_btn = Button("Plan tomorrow", "moon", "secondary")
        self.plan_btn.setToolTip("Review today and set up tomorrow")
        self.plan_btn.clicked.connect(lambda: ctx.window.open_plan_tomorrow())
        head.addWidget(self.plan_btn, 0, Qt.AlignmentFlag.AlignTop)
        new_btn = Button("New task", "plus", "primary")
        new_btn.setToolTip("New task (Ctrl+N)")
        new_btn.clicked.connect(lambda: ctx.window.open_quick_add({"when_date": ctx.today()}))
        head.addWidget(new_btn, 0, Qt.AlignmentFlag.AlignTop)

        columns = QHBoxLayout()
        columns.setSpacing(24)
        self.root.addLayout(columns, 1)

        # ---- main column
        main = QVBoxLayout()
        main.setSpacing(10)
        columns.addLayout(main, 1)
        self.intention = _IntentionField(ctx)
        main.addWidget(self.intention)
        self.banners = QVBoxLayout()
        self.banners.setSpacing(8)
        main.addLayout(self.banners)
        self.quick = QuickAddLine(ctx, "Add a task for today — try “Call Sara tomorrow #work !high”",
                                  lambda: {"when_date": ctx.today()})
        main.addWidget(self.quick)
        self.list = TaskListView(ctx)
        self.list.options = ListOptions(show_project=True, date_mode="smart")
        self.list.activated_task.connect(lambda tid: ctx.window.show_task(tid))
        self.list.headerClicked.connect(self._toggle_group)
        main.addWidget(self.list, 1)
        self.empty = EmptyState("today", "A clear day ahead",
                                "Nothing is scheduled for today. Add a task above, or pull something in from "
                                "your Inbox or projects.")
        self.empty.hide()
        main.addWidget(self.empty, 1)

        # ---- right rail
        self.rail = QWidget()
        self.rail.setFixedWidth(292)
        rail = QVBoxLayout(self.rail)
        rail.setContentsMargins(0, 2, 0, 0)
        rail.setSpacing(14)
        columns.addWidget(self.rail)

        self.focus_card = Card(padding=16, spacing=12)
        top = QHBoxLayout()
        top.addWidget(section_label("Focus today"), 1)
        rail.addWidget(self.focus_card)
        self.focus_card.body.addLayout(top)
        row = QHBoxLayout()
        row.setSpacing(14)
        self.ring = Ring(76, 6)
        row.addWidget(self.ring)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.focus_total = label("", size=22, weight=QFont.Weight.DemiBold)
        self.focus_total.setFont(theme.font(22, QFont.Weight.DemiBold, tabular=True))
        self.focus_goal = label("", tone="muted")
        self.focus_sessions = label("", tone="faint")
        col.addStretch(1)
        col.addWidget(self.focus_total)
        col.addWidget(self.focus_goal)
        col.addWidget(self.focus_sessions)
        col.addStretch(1)
        row.addLayout(col, 1)
        self.focus_card.body.addLayout(row)
        self.focus_btn = Button("Start focus", "play", "primary")
        self.focus_btn.clicked.connect(self._focus_clicked)
        self.focus_card.body.addWidget(self.focus_btn)

        self.habit_card = Card(padding=16, spacing=8)
        head2 = QHBoxLayout()
        self.habit_title = section_label("Habits")
        head2.addWidget(self.habit_title, 1)
        manage = Button("Manage", None, "ghost", "sm")
        manage.clicked.connect(lambda: ctx.window.navigate("habits"))
        head2.addWidget(manage)
        self.habit_card.body.addLayout(head2)
        self.habit_rows = QVBoxLayout()
        self.habit_rows.setSpacing(2)
        self.habit_card.body.addLayout(self.habit_rows)
        rail.addWidget(self.habit_card)

        self.week_card = Card(padding=16, spacing=8)
        self.week_card.body.addWidget(section_label("This week"))
        self.week_stats = QVBoxLayout()
        self.week_stats.setSpacing(6)
        self.week_card.body.addLayout(self.week_stats)
        rail.addWidget(self.week_card)
        rail.addStretch(1)

        ctx.timer.tick.connect(self._update_timer_button)
        ctx.timer.changed.connect(self._update_timer_button)

    # ------------------------------------------------------------------ behaviour
    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self.rail.setVisible(self.width() >= 860)

    def focus_primary(self) -> None:
        self.quick.focus()

    def _toggle_group(self, key: str) -> None:
        if key == "done":
            self._done_collapsed = not self._done_collapsed
            self.mark_dirty()

    def _focus_clicked(self) -> None:
        timer = self.ctx.timer
        if timer.is_active:
            self.ctx.window.navigate("focus")
            return
        task = self.list.current_task()
        if task is not None and not task.done:
            self.list.actions.start_focus(task.id)
        else:
            self.ctx.window.navigate("focus")

    def _update_timer_button(self) -> None:
        timer = self.ctx.timer
        if timer.is_active:
            state = "Paused" if timer.state == "paused" else timer.phase_label()
            self.focus_btn.setText(f"{format_clock(timer.display_seconds())}  ·  {state}")
            self.focus_btn.setIcon(icons.icon("focus", "#FFFFFF"))
        else:
            self.focus_btn.setText("Start focus")
            self.focus_btn.setIcon(icons.icon("play", "#FFFFFF"))

    def refresh(self) -> None:
        ctx, store = self.ctx, self.ctx.store
        today = ctx.today()
        name = ctx.settings["user_name"]
        self.title_label.setText(f"{greeting()}, {name}" if name else greeting())
        self.subtitle.setText(long_date(today))
        self.subtitle.setVisible(True)

        note = store.get_note(today)
        self.intention.set_value(note.intention)
        stars = set(note.top_tasks)

        tasks = store.list_today(today)
        overdue = [t for t in tasks if t.due_date and t.due_date < today]
        rest = [t for t in tasks if not (t.due_date and t.due_date < today)]
        order = {tid: i for i, tid in enumerate(note.top_tasks)}
        rest.sort(key=lambda t: order.get(t.id, 99))
        done = store.list_completed_on(today) if ctx.settings["show_done_today"] else []
        rows: list = []
        if overdue:
            rows.append(Header("overdue", "Overdue", len(overdue), "danger"))
            rows.extend(overdue)
        if rest:
            rows.append(Header("today", "Today", len(rest)))
            rows.extend(rest)
        if done:
            rows.append(Header("done", "Done today", len(done), collapsible=True, collapsed=self._done_collapsed))
            if not self._done_collapsed:
                rows.extend(done)
        self.list.options.stars = stars
        self.list.set_rows(rows, today)
        has_rows = bool(rows)
        self.list.setVisible(has_rows)
        self.empty.setVisible(not has_rows)
        left = len(tasks)
        self.subtitle.setText(f"{long_date(today)}  ·  " + (f"{left} task{'s' if left != 1 else ''} to go"
                                                             if left else "All clear"))

        self._build_banners(today)
        self._refresh_focus(today)
        self._refresh_habits(today)
        self._refresh_week(today)
        self._update_timer_button()

    def _build_banners(self, today) -> None:
        clear_layout(self.banners)
        ctx = self.ctx
        if ctx.settings["sample_data"]:
            self.banners.addWidget(_Banner("info", "You're exploring Morrow with sample data.",
                                           "Start fresh", lambda: ctx.window.clear_sample_data()))
        hour = ctx.settings["plan_reminder_hour"]
        tomorrow_note = ctx.store.get_note(today + timedelta(days=1))
        if hour >= 0 and datetime.now().hour >= hour and tomorrow_note.planned_at is None:
            self.banners.addWidget(_Banner("moon", "Wrap up your day — take two minutes to plan tomorrow.",
                                           "Plan tomorrow", lambda: ctx.window.open_plan_tomorrow()))
        self.plan_btn.setVisible(True)

    def _refresh_focus(self, today) -> None:
        store, s = self.ctx.store, self.ctx.settings
        secs = store.focus_seconds_between(today, today)
        sessions = len(store.list_sessions(today, today))
        goal = s["daily_focus_goal_minutes"] * 60
        pct = secs / goal if goal else 0
        self.ring.set_value(pct, f"{min(999, round(pct * 100))}%")
        self.focus_total.setText(format_duration(secs))
        self.focus_goal.setText(f"of {format_duration(goal)} daily goal")
        self.focus_sessions.setText(f"{sessions} session{'s' if sessions != 1 else ''}" if sessions
                                    else "No sessions yet")

    def _refresh_habits(self, today) -> None:
        clear_layout(self.habit_rows)
        store = self.ctx.store
        habits = store.list_habits()
        if not habits:
            hint = label("Build routines that stick. Track a habit and watch the streak grow.", tone="muted",
                         wrap=True)
            self.habit_rows.addWidget(hint)
            b = Button("New habit", "plus", "secondary", "sm")
            b.clicked.connect(lambda: self.ctx.window.open_habit_editor())
            self.habit_rows.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
            self.habit_title.setText("HABITS")
            return
        checks = store.checks_between(today - timedelta(days=400), today)
        due = []
        for h in habits:
            stats = habit_logic.compute(h, checks.get(h.id, set()), today, self.ctx.first_weekday)
            if habit_logic.is_due_today(h, stats, today):
                due.append((h, stats))
        done_count = sum(1 for _, st in due if st.done_today)
        self.habit_title.setText(f"HABITS  ·  {done_count}/{len(due)}" if due else "HABITS")
        if not due:
            self.habit_rows.addWidget(label("Nothing due today. Enjoy the rest day.", tone="muted", wrap=True))
            return
        for h, stats in due[:8]:
            self.habit_rows.addWidget(_HabitRow(self.ctx, h, stats, today))

    def _refresh_week(self, today) -> None:
        clear_layout(self.week_stats)
        store = self.ctx.store
        from ...core.dates import week_start
        start = week_start(today, self.ctx.first_weekday)
        focus = store.focus_seconds_between(start, today)
        done = store.completed_count_between(start, today)
        rows = [("focus", "Focused", format_duration(focus)), ("logbook", "Tasks completed", str(done))]
        for icon, text, value in rows:
            r = QHBoxLayout()
            ic = QLabel()
            ic.setPixmap(icons.icon(icon, theme.TEXT_3).pixmap(QSize(14, 14), self.devicePixelRatioF()))
            r.addWidget(ic)
            r.addWidget(label(text, tone="muted"), 1)
            v = label(value)
            v.setFont(theme.font(13, QFont.Weight.DemiBold, tabular=True))
            r.addWidget(v)
            self.week_stats.addLayout(r)


class _HabitRow(QWidget):
    def __init__(self, ctx, habit, stats, today):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(8)
        check = CheckCircle(stats.done_today, habit.color, 18)
        check.setToolTip("Mark done for today" if not stats.done_today else "Undo today's check-in")
        check.clicked.connect(lambda: ctx.store.set_check(habit.id, today, check.isChecked()))
        lay.addWidget(check)
        name = ElidedLabel(habit.name)
        lay.addWidget(name, 1)
        if habit.cadence == "weekly":
            meta = f"{stats.week_count}/{habit.weekly_target} this week"
        else:
            meta = f"{stats.current_streak}d streak" if stats.current_streak else ""
        lab = label(meta, tone="faint")
        lab.setFont(theme.font(12, tabular=True))
        lay.addWidget(lab)


class _IntentionField(QFrame):
    """Single-line daily intention, saved on edit."""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("Intention")
        self.setStyleSheet(f"#Intention {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER};"
                           f" border-radius: 10px; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 6, 8, 6)
        lay.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(icons.icon("goals", theme.accent().lighter(120)).pixmap(QSize(16, 16), self.devicePixelRatioF()))
        lay.addWidget(ic)
        self.edit = QLineEdit()
        self.edit.setProperty("flat", True)
        self.edit.setPlaceholderText("Set an intention — what would make today a success?")
        self.edit.setMaxLength(300)
        self.edit.editingFinished.connect(self._save)
        self.edit.setAccessibleName("Today's intention")
        lay.addWidget(self.edit, 1)
        self._value = ""

    def set_value(self, text: str) -> None:
        self._value = text
        if not self.edit.hasFocus():
            self.edit.setText(text)

    def _save(self) -> None:
        text = self.edit.text().strip()
        if text != self._value:
            self._value = text
            self.ctx.store.save_note(self.ctx.today(), intention=text)
