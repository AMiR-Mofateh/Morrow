"""Modal editors and utility dialogs."""
from __future__ import annotations

from datetime import date, datetime, time as dtime, timedelta
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QTimeEdit, QVBoxLayout, QWidget)

from . import icons, theme
from ..core import db as dbmod, nlp
from ..core.dates import WEEKDAY_SHORT, format_duration, short_date
from ..core.models import PALETTE
from ..core.store import ValidationError
from .datepicker import DatePopover
from .overlay import Modal
from .tasks_ui import ParsedChips, TaskActions
from .widgets import (AutoTextEdit, Button, ColorSwatches, SegmentedControl, Stepper, ToggleSwitch, label,
                      section_label)


def _field(title: str, widget: QWidget, hint: str | None = None) -> QVBoxLayout:
    col = QVBoxLayout()
    col.setSpacing(6)
    t = label(title, tone="muted")
    t.setFont(theme.font(12, QFont.Weight.Medium))
    col.addWidget(t)
    col.addWidget(widget)
    if hint:
        col.addWidget(label(hint, tone="faint", wrap=True))
    return col


class _Error(QLabel):
    def __init__(self):
        super().__init__()
        self.setProperty("tone", "danger")
        self.setWordWrap(True)
        self.hide()

    def show_error(self, text: str) -> None:
        self.setText(text)
        self.setVisible(bool(text))


class DateButton(Button):
    """Button that opens a date popover; holds a date or None."""

    def __init__(self, ctx, value: date | None, empty_text: str = "No date", allow_clear: bool = True):
        super().__init__("", "calendar", "secondary")
        self.ctx = ctx
        self.value = value
        self.empty_text = empty_text
        self.allow_clear = allow_clear
        self.clicked.connect(self._pick)
        self._sync()

    def _sync(self) -> None:
        self.setText(short_date(self.value, self.ctx.today()) if self.value else self.empty_text)

    def _pick(self) -> None:
        pop = DatePopover(self.value, self.ctx.first_weekday, allow_clear=self.allow_clear, clear_text=self.empty_text,
                          parent=self)
        pop.picked.connect(self._set)
        pop.popup_at(self)

    def _set(self, d) -> None:
        self.value = d
        self._sync()


# =============================================================================== project
class ProjectEditor(Modal):
    def __init__(self, ctx, project_id: int | None = None, assign_task: int | None = None):
        self.ctx = ctx
        self.project_id = project_id
        self.assign_task = assign_task
        p = ctx.store.get_project(project_id) if project_id else None
        super().__init__("Edit project" if p else "New project", 480)
        self.name = QLineEdit(p.name if p else "")
        self.name.setPlaceholderText("e.g. Thesis, Atlas website, Home renovation")
        self.name.setMaxLength(120)
        self.name.returnPressed.connect(self._save)
        self.body.addLayout(_field("Name", self.name))
        used = {x.color for x in ctx.store.list_projects()}
        default = next((c for c in PALETTE if c not in used), PALETTE[0])
        self.color = ColorSwatches(p.color if p else default)
        self.body.addLayout(_field("Color", self.color))
        self.goal = QComboBox()
        self.goal.addItem("No goal", None)
        for g in ctx.store.list_goals(("active",)):
            self.goal.addItem(g.title, g.id)
        if p and p.goal_id:
            idx = self.goal.findData(p.goal_id)
            if idx < 0:
                g = ctx.store.get_goal(p.goal_id)
                if g:
                    self.goal.addItem(g.title, g.id)
                    idx = self.goal.count() - 1
            self.goal.setCurrentIndex(max(0, idx))
        self.body.addLayout(_field("Contributes to goal", self.goal,
                                   "Focus time on this project counts towards focus-hour goals."))
        self.notes = AutoTextEdit("What is this project about? (optional)", 2, 8)
        if p:
            self.notes.setPlainText(p.notes)
        self.body.addLayout(_field("Notes", self.notes))
        self.error = _Error()
        self.body.addWidget(self.error)
        self.add_button("Cancel", "ghost", self.reject)
        self.add_button("Save" if p else "Create project", "primary", self._save)

    def initial_focus(self):
        return self.name

    def _save(self) -> None:
        store = self.ctx.store
        try:
            if self.project_id:
                store.update_project(self.project_id, name=self.name.text(), color=self.color.value(),
                                     notes=self.notes.toPlainText(), goal_id=self.goal.currentData())
            else:
                pid = store.create_project(self.name.text(), self.color.value(), self.notes.toPlainText(),
                                           self.goal.currentData())
                if self.assign_task:
                    store.update_task(self.assign_task, project_id=pid)
                else:
                    QTimer.singleShot(0, lambda: self.ctx.window.navigate(f"project:{pid}"))
        except ValidationError as exc:
            self.error.show_error(str(exc))
            return
        self.accept()


# =============================================================================== habit
class _DayToggle(QPushButton):
    def __init__(self, text: str, checked: bool):
        super().__init__(text)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(38, 32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            f"QPushButton {{ background: {theme.SURFACE_2}; border: 1px solid {theme.BORDER_STRONG};"
            f" border-radius: 7px; color: {theme.TEXT_2}; font-weight: 500; padding: 0; }}"
            f"QPushButton:checked {{ background: {theme.accent_hex()}; border-color: {theme.accent_hex()};"
            f" color: #FFFFFF; }}")


class HabitEditor(Modal):
    def __init__(self, ctx, habit_id: int | None = None):
        self.ctx = ctx
        self.habit_id = habit_id
        h = ctx.store.get_habit(habit_id) if habit_id else None
        super().__init__("Edit habit" if h else "New habit", 500,
                         subtitle=None if h else "Make it small enough that you can't say no.")
        self.name = QLineEdit(h.name if h else "")
        self.name.setPlaceholderText("e.g. Read 20 pages, Walk 10 minutes, Journal")
        self.name.setMaxLength(120)
        self.body.addLayout(_field("Habit", self.name))
        self.cadence = SegmentedControl([("daily", "On specific days"), ("weekly", "Times per week")],
                                        h.cadence if h else "daily", compact=True)
        self.cadence.changed.connect(self._sync)
        self.body.addLayout(_field("Schedule", self.cadence))
        self.days_row = QHBoxLayout()
        self.days_row.setSpacing(6)
        mask = h.weekdays if h else 127
        self.day_buttons: dict[int, _DayToggle] = {}
        fw = ctx.first_weekday
        for i in range(7):
            wd = (fw + i) % 7
            b = _DayToggle(WEEKDAY_SHORT[wd][:2], bool(mask & (1 << wd)))
            self.day_buttons[wd] = b
            self.days_row.addWidget(b)
        self.days_row.addStretch(1)
        self.days_holder = QWidget()
        self.days_holder.setLayout(self.days_row)
        self.days_holder.layout().setContentsMargins(0, 0, 0, 0)
        self.body.addWidget(self.days_holder)
        self.times = Stepper(h.weekly_target if h else 3, 1, 7, 1, lambda v: f"{v}× a week")
        self.times_holder = QWidget()
        tl = QHBoxLayout(self.times_holder)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.addWidget(self.times)
        tl.addStretch(1)
        self.body.addWidget(self.times_holder)
        used = {x.color for x in ctx.store.list_habits()}
        default = next((c for c in PALETTE if c not in used), PALETTE[0])
        self.color = ColorSwatches(h.color if h else default)
        self.body.addLayout(_field("Color", self.color))
        self.error = _Error()
        self.body.addWidget(self.error)
        self.add_button("Cancel", "ghost", self.reject)
        self.add_button("Save" if h else "Create habit", "primary", self._save)
        self.name.returnPressed.connect(self._save)
        self._sync()

    def initial_focus(self):
        return self.name

    def _sync(self, *_):
        daily = self.cadence.value() == "daily"
        self.days_holder.setVisible(daily)
        self.times_holder.setVisible(not daily)
        if self.host:
            QTimer.singleShot(0, self.host.relayout)

    def _save(self) -> None:
        mask = sum(1 << wd for wd, b in self.day_buttons.items() if b.isChecked())
        fields = dict(name=self.name.text(), color=self.color.value(), cadence=self.cadence.value(),
                      weekdays=mask if self.cadence.value() == "daily" else 127,
                      weekly_target=self.times.value())
        try:
            if self.habit_id:
                self.ctx.store.update_habit(self.habit_id, **fields)
            else:
                self.ctx.store.create_habit(fields.pop("name"), **fields)
        except ValidationError as exc:
            self.error.show_error(str(exc))
            return
        self.accept()


# =============================================================================== goal
class GoalEditor(Modal):
    def __init__(self, ctx, goal_id: int | None = None):
        self.ctx = ctx
        self.goal_id = goal_id
        g = ctx.store.get_goal(goal_id) if goal_id else None
        super().__init__("Edit goal" if g else "New goal", 540,
                         subtitle=None if g else "A clear outcome, a way to measure it and — ideally — a date.")
        self.title_edit = QLineEdit(g.title if g else "")
        self.title_edit.setPlaceholderText("e.g. Submit the thesis draft, Read 24 books, Run a half marathon")
        self.title_edit.setMaxLength(120)
        self.body.addLayout(_field("Goal", self.title_edit))
        self.why = AutoTextEdit("Why does this matter to you? (optional)", 2, 6)
        if g:
            self.why.setPlainText(g.why)
        self.body.addLayout(_field("Why", self.why))
        self.kind = SegmentedControl([("milestones", "Milestones"), ("numeric", "A number"),
                                      ("focus", "Focus hours")], g.kind if g else "milestones", compact=True)
        self.kind.changed.connect(self._sync)
        self.kind_hint = label("", tone="faint", wrap=True)
        self.body.addLayout(_field("Measure progress by", self.kind))
        self.body.addWidget(self.kind_hint)
        tgt = QHBoxLayout()
        tgt.setSpacing(8)
        self.target = QLineEdit(f"{g.target_value:g}" if g and g.target_value else "")
        self.target.setPlaceholderText("Target, e.g. 24")
        self.target.setFixedWidth(150)
        self.unit = QLineEdit(g.unit if g else "")
        self.unit.setPlaceholderText("Unit, e.g. books")
        self.unit.setMaxLength(30)
        tgt.addWidget(self.target)
        tgt.addWidget(self.unit, 1)
        self.target_holder = QWidget()
        self.target_holder.setLayout(tgt)
        tgt.setContentsMargins(0, 0, 0, 0)
        self.body.addWidget(self.target_holder)
        dates = QHBoxLayout()
        dates.setSpacing(12)
        self.start = DateButton(ctx, g.start_date if g else ctx.today(), "Today", allow_clear=False)
        self.end = DateButton(ctx, g.target_date if g else None, "No target date")
        dates.addLayout(_field("Start", self.start))
        dates.addLayout(_field("Target date", self.end))
        dates.addStretch(1)
        self.body.addLayout(dates)
        self.color = ColorSwatches(g.color if g else PALETTE[0])
        self.body.addLayout(_field("Color", self.color))
        self.error = _Error()
        self.body.addWidget(self.error)
        self.add_button("Cancel", "ghost", self.reject)
        self.add_button("Save" if g else "Create goal", "primary", self._save)
        self._sync()

    def initial_focus(self):
        return self.title_edit

    def _sync(self, *_):
        kind = self.kind.value()
        self.target_holder.setVisible(kind != "milestones")
        self.unit.setVisible(kind == "numeric")
        self.target.setPlaceholderText("Target hours, e.g. 100" if kind == "focus" else "Target, e.g. 24")
        self.kind_hint.setText({
            "milestones": "Break the goal into checkpoints. Progress is the share of milestones reached.",
            "numeric": "Log progress as you go — books read, kilometres run, savings.",
            "focus": "Link projects to this goal; focus time on them counts automatically.",
        }[kind])
        if self.host:
            QTimer.singleShot(0, self.host.relayout)

    def _save(self) -> None:
        kind = self.kind.value()
        target = self.target.text().strip().replace(",", ".") or None
        fields = dict(title=self.title_edit.text(), kind=kind, why=self.why.toPlainText(),
                      target_value=target, unit=self.unit.text() if kind == "numeric" else "",
                      start_date=self.start.value or self.ctx.today(), target_date=self.end.value,
                      color=self.color.value())
        try:
            if self.goal_id:
                self.ctx.store.update_goal(self.goal_id, **fields)
            else:
                gid = self.ctx.store.create_goal(fields.pop("title"), **fields)
                QTimer.singleShot(0, lambda: self.ctx.window.show_goal(gid))
        except ValidationError as exc:
            self.error.show_error(str(exc))
            return
        self.accept()


# =============================================================================== log time
class LogTimeModal(Modal):
    def __init__(self, ctx):
        self.ctx = ctx
        super().__init__("Log focus time", 480, subtitle="Add time you focused away from the timer.")
        row = QHBoxLayout()
        row.setSpacing(12)
        self.day = DateButton(ctx, ctx.today(), "Today", allow_clear=False)
        row.addLayout(_field("Date", self.day))
        self.start = QTimeEdit()
        self.start.setDisplayFormat("HH:mm")
        default_start = (datetime.now() - timedelta(minutes=30)).time().replace(second=0, microsecond=0)
        self.start.setTime(default_start)
        self.start.setFixedWidth(90)
        row.addLayout(_field("Start", self.start))
        self.minutes = Stepper(30, 5, 600, 5, lambda v: format_duration(v * 60))
        row.addLayout(_field("Duration", self.minutes))
        row.addStretch(1)
        self.body.addLayout(row)
        self.task = QComboBox()
        self.task.addItem("No task", None)
        for t in ctx.store.list_today(ctx.today()) + ctx.store.list_upcoming(ctx.today())[:20]:
            self.task.addItem(t.title, ("task", t.id))
        for p in ctx.store.list_projects():
            self.task.addItem(f"Project · {p.name}", ("project", p.id))
        self.body.addLayout(_field("Worked on", self.task))
        self.note = QLineEdit()
        self.note.setPlaceholderText("Note (optional)")
        self.body.addLayout(_field("Note", self.note))
        self.error = _Error()
        self.body.addWidget(self.error)
        self.add_button("Cancel", "ghost", self.reject)
        self.add_button("Log time", "primary", self._save)

    def _save(self) -> None:
        t = self.start.time()
        start = datetime.combine(self.day.value or self.ctx.today(), dtime(t.hour(), t.minute()))
        seconds = self.minutes.value() * 60
        if start + timedelta(seconds=seconds) > datetime.now() + timedelta(minutes=1):
            self.error.show_error("That session would end in the future. Adjust the start time or duration.")
            return
        data = self.task.currentData()
        task_id = data[1] if data and data[0] == "task" else None
        project_id = data[1] if data and data[0] == "project" else None
        try:
            self.ctx.store.add_session(started_at=start, seconds=seconds, task_id=task_id, project_id=project_id,
                                       source="manual", note=self.note.text())
        except ValidationError as exc:
            self.error.show_error(str(exc))
            return
        self.ctx.toast(f"Logged {format_duration(seconds)} of focus.")
        self.accept()


# =============================================================================== quick add
class QuickAddModal(Modal):
    def __init__(self, ctx, defaults: dict | None = None):
        self.ctx = ctx
        self.defaults = defaults or {}
        super().__init__(None, 620, position="top", padding=16)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("What needs doing?  e.g. “Draft proposal tomorrow #Atlas !high ~1h”")
        self.edit.setStyleSheet(f"QLineEdit {{ font-size: 16px; padding: 10px 12px; background: {theme.SURFACE_2}; }}")
        self.edit.addAction(icons.icon("plus", theme.accent()), QLineEdit.ActionPosition.LeadingPosition)
        self.edit.textChanged.connect(lambda: self._timer.start())
        self.edit.returnPressed.connect(self._submit)
        self.edit.installEventFilter(self)
        self.body.addWidget(self.edit)
        self.chips = ParsedChips()
        self.body.addWidget(self.chips)
        ctx_bits = []
        if self.defaults.get("project_id"):
            p = ctx.store.get_project(self.defaults["project_id"])
            if p:
                ctx_bits.append(f"in {p.name}")
        if self.defaults.get("when_date"):
            ctx_bits.append(f"for {short_date(self.defaults['when_date'], ctx.today())}")
        hint = "Enter to add · Shift+Enter to add another · Esc to close"
        if ctx_bits:
            hint = "Adding " + " ".join(ctx_bits) + " · " + hint
        self.hint = label(hint, tone="faint")
        self.body.addWidget(self.hint)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._parse)
        self._added = 0

    def initial_focus(self):
        return self.edit

    def eventFilter(self, obj, event):  # noqa: N802
        from PySide6.QtCore import QEvent
        if obj is self.edit and event.type() == QEvent.Type.KeyPress and event.key() in (
                Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self._submit(keep_open=True)
            return True
        return False

    def _parse(self) -> None:
        text = self.edit.text().strip()
        if not text or not self.ctx.settings["smart_parsing"]:
            self.chips.show_parsed(None, self.ctx.today())
        else:
            projects = [(p.id, p.name) for p in self.ctx.store.list_projects()]
            self.chips.show_parsed(nlp.parse(text, self.ctx.today(), projects, self.ctx.first_weekday),
                                   self.ctx.today())
        if self.host:
            self.host.relayout()

    def _submit(self, keep_open: bool = False) -> None:
        tid = TaskActions(self.ctx).create_from_text(self.edit.text(), self.defaults)
        if not tid:
            return
        self._added += 1
        if keep_open:
            self.edit.clear()
            self.hint.setText(f"Added {self._added} task{'s' if self._added != 1 else ''} · keep going, or Esc to close")
            return
        task = self.ctx.store.get_task(tid)
        where = task.project_name or "Inbox"
        when = f" · {short_date(task.when_date, self.ctx.today())}" if task and task.when_date else ""
        self.ctx.toast(f"Added to {where}{when}", "Open", lambda: self.ctx.window.show_task(tid))
        self.accept()


# =============================================================================== shortcuts
SHORTCUTS = [
    ("Anywhere", [("Ctrl+K", "Search & commands"), ("Ctrl+N", "New task"), ("Ctrl+Shift+N", "New project"),
                  ("Ctrl+Shift+F", "Start / pause focus"), ("Ctrl+1 … 8", "Go to Today, Inbox, Upcoming, Logbook, "
                                                                        "Focus, Habits, Goals, Insights"),
                  ("Ctrl+,", "Settings"), ("F1", "This list"), ("Ctrl+Q", "Quit Morrow")]),
    ("Task lists", [("↑ / ↓", "Move selection"), ("Enter", "Open details"), ("Space", "Complete"),
                    ("T / M / S", "Schedule today / tomorrow (Morrow) / someday"),
                    ("0 – 3", "Priority none / low / medium / high"), ("F", "Start focus on task"),
                    ("Delete", "Delete (undo available)")]),
    ("Focus", [("Space", "Start / pause (on the Focus page)")]),
]


class ShortcutsModal(Modal):
    def __init__(self, ctx):
        super().__init__("Keyboard shortcuts", 560)
        for group, items in SHORTCUTS:
            self.body.addWidget(section_label(group))
            grid = QGridLayout()
            grid.setHorizontalSpacing(16)
            grid.setVerticalSpacing(6)
            for i, (keys, desc) in enumerate(items):
                k = QLabel(keys)
                k.setStyleSheet(f"background: {theme.SURFACE_3}; border: 1px solid {theme.BORDER_STRONG};"
                                f" border-radius: 5px; padding: 2px 7px; color: {theme.TEXT}; font-size: 12px;")
                grid.addWidget(k, i, 0, Qt.AlignmentFlag.AlignLeft)
                grid.addWidget(label(desc, tone="muted"), i, 1)
            grid.setColumnStretch(1, 1)
            self.body.addLayout(grid)
        ok = self.add_button("Done", "primary", self.accept)
        self.initial_focus = lambda: ok  # type: ignore[method-assign]


# =============================================================================== backups
class RestoreModal(Modal):
    def __init__(self, ctx):
        self.ctx = ctx
        super().__init__("Restore from backup", 560,
                         subtitle="Your current data is backed up first, so restoring can be undone.")
        self.list = QListWidget()
        self.list.setObjectName("PlainList")
        self.list.setMinimumHeight(260)
        backups = dbmod.list_backups(ctx.db.backups_dir)
        for p in backups:
            try:
                dt = datetime.fromtimestamp(p.stat().st_mtime)
                size = p.stat().st_size / 1024
            except OSError:
                continue
            kind = ("Automatic" if "-auto" in p.name else "Manual" if "-manual" in p.name else
                    "Before restore" if "pre-restore" in p.name else "Before import" if "pre-import" in p.name else
                    "Before update" if "pre-migration" in p.name else "Safety copy")
            item = QListWidgetItem(f"{dt:%a, %b} {dt.day}, {dt:%Y  %H:%M}    ·  {kind}  ·  {size:,.0f} KB")
            item.setData(Qt.ItemDataRole.UserRole, str(p))
            item.setIcon(icons.icon("history", theme.TEXT_3))
            self.list.addItem(item)
        if not backups:
            self.body.addWidget(label("No backups yet. Morrow creates one automatically every day, or use "
                                      "“Back up now”.", tone="muted", wrap=True))
        else:
            self.body.addWidget(self.list)
            self.list.setCurrentRow(0)
        self.add_button("Cancel", "ghost", self.reject)
        self.restore_btn = self.add_button("Restore", "primary", self._restore)
        self.restore_btn.setEnabled(bool(backups))
        self.list.itemDoubleClicked.connect(lambda _: self._restore())

    def _restore(self) -> None:
        item = self.list.currentItem()
        if not item:
            return
        path = Path(item.data(Qt.ItemDataRole.UserRole))
        self.ctx.window.restore_backup(path)
        self.accept()


class EraseModal(Modal):
    def __init__(self, ctx):
        self.ctx = ctx
        super().__init__("Erase all data?", 460)
        self.body.addWidget(label("This permanently deletes every task, project, habit, goal and focus session, "
                                  "and resets your settings. A final backup is saved first, so you can still "
                                  "restore it later.", tone="muted", wrap=True))
        self.confirm_edit = QLineEdit()
        self.confirm_edit.setPlaceholderText("Type ERASE to confirm")
        self.body.addWidget(self.confirm_edit)
        self.add_button("Cancel", "ghost", self.reject)
        self.ok = self.add_button("Erase everything", "dangerFilled", self._erase)
        self.ok.setEnabled(False)
        self.confirm_edit.textChanged.connect(lambda t: self.ok.setEnabled(t.strip() == "ERASE"))

    def initial_focus(self):
        return self.confirm_edit

    def _erase(self) -> None:
        if self.confirm_edit.text().strip() != "ERASE":
            return
        self.accept()
        self.ctx.window.erase_all()


# =============================================================================== recovery
class TimerRecoveryModal(Modal):
    def __init__(self, ctx, data: dict):
        self.ctx = ctx
        self.data = data
        super().__init__("Unfinished focus session", 460, closable=False, dismiss_on_outside=False)
        what = f" on “{data['task_title']}”" if data.get("task_title") else ""
        self.body.addWidget(label(f"Morrow closed while you were focusing{what}. "
                                  f"{format_duration(data['elapsed'])} had been recorded.", tone="muted", wrap=True))
        self.add_button("Discard", "ghost", lambda: self._done_with("discard"))
        self.add_button("Resume", "secondary", lambda: self._done_with("resume"))
        save = self.add_button("Save session", "primary", lambda: self._done_with("save"))
        self.initial_focus = lambda: save  # type: ignore[method-assign]

    def _done_with(self, action: str) -> None:
        self.ctx.timer.recover(self.data, action)
        if action == "save":
            self.ctx.toast(f"Saved {format_duration(self.data['elapsed'])} of focus.")
        elif action == "resume":
            self.ctx.window.navigate("focus")
        self.force_close()
