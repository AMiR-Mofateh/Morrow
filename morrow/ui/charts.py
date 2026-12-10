"""Lightweight painted charts (no chart library; data is precomputed off the UI thread)."""
from __future__ import annotations

import math
from datetime import date, timedelta

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme
from ..core.dates import MONTH_SHORT, WEEKDAY_SHORT, format_duration, hour_label, week_start


def nice_step(max_value: float, target_ticks: int = 4) -> float:
    if max_value <= 0:
        return 1.0
    raw = max_value / target_ticks
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def time_step(max_seconds: float) -> float:
    """Step in seconds producing friendly hour/minute gridlines."""
    candidates = [900, 1800, 3600, 7200, 3 * 3600, 5 * 3600, 10 * 3600, 20 * 3600, 25 * 3600, 50 * 3600,
                  100 * 3600, 200 * 3600, 500 * 3600]
    for c in candidates:
        if max_seconds / c <= 4:
            return c
    return candidates[-1]


def axis_time_label(seconds: float) -> str:
    if seconds == 0:
        return "0"
    if seconds < 3600:
        return f"{int(seconds // 60)}m"
    h = seconds / 3600
    return f"{h:g}h"


def _draw_tooltip(p: QPainter, anchor: QPointF, title: str, value: str, bounds: QRectF) -> None:
    f1 = theme.font(11, QFont.Weight.Normal)
    f2 = theme.font(13, QFont.Weight.DemiBold, tabular=True)
    fm1, fm2 = QFontMetrics(f1), QFontMetrics(f2)
    w = max(fm1.horizontalAdvance(title), fm2.horizontalAdvance(value)) + 20
    h = 44
    x = min(max(bounds.left(), anchor.x() - w / 2), bounds.right() - w)
    y = max(bounds.top(), anchor.y() - h - 8)
    r = QRectF(x, y, w, h)
    p.setPen(QPen(QColor(theme.BORDER_STRONG), 1))
    p.setBrush(QColor("#1A1A20"))
    p.drawRoundedRect(r, 7, 7)
    p.setFont(f1)
    p.setPen(QColor(theme.TEXT_3))
    p.drawText(QRectF(x + 10, y + 6, w - 20, 16), Qt.AlignmentFlag.AlignLeft, title)
    p.setFont(f2)
    p.setPen(QColor(theme.TEXT))
    p.drawText(QRectF(x + 10, y + 21, w - 20, 18), Qt.AlignmentFlag.AlignLeft, value)


class BarChart(QWidget):
    def __init__(self, parent=None, height: int = 220, kind: str = "time"):
        super().__init__(parent)
        self.kind = kind                    # 'time' (seconds) or 'count'
        self.labels: list[str] = []
        self.values: list[float] = []
        self.tooltips: list[str] = []
        self.goal: float | None = None
        self.highlight: int | None = None
        self.color: QColor | None = None
        self._hover = -1
        self.setMinimumHeight(height)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_data(self, labels, values, tooltips=None, goal=None, highlight=None, color=None) -> None:
        self.labels = list(labels)
        self.values = [max(0.0, float(v)) for v in values]
        self.tooltips = list(tooltips or labels)
        self.goal = goal
        self.highlight = highlight
        self.color = QColor(color) if color else None
        self._hover = -1
        self.update()

    def _fmt(self, v: float) -> str:
        return format_duration(v) if self.kind == "time" else f"{int(v)}"

    def _plot(self) -> QRectF:
        return QRectF(self.rect()).adjusted(40, 12, -8, -26)

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        plot = self._plot()
        n = len(self.values)
        top_v = max(self.values + [self.goal or 0, 0])
        if self.kind == "time":
            step = time_step(top_v if top_v > 0 else 3600)
        else:
            step = max(1.0, nice_step(top_v if top_v > 0 else 4))
        top = max(step, math.ceil((top_v or step) / step) * step)
        # grid
        p.setFont(theme.font(11, tabular=True))
        ticks = int(round(top / step))
        for i in range(ticks + 1):
            v = i * step
            y = plot.bottom() - plot.height() * (v / top)
            p.setPen(QPen(QColor(theme.BORDER), 1))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(QColor(theme.TEXT_3))
            text = axis_time_label(v) if self.kind == "time" else f"{v:g}"
            p.drawText(QRectF(0, y - 8, plot.left() - 8, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       text)
        if n == 0:
            return
        slot = plot.width() / n
        bw = max(3.0, min(30.0, slot * 0.62))
        base = self.color or theme.accent()
        fm = QFontMetrics(p.font())
        widest = max((fm.horizontalAdvance(lb) for lb in self.labels), default=10) + 8
        every = max(1, math.ceil(widest / slot))
        for i, v in enumerate(self.values):
            cx = plot.left() + slot * (i + 0.5)
            h = plot.height() * (v / top)
            if v <= 0:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(theme.SURFACE_3))
                p.drawRoundedRect(QRectF(cx - bw / 2, plot.bottom() - 2, bw, 2), 1, 1)
            else:
                h = max(h, 3)
                r = QRectF(cx - bw / 2, plot.bottom() - h, bw, h)
                col = QLinearGradient(QPointF(0, r.top()), QPointF(0, r.bottom()))
                top_c, bottom_c = QColor(base).lighter(112), theme.mix(base, "#1A4FE0", 0.45)
                if self._hover >= 0 and i != self._hover:
                    top_c.setAlpha(140)
                    bottom_c.setAlpha(140)
                col.setColorAt(0.0, top_c)
                col.setColorAt(1.0, bottom_c)
                path = QPainterPath()
                rad = min(4.0, bw / 2, h)
                path.moveTo(r.left(), r.bottom())
                path.lineTo(r.left(), r.top() + rad)
                path.quadTo(r.left(), r.top(), r.left() + rad, r.top())
                path.lineTo(r.right() - rad, r.top())
                path.quadTo(r.right(), r.top(), r.right(), r.top() + rad)
                path.lineTo(r.right(), r.bottom())
                path.closeSubpath()
                p.fillPath(path, col)
            if (n - 1 - i) % every == 0:
                p.setPen(QColor(theme.TEXT if i == self._hover else theme.TEXT_3))
                p.drawText(QRectF(cx - slot * every / 2, plot.bottom() + 6, slot * every, 16),
                           Qt.AlignmentFlag.AlignHCenter, self.labels[i])
        if self.goal and self.goal > 0:
            y = plot.bottom() - plot.height() * (self.goal / top)
            pen = QPen(QColor(theme.TEXT_2), 1, Qt.PenStyle.DashLine)
            pen.setDashPattern([3, 4])
            p.setPen(pen)
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setFont(theme.font(10))
            p.setPen(QColor(theme.TEXT_2))
            p.drawText(QRectF(plot.right() - 60, y - 16, 58, 14), Qt.AlignmentFlag.AlignRight, "Daily goal")
        if 0 <= self._hover < n:
            cx = plot.left() + slot * (self._hover + 0.5)
            h = plot.height() * (self.values[self._hover] / top)
            _draw_tooltip(p, QPointF(cx, plot.bottom() - h), self.tooltips[self._hover],
                          self._fmt(self.values[self._hover]), QRectF(self.rect()).adjusted(2, 2, -2, -2))

    def mouseMoveEvent(self, event):  # noqa: N802
        plot = self._plot()
        n = len(self.values)
        idx = -1
        if n and plot.left() <= event.position().x() <= plot.right():
            idx = int((event.position().x() - plot.left()) / (plot.width() / n))
            idx = min(n - 1, max(0, idx))
        if idx != self._hover:
            self._hover = idx
            self.update()

    def leaveEvent(self, event):  # noqa: N802
        self._hover = -1
        self.update()


class HBarList(QWidget):
    """Ranked list with proportional bars (e.g. focus by project)."""

    ROW = 38

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items: list[tuple[str, str, str, float]] = []
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_items(self, items: list[tuple[str, str, str, float]]) -> None:
        self.items = items
        self.setFixedHeight(max(1, len(items)) * self.ROW)
        self.update()

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        f_name = theme.font(13)
        f_val = theme.font(12, tabular=True)
        fm = QFontMetrics(f_name)
        top_share = max((s for *_, s in self.items), default=1) or 1
        for i, (name, color, value, share) in enumerate(self.items):
            y = i * self.ROW
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            p.drawEllipse(QPointF(5, y + 11), 4, 4)
            p.setFont(f_val)
            pct = f"{round(share * 100)}%"
            p.setPen(QColor(theme.TEXT_3))
            p.drawText(QRectF(w - 40, y, 40, 22), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, pct)
            p.setPen(QColor(theme.TEXT_2))
            vw = QFontMetrics(f_val).horizontalAdvance(value)
            p.drawText(QRectF(w - 52 - vw, y, vw + 4, 22), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       value)
            p.setFont(f_name)
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRectF(16, y, w - 80 - vw, 22), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(name, Qt.TextElideMode.ElideRight, int(w - 80 - vw)))
            track = QRectF(16, y + 25, w - 16, 4)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SURFACE_3))
            p.drawRoundedRect(track, 2, 2)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(track.left(), track.top(), max(4.0, track.width() * share / top_share),
                                     track.height()), 2, 2)


class Heatmap(QWidget):
    """Weekday x hour focus heatmap."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.matrix: list[list[int]] = [[0] * 24 for _ in range(7)]
        self.rows: list[str] = WEEKDAY_SHORT[:]
        self._hover: tuple[int, int] | None = None
        self.setMouseTracking(True)
        self.setMinimumHeight(7 * 20 + 26)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_data(self, matrix, rows) -> None:
        self.matrix = matrix
        self.rows = rows
        self.update()

    def _geom(self):
        left, top = 38.0, 4.0
        cw = (self.width() - left) / 24
        ch = (self.height() - top - 22) / 7
        return left, top, cw, ch

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        left, top, cw, ch = self._geom()
        peak = max((max(r) for r in self.matrix), default=0) or 1
        p.setFont(theme.font(11))
        for r in range(7):
            p.setPen(QColor(theme.TEXT_3))
            p.drawText(QRectF(0, top + r * ch, left - 8, ch), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       self.rows[r] if r < len(self.rows) else "")
            for h in range(24):
                v = self.matrix[r][h]
                cell = QRectF(left + h * cw + 1.5, top + r * ch + 1.5, cw - 3, ch - 3)
                if v <= 0:
                    col = QColor(theme.SURFACE_2)
                else:
                    t = (v / peak) ** 0.6
                    col = theme.mix(theme.SURFACE_3, theme.accent(), 0.18 + 0.82 * t)
                if self._hover == (r, h):
                    p.setPen(QPen(QColor(theme.TEXT), 1))
                else:
                    p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
                p.drawRoundedRect(cell, 3, 3)
        p.setPen(QColor(theme.TEXT_3))
        for h in (0, 6, 12, 18):
            label = {0: "12 AM", 6: "6 AM", 12: "12 PM", 18: "6 PM"}[h]
            p.drawText(QRectF(left + h * cw, top + 7 * ch + 4, cw * 6, 16), Qt.AlignmentFlag.AlignLeft, label)
        if self._hover:
            r, h = self._hover
            v = self.matrix[r][h]
            anchor = QPointF(left + (h + 0.5) * cw, top + r * ch)
            _draw_tooltip(p, anchor, f"{self.rows[r]} · {hour_label(h)}–{hour_label(h + 1)}",
                          format_duration(v, zero="No focus"), QRectF(self.rect()))

    def mouseMoveEvent(self, event):  # noqa: N802
        left, top, cw, ch = self._geom()
        x, y = event.position().x() - left, event.position().y() - top
        hover = None
        if x >= 0 and y >= 0:
            h, r = int(x // cw), int(y // ch)
            if 0 <= h < 24 and 0 <= r < 7:
                hover = (r, h)
        if hover != self._hover:
            self._hover = hover
            self.update()

    def leaveEvent(self, event):  # noqa: N802
        self._hover = None
        self.update()


class HabitHistory(QWidget):
    """Contribution-style grid of a habit's check-ins (most recent week on the right)."""

    CELL = 12
    GAP = 3

    def __init__(self, weeks: int = 26, parent=None):
        super().__init__(parent)
        self.weeks = weeks
        self.checks: set[date] = set()
        self.scheduled = lambda d: True
        self.start: date | None = None
        self.color = QColor(theme.accent())
        self.first_weekday = 0
        self.setFixedHeight(7 * (self.CELL + self.GAP) + 18)
        self.setMinimumWidth(weeks * (self.CELL + self.GAP) + 26)

    def set_data(self, checks: set[date], scheduled, color: str, first_weekday: int, start: date | None) -> None:
        self.checks = checks
        self.scheduled = scheduled
        self.color = QColor(color)
        self.first_weekday = first_weekday
        self.start = start
        self.update()

    def sizeHint(self):  # noqa: N802
        return QSize(self.weeks * (self.CELL + self.GAP) + 26, 7 * (self.CELL + self.GAP) + 18)

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        today = date.today()
        step = self.CELL + self.GAP
        weeks = max(4, min(self.weeks, int((self.width() - 26) // step)))
        first = week_start(today, self.first_weekday) - timedelta(weeks=weeks - 1)
        left = self.width() - weeks * step
        p.setFont(theme.font(10))
        last_month = None
        for w in range(weeks):
            col_start = first + timedelta(weeks=w)
            if col_start.month != last_month and col_start.day <= 7:
                p.setPen(QColor(theme.TEXT_3))
                p.drawText(QPointF(left + w * step, 10), MONTH_SHORT[col_start.month - 1])
                last_month = col_start.month
            for r in range(7):
                d = col_start + timedelta(days=r)
                cell = QRectF(left + w * step, 16 + r * step, self.CELL, self.CELL)
                if d > today:
                    continue
                if d in self.checks:
                    col = self.color
                elif self.start and d < self.start:
                    col = QColor(theme.SURFACE)
                elif self.scheduled(d):
                    col = QColor(theme.SURFACE_3)
                else:
                    col = QColor(theme.SURFACE)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
                p.drawRoundedRect(cell, 3, 3)
                if d == today:
                    p.setPen(QPen(QColor(theme.TEXT_2), 1))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRoundedRect(cell.adjusted(-1.5, -1.5, 1.5, 1.5), 4, 4)
