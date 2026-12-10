"""Round 5: final details for the morning-star mark (tilt, rim light, glint, luminous blue)."""
import math
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from explore_v2 import crescent_path, tile  # noqa: E402

CORE = QColor("#FFFFFF")


def luminous_star(p, cx, cy, a, b, blue, k=0.17, glow=2.6):
    base = QColor(blue)
    rg = QRadialGradient(QPointF(cx, cy), a * glow)
    c = QColor(base); c.setAlpha(150); rg.setColorAt(0.0, c)
    c = QColor(base); c.setAlpha(40); rg.setColorAt(0.35, c)
    rg.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(rg)
    p.drawEllipse(QPointF(cx, cy), a * glow, a * glow)
    path = QPainterPath(QPointF(cx + a, cy))
    path.quadTo(QPointF(cx + k * a, cy - k * b), QPointF(cx, cy - b))
    path.quadTo(QPointF(cx - k * a, cy - k * b), QPointF(cx - a, cy))
    path.quadTo(QPointF(cx - k * a, cy + k * b), QPointF(cx, cy + b))
    path.quadTo(QPointF(cx + k * a, cy + k * b), QPointF(cx + a, cy))
    g = QRadialGradient(QPointF(cx, cy), max(a, b))
    g.setColorAt(0.0, CORE)
    g.setColorAt(0.12, QColor("#E4EFFF"))
    g.setColorAt(0.35, base.lighter(135))
    g.setColorAt(0.75, base)
    g.setColorAt(1.0, base.darker(115))
    p.fillPath(path, g)


def streak(p, x0, x1, sx, cy, h, blue):
    base = QColor(blue)
    path = QPainterPath(QPointF(x0, cy))
    path.cubicTo(QPointF(x0 + (sx - x0) * 0.6, cy - h * 0.6), QPointF(sx - (sx - x0) * 0.2, cy - h * 1.6),
                 QPointF(sx, cy - h * 1.7))
    path.cubicTo(QPointF(sx + (x1 - sx) * 0.1, cy - h * 1.6), QPointF(sx + (x1 - sx) * 0.5, cy - h * 0.5),
                 QPointF(x1, cy))
    path.cubicTo(QPointF(sx + (x1 - sx) * 0.5, cy + h * 0.5), QPointF(sx + (x1 - sx) * 0.1, cy + h * 1.6),
                 QPointF(sx, cy + h * 1.7))
    path.cubicTo(QPointF(sx - (sx - x0) * 0.2, cy + h * 1.6), QPointF(x0 + (sx - x0) * 0.6, cy + h * 0.6),
                 QPointF(x0, cy))
    g = QLinearGradient(QPointF(x0, 0), QPointF(x1, 0))
    t = (sx - x0) / (x1 - x0)
    c = QColor(base); c.setAlpha(90); g.setColorAt(0.0, c)
    c = QColor(base); c.setAlpha(230); g.setColorAt(t * 0.7, c)
    g.setColorAt(t, QColor("#EAF2FF"))
    c = QColor(base); c.setAlpha(210); g.setColorAt(t + (1 - t) * 0.25, c)
    c = QColor(base); c.setAlpha(0); g.setColorAt(1.0, c)
    p.fillPath(path, g)


def lit_crescent(p, cx, cy, r1, d, r2, rot, rim=True):
    path = crescent_path(cx, cy, r1, d, r2, rot)
    ang = math.radians(rot)
    # light comes from the side opposite the opening
    lx, ly = cx - r1 * math.cos(ang), cy + r1 * math.sin(ang)
    dx, dy = cx + r1 * 0.8 * math.cos(ang), cy - r1 * 0.8 * math.sin(ang)
    g = QLinearGradient(QPointF(lx, ly), QPointF(dx, dy))
    g.setColorAt(0.0, QColor("#E3E8F1"))
    g.setColorAt(0.3, QColor("#AEB8C8"))
    g.setColorAt(0.62, QColor(98, 108, 126, 235))
    g.setColorAt(1.0, QColor(40, 46, 58, 0))
    p.fillPath(path, g)
    if rim:
        rimp = QPainterPath()
        rimp.addEllipse(QPointF(cx, cy), r1, r1)
        p.save()
        p.setClipPath(path)
        rg = QLinearGradient(QPointF(lx, ly), QPointF(dx, dy))
        rg.setColorAt(0.0, QColor(255, 255, 255, 200))
        rg.setColorAt(0.45, QColor(255, 255, 255, 40))
        rg.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.setPen(QPen(rg, max(1.0, r1 * 0.035)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(rimp)
        p.restore()


def sky(p, s, cx, cy, blue):
    rg = QRadialGradient(QPointF(cx, cy), s * 0.62)
    c = QColor(blue); c.setAlpha(46); rg.setColorAt(0.0, c)
    c = QColor(blue); c.setAlpha(12); rg.setColorAt(0.55, c)
    rg.setColorAt(1.0, QColor(0, 0, 0, 0))
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, s, s), s * 0.225, s * 0.225)
    p.fillPath(path, rg)


def make(blue="#4C9EFF", rot=0.0, glint=False):
    def draw(p, s):
        cx, cy, r1 = s * 0.43, s * 0.5, s * 0.30
        d, r2 = r1 * 0.14, r1 * 0.915
        ang = math.radians(rot)
        icx, icy = cx + d * math.cos(ang), cy - d * math.sin(ang)  # centre of 'tomorrow's' circle
        if s <= 40:
            p.fillPath(crescent_path(cx, cy, r1 * 1.04, r1 * 0.22, r1 * 0.9, rot), QColor("#C9D1DE"))
            luminous_star(p, cx + r1 * 0.24, cy, s * 0.13, s * 0.16, blue, k=0.22, glow=0)
            return
        sky(p, s, icx, icy, blue)
        lit_crescent(p, cx, cy, r1, d, r2, rot)
        x0 = icx - math.sqrt(max(r2 * r2 - (cy - icy) ** 2, 0))
        streak(p, x0, s * 0.95, icx, icy, s * 0.0052, blue)
        if glint:
            gg = QRadialGradient(QPointF(x0, icy), s * 0.03)
            gg.setColorAt(0.0, QColor(255, 255, 255, 230))
            gg.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(gg)
            p.drawEllipse(QPointF(x0, icy), s * 0.03, s * 0.03)
        luminous_star(p, icx, icy, s * 0.085, s * 0.12, blue)
    return draw


VARIANTS = [
    ("1  final: luminous azure", make()),
    ("2  + 15° tilt", make(rot=15)),
    ("3  + glint at the edge", make(glint=True)),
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
    cw, ch = 420, 500
    sheet = QImage(cw * 3, ch, QImage.Format.Format_ARGB32_Premultiplied)
    sheet.fill(QColor("#000000"))
    p = QPainter(sheet)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setFont(QFont("Segoe UI", 11))
    for i, (name, fn) in enumerate(VARIANTS):
        x0 = i * cw
        p.drawImage(x0 + 30, 30, render(fn, 360))
        x = x0 + 30
        for sz in (96, 64, 48, 32, 16):
            p.drawImage(x, 410, render(fn, sz))
            x += sz + 14
        p.setPen(QColor("#9A9CA6"))
        p.drawText(x0 + 30, 22, name)
    p.end()
    sheet.save(str(out))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
