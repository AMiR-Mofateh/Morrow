"""Task list (model / painted delegate / view), quick add and shared task actions."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from PySide6.QtCore import (QAbstractListModel, QEvent, QModelIndex, QPoint, QPointF, QRect, QRectF, QSize, Qt,
                            QTimer, Signal)
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QLabel, QLineEdit, QListView, QMenu,
                               QStyle, QStyledItemDelegate, QVBoxLayout, QWidget)

from . import icons, theme
from ..core import nlp, recurrence
from ..core.dates import format_duration, humanize_date, next_week, short_date, this_weekend
from ..core.models import Task
from ..core.store import ValidationError
from .datepicker import DatePopover
from .widgets import FlowLayout, Menu, paint_check_circle

PRIORITY_COLORS = {3: theme.DANGER, 2: theme.WARNING, 1: None, 0: theme.TEXT_3}


def priority_color(priority: int) -> QColor:
    c = PRIORITY_COLORS.get(priority)
    return theme.accent() if c is None else QColor(c)


# =============================================================================== actions
class TaskActions:
    """Task operations shared by lists, the inspector and the command palette."""

    def __init__(self, ctx):
        self.ctx = ctx

    @property
    def store(self):
        return self.ctx.store

    def _guard(self, fn, *args, **kw):
        try:
            return fn(*args, **kw)
        except ValidationError as exc:
            self.ctx.toast(str(exc))
        return None

    def set_done(self, task_id: int, done: bool) -> None:
        spawned = self._guard(self.store.set_task_done, task_id, done, self.ctx.today())
        if spawned:
            nxt = self.store.get_task(spawned)
            when = (nxt.when_date or nxt.due_date) if nxt else None
            if when:
                self.ctx.toast(f"Repeating task — next one is on {short_date(when)}.")

    def delete(self, task_id: int) -> None:
        task = self.store.get_task(task_id)
        if task is None:
            return
        self.store.delete_task(task_id)
        if self.ctx.window is not None:
            self.ctx.window.close_inspector_for("task", task_id)
        title = task.title if len(task.title) <= 38 else task.title[:36] + "…"
        self.ctx.toast(f"Deleted “{title}”", "Undo", lambda: self.store.restore_task(task_id))

    def set_when(self, task_id: int, d: date | None) -> None:
        self._guard(self.store.update_task, task_id, when_date=d)

    def set_due(self, task_id: int, d: date | None) -> None:
        self._guard(self.store.update_task, task_id, due_date=d)

    def set_priority(self, task_id: int, p: int) -> None:
        self._guard(self.store.update_task, task_id, priority=p)

    def move_to(self, task_id: int, project_id: int | None) -> None:
        self._guard(self.store.update_task, task_id, project_id=project_id)

    def start_focus(self, task_id: int) -> None:
        timer = self.ctx.timer
        if timer.is_active and timer.phase == "focus":
            timer.set_task(task_id)
            self.ctx.toast("Now focusing on this task.")
        else:
            if timer.is_active:
                timer.discard()
            timer.set_phase("focus")
            timer.start(task_id)
        if self.ctx.window is not None:
            self.ctx.window.navigate("focus")

    def pick_date(self, anchor: QWidget, current: date | None, on_pick, clear_text: str = "Clear") -> None:
        pop = DatePopover(current, self.ctx.first_weekday, clear_text=clear_text, parent=anchor)
        pop.picked.connect(on_pick)
        pop.popup_at(anchor)

    def create_from_text(self, text: str, defaults: dict | None = None) -> int | None:
        """Create a task from quick-add text. Returns the new id or None."""
        text = text.strip()
        if not text:
            return None
        defaults = defaults or {}
        today = self.ctx.today()
        if self.ctx.settings["smart_parsing"]:
            projects = [(p.id, p.name) for p in self.store.list_projects()]
            parsed = nlp.parse(text, today, projects, self.ctx.first_weekday)
        else:
            parsed = nlp.ParsedTask(title=text)
        title = parsed.title or text
        when = parsed.when_date
        if when is None and not parsed.someday and not parsed.due_date:
            when = defaults.get("when_date")
        project_id = parsed.project_id if parsed.project_id is not None else defaults.get("project_id")
        try:
            return self.store.create_task(
                title, project_id=project_id, when_date=when, due_date=parsed.due_date,
                priority=parsed.priority or 0, estimate_min=parsed.estimate_min, repeat_rule=parsed.repeat_rule,
                repeat_interval=parsed.repeat_interval, tags=parsed.tags)
        except ValidationError as exc:
            self.ctx.toast(str(exc))
            return None

    # -------------------------------------------------------------------- context menu
    def build_menu(self, task: Task, parent: QWidget, anchor: QWidget | None = None) -> QMenu:
        menu = Menu(parent)
        today = self.ctx.today()
        a = menu.addAction(icons.icon("edit", theme.TEXT_2), "Open")
        a.triggered.connect(lambda: self.ctx.window.show_task(task.id))
        a = menu.addAction(icons.icon("check", theme.TEXT_2), "Mark as not done" if task.done else "Complete")
        a.triggered.connect(lambda: self.set_done(task.id, not task.done))
        if not task.done:
            a = menu.addAction(icons.icon("play", theme.TEXT_2), "Start focus")
            a.triggered.connect(lambda: self.start_focus(task.id))
        menu.addSeparator()
        when = menu.addMenu(icons.icon("calendar", theme.TEXT_2), "When")
        for text, d in (("Today", today), ("Tomorrow", today + timedelta(days=1)),
                        ("This weekend", this_weekend(today)), ("Next week", next_week(today, self.ctx.first_weekday))):
            act = when.addAction(text)
            act.triggered.connect(lambda _=False, dd=d: self.set_when(task.id, dd))
        act = when.addAction("Pick a date…")
        act.triggered.connect(lambda: self.pick_date(anchor or parent, task.when_date,
                                                     lambda d: self.set_when(task.id, d), "No date"))
        when.addSeparator()
        act = when.addAction("No date (Someday)")
        act.triggered.connect(lambda: self.set_when(task.id, None))
        prio = menu.addMenu(icons.icon("flag", theme.TEXT_2), "Priority")
        for value, text in ((3, "High"), (2, "Medium"), (1, "Low"), (0, "None")):
            act = prio.addAction(text)
            act.setCheckable(True)
            act.setChecked(task.priority == value)
            act.triggered.connect(lambda _=False, v=value: self.set_priority(task.id, v))
        move = menu.addMenu(icons.icon("folder", theme.TEXT_2), "Move to")
        act = move.addAction("Inbox")
        act.setCheckable(True)
        act.setChecked(task.project_id is None)
        act.triggered.connect(lambda: self.move_to(task.id, None))
        for p in self.store.list_projects():
            act = move.addAction(icons.icon("dot", p.color), p.name)
            act.setCheckable(True)
            act.setChecked(task.project_id == p.id)
            act.triggered.connect(lambda _=False, pid=p.id: self.move_to(task.id, pid))
        menu.addSeparator()
        a = menu.addAction(icons.icon("trash", theme.DANGER), "Delete")
        a.triggered.connect(lambda: self.delete(task.id))
        return menu


# =============================================================================== model
@dataclass
class Header:
    key: str
    title: str
    count: int = 0
    tone: str = "normal"          # normal | danger | accent
    subtitle: str = ""
    collapsible: bool = False
    collapsed: bool = False


@dataclass
class MoreRow:
    text: str = "Show more"


@dataclass
class ListOptions:
    show_project: bool = True
    date_mode: str = "smart"      # smart | due | none
    stars: set = field(default_factory=set)


class TaskListModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows: list = []

    def rowCount(self, parent=QModelIndex()):  # noqa: N802
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        item = self.rows[index.row()]
        if role == Qt.ItemDataRole.UserRole:
            return item
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole):
            if isinstance(item, Task):
                return item.title
            if isinstance(item, Header):
                return item.title
            return getattr(item, "text", "")
        return None

    def flags(self, index):
        if not index.isValid():
            return Qt.ItemFlag.NoItemFlags
        item = self.rows[index.row()]
        if isinstance(item, Task):
            return Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        return Qt.ItemFlag.ItemIsEnabled

    def set_rows(self, rows: list) -> None:
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def row_of_task(self, task_id: int) -> int:
        for i, item in enumerate(self.rows):
            if isinstance(item, Task) and item.id == task_id:
                return i
        return -1

    def tasks(self) -> list[Task]:
        return [r for r in self.rows if isinstance(r, Task)]


# =============================================================================== delegate
TASK_ROW_H = 40
HEADER_H = 40


class TaskDelegate(QStyledItemDelegate):
    def __init__(self, view: "TaskListView"):
        super().__init__(view)
        self.view = view
        self.f_title = theme.font(13)
        self.f_title_done = theme.font(13)
        self.f_title_done.setStrikeOut(True)
        self.f_meta = theme.font(12)
        self.f_header = theme.font(12, QFont.Weight.DemiBold, spacing=0.2)
        self.fm_title = QFontMetrics(self.f_title)
        self.fm_meta = QFontMetrics(self.f_meta)

    def sizeHint(self, option, index):  # noqa: N802
        item = index.data(Qt.ItemDataRole.UserRole)
        if isinstance(item, Header):
            return QSize(option.rect.width(), HEADER_H if index.row() > 0 else HEADER_H - 10)
        if isinstance(item, MoreRow):
            return QSize(option.rect.width(), 40)
        return QSize(option.rect.width(), TASK_ROW_H)

    # geometry helpers shared by paint and hit testing
    @staticmethod
    def check_rect(rect: QRect) -> QRectF:
        return QRectF(rect.left() + 14, rect.center().y() - 8.5, 17, 17)

    @staticmethod
    def play_rect(rect: QRect) -> QRectF:
        return QRectF(rect.right() - 36, rect.center().y() - 12, 24, 24)

    def paint(self, p: QPainter, option, index):
        item = index.data(Qt.ItemDataRole.UserRole)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        if isinstance(item, Header):
            self._paint_header(p, option.rect, item, index.row() == 0)
        elif isinstance(item, MoreRow):
            hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
            p.setPen(QColor(theme.TEXT if hovered else theme.TEXT_2))
            p.setFont(self.f_meta)
            p.drawText(QRectF(option.rect), Qt.AlignmentFlag.AlignCenter, item.text)
        elif isinstance(item, Task):
            self._paint_task(p, option, item)
        p.restore()

    def _paint_header(self, p: QPainter, rect: QRect, h: Header, first: bool) -> None:
        r = QRectF(rect).adjusted(14, 0, -14, 0)
        base_y = r.bottom() - 9
        x = r.left()
        if h.collapsible:
            icons.draw(p, QRectF(x - 1, base_y - 11, 13, 13), "chevron-right" if h.collapsed else "chevron-down",
                       theme.TEXT_3)
            x += 16
        color = {"danger": theme.DANGER, "accent": theme.accent().lighter(125)}.get(h.tone, QColor(theme.TEXT_2))
        p.setFont(self.f_header)
        p.setPen(QColor(color))
        fm = QFontMetrics(self.f_header)
        p.drawText(QPointF(x, base_y), h.title)
        x += fm.horizontalAdvance(h.title) + 8
        p.setFont(self.f_meta)
        p.setPen(QColor(theme.TEXT_3))
        extra = h.subtitle
        if h.count:
            extra = f"{h.count}" + (f"  ·  {h.subtitle}" if h.subtitle else "")
        if extra:
            p.drawText(QPointF(x, base_y), extra)
        p.setPen(QPen(QColor(theme.BORDER), 1))
        p.drawLine(QPointF(r.left(), r.bottom() - 0.5), QPointF(r.right(), r.bottom() - 0.5))

    def _meta_items(self, t: Task, today: date) -> list[tuple]:
        """Right-aligned metadata, most important first: (kind, text, color, icon)."""
        opts = self.view.options
        items: list[tuple] = []
        if t.done and t.completed_at:
            items.append(("date", humanize_date(t.completed_at.date(), today), theme.TEXT_3, None))
        else:
            if t.due_date and opts.date_mode != "none":
                days = (t.due_date - today).days
                if days < 0:
                    text, col = (f"{-days}d overdue" if -days > 1 else "Due yesterday"), theme.DANGER
                elif days == 0:
                    text, col = "Due today", theme.WARNING
                else:
                    when = humanize_date(t.due_date, today)
                    text = "Due " + (when.lower() if when == "Tomorrow" else when)
                    col = theme.WARNING if days <= 2 else theme.TEXT_2
                items.append(("due", text, col, "flag"))
            if t.when_date and opts.date_mode == "smart" and t.when_date != today and not (
                    t.due_date and t.when_date >= t.due_date):
                if t.when_date < today:
                    items.append(("when", humanize_date(t.when_date, today), theme.TEXT_3, "calendar"))
                else:
                    items.append(("when", humanize_date(t.when_date, today), theme.TEXT_2, "calendar"))
        if opts.show_project and t.project_name:
            items.append(("project", t.project_name, theme.TEXT_2, t.project_color))
        if t.checklist_total:
            items.append(("check", f"{t.checklist_done}/{t.checklist_total}", theme.TEXT_3, "logbook"))
        if t.focus_seconds >= 60:
            items.append(("focus", format_duration(t.focus_seconds), theme.TEXT_3, "focus"))
        for tag in t.tags[:2]:
            items.append(("tag", "#" + tag, theme.TEXT_3, None))
        if t.repeat_rule:
            items.append(("icon", "", theme.TEXT_3, "repeat"))
        if t.notes.strip():
            items.append(("icon", "", theme.TEXT_3, "note"))
        return items

    def _paint_task(self, p: QPainter, option, t: Task) -> None:
        rect = option.rect
        view = self.view
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        bg = QRectF(rect).adjusted(4, 1, -4, -1)
        if selected:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SURFACE_2))
            p.drawRoundedRect(bg, 8, 8)
        elif hovered:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SURFACE))
            p.drawRoundedRect(bg, 8, 8)

        done = t.done or t.id in view.pending_done
        if t.id in view.pending_undone:
            done = False
        cr = self.check_rect(rect)
        hover_pos = view.hover_pos
        check_hover = hovered and hover_pos is not None and cr.adjusted(-6, -6, 6, 6).contains(hover_pos)
        paint_check_circle(p, cr, done, theme.accent(), check_hover, ring=priority_color(t.priority))

        x = cr.right() + 12
        right = rect.right() - 14
        show_play = hovered and not done
        if show_play:
            pr = self.play_rect(rect)
            play_hover = hover_pos is not None and pr.contains(hover_pos)
            if play_hover:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.accent_soft(60))
                p.drawRoundedRect(pr, 6, 6)
            icons.draw(p, pr.adjusted(6, 6, -6, -6), "play", theme.accent().lighter(130) if play_hover
                       else QColor(theme.TEXT_2))
        right -= 30  # play button reserve

        if t.id in view.options.stars and not done:
            icons.draw(p, QRectF(x, rect.center().y() - 7, 14, 14), "star-filled", theme.accent())
            x += 20

        # metadata, laid out right-to-left; drop items that don't fit
        today = view.today
        items = self._meta_items(t, today)
        min_title = max(120, int((right - x) * 0.42))
        placed: list[tuple[QRectF, tuple]] = []
        cursor = right
        fm = self.fm_meta
        for it in items:
            kind, text, col, icon = it
            if kind == "icon":
                w = 14
            elif kind == "project":
                w = 17 + min(150, fm.horizontalAdvance(text))
            else:
                w = fm.horizontalAdvance(text) + (17 if icon else 0)
            if cursor - w < x + min_title:
                continue
            r = QRectF(cursor - w, rect.top(), w, rect.height())
            placed.append((r, it))
            cursor -= w + 12
        cy = rect.center().y()
        p.setFont(self.f_meta)
        for r, (kind, text, col, icon) in placed:
            if kind == "icon":
                icons.draw(p, QRectF(r.left(), cy - 7, 14, 14), icon, col)
                continue
            tx = r.left()
            if kind == "project":
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(icon or theme.TEXT_3))
                p.drawEllipse(QPointF(tx + 4, cy + 0.5), 3.5, 3.5)
                tx += 14
                p.setPen(QColor(col))
                p.drawText(QRectF(tx, rect.top(), r.right() - tx, rect.height()),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                           fm.elidedText(text, Qt.TextElideMode.ElideRight, int(r.right() - tx)))
                continue
            if icon:
                icons.draw(p, QRectF(tx, cy - 6.5, 13, 13), icon, col)
                tx += 17
            p.setPen(QColor(col))
            p.drawText(QRectF(tx, rect.top(), r.right() - tx + 1, rect.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)

        title_w = int(cursor - x - 8)
        p.setFont(self.f_title_done if done else self.f_title)
        p.setPen(QColor(theme.TEXT_3 if done else theme.TEXT))
        title = self.fm_title.elidedText(t.title, Qt.TextElideMode.ElideRight, max(20, title_w))
        p.drawText(QRectF(x, rect.top(), max(20, title_w), rect.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, title)

    def editorEvent(self, event, model, option, index):  # noqa: N802
        item = index.data(Qt.ItemDataRole.UserRole)
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            if isinstance(item, Task):
                if self.check_rect(option.rect).adjusted(-7, -9, 7, 9).contains(pos):
                    self.view.toggle_task(item)
                    return True
                if not item.done and self.play_rect(option.rect).contains(pos):
                    self.view.focusRequested.emit(item.id)
                    return True
            elif isinstance(item, Header) and item.collapsible:
                self.view.headerClicked.emit(item.key)
                return True
            elif isinstance(item, MoreRow):
                self.view.moreRequested.emit()
                return True
        return False


# =============================================================================== view
class TaskListView(QListView):
    activated_task = Signal(int)
    focusRequested = Signal(int)
    headerClicked = Signal(str)
    moreRequested = Signal()

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.actions = TaskActions(ctx)
        self.options = ListOptions()
        self.today = ctx.today()
        self.hover_pos: QPointF | None = None
        self.pending_done: set[int] = set()
        self.pending_undone: set[int] = set()
        self._commit_timer = QTimer(self)
        self._commit_timer.setSingleShot(True)
        self._commit_timer.timeout.connect(self._commit_pending)
        self.model_ = TaskListModel(self)
        self.setModel(self.model_)
        self.delegate = TaskDelegate(self)
        self.setItemDelegate(self.delegate)
        self.setMouseTracking(True)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(18)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setUniformItemSizes(False)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)
        self.doubleClicked.connect(self._on_double)
        self.clicked.connect(self._on_click)
        self.focusRequested.connect(lambda tid: self.actions.start_focus(tid))
        self.setAccessibleName("Tasks")

    # ------------------------------------------------------------------ data
    def set_rows(self, rows: list, today: date | None = None) -> None:
        self.today = today or self.ctx.today()
        selected = self.current_task()
        sel_id = selected.id if selected else None
        scroll = self.verticalScrollBar().value()
        self.pending_done.clear()
        self.pending_undone.clear()
        self.model_.set_rows(rows)
        if sel_id is not None:
            row = self.model_.row_of_task(sel_id)
            if row >= 0:
                self.setCurrentIndex(self.model_.index(row))
        self.verticalScrollBar().setValue(scroll)

    def current_task(self) -> Task | None:
        idx = self.currentIndex()
        item = idx.data(Qt.ItemDataRole.UserRole) if idx.isValid() else None
        return item if isinstance(item, Task) else None

    def select_task(self, task_id: int) -> bool:
        row = self.model_.row_of_task(task_id)
        if row < 0:
            return False
        idx = self.model_.index(row)
        self.setCurrentIndex(idx)
        self.scrollTo(idx, QAbstractItemView.ScrollHint.EnsureVisible)
        return True

    # ------------------------------------------------------------------ completion with feedback
    def toggle_task(self, task: Task) -> None:
        if task.done and task.id not in self.pending_undone:
            self.actions.set_done(task.id, False)
            return
        if task.id in self.pending_done:
            self.pending_done.discard(task.id)
        else:
            self.pending_done.add(task.id)
        self.viewport().update()
        self._commit_timer.start(420)

    def _commit_pending(self) -> None:
        ids = list(self.pending_done)
        self.pending_done.clear()
        for tid in ids:
            self.actions.set_done(tid, True)

    # ------------------------------------------------------------------ interaction
    def _on_click(self, index) -> None:
        item = index.data(Qt.ItemDataRole.UserRole)
        if isinstance(item, Task) and self.ctx.window is not None and self.ctx.window.inspector_visible():
            self.ctx.window.show_task(item.id)

    def _on_double(self, index) -> None:
        item = index.data(Qt.ItemDataRole.UserRole)
        if isinstance(item, Task):
            self.activated_task.emit(item.id)

    def _context_menu(self, pos: QPoint) -> None:
        idx = self.indexAt(pos)
        item = idx.data(Qt.ItemDataRole.UserRole) if idx.isValid() else None
        if not isinstance(item, Task):
            return
        self.setCurrentIndex(idx)
        menu = self.actions.build_menu(item, self, self)
        menu.exec(self.viewport().mapToGlobal(pos))

    def mouseMoveEvent(self, event):  # noqa: N802
        old = self.hover_pos
        self.hover_pos = event.position()
        idx = self.indexAt(event.position().toPoint())
        if idx.isValid():
            self.viewport().update(self.visualRect(idx))
        if old is not None:
            old_idx = self.indexAt(old.toPoint())
            if old_idx.isValid() and old_idx != idx:
                self.viewport().update(self.visualRect(old_idx))
        item = idx.data(Qt.ItemDataRole.UserRole) if idx.isValid() else None
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if isinstance(item, (Header, MoreRow)) and (
            not isinstance(item, Header) or item.collapsible) else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):  # noqa: N802
        self.hover_pos = None
        self.viewport().update()
        super().leaveEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        task = self.current_task()
        key = event.key()
        mods = event.modifiers()
        if task is not None and not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)):
            today = self.ctx.today()
            if key == Qt.Key.Key_Space:
                self.toggle_task(task)
                return
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.activated_task.emit(task.id)
                return
            if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                self.actions.delete(task.id)
                return
            if key == Qt.Key.Key_T:
                self.actions.set_when(task.id, today)
                return
            if key == Qt.Key.Key_M:
                self.actions.set_when(task.id, today + timedelta(days=1))
                return
            if key == Qt.Key.Key_S:
                self.actions.set_when(task.id, None)
                return
            if key == Qt.Key.Key_F and not task.done:
                self.actions.start_focus(task.id)
                return
            if Qt.Key.Key_0 <= key <= Qt.Key.Key_3:
                self.actions.set_priority(task.id, key - Qt.Key.Key_0)
                return
        if key in (Qt.Key.Key_Down, Qt.Key.Key_Up) and not mods:
            self._move_selection(1 if key == Qt.Key.Key_Down else -1)
            return
        super().keyPressEvent(event)

    def _move_selection(self, step: int) -> None:
        rows = self.model_.rows
        cur = self.currentIndex().row() if self.currentIndex().isValid() else (-1 if step > 0 else len(rows))
        i = cur + step
        while 0 <= i < len(rows):
            if isinstance(rows[i], Task):
                idx = self.model_.index(i)
                self.setCurrentIndex(idx)
                self.scrollTo(idx)
                if self.ctx.window is not None and self.ctx.window.inspector_visible():
                    self.ctx.window.show_task(rows[i].id)
                return
            i += step

    def keyboardSearch(self, search):  # noqa: N802 - single letters are shortcuts here
        return


# =============================================================================== quick add
CHIP_COLORS = {
    "when": None, "repeat": None, "due": theme.WARNING, "warning": theme.DANGER,
    "priority": theme.TEXT_2, "project": theme.TEXT_2, "tag": theme.TEXT_2, "estimate": theme.TEXT_2,
}
CHIP_ICONS = {"when": "calendar", "due": "flag", "repeat": "repeat", "project": "folder", "priority": "flag",
              "tag": "tag", "estimate": "clock", "warning": "alert"}


class ParsedChips(QWidget):
    """Shows what the quick-add parser understood."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._flow = FlowLayout(self, spacing=6)
        self.setVisible(False)

    def show_parsed(self, parsed: nlp.ParsedTask | None, today: date, defaults: dict | None = None,
                    project_names: dict | None = None) -> None:
        while self._flow.count():
            item = self._flow.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        chips = parsed.chips(today) if parsed else []
        if not chips:
            self.setVisible(False)
            return
        for kind, text in chips:
            col = CHIP_COLORS.get(kind) or theme.accent().lighter(135).name()
            lab = QLabel()
            lab.setTextFormat(Qt.TextFormat.PlainText)
            lab.setText(text)
            lab.setStyleSheet(f"background: {theme.SURFACE_3}; color: {col}; border-radius: 6px; "
                              f"padding: 2px 8px; font-size: 12px;")
            self._flow.addWidget(lab)
        self.setVisible(True)
        self.updateGeometry()


class QuickAddLine(QFrame):
    """Inline "Add a task" field with natural-language parsing."""
    created = Signal(int)

    def __init__(self, ctx, placeholder: str = "Add a task", defaults=None, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self._defaults = defaults or (lambda: {})
        self.setObjectName("QuickAdd")
        self.setStyleSheet(
            f"#QuickAdd {{ background: transparent; border: none; }}"
            f"#QuickAdd QLineEdit {{ background: transparent; border: 1px solid transparent; border-radius: 8px;"
            f" padding: 7px 10px 7px 8px; font-size: 13px; }}"
            f"#QuickAdd QLineEdit:hover {{ background: {theme.SURFACE}; }}"
            f"#QuickAdd QLineEdit:focus {{ background: {theme.SURFACE}; border-color: {theme.BORDER_STRONG}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(6)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.addAction(icons.icon("plus", theme.accent()), QLineEdit.ActionPosition.LeadingPosition)
        self.edit.returnPressed.connect(self._submit)
        self.edit.textChanged.connect(self._schedule_parse)
        self.edit.setAccessibleName(placeholder)
        lay.addWidget(self.edit)
        self.chips = ParsedChips()
        chip_row = QHBoxLayout()
        chip_row.setContentsMargins(34, 0, 0, 4)
        chip_row.addWidget(self.chips, 1)
        lay.addLayout(chip_row)
        self._parse_timer = QTimer(self)
        self._parse_timer.setSingleShot(True)
        self._parse_timer.setInterval(120)
        self._parse_timer.timeout.connect(self._parse)

    def _schedule_parse(self) -> None:
        self._parse_timer.start()

    def _parse(self) -> None:
        text = self.edit.text().strip()
        if not text or not self.ctx.settings["smart_parsing"]:
            self.chips.show_parsed(None, self.ctx.today())
            return
        projects = [(p.id, p.name) for p in self.ctx.store.list_projects()]
        parsed = nlp.parse(text, self.ctx.today(), projects, self.ctx.first_weekday)
        self.chips.show_parsed(parsed, self.ctx.today())

    def _submit(self) -> None:
        text = self.edit.text()
        tid = TaskActions(self.ctx).create_from_text(text, self._defaults())
        if tid:
            self.edit.clear()
            self.chips.show_parsed(None, self.ctx.today())
            self.created.emit(tid)

    def focus(self) -> None:
        self.edit.setFocus(Qt.FocusReason.ShortcutFocusReason)
