"""Round 3 exploration: the 'morning star' direction (crescent + herald star + horizon light).

Design-process artifact; the final mark lives in morrow/ui/brand.py.
"""
import math
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)

INK = QColor("#07080B")
BLUE = QColor("#3E8BFF")
BLUE_HI = QColor("#9CC4FF")
CORE = QColor("#F2F7FF")


def tile(p, s):
    r = s * 0.225
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, s, s), r, r)
    p.fillPath(path, INK)
    p.setPen(QPen(QColor(255, 255, 255, 24), max(1.0, s / 256)))
    p.drawPath(path)


def crescent_path(cx, cy, r1, d, r2, rot=0.0):
    a = QPainterPath()
    a.addEllipse(QPointF(cx, cy), r1, r1)
    b = QPainterPath()
    ang = math.radians(rot)
    b.addEllipse(QPointF(cx + d * math.cos(ang), cy - d * math.sin(ang)), r2, r2)
    return a.subtracted(b)


def metal(p, path, x0, x1, fade_to=0.0):
    g = QLinearGradient(QPointF(x0, 0), QPointF(x1, 0))
    g.setColorAt(0.0, QColor("#D5DCE8"))
    g.setColorAt(0.35, QColor("#8E99AB"))
    g.setColorAt(0.7, QColor(70, 78, 92, 230))
    g.setColorAt(1.0, QColor(40, 45, 55, int(255 * fade_to)))
    p.fillPath(path, g)


def star(p, cx, cy, a, b, k=0.16, glow=2.4, color=BLUE):
    if glow:
        rg = QRadialGradient(QPointF(cx, cy), a * glow)
        c0 = QColor(color)
        c0.setAlpha(120)
        rg.setColorAt(0.0, c0)
        c1 = QColor(color)
        c1.setAlpha(28)
        rg.setColorAt(0.45, c1)
        rg.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(rg)
        p.drawEllipse(QPointF(cx, cy), a * glow, a * glow)
    path = QPainterPath(QPointF(cx + a, cy))
    path.quadTo(QPointF(cx + k * a, cy - k * b), QPointF(cx, cy - b))
    path.quadTo(QPointF(cx - k * a, cy - k * b), QPointF(cx - a, cy))
    path.quadTo(QPointF(cx - k * a, cy + k * b), QPointF(cx, cy + b))
    path.quadTo(QPointF(cx + k * a, cy + k * b), QPointF(cx + a, cy))
    rg = QRadialGradient(QPointF(cx, cy), max(a, b))
    rg.setColorAt(0.0, CORE)
    rg.setColorAt(0.18, BLUE_HI)
    rg.setColorAt(0.55, color)
    rg.setColorAt(1.0, color)
    p.fillPath(path, rg)


def flare(p, x0, x1, cx, cy, h, color=BLUE):
    path = QPainterPath(QPointF(x0, cy))
    path.quadTo(QPointF(cx, cy - 2 * h), QPointF(x1, cy))
    path.quadTo(QPointF(cx, cy + 2 * h), QPointF(x0, cy))
    g = QLinearGradient(QPointF(x0, 0), QPointF(x1, 0))
    c = QColor(color)
    t = (cx - x0) / (x1 - x0)
    c.setAlpha(0)
    g.setColorAt(0.0, c)
    c2 = QColor(color)
    c2.setAlpha(200)
    g.setColorAt(max(0.0, t - 0.08), c2)
    g.setColorAt(t, QColor(220, 235, 255, 255))
    g.setColorAt(min(1.0, t + 0.08), c2)
    c3 = QColor(color)
    c3.setAlpha(0)
    g.setColorAt(1.0, c3)
    p.fillPath(path, g)


# ---------------------------------------------------------------------- variants (unit square s)
def v_reference(p, s):
    cx, cy, r1 = s * 0.44, s * 0.5, s * 0.30
    metal(p, crescent_path(cx, cy, r1, r1 * 0.13, r1 * 0.92), cx - r1, cx + r1 * 0.7)
    sx = cx + r1 * 0.13
    flare(p, cx - r1 * 0.78, s * 0.97, sx, cy, s * 0.006)
    star(p, sx, cy, s * 0.085, s * 0.10)


def v_diamond_ring(p, s):
    cx, cy, r1 = s * 0.47, s * 0.5, s * 0.27
    metal(p, crescent_path(cx, cy, r1, r1 * 0.16, r1 * 0.9), cx - r1, cx + r1 * 0.9, fade_to=0.0)
    sx = cx + r1 * 0.98
    flare(p, s * 0.18, s * 0.98, sx, cy, s * 0.005)
    star(p, sx, cy, s * 0.11, s * 0.075)


def v_rising(p, s):
    cx, cy, r1 = s * 0.46, s * 0.55, s * 0.28
    metal(p, crescent_path(cx, cy, r1, r1 * 0.14, r1 * 0.91, rot=35), cx - r1, cx + r1 * 0.8)
    a = math.radians(35)
    sx, sy = cx + r1 * 0.95 * math.cos(a), cy - r1 * 0.95 * math.sin(a)
    star(p, sx, sy, s * 0.08, s * 0.09)


def v_horizon(p, s):
    cx, cy, r1 = s * 0.5, s * 0.56, s * 0.27
    metal(p, crescent_path(cx, cy, r1, r1 * 0.14, r1 * 0.9, rot=90), cx - r1, cx + r1)
    flare(p, s * 0.06, s * 0.94, cx, cy - r1 * 0.25, s * 0.005)
    star(p, cx, cy - r1 * 0.25, s * 0.07, s * 0.095)


def v_eclipse(p, s):
    cx, cy, r1 = s * 0.47, s * 0.5, s * 0.28
    rg = QRadialGradient(QPointF(cx - r1 * 0.2, cy), r1 * 1.25)
    rg.setColorAt(0.75, QColor(62, 139, 255, 0))
    rg.setColorAt(0.85, QColor(62, 139, 255, 90))
    rg.setColorAt(1.0, QColor(62, 139, 255, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(rg)
    p.drawEllipse(QPointF(cx, cy), r1 * 1.25, r1 * 1.25)
    path = crescent_path(cx, cy, r1, r1 * 0.12, r1 * 0.95)
    g = QLinearGradient(QPointF(cx - r1, 0), QPointF(cx + r1, 0))
    g.setColorAt(0.0, BLUE_HI)
    g.setColorAt(0.5, BLUE)
    g.setColorAt(1.0, QColor(62, 139, 255, 0))
    p.fillPath(path, g)
    star(p, cx + r1 * 0.12, cy, s * 0.06, s * 0.08)


def v_flat(p, s):
    cx, cy, r1 = s * 0.45, s * 0.5, s * 0.30
    p.fillPath(crescent_path(cx, cy, r1, r1 * 0.2, r1 * 0.9), QColor("#C9D1DE"))
    star(p, cx + r1 * 0.2, cy, s * 0.11, s * 0.13, k=0.2, glow=0)


VARIANTS = [("A  Morning star (reference-like)", v_reference), ("B  Diamond ring", v_diamond_ring),
            ("C  Rising", v_rising), ("D  Horizon", v_horizon), ("E  Eclipse light", v_eclipse),
            ("F  Flat / small-size", v_flat)]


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
    cw, ch = 360, 420
    sheet = QImage(cw * 3, ch * 2, QImage.Format.Format_ARGB32_Premultiplied)
    sheet.fill(QColor("#000000"))
    p = QPainter(sheet)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setFont(QFont("Segoe UI", 11))
    for i, (name, fn) in enumerate(VARIANTS):
        x0, y0 = (i % 3) * cw, (i // 3) * ch
        p.drawImage(x0 + 40, y0 + 30, render(fn, 280))
        x = x0 + 40
        for sz in (64, 32, 24, 16):
            p.drawImage(x, y0 + 330, render(fn, sz))
            x += sz + 18
        p.setPen(QColor("#9A9CA6"))
        p.drawText(x0 + 40, y0 + 22, name)
    p.end()
    sheet.save(str(out))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
