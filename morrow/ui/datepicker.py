"""Compact calendar popover with quick picks."""
from __future__ import annotations

import calendar
from datetime import date, timedelta

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import theme
from ..core.dates import MONTH_NAMES, WEEKDAY_SHORT, next_week, this_weekend
from .widgets import IconButton


class _MonthGrid(QWidget):
    picked = Signal(object)

    CELL = 32

    def __init__(self, first_weekday: int, parent=None):
        super().__init__(parent)
        self.first_weekday = first_weekday
        self.month = date.today().replace(day=1)
        self.selected: date | None = None
        self.minimum: date | None = None
        self._hover: date | None = None
        self.setMouseTracking(True)
        self.setFixedSize(QSize(self.CELL * 7, self.CELL * 7 - 6))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _days(self) -> list[date]:
        start = self.month - timedelta(days=(self.month.weekday() - self.first_weekday) % 7)
        return [start + timedelta(days=i) for i in range(42)]

    def _cell(self, i: int) -> QRectF:
        row, col = divmod(i, 7)
        return QRectF(col * self.CELL, 22 + row * (self.CELL - 4), self.CELL, self.CELL - 4)

    def _at(self, pos) -> date | None:
        for i, d in enumerate(self._days()):
            if self._cell(i).contains(pos):
                return d
        return None

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(theme.font(11, QFont.Weight.DemiBold))
        p.setPen(QColor(theme.TEXT_3))
        for col in range(7):
            wd = (self.first_weekday + col) % 7
            p.drawText(QRectF(col * self.CELL, 0, self.CELL, 18), Qt.AlignmentFlag.AlignCenter, WEEKDAY_SHORT[wd][:2])
        today = date.today()
        p.setFont(theme.font(12, tabular=True))
        for i, d in enumerate(self._days()):
            r = self._cell(i).adjusted(2, 1, -2, -1)
            in_month = d.month == self.month.month
            disabled = self.minimum is not None and d < self.minimum
            if d == self.selected:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.accent_fill()[1])
                p.drawRoundedRect(r, 7, 7)
                p.setPen(QColor("#FFFFFF"))
            else:
                if d == self._hover and not disabled:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(QColor(theme.SURFACE_3))
                    p.drawRoundedRect(r, 7, 7)
                if d == today:
                    p.setPen(theme.accent().lighter(125))
                elif disabled:
                    p.setPen(QColor(theme.TEXT_4))
                else:
                    p.setPen(QColor(theme.TEXT if in_month else theme.TEXT_4))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, str(d.day))
            if d == today and d != self.selected:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.accent())
                p.drawEllipse(r.center() + QPoint(0, 9), 1.6, 1.6)

    def mouseMoveEvent(self, event):  # noqa: N802
        d = self._at(event.position())
        if d != self._hover:
            self._hover = d
            self.update()

    def leaveEvent(self, event):  # noqa: N802
        self._hover = None
        self.update()

    def mouseReleaseEvent(self, event):  # noqa: N802
        d = self._at(event.position())
        if d is not None and not (self.minimum and d < self.minimum):
            self.picked.emit(d)

    def keyPressEvent(self, event):  # noqa: N802
        cur = self.selected or date.today()
        moves = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1, Qt.Key.Key_Up: -7, Qt.Key.Key_Down: 7}
        if event.key() in moves:
            self.selected = cur + timedelta(days=moves[event.key()])
            self.month = self.selected.replace(day=1)
            popover = self.parent()
            if hasattr(popover, "_sync_title"):
                popover._sync_title()
            self.update()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.picked.emit(cur)
        else:
            super().keyPressEvent(event)


class DatePopover(QFrame):
    """Popup calendar. Emits ``picked(date | None)``; None means "clear"."""
    picked = Signal(object)

    def __init__(self, selected: date | None = None, first_weekday: int = 0, allow_clear: bool = True,
                 clear_text: str = "Clear", parent: QWidget | None = None, quick: bool = True):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setObjectName("DatePopover")
        self.setStyleSheet(
            f"#DatePopover {{ background: #121216; border: 1px solid {theme.BORDER_STRONG}; border-radius: 10px; }}"
            f"#DatePopover QPushButton#Quick {{ background: {theme.SURFACE_2}; border: 1px solid {theme.BORDER};"
            f" border-radius: 6px; padding: 4px 8px; font-size: 12px; color: {theme.TEXT_2}; }}"
            f"#DatePopover QPushButton#Quick:hover {{ background: {theme.SURFACE_3}; color: {theme.TEXT}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 10)
        lay.setSpacing(10)
        today = date.today()
        if quick:
            row = QHBoxLayout()
            row.setSpacing(6)
            for text, d in (("Today", today), ("Tomorrow", today + timedelta(days=1)),
                            ("Weekend", this_weekend(today)), ("Next week", next_week(today, first_weekday))):
                b = QPushButton(text)
                b.setObjectName("Quick")
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(lambda _=False, dd=d: self._emit(dd))
                row.addWidget(b)
            lay.addLayout(row)
        head = QHBoxLayout()
        self.title = QLabel()
        self.title.setFont(theme.font(13, QFont.Weight.DemiBold))
        head.addWidget(self.title, 1)
        prev_btn = IconButton("chevron-left", "Previous month", 26, 14)
        next_btn = IconButton("chevron-right", "Next month", 26, 14)
        head.addWidget(prev_btn)
        head.addWidget(next_btn)
        lay.addLayout(head)
        self.grid = _MonthGrid(first_weekday, self)
        self.grid.selected = selected
        self.grid.month = (selected or today).replace(day=1)
        self.grid.picked.connect(self._emit)
        lay.addWidget(self.grid, 0, Qt.AlignmentFlag.AlignHCenter)
        prev_btn.clicked.connect(lambda: self._shift(-1))
        next_btn.clicked.connect(lambda: self._shift(1))
        if allow_clear:
            clear = QPushButton(clear_text)
            clear.setProperty("variant", "ghost")
            clear.setProperty("size", "sm")
            clear.setCursor(Qt.CursorShape.PointingHandCursor)
            clear.clicked.connect(lambda: self._emit(None))
            lay.addWidget(clear, 0, Qt.AlignmentFlag.AlignRight)
        self._sync_title()

    def _shift(self, months: int) -> None:
        m = self.grid.month
        idx = m.month - 1 + months
        self.grid.month = date(m.year + idx // 12, idx % 12 + 1, 1)
        self._sync_title()
        self.grid.update()

    def _sync_title(self) -> None:
        m = self.grid.month
        self.title.setText(f"{MONTH_NAMES[m.month - 1]} {m.year}")

    def _emit(self, d) -> None:
        self.picked.emit(d)
        self.close()

    def showEvent(self, event):  # noqa: N802
        from .widgets import round_native
        round_native(self)
        super().showEvent(event)

    def popup_at(self, widget: QWidget) -> None:
        self.adjustSize()
        pos = widget.mapToGlobal(QPoint(0, widget.height() + 4))
        screen = widget.screen().availableGeometry()
        x = min(max(screen.left() + 8, pos.x()), screen.right() - self.width() - 8)
        y = pos.y()
        if y + self.height() > screen.bottom() - 8:
            y = widget.mapToGlobal(QPoint(0, 0)).y() - self.height() - 4
        self.move(x, y)
        self.show()
        self.grid.setFocus()


def month_days(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]
