"""Morrow brand geometry - the single source of truth for the logo.

The mark is a lowercase *m* built from two arches: today (white) and tomorrow
(electric blue). Tomorrow's arch sits in front of today's, separated by a thin
"midnight seam" - the moment one day becomes the next.

All outlines are computed analytically (lines + circular arcs) so the same
geometry can be emitted as a ``QPainterPath`` for crisp in-app rendering and as
clean SVG path data for the brand assets.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

BLUE = "#2F62FF"
WHITE = "#ECEEF3"
INK = "#0B0B0E"

# Symbol proportions (unit square).
STROKE = 0.115
RADIUS = 0.148
BASELINE = 0.72
SHOULDER = 0.50
SEAM = 0.022


@dataclass
class Shape:
    """An outline made of move/line/arc operations (Qt angle convention, y down)."""

    ops: list = field(default_factory=list)

    def move(self, x: float, y: float) -> "Shape":
        self.ops.append(("M", x, y))
        return self

    def line(self, x: float, y: float) -> "Shape":
        self.ops.append(("L", x, y))
        return self

    def arc(self, cx: float, cy: float, r: float, a0: float, a1: float) -> "Shape":
        """Arc around (cx, cy) from angle a0 to a1 (degrees, counter-clockwise positive)."""
        self.ops.append(("A", cx, cy, r, a0, a1))
        return self

    def circle(self, cx: float, cy: float, r: float, clockwise: bool = False) -> "Shape":
        self.move(cx + r, cy)
        self.arc(cx, cy, r, 0, -360 if clockwise else 360)
        return self.close()

    def close(self) -> "Shape":
        self.ops.append(("Z",))
        return self

    def transformed(self, sx: float, tx: float = 0.0, ty: float = 0.0) -> "Shape":
        out = Shape()
        for op in self.ops:
            if op[0] in ("M", "L"):
                out.ops.append((op[0], op[1] * sx + tx, op[2] * sx + ty))
            elif op[0] == "A":
                _, cx, cy, r, a0, a1 = op
                out.ops.append(("A", cx * sx + tx, cy * sx + ty, r * sx, a0, a1))
            else:
                out.ops.append(op)
        return out

    # -- emitters -----------------------------------------------------------------
    def to_path(self) -> QPainterPath:
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.WindingFill)
        for op in self.ops:
            kind = op[0]
            if kind == "M":
                path.moveTo(op[1], op[2])
            elif kind == "L":
                path.lineTo(op[1], op[2])
            elif kind == "A":
                _, cx, cy, r, a0, a1 = op
                path.arcTo(QRectF(cx - r, cy - r, 2 * r, 2 * r), a0, a1 - a0)
            else:
                path.closeSubpath()
        return path

    def to_svg(self, digits: int = 2) -> str:
        def f(v: float) -> str:
            s = f"{v:.{digits}f}".rstrip("0").rstrip(".")
            return "0" if s in ("-0", "") else s

        parts: list[str] = []
        for op in self.ops:
            kind = op[0]
            if kind in ("M", "L"):
                parts.append(f"{kind}{f(op[1])} {f(op[2])}")
            elif kind == "A":
                _, cx, cy, r, a0, a1 = op
                sweep = a1 - a0
                steps = max(1, math.ceil(abs(sweep) / 90.0 - 1e-9))
                for i in range(1, steps + 1):
                    a = math.radians(a0 + sweep * i / steps)
                    x = cx + r * math.cos(a)
                    y = cy - r * math.sin(a)
                    flag = 1 if sweep < 0 else 0
                    parts.append(f"A{f(r)} {f(r)} 0 0 {flag} {f(x)} {f(y)}")
            else:
                parts.append("Z")
        return "".join(parts)


def _arch(x: float, yb: float, yc: float, r: float, w: float) -> Shape:
    """Flat-capped inverted U whose left stem centre-line is at x."""
    ro, ri = r + w / 2, r - w / 2
    s = Shape()
    s.move(x - w / 2, yb).line(x - w / 2, yc)
    s.arc(x + r, yc, ro, 180, 0)
    s.line(x + 2 * r + w / 2, yb).line(x + 2 * r - w / 2, yb).line(x + 2 * r - w / 2, yc)
    s.arc(x + r, yc, ri, 0, 180)
    s.line(x + w / 2, yb).close()
    return s


def _cut_shoulder(x: float, yb: float, yc: float, r: float, w: float, cut_r: float) -> Shape:
    """Today's arch: stem + shoulder, ending where tomorrow's (dilated) arch begins."""
    c1x = x + r
    c2x = x + 3 * r
    d = 2 * r
    ro, ri = r + w / 2, r - w / 2

    def meet(rad: float) -> tuple[float, float, float, float]:
        u = (rad * rad - cut_r * cut_r + d * d) / (2 * d)
        h = math.sqrt(max(rad * rad - u * u, 0.0))
        px, py = c1x + u, yc - h
        a_own = math.degrees(math.atan2(yc - py, px - c1x))
        a_cut = math.degrees(math.atan2(yc - py, px - c2x))
        return px, py, a_own, a_cut

    _, _, a_out, c_out = meet(ro)
    _, _, a_in, c_in = meet(ri)
    s = Shape()
    s.move(x - w / 2, yb).line(x - w / 2, yc)
    s.arc(c1x, yc, ro, 180, a_out)
    s.arc(c2x, yc, cut_r, c_out, c_in)
    s.arc(c1x, yc, ri, a_in, 180)
    s.line(x + w / 2, yb).close()
    return s


@dataclass
class SymbolGeometry:
    today: Shape
    tomorrow: Shape


def symbol(size: float = 1.0, hint: bool = False) -> SymbolGeometry:
    """The Morrow mark inside a ``size`` x ``size`` square.

    With ``hint=True`` stems and baseline are snapped to the pixel grid, which keeps
    the mark crisp at icon sizes (16-48 px).
    """
    s = float(size)
    w = STROKE * s
    r = RADIUS * s
    yb = BASELINE * s
    yc = SHOULDER * s
    seam = SEAM * s
    if hint:
        w = max(2.0, round(w))
        two_r = max(3.0, round(2 * r))
        r = two_r / 2
        width = 2 * two_r + w
        left = math.floor((s - width) / 2 + 0.5)
        x0 = left + w / 2
        yb = round(yb)
        yc = yb - max(1.0, round((BASELINE - SHOULDER) * s))
        seam = max(seam, 0.85 if s <= 24 else 1.0)
    else:
        x0 = s / 2 - 2 * r
    tomorrow = _arch(x0 + 2 * r, yb, yc, r, w)
    today = _cut_shoulder(x0, yb, yc, r, w, r + w / 2 + seam)
    return SymbolGeometry(today, tomorrow)


def symbol_bounds(size: float = 1.0) -> QRectF:
    """Tight bounds of the (unhinted) mark inside its square."""
    s = float(size)
    w, r = STROKE * s, RADIUS * s
    x0 = s / 2 - 2 * r
    top = SHOULDER * s - r - w / 2
    return QRectF(x0 - w / 2, top, 4 * r + w, BASELINE * s - top)


def tile_radius(size: float) -> float:
    return size * 0.225


def paint_symbol(p: QPainter, rect: QRectF, *, hint: bool | None = None,
                 today: str | QColor = WHITE, tomorrow: str | QColor = BLUE) -> None:
    """Paint the mark scaled into ``rect`` (square; centred if not)."""
    size = min(rect.width(), rect.height())
    ox = rect.x() + (rect.width() - size) / 2
    oy = rect.y() + (rect.height() - size) / 2
    if hint is None:
        hint = size <= 48
    geo = symbol(size, hint=hint)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(ox, oy)
    p.setPen(Qt.PenStyle.NoPen)
    p.fillPath(geo.today.to_path(), QColor(today))
    p.fillPath(geo.tomorrow.to_path(), QColor(tomorrow))
    p.restore()


def paint_app_icon(p: QPainter, rect: QRectF) -> None:
    """The application icon: the mark on a near-black rounded tile."""
    size = min(rect.width(), rect.height())
    ox = rect.x() + (rect.width() - size) / 2
    oy = rect.y() + (rect.height() - size) / 2
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    tile = QPainterPath()
    rad = tile_radius(size)
    tile.addRoundedRect(QRectF(ox, oy, size, size), rad, rad)
    p.fillPath(tile, QColor(INK))
    border = max(1.0, size / 256)
    p.setPen(QPen(QColor(255, 255, 255, 26), border))
    inset = border / 2
    edge = QPainterPath()
    edge.addRoundedRect(QRectF(ox + inset, oy + inset, size - 2 * inset, size - 2 * inset),
                        rad - inset, rad - inset)
    p.drawPath(edge)
    p.restore()
    paint_symbol(p, QRectF(ox, oy, size, size))


# ---------------------------------------------------------------------------------------
# Wordmark: "morrow" drawn from the same monoline parts (x-height letters only).
# The leading m is the two-colour mark itself; the rest is set in white.
# ---------------------------------------------------------------------------------------
WM_STROKE = 0.205   # relative to x-height
WM_RADIUS = 0.268
WM_SEAM = 0.05


@dataclass
class WordmarkGeometry:
    white: list
    blue: list
    width: float
    height: float


def wordmark(x_height: float = 100.0, two_tone: bool = True) -> WordmarkGeometry:
    h = float(x_height)
    w = WM_STROKE * h
    r = WM_RADIUS * h
    yb = h                    # baseline (top of x-height at y = 0)
    yc = w / 2 + r            # arch centre-line height (y down)
    white: list[Shape] = []
    blue: list[Shape] = []
    x = w / 2                 # current stem centre-line

    # m (today + tomorrow, with seam)
    if two_tone:
        white.append(_cut_shoulder(x, yb, yc, r, w, r + w / 2 + WM_SEAM * h))
        blue.append(_arch(x + 2 * r, yb, yc, r, w))
    else:
        white.append(_arch(x, yb, yc, r, w))
        white.append(_arch(x + 2 * r, yb, yc, r, w))
    cursor = x + 4 * r + w / 2

    def o(left: float) -> float:
        over = 0.025 * h
        ro = h / 2 + over
        cx = left + ro
        ring = Shape()
        ring.circle(cx, h / 2, ro)
        ring.circle(cx, h / 2, ro - w, clockwise=True)
        white.append(ring)
        return left + 2 * ro

    def rr(left: float) -> float:
        sx = left + w / 2
        ro, ri = r + w / 2, r - w / 2
        end = 38.0
        s = Shape()
        s.move(sx - w / 2, yb).line(sx - w / 2, yc)
        s.arc(sx + r, yc, ro, 180, end)
        a = math.radians(end)
        s.line(sx + r + ri * math.cos(a), yc - ri * math.sin(a))
        s.arc(sx + r, yc, ri, end, 180)
        s.line(sx + w / 2, yb).close()
        white.append(s)
        return sx + r + ro * math.cos(a)

    def ww(left: float) -> float:
        sx = left + w / 2
        ycu = yb - (w / 2 + r)     # cup centre-line height
        ro, ri = r + w / 2, r - w / 2
        for k in range(2):
            cx = sx + 2 * r * k
            s = Shape()
            s.move(cx - w / 2, 0).line(cx - w / 2, ycu)
            s.arc(cx + r, ycu, ro, 180, 360)
            s.line(cx + 2 * r + w / 2, 0).line(cx + 2 * r - w / 2, 0).line(cx + 2 * r - w / 2, ycu)
            s.arc(cx + r, ycu, ri, 360, 180)
            s.line(cx + w / 2, 0).close()
            white.append(s)
        return sx + 4 * r + w / 2

    gap = 0.15 * h
    cursor = o(cursor + gap * 0.95)
    cursor = rr(cursor + gap * 0.95)
    cursor = rr(cursor + gap * 0.62)
    cursor = o(cursor + gap * 0.55)
    cursor = ww(cursor + gap * 0.85)
    return WordmarkGeometry(white, blue, cursor, h)


def paint_wordmark(p: QPainter, origin: QPointF, x_height: float, *, color: str | QColor = WHITE,
                   accent: str | QColor = BLUE, two_tone: bool = True) -> float:
    """Paint the wordmark with its top-left x-height corner at ``origin``. Returns width."""
    geo = wordmark(x_height, two_tone=two_tone)
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(origin)
    p.setPen(Qt.PenStyle.NoPen)
    for shape in geo.white:
        p.fillPath(shape.to_path(), QColor(color))
    for shape in geo.blue:
        p.fillPath(shape.to_path(), QColor(accent))
    p.restore()
    return geo.width
