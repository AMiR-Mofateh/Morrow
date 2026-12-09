"""Logo exploration sheet for Morrow.

Renders several symbol concepts on the dark app tile at large and small sizes so
they can be compared side by side. This is a design-process artifact; the final
mark is produced by ``branding/build_brand.py``.
"""
import math
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QGuiApplication, QImage, QPainter,
                           QPainterPath, QPen)

BLUE = QColor("#2F62FF")
WHITE = QColor("#ECEEF3")
GRAPHITE = QColor("#3A3C45")
TILE = QColor("#0B0B0E")
BG = QColor("#050506")


def tile(p: QPainter, s: float):
    r = s * 0.225
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, s, s), r, r)
    p.fillPath(path, TILE)
    p.setPen(QPen(QColor(255, 255, 255, 22), max(1.0, s / 256)))
    p.drawPath(path)


def pen(color, w, cap=Qt.PenCapStyle.FlatCap):
    pn = QPen(color, w)
    pn.setCapStyle(cap)
    pn.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    return pn


def arch(x, yb, yc, r):
    path = QPainterPath(QPointF(x, yb))
    path.lineTo(x, yc)
    path.arcTo(QRectF(x, yc - r, 2 * r, 2 * r), 180, -180)
    path.lineTo(x + 2 * r, yb)
    return path


# ---- concepts: each draws into a unit square of size s --------------------------------

def c_two_days(p, s):
    """A: lowercase m from two arches. Today (white) -> tomorrow (blue)."""
    w = s * 0.105
    r = s * 0.15
    x0 = s / 2 - 2 * r
    yb = s * 0.72
    yc = s * 0.50
    p.setPen(pen(WHITE, w))
    p.drawPath(arch(x0, yb, yc, r))
    p.setPen(pen(BLUE, w))
    p.drawPath(arch(x0 + 2 * r, yb, yc, r))


def c_step_up(p, s):
    """B: second arch steps up - momentum into tomorrow."""
    w = s * 0.10
    r = s * 0.145
    x0 = s / 2 - 2 * r
    yb = s * 0.74
    yc = s * 0.54
    p.setPen(pen(WHITE, w))
    p.drawPath(arch(x0, yb, yc, r))
    p.setPen(pen(BLUE, w))
    lift = s * 0.09
    p.drawPath(arch(x0 + 2 * r, yb - lift, yc - lift, r))


def c_in_progress(p, s):
    """C: the tomorrow arch is still being drawn and ends in a round 'now' cap."""
    w = s * 0.105
    r = s * 0.15
    x0 = s / 2 - 2 * r
    yb = s * 0.72
    yc = s * 0.50
    p.setPen(pen(WHITE, w))
    p.drawPath(arch(x0, yb, yc, r))
    path = QPainterPath(QPointF(x0 + 2 * r, yb))
    path.lineTo(x0 + 2 * r, yc)
    path.arcTo(QRectF(x0 + 2 * r, yc - r, 2 * r, 2 * r), 180, -135)
    p.setPen(pen(BLUE, w))
    p.drawPath(path)
    ang = math.radians(45)
    cx = x0 + 3 * r + r * math.cos(ang)
    cy = yc - r * math.sin(ang)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(BLUE)
    # a detached 'next step' dot continuing the arc
    a2 = math.radians(-20)
    dx = x0 + 3 * r + r * math.cos(a2)
    dy = yc - r * math.sin(a2)
    p.drawEllipse(QPointF(dx, dy), w * 0.5, w * 0.5)


def c_eclipse(p, s):
    """D: tomorrow rising behind today (two discs)."""
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(BLUE)
    p.drawEllipse(QPointF(s * 0.56, s * 0.45), s * 0.25, s * 0.25)
    p.setBrush(TILE)
    p.drawEllipse(QPointF(s * 0.47, s * 0.53), s * 0.25, s * 0.25)
    p.setPen(pen(WHITE, s * 0.018))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(QPointF(s * 0.47, s * 0.53), s * 0.25, s * 0.25)


def c_portal(p, s):
    """E: an arch (threshold) with the focus point stepping through."""
    w = s * 0.11
    r = s * 0.2
    x0 = s / 2 - r
    p.setPen(pen(WHITE, w))
    p.drawPath(arch(x0, s * 0.76, s * 0.47, r))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(BLUE)
    p.drawEllipse(QPointF(s / 2 + r * 0.95, s * 0.70), w * 0.62, w * 0.62)


def c_wave(p, s):
    """F: continuous stroke: today's arch flowing into tomorrow's horizon."""
    w = s * 0.1
    r = s * 0.13
    x0 = s * 0.20
    yb = s * 0.70
    yc = s * 0.50
    path = QPainterPath(QPointF(x0, yb))
    path.lineTo(x0, yc)
    path.arcTo(QRectF(x0, yc - r, 2 * r, 2 * r), 180, -180)
    path.lineTo(x0 + 2 * r, yc)
    p.setPen(pen(WHITE, w))
    p.drawPath(path)
    path2 = QPainterPath(QPointF(x0 + 2 * r, yc))
    path2.arcTo(QRectF(x0 + 2 * r, yc - r, 2 * r, 2 * r), 180, -180)
    path2.lineTo(x0 + 4 * r, yb - r)
    path2.arcTo(QRectF(x0 + 4 * r, yb - 2 * r, 2 * r, 2 * r), 180, 90)
    path2.lineTo(s * 0.86, yb)
    p.setPen(pen(BLUE, w))
    p.drawPath(path2)


def c_split_ring(p, s):
    """G: a day ring whose final segment has broken away forward."""
    w = s * 0.1
    r = s * 0.25
    c = QPointF(s / 2, s / 2)
    rect = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
    p.setPen(pen(WHITE, w))
    p.drawArc(rect, int(70 * 16), int(290 * 16))
    p.setPen(pen(BLUE, w))
    shift = s * 0.06
    p.drawArc(rect.translated(shift, -shift), int(10 * 16), int(50 * 16))


CONCEPTS = [
    ("A  Two days (m)", c_two_days),
    ("B  Step up", c_step_up),
    ("C  In progress", c_in_progress),
    ("D  Eclipse", c_eclipse),
    ("E  Threshold", c_portal),
    ("F  Flow", c_wave),
    ("G  Breakaway ring", c_split_ring),
]


def render(fn, size):
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    tile(p, size)
    fn(p, size)
    p.end()
    return img


def main(out: Path):
    QGuiApplication(sys.argv)
    cell_w, cell_h = 360, 420
    sheet = QImage(cell_w * 4, cell_h * 2, QImage.Format.Format_ARGB32_Premultiplied)
    sheet.fill(BG)
    p = QPainter(sheet)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    font = QFont("Segoe UI", 11)
    for i, (name, fn) in enumerate(CONCEPTS):
        cx = (i % 4) * cell_w
        cy = (i // 4) * cell_h
        p.drawImage(cx + 40, cy + 30, render(fn, 280))
        x = cx + 40
        for sz in (64, 32, 24, 16):
            p.drawImage(x, cy + 330, render(fn, sz))
            x += sz + 18
        p.setPen(QColor("#9A9CA6"))
        p.setFont(font)
        p.drawText(cx + 40, cy + 22, name)
    p.end()
    sheet.save(str(out))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
