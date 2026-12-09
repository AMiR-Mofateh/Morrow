"""Right-hand detail panels for tasks, habits and goals."""
from __future__ import annotations

from datetime import timedelta

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QCompleter, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QScrollArea, QVBoxLayout, QWidget)

from . import icons, theme
from ..core import habits as habit_logic
from ..core import recurrence
from ..core.dates import (format_duration, humanize_date, next_week, relative_time, short_date, this_weekend)
from ..core.store import ValidationError
from .charts import HabitHistory
from .datepicker import DatePopover
from .pages.goals import PACE, goal_value_text, time_left_text
from .tasks_ui import TaskActions
from .widgets import (AutoTextEdit, Button, CheckCircle, ColorDot, ElidedLabel, FlowLayout, IconButton, Menu,
                      ProgressBar, SegmentedControl, clear_layout, label, section_label)


class InspectorBase(QWidget):
    kind = ""
    closed = Signal()

    def __init__(self, ctx, item_id: int):
        super().__init__()
        self.ctx = ctx
        self.item_id = item_id
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.top = QHBoxLayout()
        self.top.setContentsMargins(18, 12, 10, 6)
        self.top.setSpacing(4)
        outer.addLayout(self.top)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.body = QVBoxLayout(holder)
        self.body.setContentsMargins(20, 4, 18, 20)
        self.body.setSpacing(14)
        scroll.setWidget(holder)
        outer.addWidget(scroll, 1)
        self._reload_timer = QTimer(self)
        self._reload_timer.setSingleShot(True)
        self._reload_timer.setInterval(30)
        self._reload_timer.timeout.connect(self.reload)
        ctx.dataChanged.connect(self._on_data)

    TOPICS: set[str] = {"all"}

    def _on_data(self, topics) -> None:
        if "all" in topics or topics & self.TOPICS:
            self._reload_timer.start()

    def add_close(self) -> None:
        close = IconButton("close", "Close (Esc)", 28, 14)
        close.clicked.connect(lambda: self.ctx.window.close_inspector())
        self.top.addWidget(close)

    def reload(self) -> None:  # pragma: no cover - overridden
        pass


def _prop_row(grid: QGridLayout, row: int, icon: str, text: str, widget: QWidget) -> None:
    ic = QLabel()
    ic.setPixmap(icons.icon(icon, theme.TEXT_3).pixmap(QSize(14, 14), ic.devicePixelRatioF()))
    ic.setFixedWidth(18)
    grid.addWidget(ic, row, 0, Qt.AlignmentFlag.AlignVCenter)
    lab = label(text, tone="muted")
    lab.setFixedWidth(74)
    grid.addWidget(lab, row, 1, Qt.AlignmentFlag.AlignVCenter)
    grid.addWidget(widget, row, 2)


def _chip(text: str = "") -> Button:
    b = Button(text, None, "chip")
    b.setMinimumHeight(28)
    return b


# =============================================================================== task
class TaskInspector(InspectorBase):
    kind = "task"
    TOPICS = {"tasks", "projects", "sessions"}

    def __init__(self, ctx, task_id: int):
        super().__init__(ctx, task_id)
        self.actions = TaskActions(ctx)
        self.crumb = ElidedLabel("")
        self.crumb.setProperty("tone", "faint")
        self.top.addWidget(self.crumb, 1)
        self.focus_btn = IconButton("play", "Start focus on this task (F)", 28, 14)
        self.focus_btn.clicked.connect(lambda: self.actions.start_focus(self.item_id))
        self.top.addWidget(self.focus_btn)
        more = IconButton("more", "More", 28, 16)
        more.clicked.connect(lambda: self._more(more))
        self.top.addWidget(more)
        self.add_close()

        head = QHBoxLayout()
        head.setSpacing(10)
        self.check = CheckCircle(False, None, 20)
        self.check.clicked.connect(lambda: self.actions.set_done(self.item_id, self.check.isChecked()))
        head.addWidget(self.check, 0, Qt.AlignmentFlag.AlignTop)
        self.title = AutoTextEdit("Task title", 1, 6, single_line=True)
        self.title.setProperty("flat", True)
        self.title.setFont(theme.font(17, QFont.Weight.DemiBold))
        self.title.committed.connect(self._save_title)
        self.title.setAccessibleName("Task title")
        head.addWidget(self.title, 1)
        self.body.addLayout(head)

        self.notes = AutoTextEdit("Add notes, links or context…", 3, 30)
        self.notes.setProperty("flat", True)
        self.notes.setStyleSheet(f"color: {theme.TEXT_2};")
        self.notes.textChanged.connect(lambda: self._notes_timer.start())
        self.notes.committed.connect(self._save_notes)
        self.notes.setAccessibleName("Notes")
        self._notes_timer = QTimer(self)
        self._notes_timer.setSingleShot(True)
        self._notes_timer.setInterval(800)
        self._notes_timer.timeout.connect(self._save_notes)
        self.body.addWidget(self.notes)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        self.when_btn = _chip()
        self.when_btn.clicked.connect(self._when_menu)
        _prop_row(grid, 0, "calendar", "When", self.when_btn)
        self.due_btn = _chip()
        self.due_btn.clicked.connect(self._pick_due)
        _prop_row(grid, 1, "flag", "Deadline", self.due_btn)
        self.project_btn = _chip()
        self.project_btn.clicked.connect(self._project_menu)
        _prop_row(grid, 2, "folder", "Project", self.project_btn)
        self.priority = SegmentedControl([(0, "None"), (1, "Low"), (2, "Med"), (3, "High")], 0, compact=True)
        self.priority.changed.connect(lambda v: self.actions.set_priority(self.item_id, v))
        _prop_row(grid, 3, "flag", "Priority", self.priority)
        self.repeat_btn = _chip()
        self.repeat_btn.clicked.connect(self._repeat_menu)
        _prop_row(grid, 4, "repeat", "Repeat", self.repeat_btn)
        self.estimate_btn = _chip()
        self.estimate_btn.clicked.connect(self._estimate_menu)
        _prop_row(grid, 5, "clock", "Estimate", self.estimate_btn)
        self.tags = TagEditor(ctx)
        self.tags.changed.connect(lambda names: self._update(tags=names))
        _prop_row(grid, 6, "tag", "Tags", self.tags)
        grid.setColumnStretch(2, 1)
        self.body.addLayout(grid)

        self.body.addWidget(self._divider())
        cl_head = QHBoxLayout()
        self.cl_title = section_label("Checklist")
        cl_head.addWidget(self.cl_title, 1)
        self.body.addLayout(cl_head)
        self.cl_box = QVBoxLayout()
        self.cl_box.setSpacing(0)
        self.body.addLayout(self.cl_box)
        self.cl_add = QLineEdit()
        self.cl_add.setPlaceholderText("Add a step")
        self.cl_add.setProperty("flat", True)
        self.cl_add.addAction(icons.icon("plus", theme.TEXT_3), QLineEdit.ActionPosition.LeadingPosition)
        self.cl_add.returnPressed.connect(self._add_item)
        self.body.addWidget(self.cl_add)

        self.body.addWidget(self._divider())
        self.focus_info = label("", tone="muted")
        frow = QHBoxLayout()
        frow.addWidget(self.focus_info, 1)
        self.start_btn = Button("Start focus", "play", "secondary", "sm")
        self.start_btn.clicked.connect(lambda: self.actions.start_focus(self.item_id))
        frow.addWidget(self.start_btn)
        self.body.addLayout(frow)
        self.meta = label("", tone="faint", wrap=True)
        self.body.addWidget(self.meta)
        self.body.addStretch(1)
        self.task = None
        self.reload()

    @staticmethod
    def _divider() -> QFrame:
        line = QFrame()
        line.setObjectName("Divider")
        line.setFixedHeight(1)
        return line

    # ------------------------------------------------------------------ data
    def reload(self) -> None:
        t = self.ctx.store.get_task(self.item_id)
        if t is None or t.deleted:
            self.ctx.window.close_inspector_for("task", self.item_id)
            return
        self.task = t
        today = self.ctx.today()
        self.crumb.setText(("Logbook · " if t.done else "") + (t.project_name or "Inbox"))
        self.check.setChecked(t.done)
        if not self.title.hasFocus():
            self.title.blockSignals(True)
            self.title.setPlainText(t.title)
            self.title.blockSignals(False)
        if not self.notes.hasFocus() and not self._notes_timer.isActive():
            self.notes.blockSignals(True)
            self.notes.setPlainText(t.notes)
            self.notes.blockSignals(False)
        self.when_btn.setText(humanize_date(t.when_date, today) if t.when_date else "Someday")
        self.due_btn.setText(short_date(t.due_date, today) if t.due_date else "Add deadline")
        if t.due_date and t.due_date < today and not t.done:
            self.due_btn.setStyleSheet(f"color: {theme.DANGER};")
        else:
            self.due_btn.setStyleSheet("")
        self.project_btn.setText(t.project_name or "Inbox")
        self.project_btn.setIcon(icons.icon("dot", t.project_color or theme.TEXT_3))
        self.priority.set_value(t.priority)
        self.repeat_btn.setText(recurrence.describe(t.repeat_rule, t.repeat_interval, t.when_date or t.due_date))
        self.estimate_btn.setText(format_duration(t.estimate_min * 60) if t.estimate_min else "No estimate")
        self.tags.set_tags(t.tags)
        self._load_checklist()
        secs, count = self.ctx.store.task_focus(t.id)
        self.focus_info.setText(f"Focused {format_duration(secs)} across {count} session{'s' if count != 1 else ''}"
                                if count else "No focus time yet")
        self.start_btn.setVisible(not t.done)
        self.focus_btn.setVisible(not t.done)
        bits = []
        if t.created_at:
            bits.append(f"Created {relative_time(t.created_at)}")
        if t.done and t.completed_at:
            bits.append(f"completed {relative_time(t.completed_at)}")
        elif t.updated_at and t.updated_at != t.created_at:
            bits.append(f"edited {relative_time(t.updated_at)}")
        self.meta.setText(" · ".join(bits))

    def _load_checklist(self) -> None:
        for i in range(self.cl_box.count()):
            row = self.cl_box.itemAt(i).widget()
            if isinstance(row, _ChecklistRow) and row.edit.hasFocus():
                return  # don't rebuild under the user's cursor
        clear_layout(self.cl_box)
        items = self.ctx.store.list_checklist(self.item_id)
        done = sum(1 for i in items if i.done)
        self.cl_title.setText(f"CHECKLIST  ·  {done}/{len(items)}" if items else "CHECKLIST")
        for it in items:
            self.cl_box.addWidget(_ChecklistRow(self.ctx, it))

    def _update(self, **fields) -> None:
        try:
            self.ctx.store.update_task(self.item_id, **fields)
        except ValidationError as exc:
            self.ctx.toast(str(exc))
            self.reload()

    def _save_title(self) -> None:
        if self.task is None:
            return
        text = " ".join(self.title.toPlainText().split())
        if not text:
            self.title.setPlainText(self.task.title)
            return
        if text != self.task.title:
            self._update(title=text)

    def _save_notes(self) -> None:
        self._notes_timer.stop()
        if self.task is None:
            return
        text = self.notes.toPlainText()
        if text != self.task.notes:
            self.task.notes = text
            self._update(notes=text)

    def _add_item(self) -> None:
        text = self.cl_add.text().strip()
        if not text:
            return
        try:
            self.ctx.store.add_checklist_item(self.item_id, text)
            self.cl_add.clear()
        except ValidationError as exc:
            self.ctx.toast(str(exc))

    # ------------------------------------------------------------------ menus
    def _when_menu(self) -> None:
        today = self.ctx.today()
        menu = Menu(self)
        for text, d in (("Today", today), ("Tomorrow", today + timedelta(days=1)),
                        ("This weekend", this_weekend(today)), ("Next week", next_week(today, self.ctx.first_weekday))):
            menu.addAction(text).triggered.connect(lambda _=False, dd=d: self._update(when_date=dd))
        menu.addAction("Pick a date…").triggered.connect(
            lambda: self.actions.pick_date(self.when_btn, self.task.when_date if self.task else None,
                                           lambda d: self._update(when_date=d), "Someday"))
        menu.addSeparator()
        menu.addAction("Someday (no date)").triggered.connect(lambda: self._update(when_date=None))
        menu.exec(self.when_btn.mapToGlobal(self.when_btn.rect().bottomLeft()))

    def _pick_due(self) -> None:
        self.actions.pick_date(self.due_btn, self.task.due_date if self.task else None,
                               lambda d: self._update(due_date=d), "No deadline")

    def _project_menu(self) -> None:
        menu = Menu(self)
        act = menu.addAction(icons.icon("inbox", theme.TEXT_2), "Inbox")
        act.triggered.connect(lambda: self._update(project_id=None))
        for p in self.ctx.store.list_projects():
            a = menu.addAction(icons.icon("dot", p.color), p.name)
            a.triggered.connect(lambda _=False, pid=p.id: self._update(project_id=pid))
        menu.addSeparator()
        menu.addAction(icons.icon("plus", theme.TEXT_2), "New project…").triggered.connect(
            lambda: self.ctx.window.open_project_editor(assign_task=self.item_id))
        menu.exec(self.project_btn.mapToGlobal(self.project_btn.rect().bottomLeft()))

    def _repeat_menu(self) -> None:
        menu = Menu(self)
        options = [(None, 1, "Doesn't repeat"), ("daily", 1, "Every day"), ("weekdays", 1, "Every weekday"),
                   ("weekly", 1, "Every week"), ("weekly", 2, "Every 2 weeks"), ("monthly", 1, "Every month"),
                   ("yearly", 1, "Every year")]
        for rule, n, text in options:
            a = menu.addAction(text)
            a.setCheckable(True)
            a.setChecked(self.task is not None and self.task.repeat_rule == rule and
                         (rule is None or self.task.repeat_interval == n))
            a.triggered.connect(lambda _=False, r=rule, k=n: self._set_repeat(r, k))
        menu.exec(self.repeat_btn.mapToGlobal(self.repeat_btn.rect().bottomLeft()))

    def _set_repeat(self, rule, n) -> None:
        fields = {"repeat_rule": rule, "repeat_interval": n}
        if rule and self.task and not self.task.when_date and not self.task.due_date:
            fields["when_date"] = self.ctx.today()
        self._update(**fields)

    def _estimate_menu(self) -> None:
        menu = Menu(self)
        for m in (15, 25, 30, 45, 60, 90, 120, 180, 240):
            menu.addAction(format_duration(m * 60)).triggered.connect(
                lambda _=False, v=m: self._update(estimate_min=v))
        menu.addSeparator()
        menu.addAction("No estimate").triggered.connect(lambda: self._update(estimate_min=None))
        menu.exec(self.estimate_btn.mapToGlobal(self.estimate_btn.rect().bottomLeft()))

    def _more(self, anchor) -> None:
        if self.task is None:
            return
        menu = self.actions.build_menu(self.task, self, anchor)
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))


class _ChecklistRow(QWidget):
    def __init__(self, ctx, item):
        super().__init__()
        self.ctx = ctx
        self.item = item
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 1, 0, 1)
        lay.setSpacing(6)
        c = CheckCircle(item.done, None, 16)
        c.clicked.connect(lambda: ctx.store.update_checklist_item(item.id, done=c.isChecked()))
        lay.addWidget(c)
        self.edit = QLineEdit(item.title)
        self.edit.setProperty("flat", True)
        if item.done:
            f = self.edit.font()
            f.setStrikeOut(True)
            self.edit.setFont(f)
            self.edit.setStyleSheet(f"color: {theme.TEXT_3};")
        self.edit.editingFinished.connect(self._rename)
        lay.addWidget(self.edit, 1)
        rm = IconButton("close", "Remove step", 22, 11)
        rm.clicked.connect(lambda: ctx.store.delete_checklist_item(item.id))
        lay.addWidget(rm)

    def _rename(self) -> None:
        text = self.edit.text().strip()
        if not text:
            self.edit.setText(self.item.title)
        elif text != self.item.title:
            self.item.title = text
            self.ctx.store.update_checklist_item(self.item.id, title=text)


class TagEditor(QWidget):
    changed = Signal(list)

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._tags: list[str] = []
        self.flow = FlowLayout(self, spacing=5)
        self.input = QLineEdit()
        self.input.setPlaceholderText("Add tag")
        self.input.setProperty("flat", True)
        self.input.setFixedWidth(110)
        self.input.returnPressed.connect(self._add)
        self._completer = None

    def set_tags(self, tags: list[str]) -> None:
        if self.input.hasFocus() and tags == self._tags:
            return
        self._tags = list(tags)
        while self.flow.count():
            it = self.flow.takeAt(0)
            if it.widget() and it.widget() is not self.input:
                it.widget().deleteLater()
        for t in self._tags:
            chip = QFrame()
            chip.setStyleSheet(f"QFrame {{ background: {theme.SURFACE_3}; border-radius: 6px; }}")
            cl = QHBoxLayout(chip)
            cl.setContentsMargins(8, 2, 2, 2)
            cl.setSpacing(2)
            cl.addWidget(label("#" + t, tone="muted"))
            x = IconButton("close", f"Remove #{t}", 18, 9)
            x.clicked.connect(lambda _=False, name=t: self._remove(name))
            cl.addWidget(x)
            self.flow.addWidget(chip)
        self.flow.addWidget(self.input)
        all_tags = self.ctx.store.all_tags()
        self._completer = QCompleter(all_tags, self)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.input.setCompleter(self._completer)
        self.updateGeometry()

    def _add(self) -> None:
        name = self.input.text().strip().lstrip("#@")
        self.input.clear()
        if name and name.casefold() not in (t.casefold() for t in self._tags):
            self.changed.emit(self._tags + [name])

    def _remove(self, name: str) -> None:
        self.changed.emit([t for t in self._tags if t != name])

    def hasHeightForWidth(self):  # noqa: N802
        return True

    def heightForWidth(self, w):  # noqa: N802
        return self.flow.heightForWidth(w)


# =============================================================================== habit
class HabitInspector(InspectorBase):
    kind = "habit"
    TOPICS = {"habits", "settings"}

    def __init__(self, ctx, habit_id: int):
        super().__init__(ctx, habit_id)
        self.top.addWidget(label("Habit", tone="faint"), 1)
        self.add_close()
        self.content = QVBoxLayout()
        self.content.setSpacing(14)
        self.body.addLayout(self.content)
        self.body.addStretch(1)
        self.reload()

    def reload(self) -> None:
        store = self.ctx.store
        h = store.get_habit(self.item_id)
        if h is None:
            self.ctx.window.close_inspector_for("habit", self.item_id)
            return
        clear_layout(self.content)
        today = self.ctx.today()
        checks = store.habit_checks(h.id)
        stats = habit_logic.compute(h, checks, today, self.ctx.first_weekday)
        head = QHBoxLayout()
        dot = QLabel()
        dot.setPixmap(icons.icon("habits", h.color).pixmap(QSize(20, 20), self.devicePixelRatioF()))
        head.addWidget(dot)
        name = label(h.name, size=17, weight=QFont.Weight.DemiBold, wrap=True)
        head.addWidget(name, 1)
        self.content.addLayout(head)
        self.content.addWidget(label(habit_logic.schedule_label(h) + (f" · since {short_date(h.start_date, today)}"
                                                                     if h.start_date else ""), tone="muted"))
        toggle = Button("Done today" if stats.done_today else "Mark done today",
                        "check", "secondary" if stats.done_today else "primary", "sm")
        toggle.clicked.connect(lambda: store.set_check(h.id, today, not stats.done_today))
        self.content.addWidget(toggle, 0, Qt.AlignmentFlag.AlignLeft)

        grid = QGridLayout()
        grid.setSpacing(10)
        unit = "week" if h.cadence == "weekly" else "day"
        cells = [("Current streak", f"{stats.current_streak} {unit}{'s' if stats.current_streak != 1 else ''}"),
                 ("Best streak", f"{stats.best_streak} {unit}{'s' if stats.best_streak != 1 else ''}"),
                 ("Consistency", f"{round(stats.consistency * 100)}%"),
                 ("Check-ins", str(stats.total))]
        for i, (k, v) in enumerate(cells):
            box = QFrame()
            box.setObjectName("Card")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(12, 10, 12, 10)
            bl.setSpacing(2)
            bl.addWidget(label(k, tone="faint"))
            val = label(v)
            val.setFont(theme.font(17, QFont.Weight.DemiBold, tabular=True))
            bl.addWidget(val)
            grid.addWidget(box, i // 2, i % 2)
        self.content.addLayout(grid)
        self.content.addWidget(section_label("Last 6 months"))
        hist = HabitHistory(weeks=22)
        hist.set_data(checks, h.scheduled_on, h.color, self.ctx.first_weekday, h.start_date)
        self.content.addWidget(hist)
        row = QHBoxLayout()
        row.setSpacing(8)
        e = Button("Edit", "edit", "secondary", "sm")
        e.clicked.connect(lambda: self.ctx.window.open_habit_editor(h.id))
        row.addWidget(e)
        a = Button("Archive", "archive", "ghost", "sm")
        a.clicked.connect(lambda: self._archive(h))
        row.addWidget(a)
        row.addStretch(1)
        d = IconButton("trash", "Delete habit…", 28, 15, color=theme.DANGER)
        d.clicked.connect(lambda: self.ctx.window.delete_habit(h.id))
        row.addWidget(d)
        self.content.addSpacing(6)
        self.content.addLayout(row)

    def _archive(self, h) -> None:
        self.ctx.store.update_habit(h.id, archived=True)
        self.ctx.window.close_inspector()
        self.ctx.toast(f"Archived “{h.name}”", "Undo", lambda: self.ctx.store.update_habit(h.id, archived=False))


# =============================================================================== goal
class GoalInspector(InspectorBase):
    kind = "goal"
    TOPICS = {"goals", "projects", "sessions"}

    def __init__(self, ctx, goal_id: int):
        super().__init__(ctx, goal_id)
        self.top.addWidget(label("Goal", tone="faint"), 1)
        self.add_close()
        self.content = QVBoxLayout()
        self.content.setSpacing(14)
        self.body.addLayout(self.content)
        self.body.addStretch(1)
        self.reload()

    def reload(self) -> None:
        store = self.ctx.store
        g = store.get_goal(self.item_id)
        if g is None:
            self.ctx.window.close_inspector_for("goal", self.item_id)
            return
        focus_widget = self.focusWidget()
        if isinstance(focus_widget, QLineEdit) and focus_widget.text():
            return  # don't wipe what the user is typing
        clear_layout(self.content)
        today = self.ctx.today()
        head = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(icons.icon("goals", g.color).pixmap(QSize(20, 20), self.devicePixelRatioF()))
        head.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)
        head.addWidget(label(g.title, size=17, weight=QFont.Weight.DemiBold, wrap=True), 1)
        self.content.addLayout(head)
        if g.why:
            self.content.addWidget(label(g.why, tone="muted", wrap=True))

        prog = QHBoxLayout()
        big = label(f"{round(g.progress * 100)}%")
        big.setFont(theme.font(30, QFont.Weight.DemiBold, tabular=True))
        prog.addWidget(big)
        col = QVBoxLayout()
        col.setSpacing(1)
        col.addStretch(1)
        col.addWidget(label(goal_value_text(g), tone="muted"))
        pace = g.pace(today)
        sub = time_left_text(g, today)
        if pace:
            sub = PACE[pace][0] + " · " + sub
        col.addWidget(label(sub, tone="faint"))
        prog.addLayout(col, 1)
        self.content.addLayout(prog)
        bar = ProgressBar(g.progress, g.color, 6)
        bar.set_value(g.progress, g.color, g.expected_progress(today) if g.status == "active" else None)
        self.content.addWidget(bar)
        if g.target_date:
            self.content.addWidget(label(f"{short_date(g.start_date, today)} → {short_date(g.target_date, today)}"
                                         "  ·  the marker shows where you'd be at an even pace", tone="faint",
                                         wrap=True))

        if g.kind == "milestones":
            self._milestones(g)
        elif g.kind == "numeric":
            self._numeric(g)
        else:
            self._focus(g, today)

        row = QHBoxLayout()
        row.setSpacing(8)
        e = Button("Edit", "edit", "secondary", "sm")
        e.clicked.connect(lambda: self.ctx.window.open_goal_editor(g.id))
        row.addWidget(e)
        if g.status == "active":
            done = Button("Mark achieved", "check", "secondary", "sm")
            done.clicked.connect(lambda: self._status(g, "achieved"))
            row.addWidget(done)
        else:
            reopen = Button("Reopen", "undo", "secondary", "sm")
            reopen.clicked.connect(lambda: self._status(g, "active"))
            row.addWidget(reopen)
        row.addStretch(1)
        more = IconButton("more", "More actions", 28, 16)

        def more_menu():
            m = Menu(self)
            if g.status == "active":
                m.addAction(icons.icon("archive", theme.TEXT_2), "Archive").triggered.connect(
                    lambda: self._status(g, "archived"))
            m.addAction(icons.icon("trash", theme.DANGER), "Delete goal…").triggered.connect(
                lambda: self.ctx.window.delete_goal(g.id))
            m.exec(more.mapToGlobal(more.rect().bottomLeft()))

        more.clicked.connect(more_menu)
        row.addWidget(more)
        self.content.addSpacing(6)
        self.content.addLayout(row)

    def _status(self, g, status: str) -> None:
        self.ctx.store.set_goal_status(g.id, status)
        if status == "achieved":
            self.ctx.toast(f"Goal achieved — “{g.title}”. Well done.")

    def _milestones(self, g) -> None:
        store = self.ctx.store
        self.content.addWidget(section_label("Milestones"))
        for m in store.list_milestones(g.id):
            r = QHBoxLayout()
            r.setSpacing(8)
            c = CheckCircle(m.done, g.color, 16)
            c.clicked.connect(lambda _=False, mid=m.id, cc=c: store.set_milestone_done(mid, cc.isChecked()))
            r.addWidget(c)
            e = QLineEdit(m.title)
            e.setProperty("flat", True)
            if m.done:
                e.setStyleSheet(f"color: {theme.TEXT_3};")
            e.editingFinished.connect(lambda mid=m.id, ed=e, old=m.title: self._rename_ms(mid, ed, old))
            r.addWidget(e, 1)
            x = IconButton("close", "Remove milestone", 22, 11)
            x.clicked.connect(lambda _=False, mid=m.id: store.delete_milestone(mid))
            r.addWidget(x)
            self.content.addLayout(r)
        add = QLineEdit()
        add.setPlaceholderText("Add a milestone")
        add.setProperty("flat", True)
        add.addAction(icons.icon("plus", theme.TEXT_3), QLineEdit.ActionPosition.LeadingPosition)
        add.returnPressed.connect(lambda: self._add_ms(g.id, add))
        self.content.addWidget(add)

    def _rename_ms(self, mid, edit, old) -> None:
        text = edit.text().strip()
        if not text:
            edit.setText(old)
        elif text != old:
            self.ctx.store.rename_milestone(mid, text)

    def _add_ms(self, gid, edit) -> None:
        text = edit.text().strip()
        if text:
            edit.clear()
            self.ctx.store.add_milestone(gid, text)

    def _numeric(self, g) -> None:
        store = self.ctx.store
        self.content.addWidget(section_label("Log progress"))
        r = QHBoxLayout()
        r.setSpacing(8)
        amount = QLineEdit()
        amount.setPlaceholderText(f"+1 {g.unit}".strip())
        amount.setFixedWidth(110)
        note = QLineEdit()
        note.setPlaceholderText("Note (optional)")
        add = Button("Add", None, "primary", "sm")

        def submit():
            raw = amount.text().strip().replace(",", ".").lstrip("+")
            if not raw:
                raw = "1"
            try:
                store.add_entry(g.id, float(raw), note.text().strip())
            except (ValueError, ValidationError) as exc:
                self.ctx.toast(str(exc) if isinstance(exc, ValidationError) else "Enter a number, e.g. 1 or 2.5")
                return
            amount.clear()
            note.clear()

        add.clicked.connect(submit)
        amount.returnPressed.connect(submit)
        note.returnPressed.connect(submit)
        r.addWidget(amount)
        r.addWidget(note, 1)
        r.addWidget(add)
        self.content.addLayout(r)
        entries = store.list_entries(g.id)
        if entries:
            self.content.addWidget(section_label("History"))
        for e in entries[:30]:
            row = QHBoxLayout()
            v = f"{e.amount:+g} {g.unit}".strip()
            val = label(v)
            val.setFont(theme.font(13, QFont.Weight.DemiBold, tabular=True))
            val.setFixedWidth(90)
            row.addWidget(val)
            row.addWidget(ElidedLabel(e.note or "—"), 1)
            row.addWidget(label(humanize_date(e.day, self.ctx.today()), tone="faint"))
            x = IconButton("close", "Remove entry", 22, 11)
            x.clicked.connect(lambda _=False, eid=e.id: store.delete_entry(eid))
            row.addWidget(x)
            self.content.addLayout(row)

    def _focus(self, g, today) -> None:
        store = self.ctx.store
        self.content.addWidget(section_label("Linked projects"))
        self.content.addWidget(label("Focus sessions on these projects count towards this goal.", tone="faint",
                                     wrap=True))
        linked = store.goal_projects(g.id)
        for p in linked:
            row = QHBoxLayout()
            row.addWidget(ColorDot(p.color, 9))
            row.addWidget(ElidedLabel(p.name), 1)
            row.addWidget(label(format_duration(p.focus_seconds) + " total", tone="faint"))
            x = IconButton("close", "Unlink", 22, 11)
            x.clicked.connect(lambda _=False, pid=p.id: store.update_project(pid, goal_id=None))
            row.addWidget(x)
            self.content.addLayout(row)
        others = [p for p in store.list_projects() if p.goal_id != g.id]
        if others:
            b = Button("Link a project", "link", "secondary", "sm")

            def menu():
                m = Menu(self)
                for p in others:
                    m.addAction(icons.icon("dot", p.color), p.name).triggered.connect(
                        lambda _=False, pid=p.id: store.update_project(pid, goal_id=g.id))
                m.exec(b.mapToGlobal(b.rect().bottomLeft()))

            b.clicked.connect(menu)
            self.content.addWidget(b, 0, Qt.AlignmentFlag.AlignLeft)
        elif not linked:
            self.content.addWidget(label("Create a project first, then link it here.", tone="faint"))
