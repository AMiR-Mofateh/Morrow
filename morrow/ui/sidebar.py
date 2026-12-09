"""Sidebar navigation with counts, projects and the mini timer."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from . import brand, icons, theme
from ..core.dates import format_clock
from .widgets import IconButton, section_label


class NavButton(QAbstractButton):
    def __init__(self, route: str, text: str, icon: str | None = None, color: str | None = None, parent=None):
        super().__init__(parent)
        self.route = route
        self._text = text
        self._icon = icon
        self._color = color
        self._count = 0
        self._count_tone = "normal"
        self._active = False
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(32)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(text)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.f_text = theme.font(13)
        self.f_active = theme.font(13, QFont.Weight.DemiBold)
        self.f_count = theme.font(12, tabular=True)

    def set_text(self, text: str, color: str | None = None) -> None:
        self._text = text
        if color:
            self._color = color
        self.update()

    def set_count(self, n: int, tone: str = "normal") -> None:
        if n != self._count or tone != self._count_tone:
            self._count, self._count_tone = n, tone
            self.update()

    def set_active(self, active: bool) -> None:
        if active != self._active:
            self._active = active
            self.update()

    def enterEvent(self, e):  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, e):  # noqa: N802
        self._hover = False
        self.update()

    def sizeHint(self):  # noqa: N802
        return QSize(200, 32)

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(8, 1, -8, -1)
        if self._active:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SURFACE_3))
            p.drawRoundedRect(r, 7, 7)
        elif self._hover or self.hasFocus():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SURFACE_2))
            p.drawRoundedRect(r, 7, 7)
        x = r.left() + 10
        cy = r.center().y()
        if self._icon:
            col = theme.accent().lighter(118) if self._active else QColor(theme.TEXT_2)
            icons.draw(p, QRectF(x, cy - 8, 16, 16), self._icon, col)
        elif self._color:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(self._color))
            p.drawEllipse(QPointF(x + 8, cy + 0.5), 4.2, 4.2)
        x += 26
        right = r.right() - 10
        if self._count:
            p.setFont(self.f_count)
            text = str(self._count)
            fm = QFontMetrics(self.f_count)
            w = fm.horizontalAdvance(text)
            col = theme.DANGER if self._count_tone == "danger" else (theme.TEXT_2 if self._active else theme.TEXT_3)
            p.setPen(QColor(col))
            p.drawText(QRectF(right - w, r.top(), w + 1, r.height()), Qt.AlignmentFlag.AlignVCenter, text)
            right -= w + 10
        f = self.f_active if self._active else self.f_text
        p.setFont(f)
        p.setPen(QColor(theme.TEXT if (self._active or self._hover) else theme.TEXT_2))
        fm = QFontMetrics(f)
        p.drawText(QRectF(x, r.top(), right - x, r.height()), Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(self._text, Qt.TextElideMode.ElideRight, int(right - x)))


class SearchButton(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(34)
        self._hover = False
        self.setToolTip("Search and commands (Ctrl+K)")
        self.setAccessibleName("Search")
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def enterEvent(self, e):  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, e):  # noqa: N802
        self._hover = False
        self.update()

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(8.5, 1.5, -8.5, -1.5)
        p.setPen(QPen(QColor(theme.BORDER_STRONG if self._hover else theme.BORDER), 1))
        p.setBrush(QColor(theme.SURFACE_2 if self._hover else theme.SURFACE))
        p.drawRoundedRect(r, 8, 8)
        icons.draw(p, QRectF(r.left() + 10, r.center().y() - 7, 14, 14), "search", theme.TEXT_3)
        p.setFont(theme.font(13))
        p.setPen(QColor(theme.TEXT_3))
        p.drawText(QRectF(r.left() + 32, r.top(), r.width() - 80, r.height()), Qt.AlignmentFlag.AlignVCenter,
                   "Search")
        f = theme.font(11)
        p.setFont(f)
        text = "Ctrl K"
        w = QFontMetrics(f).horizontalAdvance(text) + 10
        box = QRectF(r.right() - w - 7, r.center().y() - 9, w, 18)
        p.setPen(QPen(QColor(theme.BORDER_STRONG), 1))
        p.setBrush(QColor(theme.SURFACE_3))
        p.drawRoundedRect(box, 4, 4)
        p.setPen(QColor(theme.TEXT_3))
        p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)


class BrandHeader(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(52)

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        brand.paint_app_icon(p, QRectF(18, 14, 24, 24))
        brand.paint_wordmark(p, QPointF(50, 21.5), 10.5)


class MiniTimer(QFrame):
    clicked = Signal()

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("MiniTimer")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"#MiniTimer {{ background: {theme.SURFACE_2}; border: 1px solid {theme.BORDER_STRONG};"
                           f" border-radius: 10px; }} #MiniTimer:hover {{ border-color: #3A3A45; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 6, 8)
        lay.setSpacing(8)
        col = QVBoxLayout()
        col.setSpacing(0)
        from .widgets import ElidedLabel, label
        self.time = label("")
        self.time.setFont(theme.font(16, QFont.Weight.DemiBold, tabular=True))
        col.addWidget(self.time)
        self.what = ElidedLabel("")
        self.what.setProperty("tone", "faint")
        self.what.setFont(theme.font(12))
        col.addWidget(self.what)
        lay.addLayout(col, 1)
        self.toggle = IconButton("pause", "Pause / resume (Ctrl+Shift+F)", 30, 14)
        self.toggle.clicked.connect(lambda: ctx.timer.toggle())
        lay.addWidget(self.toggle)
        self.hide()

    def sync(self) -> None:
        t = self.ctx.timer
        self.setVisible(t.is_active)
        if not t.is_active:
            return
        self.time.setText(format_clock(t.display_seconds()))
        col = theme.TEXT_2 if t.state == "paused" else (theme.TEXT if t.phase == "focus" else "#9AA0AE")
        self.time.setStyleSheet(f"color: {col};")
        if t.state == "paused":
            what = "Paused"
        elif t.phase == "focus":
            what = t.task_title or "Focusing"
        else:
            what = t.phase_label()
        self.what.setText(what)
        self.toggle.set_icon("play" if t.state == "paused" else "pause")

    def mousePressEvent(self, e):  # noqa: N802
        e.accept()

    def mouseReleaseEvent(self, e):  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


class Sidebar(QFrame):
    navigate = Signal(str)

    MAIN = [("today", "Today", "today"), ("inbox", "Inbox", "inbox"), ("upcoming", "Upcoming", "upcoming"),
            ("logbook", "Logbook", "logbook")]
    TOOLS = [("focus", "Focus", "focus"), ("habits", "Habits", "habits"), ("goals", "Goals", "goals"),
             ("insights", "Insights", "insights")]

    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("Sidebar")
        self.setFixedWidth(240)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 10)
        lay.setSpacing(0)
        lay.addWidget(BrandHeader())
        self.search = SearchButton()
        self.search.clicked.connect(lambda: ctx.window.open_palette())
        lay.addWidget(self.search)
        lay.addSpacing(12)
        self.buttons: dict[str, NavButton] = {}
        for route, text, icon in self.MAIN:
            lay.addWidget(self._nav(route, text, icon))
        lay.addSpacing(12)
        for route, text, icon in self.TOOLS:
            lay.addWidget(self._nav(route, text, icon))
        lay.addSpacing(16)
        head = QHBoxLayout()
        head.setContentsMargins(18, 0, 12, 4)
        proj_label = section_label("Projects")
        proj_label.setCursor(Qt.CursorShape.PointingHandCursor)
        proj_label.mousePressEvent = lambda e: self.navigate.emit("projects")  # type: ignore[assignment]
        proj_label.setToolTip("All projects")
        head.addWidget(proj_label, 1)
        add = IconButton("plus", "New project (Ctrl+Shift+N)", 24, 14)
        add.clicked.connect(lambda: ctx.window.open_project_editor())
        head.addWidget(add)
        lay.addLayout(head)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.project_box = QVBoxLayout(holder)
        self.project_box.setContentsMargins(0, 0, 0, 0)
        self.project_box.setSpacing(0)
        self.project_box.addStretch(1)
        scroll.setWidget(holder)
        lay.addWidget(scroll, 1)
        self.project_buttons: dict[int, NavButton] = {}
        self.mini = MiniTimer(ctx)
        self.mini.clicked.connect(lambda: self.navigate.emit("focus"))
        mini_wrap = QHBoxLayout()
        mini_wrap.setContentsMargins(10, 6, 10, 6)
        mini_wrap.addWidget(self.mini)
        lay.addLayout(mini_wrap)
        lay.addWidget(self._nav("settings", "Settings", "settings"))
        self._active = ""
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(30)
        self._refresh_timer.timeout.connect(self.refresh)
        ctx.dataChanged.connect(lambda topics: self._refresh_timer.start())
        self.refresh()

    def _nav(self, route: str, text: str, icon: str) -> NavButton:
        b = NavButton(route, text, icon)
        b.clicked.connect(lambda: self.navigate.emit(route))
        self.buttons[route] = b
        return b

    def set_active(self, route: str) -> None:
        self._active = route
        for r, b in self.buttons.items():
            b.set_active(r == route)
        for pid, b in self.project_buttons.items():
            b.set_active(route == f"project:{pid}")

    def refresh(self) -> None:
        store = self.ctx.store
        counts = store.counts(self.ctx.today())
        self.buttons["today"].set_count(counts["today"], "danger" if counts["overdue"] else "normal")
        self.buttons["inbox"].set_count(counts["inbox"])
        projects = store.list_projects()
        ids = [p.id for p in projects]
        if ids != list(self.project_buttons):
            for b in self.project_buttons.values():
                b.setParent(None)
                b.deleteLater()
            self.project_buttons.clear()
            for i, p in enumerate(projects):
                b = NavButton(f"project:{p.id}", p.name, None, p.color)
                b.clicked.connect(lambda _=False, pid=p.id: self.navigate.emit(f"project:{pid}"))
                self.project_box.insertWidget(i, b)
                self.project_buttons[p.id] = b
        for p in projects:
            b = self.project_buttons[p.id]
            b.set_text(p.name, p.color)
            b.set_count(counts["projects"].get(p.id, 0))
        self.set_active(self._active)
