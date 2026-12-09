"""Command palette (Ctrl+K): search everything and run any command from the keyboard."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QLineEdit, QListWidget, QListWidgetItem, QStyle,
                               QStyledItemDelegate)

from . import icons, theme
from .overlay import Modal
from .widgets import label


@dataclass
class PaletteItem:
    title: str
    action: Callable[[], None]
    icon: str = "arrow-right"
    icon_color: str | None = None
    subtitle: str = ""
    hint: str = ""
    kind: str = "Command"
    keywords: str = ""


def fuzzy_score(query: str, text: str) -> float:
    q, t = query.casefold().strip(), text.casefold()
    if not q:
        return 1.0
    if t.startswith(q):
        return 100.0 - len(t) * 0.01
    idx = t.find(q)
    if idx >= 0:
        boundary = idx == 0 or not t[idx - 1].isalnum()
        return (90.0 if boundary else 70.0) - idx * 0.2
    pos, last, score = 0, -2, 0.0
    for ch in q:
        if ch == " ":
            continue
        j = t.find(ch, pos)
        if j < 0:
            return 0.0
        score += 1.0 if j == last + 1 else (0.6 if j == 0 or not t[j - 1].isalnum() else 0.25)
        last, pos = j, j + 1
    return 20.0 + score * 2


class _Delegate(QStyledItemDelegate):
    def sizeHint(self, option, index):  # noqa: N802
        return QSize(option.rect.width(), 44)

    def paint(self, p: QPainter, option, index):
        item: PaletteItem = index.data(Qt.ItemDataRole.UserRole)
        if item is None:
            return
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(option.rect).adjusted(4, 1, -4, -1)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        if selected:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SURFACE_3))
            p.drawRoundedRect(r, 8, 8)
        icons.draw(p, QRectF(r.left() + 12, r.center().y() - 8, 16, 16), item.icon,
                   item.icon_color or (theme.TEXT if selected else theme.TEXT_2))
        x = r.left() + 40
        right = r.right() - 12
        f_meta = theme.font(12)
        fm_meta = QFontMetrics(f_meta)
        meta = item.hint or item.kind
        mw = fm_meta.horizontalAdvance(meta) + 4
        p.setFont(f_meta)
        if item.hint:
            box = QRectF(right - mw - 8, r.center().y() - 10, mw + 8, 20)
            p.setPen(QColor(theme.BORDER_STRONG))
            p.setBrush(QColor(theme.SURFACE_2))
            p.drawRoundedRect(box, 5, 5)
            p.setPen(QColor(theme.TEXT_2))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, meta)
            right = box.left() - 10
        else:
            p.setPen(QColor(theme.TEXT_3))
            p.drawText(QRectF(right - mw, r.top(), mw, r.height()), Qt.AlignmentFlag.AlignVCenter |
                       Qt.AlignmentFlag.AlignRight, meta)
            right -= mw + 10
        f_title = theme.font(13, QFont.Weight.Medium if selected else QFont.Weight.Normal)
        fm = QFontMetrics(f_title)
        p.setFont(f_title)
        p.setPen(QColor(theme.TEXT))
        avail = int(right - x)
        title = fm.elidedText(item.title, Qt.TextElideMode.ElideRight, avail)
        tw = fm.horizontalAdvance(title)
        p.drawText(QRectF(x, r.top(), avail, r.height()), Qt.AlignmentFlag.AlignVCenter, title)
        if item.subtitle and tw + 20 < avail:
            p.setFont(f_meta)
            p.setPen(QColor(theme.TEXT_3))
            sub = fm_meta.elidedText(item.subtitle, Qt.TextElideMode.ElideRight, int(avail - tw - 14))
            p.drawText(QRectF(x + tw + 12, r.top(), avail - tw - 12, r.height()), Qt.AlignmentFlag.AlignVCenter, sub)
        p.restore()


class CommandPalette(Modal):
    MAX_ROWS = 9

    def __init__(self, ctx, commands: list[PaletteItem]):
        self.ctx = ctx
        self.commands = commands
        super().__init__(None, 640, position="top", padding=10)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Search tasks, projects, habits and goals — or run a command")
        self.edit.setStyleSheet(f"QLineEdit {{ font-size: 15px; padding: 10px 10px; background: transparent;"
                                f" border: none; }}")
        self.edit.addAction(icons.icon("search", theme.TEXT_3), QLineEdit.ActionPosition.LeadingPosition)
        self.edit.installEventFilter(self)
        self.edit.textChanged.connect(lambda: self._timer.start())
        self.edit.returnPressed.connect(self._run_current)
        self.body.setSpacing(6)
        self.body.addWidget(self.edit)
        self.list = QListWidget()
        self.list.setItemDelegate(_Delegate(self.list))
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list.itemClicked.connect(lambda it: self._run(it))
        self.body.addWidget(self.list)
        self.empty = label("No matches. Press Enter to create a task with this title.", tone="faint")
        self.empty.setContentsMargins(12, 4, 12, 8)
        self.body.addWidget(self.empty)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._update)
        self._update()

    def initial_focus(self):
        return self.edit

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self.edit and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key in (Qt.Key.Key_Down, Qt.Key.Key_Up, Qt.Key.Key_PageDown, Qt.Key.Key_PageUp):
                step = {Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1, Qt.Key.Key_PageDown: 5, Qt.Key.Key_PageUp: -5}[key]
                n = self.list.count()
                if n:
                    row = max(0, min(n - 1, self.list.currentRow() + step))
                    self.list.setCurrentRow(row)
                return True
        return False

    def _entities(self, q: str) -> list[tuple[float, PaletteItem]]:
        store = self.ctx.store
        w = self.ctx.window
        out: list[tuple[float, PaletteItem]] = []
        for t in store.search_tasks(q, 14):
            score = fuzzy_score(q, t.title) or 40.0
            if t.done:
                score -= 15
            out.append((score + 5, PaletteItem(
                t.title, (lambda tid=t.id: w.show_task(tid)), "logbook" if t.done else "check",
                theme.TEXT_3 if t.done else None, (t.project_name or "Inbox") + (" · done" if t.done else ""),
                kind="Task")))
        for p in store.list_projects(include_archived=True):
            s = fuzzy_score(q, p.name)
            if s:
                out.append((s + 8, PaletteItem(p.name, (lambda pid=p.id: w.navigate(f"project:{pid}")), "dot",
                                               p.color, f"{p.open_count} open" + (" · archived" if p.archived else ""),
                                               kind="Project")))
        for h in store.list_habits():
            s = fuzzy_score(q, h.name)
            if s:
                out.append((s, PaletteItem(h.name, (lambda hid=h.id: w.show_habit(hid)), "habits", h.color,
                                           kind="Habit")))
        for g in store.list_goals(("active", "achieved")):
            s = fuzzy_score(q, g.title)
            if s:
                out.append((s, PaletteItem(g.title, (lambda gid=g.id: w.show_goal(gid)), "goals", g.color,
                                           f"{round(g.progress * 100)}%", kind="Goal")))
        return out

    def _update(self) -> None:
        q = self.edit.text().strip()
        scored: list[tuple[float, PaletteItem]] = []
        for c in self.commands:
            s = max(fuzzy_score(q, c.title), fuzzy_score(q, c.keywords) * 0.8 if c.keywords else 0)
            if s:
                scored.append((s + (12 if not q else 10), c))
        if q:
            scored += self._entities(q)
        scored.sort(key=lambda x: -x[0])
        self.list.clear()
        for _, item in scored[:40]:
            it = QListWidgetItem()
            it.setData(Qt.ItemDataRole.UserRole, item)
            it.setData(Qt.ItemDataRole.DisplayRole, item.title)
            self.list.addItem(it)
        n = self.list.count()
        self.list.setFixedHeight(min(n, self.MAX_ROWS) * 44 + (4 if n else 0))
        self.list.setVisible(n > 0)
        self.empty.setVisible(n == 0 and bool(q))
        if n:
            self.list.setCurrentRow(0)
        if self.host:
            self.host.relayout()

    def _run_current(self) -> None:
        item = self.list.currentItem()
        if item is not None:
            self._run(item)
            return
        text = self.edit.text().strip()
        if text:
            from .tasks_ui import TaskActions
            tid = TaskActions(self.ctx).create_from_text(text, {})
            if tid:
                self.accept()
                self.ctx.toast("Task added to your Inbox", "Open", lambda: self.ctx.window.show_task(tid))

    def _run(self, it: QListWidgetItem) -> None:
        item: PaletteItem = it.data(Qt.ItemDataRole.UserRole)
        self.accept()
        QTimer.singleShot(0, item.action)
