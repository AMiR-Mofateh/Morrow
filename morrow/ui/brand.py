"""Morrow brand: the Morning Star mark.

Before every sunrise the morning star appears low in the sky - the herald of
tomorrow. The mark tells that moment in three elements:

* a silver crescent, lit from one side and fading into the night - today, ending;
* a luminous four-point star at the centre of *tomorrow's circle* (the circle whose
  edge carves the crescent) - tomorrow, arriving;
* a thin streak of light that starts exactly at today's edge and runs forward through
  the star - the horizon of the new day.

The crescent is tilted 15 degrees, like a real evening moon. Below 40 px a simplified,
pixel-friendly version (solid crescent + crisp star, no glow) keeps the icon legible.

Everything is computed here, once: QPainter rendering for the app and PNG/ICO exports,
and clean SVG output (analytic arcs and gradients) for the vector masters.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)

# ---------------------------------------------------------------------------- palette
ION = "#4C9EFF"          # Morrow blue: luminous azure
ION_DEEP = "#2663E8"     # depth / fills
ION_ICE = "#DCEBFF"      # star highlights
SILVER_HI = "#E6EBF3"
SILVER_MID = "#AEB8C8"
SILVER_LO = "#626C7E"
INK = "#07080B"          # icon tile
NAME_GRAY = "#8E97AA"    # spaced-caps product name

# ---------------------------------------------------------------------------- geometry (unit square)
ROT = 15.0
CX, CY, R1 = 0.43, 0.50, 0.30
D_REL, R2_REL = 0.14, 0.915
STAR_A, STAR_B, STAR_K = 0.085, 0.12, 0.17
GLOW = 2.6
STREAK_END, STREAK_H = 0.95, 0.0052
SMALL = 40               # px: at or below this size the simplified mark is used


@dataclass
class Shape:
    """Outline made of move/line/arc/quad/cubic operations (Qt angle convention, y down)."""

    ops: list = field(default_factory=list)

    def move(self, x, y):
        self.ops.append(("M", x, y))
        return self

    def line(self, x, y):
        self.ops.append(("L", x, y))
        return self

    def arc(self, cx, cy, r, a0, a1):
        self.ops.append(("A", cx, cy, r, a0, a1))
        return self

    def quad(self, x1, y1, x, y):
        self.ops.append(("Q", x1, y1, x, y))
        return self

    def cubic(self, x1, y1, x2, y2, x, y):
        self.ops.append(("C", x1, y1, x2, y2, x, y))
        return self

    def close(self):
        self.ops.append(("Z",))
        return self

    def to_path(self) -> QPainterPath:
        path = QPainterPath()
        for op in self.ops:
            k = op[0]
            if k == "M":
                path.moveTo(op[1], op[2])
            elif k == "L":
                path.lineTo(op[1], op[2])
            elif k == "A":
                _, cx, cy, r, a0, a1 = op
                path.arcTo(QRectF(cx - r, cy - r, 2 * r, 2 * r), a0, a1 - a0)
            elif k == "Q":
                path.quadTo(op[1], op[2], op[3], op[4])
            elif k == "C":
                path.cubicTo(op[1], op[2], op[3], op[4], op[5], op[6])
            else:
                path.closeSubpath()
        return path

    def to_svg(self, digits: int = 2) -> str:
        def f(v):
            s = f"{v:.{digits}f}".rstrip("0").rstrip(".")
            return "0" if s in ("-0", "") else s

        out = []
        for op in self.ops:
            k = op[0]
            if k in ("M", "L"):
                out.append(f"{k}{f(op[1])} {f(op[2])}")
            elif k == "A":
                _, cx, cy, r, a0, a1 = op
                sweep = a1 - a0
                steps = max(1, math.ceil(abs(sweep) / 90.0 - 1e-9))
                for i in range(1, steps + 1):
                    a = math.radians(a0 + sweep * i / steps)
                    out.append(f"A{f(r)} {f(r)} 0 0 {1 if sweep < 0 else 0} {f(cx + r * math.cos(a))} "
                               f"{f(cy - r * math.sin(a))}")
            elif k == "Q":
                out.append(f"Q{f(op[1])} {f(op[2])} {f(op[3])} {f(op[4])}")
            elif k == "C":
                out.append("C" + " ".join(f(v) for v in op[1:]))
            else:
                out.append("Z")
        return "".join(out)


@dataclass
class Mark:
    size: float
    small: bool
    cx: float
    cy: float
    r1: float
    ix: float           # centre of tomorrow's circle (and the star)
    iy: float
    r2: float
    star_a: float
    star_b: float
    star_k: float
    crescent: Shape
    rim: Shape | None
    star: Shape
    streak: Shape | None
    light_from: tuple[float, float]
    light_to: tuple[float, float]


def _angle(cx, cy, x, y) -> float:
    return math.degrees(math.atan2(-(y - cy), x - cx))


def _crescent(cx, cy, r1, ix, iy, r2) -> tuple[Shape, Shape]:
    dx, dy = ix - cx, iy - cy
    d = math.hypot(dx, dy)
    ex, ey = dx / d, dy / d
    u = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(r1 * r1 - u * u, 0.0))
    px, py = cx + u * ex, cy + u * ey
    t1 = (px - h * ey, py + h * ex)
    t2 = (px + h * ey, py - h * ex)
    # name the tips so the outer arc runs counter-clockwise from 'up' to 'lo' through the lit side
    a1, a2 = _angle(cx, cy, *t1), _angle(cx, cy, *t2)
    opening = _angle(cx, cy, ix, iy)
    up, lo, a_up, a_lo = (t1, t2, a1, a2) if (a1 - opening) % 360 < 180 else (t2, t1, a2, a1)
    sweep_outer = (a_lo - a_up) % 360
    b_up, b_lo = _angle(ix, iy, *up), _angle(ix, iy, *lo)
    while b_lo < b_up:
        b_lo += 360
    while b_lo - b_up > 360:
        b_lo -= 360
    shape = Shape().move(*up)
    shape.arc(cx, cy, r1, a_up, a_up + sweep_outer)
    shape.arc(ix, iy, r2, b_lo, b_up)
    shape.close()
    rim = Shape().move(*up).arc(cx, cy, r1, a_up, a_up + sweep_outer)
    return shape, rim


def _star(x, y, a, b, k) -> Shape:
    s = Shape().move(x + a, y)
    s.quad(x + k * a, y - k * b, x, y - b)
    s.quad(x - k * a, y - k * b, x - a, y)
    s.quad(x - k * a, y + k * b, x, y + b)
    s.quad(x + k * a, y + k * b, x + a, y)
    return s.close()


def _streak(x0, x1, sx, y, h) -> Shape:
    s = Shape().move(x0, y)
    s.cubic(x0 + (sx - x0) * 0.6, y - h * 0.6, sx - (sx - x0) * 0.2, y - h * 1.6, sx, y - h * 1.7)
    s.cubic(sx + (x1 - sx) * 0.1, y - h * 1.6, sx + (x1 - sx) * 0.5, y - h * 0.5, x1, y)
    s.cubic(sx + (x1 - sx) * 0.5, y + h * 0.5, sx + (x1 - sx) * 0.1, y + h * 1.6, sx, y + h * 1.7)
    s.cubic(sx - (sx - x0) * 0.2, y + h * 1.6, x0 + (sx - x0) * 0.6, y + h * 0.6, x0, y)
    return s.close()


def mark(size: float = 1.0, small: bool | None = None) -> Mark:
    s = float(size)
    if small is None:
        small = s <= SMALL
    rot = math.radians(ROT)
    cx, cy = CX * s, CY * s
    if small:
        r1 = R1 * s * 1.04
        d, r2 = R1 * s * 0.22, R1 * s * 0.90
        a, b, k = 0.13 * s, 0.16 * s, 0.22
    else:
        r1 = R1 * s
        d, r2 = r1 * D_REL, r1 * R2_REL
        a, b, k = STAR_A * s, STAR_B * s, STAR_K
    ix, iy = cx + d * math.cos(rot), cy - d * math.sin(rot)
    crescent, rim = _crescent(cx, cy, r1, ix, iy, r2)
    streak = None
    if not small:
        x0 = ix - r2  # the streak starts exactly at today's edge
        streak = _streak(x0, STREAK_END * s, ix, iy, STREAK_H * s)
    light_from = (cx - r1 * math.cos(rot), cy + r1 * math.sin(rot))
    light_to = (cx + r1 * 0.8 * math.cos(rot), cy - r1 * 0.8 * math.sin(rot))
    return Mark(s, small, cx, cy, r1, ix, iy, r2, a, b, k, crescent, None if small else rim,
                _star(ix, iy, a, b, k), streak, light_from, light_to)


# ---------------------------------------------------------------------------- painting
def _crescent_gradient(m: Mark) -> QLinearGradient:
    g = QLinearGradient(QPointF(*m.light_from), QPointF(*m.light_to))
    g.setColorAt(0.0, QColor(SILVER_HI))
    g.setColorAt(0.30, QColor(SILVER_MID))
    c = QColor(SILVER_LO)
    c.setAlpha(235)
    g.setColorAt(0.62, c)
    g.setColorAt(1.0, QColor(40, 46, 58, 0))
    return g


def paint_mark(p: QPainter, m: Mark, *, star_color: str = ION, glow: bool = True) -> None:
    """Paint a computed mark at the painter's origin."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    blue = QColor(star_color)
    if m.small:
        flat = QLinearGradient(QPointF(*m.light_from), QPointF(*m.light_to))
        flat.setColorAt(0.0, QColor(SILVER_HI))
        flat.setColorAt(1.0, QColor(SILVER_MID))
        p.fillPath(m.crescent.to_path(), flat)
    else:
        crescent_path = m.crescent.to_path()
        p.fillPath(crescent_path, _crescent_gradient(m))
        # rim light along the lit edge
        p.save()
        p.setClipPath(crescent_path)
        rg = QLinearGradient(QPointF(*m.light_from), QPointF(*m.light_to))
        rg.setColorAt(0.0, QColor(255, 255, 255, 200))
        rg.setColorAt(0.45, QColor(255, 255, 255, 40))
        rg.setColorAt(1.0, QColor(255, 255, 255, 0))
        pen = QPen(rg, max(1.0, m.r1 * 0.035))
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(m.rim.to_path())
        p.restore()
        p.setPen(Qt.PenStyle.NoPen)
        # streak
        x0 = m.ix - m.r2
        x1 = STREAK_END * m.size
        t = (m.ix - x0) / (x1 - x0)
        sg = QLinearGradient(QPointF(x0, 0), QPointF(x1, 0))
        for pos, alpha in ((0.0, 90), (t * 0.7, 230)):
            c = QColor(blue)
            c.setAlpha(alpha)
            sg.setColorAt(pos, c)
        sg.setColorAt(t, QColor("#EAF2FF"))
        c = QColor(blue)
        c.setAlpha(210)
        sg.setColorAt(t + (1 - t) * 0.25, c)
        c = QColor(blue)
        c.setAlpha(0)
        sg.setColorAt(1.0, c)
        p.fillPath(m.streak.to_path(), sg)
        if glow:
            gr = m.star_a * GLOW
            halo = QRadialGradient(QPointF(m.ix, m.iy), gr)
            c = QColor(blue)
            c.setAlpha(150)
            halo.setColorAt(0.0, c)
            c = QColor(blue)
            c.setAlpha(40)
            halo.setColorAt(0.35, c)
            halo.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setBrush(halo)
            p.drawEllipse(QPointF(m.ix, m.iy), gr, gr)
    body = QRadialGradient(QPointF(m.ix, m.iy), max(m.star_a, m.star_b))
    body.setColorAt(0.0, QColor("#FFFFFF"))
    body.setColorAt(0.12, QColor(ION_ICE))
    body.setColorAt(0.35, blue.lighter(135))
    body.setColorAt(0.75, blue)
    body.setColorAt(1.0, blue.darker(112))
    p.fillPath(m.star.to_path(), body)
    p.restore()


def _square(rect: QRectF) -> tuple[float, float, float]:
    size = min(rect.width(), rect.height())
    return rect.x() + (rect.width() - size) / 2, rect.y() + (rect.height() - size) / 2, size


def paint_symbol(p: QPainter, rect: QRectF, *, small: bool | None = None, glow: bool = True,
                 star_color: str = ION) -> None:
    """The mark on a transparent background, scaled into ``rect``."""
    ox, oy, size = _square(QRectF(rect))
    p.save()
    p.translate(ox, oy)
    if glow and not (small if small is not None else size <= SMALL):
        m = mark(size, small)
        amb = QRadialGradient(QPointF(m.ix, m.iy), size * 0.5)
        c = QColor(star_color)
        c.setAlpha(40)
        amb.setColorAt(0.0, c)
        amb.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(amb)
        p.drawEllipse(QPointF(m.ix, m.iy), size * 0.5, size * 0.5)
    paint_mark(p, mark(size, small), star_color=star_color, glow=glow)
    p.restore()


def tile_radius(size: float) -> float:
    return size * 0.225


def paint_app_icon(p: QPainter, rect: QRectF) -> None:
    """The application icon: the mark on a deep night tile with a soft ambient glow."""
    ox, oy, size = _square(QRectF(rect))
    m = mark(size)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(ox, oy)
    tile = QPainterPath()
    rad = tile_radius(size)
    tile.addRoundedRect(QRectF(0, 0, size, size), rad, rad)
    p.fillPath(tile, QColor(INK))
    if not m.small:
        sky = QRadialGradient(QPointF(m.ix, m.iy), size * 0.62)
        c = QColor(ION)
        c.setAlpha(46)
        sky.setColorAt(0.0, c)
        c = QColor(ION)
        c.setAlpha(12)
        sky.setColorAt(0.55, c)
        sky.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillPath(tile, sky)
    border = max(1.0, size / 256)
    p.setPen(QPen(QColor(255, 255, 255, 26), border))
    edge = QPainterPath()
    edge.addRoundedRect(QRectF(border / 2, border / 2, size - border, size - border), rad - border / 2,
                        rad - border / 2)
    p.drawPath(edge)
    paint_mark(p, m)
    p.restore()


def name_font(px: float, weight: QFont.Weight = QFont.Weight.Light) -> QFont:
    f = QFont("Segoe UI")
    f.setPixelSize(max(1, int(round(px))))
    f.setWeight(weight)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, px * 0.42)
    return f


def name_width(px: float) -> float:
    return QFontMetricsF(name_font(px)).horizontalAdvance("MORROW") - px * 0.42


def paint_name(p: QPainter, x: float, baseline: float, px: float, color: str = NAME_GRAY) -> float:
    """The product name in wide-spaced capitals (used beside or below the mark, never inside it)."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.setFont(name_font(px))
    p.setPen(QColor(color))
    p.drawText(QPointF(x, baseline), "MORROW")
    p.restore()
    return name_width(px)


# ---------------------------------------------------------------------------- SVG
def _stops(stops) -> str:
    out = []
    for offset, color, opacity in stops:
        out.append(f'<stop offset="{offset:.3f}" stop-color="{color}"' +
                   (f' stop-opacity="{opacity:.3f}"' if opacity < 1 else "") + "/>")
    return "".join(out)


def svg_body(size: float, *, tile: bool, ambient: bool = True, prefix: str = "m") -> str:
    """SVG elements for the mark (and optional tile) on a ``size`` square canvas."""
    m = mark(size)
    fx, fy = m.light_from
    tx, ty = m.light_to
    x0, x1 = m.ix - m.r2, STREAK_END * size
    t = (m.ix - x0) / (x1 - x0)
    gr = m.star_a * GLOW
    defs = [
        f'<linearGradient id="{prefix}c" gradientUnits="userSpaceOnUse" x1="{fx:.2f}" y1="{fy:.2f}" '
        f'x2="{tx:.2f}" y2="{ty:.2f}">' + _stops([(0, SILVER_HI, 1), (0.30, SILVER_MID, 1), (0.62, SILVER_LO, 0.92),
                                                  (1, "#282E3A", 0)]) + "</linearGradient>",
        f'<linearGradient id="{prefix}r" gradientUnits="userSpaceOnUse" x1="{fx:.2f}" y1="{fy:.2f}" '
        f'x2="{tx:.2f}" y2="{ty:.2f}">' + _stops([(0, "#FFFFFF", 0.78), (0.45, "#FFFFFF", 0.16), (1, "#FFFFFF", 0)])
        + "</linearGradient>",
        f'<linearGradient id="{prefix}s" gradientUnits="userSpaceOnUse" x1="{x0:.2f}" y1="0" x2="{x1:.2f}" y2="0">'
        + _stops([(0, ION, 0.35), (t * 0.7, ION, 0.9), (t, "#EAF2FF", 1), (t + (1 - t) * 0.25, ION, 0.82),
                  (1, ION, 0)]) + "</linearGradient>",
        f'<radialGradient id="{prefix}h" gradientUnits="userSpaceOnUse" cx="{m.ix:.2f}" cy="{m.iy:.2f}" '
        f'r="{gr:.2f}">' + _stops([(0, ION, 0.59), (0.35, ION, 0.16), (1, ION, 0)]) + "</radialGradient>",
        f'<radialGradient id="{prefix}b" gradientUnits="userSpaceOnUse" cx="{m.ix:.2f}" cy="{m.iy:.2f}" '
        f'r="{max(m.star_a, m.star_b):.2f}">' + _stops([(0, "#FFFFFF", 1), (0.12, ION_ICE, 1), (0.35, "#8CC0FF", 1),
                                                         (0.75, ION, 1), (1, "#4189EA", 1)]) + "</radialGradient>",
    ]
    body = []
    if tile:
        rad = tile_radius(size)
        defs.append(f'<radialGradient id="{prefix}k" gradientUnits="userSpaceOnUse" cx="{m.ix:.2f}" '
                    f'cy="{m.iy:.2f}" r="{size * 0.62:.2f}">' +
                    _stops([(0, ION, 0.18), (0.55, ION, 0.05), (1, ION, 0)]) + "</radialGradient>")
        body.append(f'<rect width="{size:g}" height="{size:g}" rx="{rad:.2f}" fill="{INK}"/>')
        body.append(f'<rect width="{size:g}" height="{size:g}" rx="{rad:.2f}" fill="url(#{prefix}k)"/>')
        bw = max(1.0, size / 256)
        body.append(f'<rect x="{bw / 2:.2f}" y="{bw / 2:.2f}" width="{size - bw:.2f}" height="{size - bw:.2f}" '
                    f'rx="{rad - bw / 2:.2f}" fill="none" stroke="#FFFFFF" stroke-opacity="0.1" '
                    f'stroke-width="{bw:.2f}"/>')
    elif ambient:
        defs.append(f'<radialGradient id="{prefix}k" gradientUnits="userSpaceOnUse" cx="{m.ix:.2f}" '
                    f'cy="{m.iy:.2f}" r="{size * 0.5:.2f}">' + _stops([(0, ION, 0.16), (1, ION, 0)])
                    + "</radialGradient>")
        body.append(f'<circle cx="{m.ix:.2f}" cy="{m.iy:.2f}" r="{size * 0.5:.2f}" fill="url(#{prefix}k)"/>')
    body.append(f'<path fill="url(#{prefix}c)" d="{m.crescent.to_svg()}"/>')
    body.append(f'<path fill="none" stroke="url(#{prefix}r)" stroke-width="{max(1.0, m.r1 * 0.035):.2f}" '
                f'd="{m.rim.to_svg()}"/>')
    body.append(f'<path fill="url(#{prefix}s)" d="{m.streak.to_svg()}"/>')
    body.append(f'<circle cx="{m.ix:.2f}" cy="{m.iy:.2f}" r="{gr:.2f}" fill="url(#{prefix}h)"/>')
    body.append(f'<path fill="url(#{prefix}b)" d="{m.star.to_svg()}"/>')
    return "<defs>" + "".join(defs) + "</defs>\n" + "\n".join(body)
