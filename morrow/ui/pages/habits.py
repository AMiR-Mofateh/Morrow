"""Habits: check-ins for the last seven days, streaks and consistency."""
from __future__ import annotations

from datetime import timedelta

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import icons, theme
from ...core import habits as habit_logic
from ...core.dates import WEEKDAY_SHORT, short_date
from ..widgets import Button, ColorDot, ElidedLabel, EmptyState, clear_layout, label, paint_check_circle, \
    section_label
from .base import ScrollPage

DAYS = 7
CELL = 30


class DayCells(QWidget):
    toggled = Signal(object)   # date

    def __init__(self, habit, checks: set, today, parent=None):
        super().__init__(parent)
        self.habit = habit
        self.checks = checks
        self.today = today
        self._hover = -1
        self.setFixedSize(DAYS * CELL, CELL)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def day(self, i: int):
        return self.today - timedelta(days=DAYS - 1 - i)

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(self.habit.color)
        for i in range(DAYS):
            d = self.day(i)
            r = QRectF(i * CELL + 5, 5, CELL - 10, CELL - 10)
            checked = d in self.checks
            scheduled = self.habit.scheduled_on(d)
            if checked:
                paint_check_circle(p, r, True, color)
            elif scheduled or i == self._hover:
                ring = QColor(theme.TEXT_4) if d != self.today else color.darker(130)
                paint_check_circle(p, r, False, color, hover=(i == self._hover), ring=ring)
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(theme.SURFACE_4))
                p.drawEllipse(r.center(), 2.2, 2.2)

    def mouseMoveEvent(self, event):  # noqa: N802
        i = int(event.position().x() // CELL)
        i = i if 0 <= i < DAYS else -1
        if i != self._hover:
            self._hover = i
            d = self.day(i) if i >= 0 else None
            self.setToolTip(short_date(d) if d else "")
            self.update()

    def leaveEvent(self, event):  # noqa: N802
        self._hover = -1
        self.update()

    def mousePressEvent(self, event):  # noqa: N802
        event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        i = int(event.position().x() // CELL)
        if 0 <= i < DAYS and self.rect().contains(event.position().toPoint()):
            self.toggled.emit(self.day(i))


class _HabitRow(QFrame):
    """One habit. Built once, then updated in place on refresh (no widget churn)."""

    def __init__(self, ctx, habit, checks, stats, today):
        super().__init__()
        self.ctx = ctx
        self.habit = habit
        self.setObjectName("HabitRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"#HabitRow {{ background: transparent; border-radius: 10px; }}"
                           f"#HabitRow:hover {{ background: {theme.SURFACE}; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(14)
        self.dot = ColorDot(habit.color, 10)
        lay.addWidget(self.dot)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.name = ElidedLabel(habit.name)
        self.name.setFont(theme.font(14, QFont.Weight.Medium))
        col.addWidget(self.name)
        self.schedule = label("", tone="faint")
        col.addWidget(self.schedule)
        lay.addLayout(col, 1)
        self.cells = DayCells(habit, checks, today)
        self.cells.toggled.connect(self._toggle)
        lay.addWidget(self.cells)
        s_col = QVBoxLayout()
        s_col.setSpacing(1)
        self.streak = label("")
        self.streak.setFont(theme.font(14, QFont.Weight.DemiBold, tabular=True))
        self.streak.setAlignment(Qt.AlignmentFlag.AlignRight)
        s_col.addWidget(self.streak)
        self.streak_sub = label("", tone="faint")
        self.streak_sub.setAlignment(Qt.AlignmentFlag.AlignRight)
        s_col.addWidget(self.streak_sub)
        w = QWidget()
        w.setFixedWidth(104)
        w.setLayout(s_col)
        lay.addWidget(w)
        self.pct = label("")
        self.pct.setFont(theme.font(14, QFont.Weight.DemiBold, tabular=True))
        self.pct.setFixedWidth(52)
        self.pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self.pct)
        self.update_data(habit, checks, stats, today)

    def update_data(self, habit, checks, stats, today) -> None:
        self.habit = habit
        self.dot.set_color(habit.color)
        self.name.setText(habit.name)
        self.schedule.setText(habit_logic.schedule_label(habit))
        self.cells.habit, self.cells.checks, self.cells.today = habit, checks, today
        self.cells.update()
        if habit.cadence == "weekly":
            self.streak.setText(f"{stats.current_streak} wk" if stats.current_streak else "—")
            self.streak_sub.setText(f"{stats.week_count}/{habit.weekly_target} this week")
        else:
            self.streak.setText(f"{stats.current_streak} d" if stats.current_streak else "—")
            self.streak_sub.setText(f"best {stats.best_streak} d")
        self.pct.setText(f"{round(stats.consistency * 100)}%")
        self.pct.setToolTip("Consistency over the last 30 days" if habit.cadence == "daily"
                            else "Share of weekly target met over the last 4 weeks")

    def _toggle(self, d) -> None:
        try:
            self.ctx.store.toggle_check(self.habit.id, d)
        except ValueError as exc:
            self.ctx.toast(str(exc))

    def mousePressEvent(self, event):  # noqa: N802
        event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.ctx.window.show_habit(self.habit.id)


class _WeekLetters(QWidget):
    def __init__(self):
        super().__init__()
        self.today = None
        self.setFixedSize(DAYS * CELL, 18)

    def paintEvent(self, event):  # noqa: N802
        if self.today is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setFont(theme.font(11, QFont.Weight.DemiBold))
        for i in range(DAYS):
            d = self.today - timedelta(days=DAYS - 1 - i)
            p.setPen(QColor(theme.TEXT if d == self.today else theme.TEXT_3))
            p.drawText(QRectF(i * CELL, 0, CELL, 18), Qt.AlignmentFlag.AlignCenter, WEEKDAY_SHORT[d.weekday()][:2])


class HabitsPage(ScrollPage):
    route = "habits"
    TOPICS = {"habits", "settings"}

    def __init__(self, ctx):
        super().__init__(ctx, max_width=1100)
        head, _, self.subtitle = self.make_header("Habits", "Small actions, repeated")
        b = Button("New habit", "plus", "primary")
        b.clicked.connect(lambda: ctx.window.open_habit_editor())
        head.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        self.header_row = QHBoxLayout()
        self.header_row.setContentsMargins(12, 0, 12, 0)
        self.body.addLayout(self.header_row)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(2)
        self.body.addLayout(self.rows)
        self.archived_box = QVBoxLayout()
        self.archived_box.setSpacing(6)
        self.body.addLayout(self.archived_box)
        self.body.addStretch(1)
        self._show_archived = False
        self._rows: dict[int, _HabitRow] = {}
        self._empty = None
        self._letters = None

    def refresh(self) -> None:
        store = self.ctx.store
        today = self.ctx.today()
        habits = store.list_habits(include_archived=True)
        active = [h for h in habits if not h.archived]
        archived = [h for h in habits if h.archived]
        clear_layout(self.archived_box)
        if not active:
            for row in self._rows.values():
                row.setParent(None)
                row.deleteLater()
            self._rows.clear()
            clear_layout(self.header_row)
            if self._empty is None:
                self._empty = EmptyState(
                    "habits", "No habits yet",
                    "Pick one small thing you want to do regularly — read 20 pages, a 10-minute walk, "
                    "no screens after 11 PM. Morrow tracks the streak for you.",
                    "New habit", lambda: self.ctx.window.open_habit_editor())
                self.rows.addWidget(self._empty)
            self.subtitle.setText("Small actions, repeated")
        else:
            if self._empty is not None:
                self._empty.setParent(None)
                self._empty.deleteLater()
                self._empty = None
            if self.header_row.count() == 0:
                self._build_header()
            self._letters.today = today
            self._letters.update()
            checks = store.checks_between(today - timedelta(days=800), today)
            done_today = due_today = 0
            keep = set()
            for i, h in enumerate(active):
                hc = checks.get(h.id, set())
                stats = habit_logic.compute(h, hc, today, self.ctx.first_weekday)
                if habit_logic.is_due_today(h, stats, today):
                    due_today += 1
                    done_today += 1 if stats.done_today else 0
                row = self._rows.get(h.id)
                if row is None:
                    row = _HabitRow(self.ctx, h, hc, stats, today)
                    self._rows[h.id] = row
                else:
                    row.update_data(h, hc, stats, today)
                if self.rows.indexOf(row) != i:
                    self.rows.insertWidget(i, row)
                keep.add(h.id)
            for hid in [k for k in self._rows if k not in keep]:
                row = self._rows.pop(hid)
                row.setParent(None)
                row.deleteLater()
            self.subtitle.setText(f"{done_today} of {due_today} done today" if due_today else "Nothing due today")
        if archived:
            toggle = Button(("Hide" if self._show_archived else "Show") + f" archived habits ({len(archived)})",
                            "chevron-down" if self._show_archived else "chevron-right", "ghost", "sm")
            toggle.clicked.connect(self._toggle_archived)
            self.archived_box.addSpacing(10)
            self.archived_box.addWidget(toggle, 0, Qt.AlignmentFlag.AlignLeft)
            if self._show_archived:
                for h in archived:
                    row = QHBoxLayout()
                    row.setContentsMargins(12, 0, 0, 0)
                    row.addWidget(ColorDot(h.color, 8))
                    row.addWidget(label(h.name, tone="muted"), 1)
                    restore = Button("Restore", None, "ghost", "sm")
                    restore.clicked.connect(lambda _=False, hid=h.id: self.ctx.store.update_habit(hid, archived=False))
                    row.addWidget(restore)
                    delete = Button("Delete", None, "ghost", "sm")
                    delete.clicked.connect(lambda _=False, hid=h.id: self.ctx.window.delete_habit(hid))
                    row.addWidget(delete)
                    self.archived_box.addLayout(row)

    def _build_header(self) -> None:
        self.header_row.addStretch(1)
        self._letters = _WeekLetters()
        self.header_row.addWidget(self._letters)
        self.header_row.addSpacing(14)
        st = label("Streak", tone="faint")
        st.setFixedWidth(104)
        st.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.header_row.addWidget(st)
        self.header_row.addSpacing(14)
        c = label("30 days", tone="faint")
        c.setFixedWidth(52)
        c.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.header_row.addWidget(c)

    def _toggle_archived(self) -> None:
        self._show_archived = not self._show_archived
        self.mark_dirty()
