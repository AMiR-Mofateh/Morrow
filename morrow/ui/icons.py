"""Morrow's icon set, drawn in code on a 24-unit grid.

Icons are vector (QPainterPath) so they stay crisp at every size and DPI and can
be tinted freely. ``icon()`` returns a QIcon backed by a painting engine;
``draw()`` paints straight into an existing painter (used by delegates/charts).
"""
from __future__ import annotations

import math
from functools import lru_cache

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import (QColor, QIcon, QIconEngine, QImage, QPainter, QPainterPath, QPen, QPixmap)

from . import theme

STROKE = 1.65


def _pen(p: QPainter, color: QColor, width: float = STROKE) -> None:
    pen = QPen(color, width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)


def _fill(p: QPainter, color: QColor) -> None:
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)


def _poly(p: QPainter, *pts) -> None:
    path = QPainterPath(QPointF(*pts[0]))
    for pt in pts[1:]:
        path.lineTo(QPointF(*pt))
    p.drawPath(path)


def _calendar_base(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(4, 5.5, 16, 14.5), 3, 3)
    p.drawLine(QPointF(4, 10), QPointF(20, 10))
    p.drawLine(QPointF(8.5, 3.5), QPointF(8.5, 7))
    p.drawLine(QPointF(15.5, 3.5), QPointF(15.5, 7))


# --------------------------------------------------------------------------- icon bodies
def _today(p, c):
    _pen(p, c)
    _calendar_base(p)
    _fill(p, c)
    p.drawRoundedRect(QRectF(13, 13.2, 4, 3.8), 1, 1)


def _inbox(p, c):
    _pen(p, c)
    path = QPainterPath(QPointF(4, 13.5))
    path.lineTo(6.8, 6.2)
    path.quadTo(7.2, 5, 8.5, 5)
    path.lineTo(15.5, 5)
    path.quadTo(16.8, 5, 17.2, 6.2)
    path.lineTo(20, 13.5)
    path.lineTo(20, 17.5)
    path.quadTo(20, 19.5, 18, 19.5)
    path.lineTo(6, 19.5)
    path.quadTo(4, 19.5, 4, 17.5)
    path.closeSubpath()
    p.drawPath(path)
    _poly(p, (4, 13.5), (8.5, 13.5), (9.8, 15.8), (14.2, 15.8), (15.5, 13.5), (20, 13.5))


def _upcoming(p, c):
    _pen(p, c)
    _calendar_base(p)
    _fill(p, c)
    for x, y in ((8.5, 13.5), (12, 13.5), (15.5, 13.5), (8.5, 16.8), (12, 16.8)):
        p.drawEllipse(QPointF(x, y), 1.05, 1.05)


def _logbook(p, c):
    _pen(p, c)
    p.drawEllipse(QPointF(12, 12), 8, 8)
    _poly(p, (8.4, 12.2), (11, 14.8), (15.8, 9.6))


def _focus(p, c):
    _pen(p, c)
    p.drawEllipse(QPointF(12, 13.2), 7.3, 7.3)
    p.drawLine(QPointF(10, 3.2), QPointF(14, 3.2))
    p.drawLine(QPointF(12, 3.2), QPointF(12, 5.9))
    p.drawLine(QPointF(12, 13.2), QPointF(15, 10.2))


def _habits(p, c):
    _pen(p, c)
    path = QPainterPath(QPointF(4.5, 12))
    path.lineTo(4.5, 10)
    path.quadTo(4.5, 7, 7.5, 7)
    path.lineTo(19, 7)
    p.drawPath(path)
    _poly(p, (16.5, 4.5), (19, 7), (16.5, 9.5))
    path = QPainterPath(QPointF(19.5, 12))
    path.lineTo(19.5, 14)
    path.quadTo(19.5, 17, 16.5, 17)
    path.lineTo(5, 17)
    p.drawPath(path)
    _poly(p, (7.5, 14.5), (5, 17), (7.5, 19.5))


def _goals(p, c):
    _pen(p, c)
    p.drawEllipse(QPointF(12, 12), 8, 8)
    p.drawEllipse(QPointF(12, 12), 4.3, 4.3)
    _fill(p, c)
    p.drawEllipse(QPointF(12, 12), 1.3, 1.3)


def _insights(p, c):
    _pen(p, c, STROKE * 1.15)
    for x, top in ((6.5, 13), (12, 6), (17.5, 10)):
        p.drawLine(QPointF(x, 19), QPointF(x, top))


def _settings(p, c):
    _pen(p, c)
    rows = ((7, 9.5), (12, 15), (17, 7.5))
    for y, knob in rows:
        if knob - 2.2 > 4:
            p.drawLine(QPointF(4, y), QPointF(knob - 2.2, y))
        if knob + 2.2 < 20:
            p.drawLine(QPointF(knob + 2.2, y), QPointF(20, y))
        p.drawEllipse(QPointF(knob, y), 2.2, 2.2)


def _search(p, c):
    _pen(p, c)
    p.drawEllipse(QPointF(10.8, 10.8), 6.2, 6.2)
    p.drawLine(QPointF(15.4, 15.4), QPointF(19.8, 19.8))


def _plus(p, c):
    _pen(p, c, STROKE * 1.1)
    p.drawLine(QPointF(12, 5), QPointF(12, 19))
    p.drawLine(QPointF(5, 12), QPointF(19, 12))


def _minus(p, c):
    _pen(p, c, STROKE * 1.1)
    p.drawLine(QPointF(5, 12), QPointF(19, 12))


def _play(p, c):
    _fill(p, c)
    path = QPainterPath(QPointF(8, 5.6))
    path.lineTo(18.6, 11.2)
    path.quadTo(19.8, 12, 18.6, 12.8)
    path.lineTo(8, 18.4)
    path.quadTo(6.8, 19, 6.8, 17.6)
    path.lineTo(6.8, 6.4)
    path.quadTo(6.8, 5, 8, 5.6)
    p.drawPath(path)


def _pause(p, c):
    _fill(p, c)
    p.drawRoundedRect(QRectF(6.5, 5, 3.8, 14), 1.4, 1.4)
    p.drawRoundedRect(QRectF(13.7, 5, 3.8, 14), 1.4, 1.4)


def _stop(p, c):
    _fill(p, c)
    p.drawRoundedRect(QRectF(6, 6, 12, 12), 2.6, 2.6)


def _skip(p, c):
    _fill(p, c)
    path = QPainterPath(QPointF(6.5, 6))
    path.lineTo(15, 12)
    path.lineTo(6.5, 18)
    path.closeSubpath()
    p.drawPath(path)
    p.drawRoundedRect(QRectF(15.8, 6, 2.6, 12), 1, 1)


def _check(p, c):
    _pen(p, c, STROKE * 1.2)
    _poly(p, (5.5, 12.5), (10, 17), (18.5, 7.5))


def _close(p, c):
    _pen(p, c)
    p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
    p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))


def _chevron_down(p, c):
    _pen(p, c, STROKE * 1.1)
    _poly(p, (7, 9.5), (12, 14.5), (17, 9.5))


def _chevron_up(p, c):
    _pen(p, c, STROKE * 1.1)
    _poly(p, (7, 14.5), (12, 9.5), (17, 14.5))


def _chevron_right(p, c):
    _pen(p, c, STROKE * 1.1)
    _poly(p, (9.5, 7), (14.5, 12), (9.5, 17))


def _chevron_left(p, c):
    _pen(p, c, STROKE * 1.1)
    _poly(p, (14.5, 7), (9.5, 12), (14.5, 17))


def _more(p, c):
    _fill(p, c)
    for x in (6, 12, 18):
        p.drawEllipse(QPointF(x, 12), 1.6, 1.6)


def _trash(p, c):
    _pen(p, c)
    p.drawLine(QPointF(4.5, 7), QPointF(19.5, 7))
    _poly(p, (9, 7), (9, 4.8), (15, 4.8), (15, 7))
    path = QPainterPath(QPointF(6.5, 7))
    path.lineTo(7.4, 18.5)
    path.quadTo(7.6, 20, 9, 20)
    path.lineTo(15, 20)
    path.quadTo(16.4, 20, 16.6, 18.5)
    path.lineTo(17.5, 7)
    p.drawPath(path)
    p.drawLine(QPointF(10.2, 10.5), QPointF(10.5, 16.5))
    p.drawLine(QPointF(13.8, 10.5), QPointF(13.5, 16.5))


def _edit(p, c):
    _pen(p, c)
    path = QPainterPath(QPointF(15.5, 5))
    path.lineTo(19, 8.5)
    path.lineTo(9, 18.5)
    path.lineTo(5, 19)
    path.lineTo(5.5, 15)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(13.2, 7.3), QPointF(16.7, 10.8))


def _calendar(p, c):
    _pen(p, c)
    _calendar_base(p)


def _flag(p, c):
    _pen(p, c)
    p.drawLine(QPointF(6, 20.5), QPointF(6, 4))
    path = QPainterPath(QPointF(6, 4.5))
    path.lineTo(17.5, 4.5)
    path.lineTo(15, 8.5)
    path.lineTo(17.5, 12.5)
    path.lineTo(6, 12.5)
    p.drawPath(path)


def _tag(p, c):
    _pen(p, c)
    path = QPainterPath(QPointF(4.5, 5.5))
    path.lineTo(4.5, 11.3)
    path.lineTo(13, 19.8)
    path.lineTo(19.8, 13)
    path.lineTo(11.3, 4.5)
    path.lineTo(5.5, 4.5)
    path.closeSubpath()
    p.drawPath(path)
    _fill(p, c)
    p.drawEllipse(QPointF(8.6, 8.6), 1.3, 1.3)


def _clock(p, c):
    _pen(p, c)
    p.drawEllipse(QPointF(12, 12), 8, 8)
    _poly(p, (12, 7.5), (12, 12), (15, 14))


def _note(p, c):
    _pen(p, c)
    p.drawRoundedRect(QRectF(5, 4, 14, 16), 2.5, 2.5)
    for y in (9, 12.5, 16):
        p.drawLine(QPointF(8.5, y), QPointF(15.5 if y < 16 else 12.5, y))


def _archive(p, c):
    _pen(p, c)
    p.drawRoundedRect(QRectF(3.8, 5, 16.4, 4.5), 1.2, 1.2)
    path = QPainterPath(QPointF(5.5, 9.5))
    path.lineTo(5.5, 18)
    path.quadTo(5.5, 19.5, 7, 19.5)
    path.lineTo(17, 19.5)
    path.quadTo(18.5, 19.5, 18.5, 18)
    path.lineTo(18.5, 9.5)
    p.drawPath(path)
    p.drawLine(QPointF(10, 13), QPointF(14, 13))


def _folder(p, c):
    _pen(p, c)
    path = QPainterPath(QPointF(4, 7))
    path.quadTo(4, 5, 6, 5)
    path.lineTo(9.5, 5)
    path.lineTo(11.5, 7.2)
    path.lineTo(18, 7.2)
    path.quadTo(20, 7.2, 20, 9.2)
    path.lineTo(20, 17)
    path.quadTo(20, 19, 18, 19)
    path.lineTo(6, 19)
    path.quadTo(4, 19, 4, 17)
    path.closeSubpath()
    p.drawPath(path)


def _star_path() -> QPainterPath:
    path = QPainterPath()
    for i in range(10):
        r = 8.2 if i % 2 == 0 else 3.6
        a = math.radians(-90 + i * 36)
        pt = QPointF(12 + r * math.cos(a), 12.6 + r * math.sin(a))
        if i == 0:
            path.moveTo(pt)
        else:
            path.lineTo(pt)
    path.closeSubpath()
    return path


def _star(p, c):
    _pen(p, c, STROKE * 0.95)
    p.drawPath(_star_path())


def _star_filled(p, c):
    pen = QPen(c, 1.2)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(c)
    p.drawPath(_star_path())


def _download(p, c):
    _pen(p, c)
    p.drawLine(QPointF(12, 4), QPointF(12, 15))
    _poly(p, (7.5, 10.5), (12, 15), (16.5, 10.5))
    _poly(p, (4.5, 15.5), (4.5, 19.5), (19.5, 19.5), (19.5, 15.5))


def _upload(p, c):
    _pen(p, c)
    p.drawLine(QPointF(12, 15), QPointF(12, 4))
    _poly(p, (7.5, 8.5), (12, 4), (16.5, 8.5))
    _poly(p, (4.5, 15.5), (4.5, 19.5), (19.5, 19.5), (19.5, 15.5))


def _history(p, c):
    _pen(p, c)
    path = QPainterPath()
    path.arcMoveTo(QRectF(4, 4, 16, 16), 160)
    path.arcTo(QRectF(4, 4, 16, 16), 160, -320)
    p.drawPath(path)
    _poly(p, (3.6, 6.8), (4.4, 10.4), (8, 9.6))
    _poly(p, (12, 8), (12, 12), (14.8, 13.8))


def _moon(p, c):
    _pen(p, c)
    path = QPainterPath()
    outer = QPainterPath()
    outer.addEllipse(QPointF(12, 12), 7.8, 7.8)
    inner = QPainterPath()
    inner.addEllipse(QPointF(16.2, 8.6), 6.6, 6.6)
    path = outer.subtracted(inner)
    p.drawPath(path)


def _coffee(p, c):
    _pen(p, c)
    path = QPainterPath(QPointF(5, 9.5))
    path.lineTo(16, 9.5)
    path.lineTo(16, 15)
    path.quadTo(16, 19.5, 11.5, 19.5)
    path.lineTo(9.5, 19.5)
    path.quadTo(5, 19.5, 5, 15)
    path.closeSubpath()
    p.drawPath(path)
    path = QPainterPath(QPointF(16, 11))
    path.lineTo(17.5, 11)
    path.quadTo(19.8, 11, 19.8, 13.3)
    path.quadTo(19.8, 15.6, 17.5, 15.6)
    path.lineTo(16, 15.6)
    p.drawPath(path)
    p.drawLine(QPointF(8.5, 4), QPointF(8.5, 6.5))
    p.drawLine(QPointF(12.5, 4), QPointF(12.5, 6.5))


def _bell(p, c):
    _pen(p, c)
    path = QPainterPath(QPointF(5, 16.5))
    path.lineTo(19, 16.5)
    path.quadTo(17.3, 15, 17.3, 12.5)
    path.lineTo(17.3, 10)
    path.quadTo(17.3, 4.8, 12, 4.8)
    path.quadTo(6.7, 4.8, 6.7, 10)
    path.lineTo(6.7, 12.5)
    path.quadTo(6.7, 15, 5, 16.5)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(10.2, 19.5), QPointF(13.8, 19.5))


def _keyboard(p, c):
    _pen(p, c)
    p.drawRoundedRect(QRectF(3.5, 6.5, 17, 11), 2.5, 2.5)
    _fill(p, c)
    for y in (10, 13):
        for x in (7, 10, 13, 16.5 if y == 13 else 16):
            if not (y == 13 and 9 < x < 15):
                p.drawEllipse(QPointF(x, y), 0.9, 0.9)
    _pen(p, c)
    p.drawLine(QPointF(9.5, 14.3), QPointF(14.5, 14.3))


def _info(p, c):
    _pen(p, c)
    p.drawEllipse(QPointF(12, 12), 8, 8)
    p.drawLine(QPointF(12, 11), QPointF(12, 16))
    _fill(p, c)
    p.drawEllipse(QPointF(12, 8), 1.1, 1.1)


def _alert(p, c):
    _pen(p, c)
    path = QPainterPath(QPointF(12, 4.5))
    path.lineTo(20.5, 19)
    path.lineTo(3.5, 19)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(12, 10), QPointF(12, 14))
    _fill(p, c)
    p.drawEllipse(QPointF(12, 16.6), 1.05, 1.05)


def _undo(p, c):
    _pen(p, c)
    path = QPainterPath(QPointF(5.5, 10))
    path.lineTo(14.5, 10)
    path.quadTo(19.5, 10, 19.5, 14.5)
    path.quadTo(19.5, 19, 14.5, 19)
    path.lineTo(10, 19)
    p.drawPath(path)
    _poly(p, (9, 6.5), (5.5, 10), (9, 13.5))


def _external(p, c):
    _pen(p, c)
    _poly(p, (13.5, 4.5), (19.5, 4.5), (19.5, 10.5))
    p.drawLine(QPointF(19.5, 4.5), QPointF(11, 13))
    _poly(p, (16.5, 13.5), (16.5, 18), (15, 19.5), (6, 19.5), (4.5, 18), (4.5, 9), (6, 7.5), (10.5, 7.5))


def _layers(p, c):
    _pen(p, c)
    _poly(p, (12, 4), (20, 8.2), (12, 12.4), (4, 8.2), (12, 4))
    _poly(p, (4, 12), (12, 16.2), (20, 12))
    _poly(p, (4, 15.8), (12, 20), (20, 15.8))


def _arrow_right(p, c):
    _pen(p, c)
    p.drawLine(QPointF(5, 12), QPointF(19, 12))
    _poly(p, (13.5, 6.5), (19, 12), (13.5, 17.5))


def _trend_up(p, c):
    _pen(p, c)
    _poly(p, (4, 17), (10, 11), (13.5, 14.5), (20, 8))
    _poly(p, (15, 8), (20, 8), (20, 13))


def _trend_down(p, c):
    _pen(p, c)
    _poly(p, (4, 7), (10, 13), (13.5, 9.5), (20, 16))
    _poly(p, (15, 16), (20, 16), (20, 11))


def _repeat_small(p, c):
    _habits(p, c)


def _dot(p, c):
    _fill(p, c)
    p.drawEllipse(QPointF(12, 12), 4, 4)


def _sunrise(p, c):
    _pen(p, c)
    path = QPainterPath()
    path.arcMoveTo(QRectF(6, 9, 12, 12), 180)
    path.arcTo(QRectF(6, 9, 12, 12), 180, -180)
    p.drawPath(path)
    p.drawLine(QPointF(3.5, 15), QPointF(20.5, 15))
    p.drawLine(QPointF(7, 19), QPointF(17, 19))
    p.drawLine(QPointF(12, 3.5), QPointF(12, 6.5))


def _logo(p, c):
    from . import brand
    brand.paint_symbol(p, QRectF(0, 0, 24, 24), hint=False)


def _grip(p, c):
    _fill(p, c)
    for x in (9.5, 14.5):
        for y in (7, 12, 17):
            p.drawEllipse(QPointF(x, y), 1.2, 1.2)


def _link(p, c):
    _pen(p, c)
    p.drawLine(QPointF(9.8, 14.2), QPointF(14.2, 9.8))
    a = QPainterPath(QPointF(11, 8))
    a.lineTo(13.2, 5.8)
    a.quadTo(15.5, 3.5, 17.8, 5.8)
    a.lineTo(18.2, 6.2)
    a.quadTo(20.5, 8.5, 18.2, 10.8)
    a.lineTo(16, 13)
    p.drawPath(a)
    b = QPainterPath(QPointF(13, 16))
    b.lineTo(10.8, 18.2)
    b.quadTo(8.5, 20.5, 6.2, 18.2)
    b.lineTo(5.8, 17.8)
    b.quadTo(3.5, 15.5, 5.8, 13.2)
    b.lineTo(8, 11)
    p.drawPath(b)


_ICONS = {
    "today": _today, "inbox": _inbox, "upcoming": _upcoming, "logbook": _logbook, "focus": _focus,
    "habits": _habits, "goals": _goals, "insights": _insights, "settings": _settings, "search": _search,
    "plus": _plus, "minus": _minus, "play": _play, "pause": _pause, "stop": _stop, "skip": _skip,
    "check": _check, "close": _close, "chevron-down": _chevron_down, "chevron-up": _chevron_up,
    "chevron-right": _chevron_right, "chevron-left": _chevron_left, "more": _more, "trash": _trash,
    "edit": _edit, "calendar": _calendar, "flag": _flag, "tag": _tag, "clock": _clock, "note": _note,
    "archive": _archive, "folder": _folder, "star": _star, "star-filled": _star_filled,
    "download": _download, "upload": _upload, "history": _history, "moon": _moon, "coffee": _coffee,
    "bell": _bell, "keyboard": _keyboard, "info": _info, "alert": _alert, "undo": _undo,
    "external": _external, "layers": _layers, "arrow-right": _arrow_right, "trend-up": _trend_up,
    "trend-down": _trend_down, "repeat": _repeat_small, "dot": _dot, "sunrise": _sunrise, "logo": _logo,
    "grip": _grip, "link": _link,
}


def names() -> list[str]:
    return sorted(_ICONS)


def draw(p: QPainter, rect: QRectF | QRect, name: str, color: QColor | str) -> None:
    fn = _ICONS.get(name)
    if fn is None:
        return
    rect = QRectF(rect)
    side = min(rect.width(), rect.height())
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(rect.x() + (rect.width() - side) / 2, rect.y() + (rect.height() - side) / 2)
    p.scale(side / 24.0, side / 24.0)
    fn(p, QColor(color))
    p.restore()


class _Engine(QIconEngine):
    def __init__(self, name: str, color: QColor, active: QColor | None):
        super().__init__()
        self._name = name
        self._color = QColor(color)
        self._active = QColor(active) if active is not None else None

    def _color_for(self, mode) -> QColor:
        if mode == QIcon.Mode.Disabled:
            return QColor(theme.TEXT_4)
        if mode in (QIcon.Mode.Active, QIcon.Mode.Selected) and self._active is not None:
            return self._active
        return self._color

    def paint(self, painter, rect, mode, state):
        draw(painter, rect, self._name, self._color_for(mode))

    def pixmap(self, size, mode, state):
        return self.scaledPixmap(size, mode, state, 1.0)

    def scaledPixmap(self, size, mode, state, scale):
        scale = max(1.0, float(scale))
        pm = QPixmap(QSize(max(1, round(size.width() * scale)), max(1, round(size.height() * scale))))
        pm.setDevicePixelRatio(scale)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        draw(p, QRectF(0, 0, size.width(), size.height()), self._name, self._color_for(mode))
        p.end()
        return pm

    def clone(self):
        return _Engine(self._name, self._color, self._active)


@lru_cache(maxsize=512)
def _icon_cached(name: str, color: str, active: str | None) -> QIcon:
    return QIcon(_Engine(name, QColor(color), QColor(active) if active else None))


def icon(name: str, color: QColor | str | None = None, active: QColor | str | None = None) -> QIcon:
    c = QColor(color).name(QColor.NameFormat.HexArgb) if color is not None else theme.TEXT_2
    a = QColor(active).name(QColor.NameFormat.HexArgb) if active is not None else None
    return _icon_cached(name, c, a)


def clear_cache() -> None:
    _icon_cached.cache_clear()


def image(name: str, size: int, color: QColor | str) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    draw(p, QRectF(0, 0, size, size), name, color)
    p.end()
    return img


def write_stylesheet_assets(folder) -> None:
    """PNG glyphs referenced from the stylesheet (1x and @2x)."""
    from pathlib import Path
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    specs = [("chevron-down", theme.TEXT_2, "chevron-down"), ("chevron-right", theme.TEXT_2, "chevron-right"),
             ("check", "#FFFFFF", "check-white")]
    for name, col, out in specs:
        for scale, suffix in ((1, ""), (2, "@2x")):
            img = image(name, 16 * scale, col)
            img.setDevicePixelRatio(scale)
            img.save(str(folder / f"{out}{suffix}.png"))
