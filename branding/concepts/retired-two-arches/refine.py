"""Round 2: refinements of concept A ("Two days").

Explores the junction between today's arch (white) and tomorrow's arch (blue):
a knockout seam ("midnight"), slanted terminals (momentum), squarer arches and
stroke weights. Design-process artifact.
"""
import math
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath,
                           QPainterPathStroker, QPen, QPolygonF)

BLUE = QColor("#2F62FF")
WHITE = QColor("#ECEEF3")
TILE = QColor("#0B0B0E")
BG = QColor("#050506")


def tile(p, s):
    r = s * 0.225
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, s, s), r, r)
    p.fillPath(path, TILE)
    p.setPen(QPen(QColor(255, 255, 255, 22), max(1.0, s / 256)))
    p.drawPath(path)


def stroke_outline(path, w, cap=Qt.PenCapStyle.FlatCap):
    st = QPainterPathStroker()
    st.setWidth(w)
    st.setCapStyle(cap)
    st.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    return st.createStroke(path).simplified()


def arch(x, yb, yc, r, squareness=0.0):
    """Inverted-U centreline. squareness 0 = semicircle, 1 = very square shoulders."""
    path = QPainterPath(QPointF(x, yb))
    path.lineTo(x, yc)
    if squareness <= 0:
        path.arcTo(QRectF(x, yc - r, 2 * r, 2 * r), 180, -180)
    else:
        k = 0.5523 + squareness * 0.35  # bezier handle factor (0.5523 = circle)
        top = yc - r
        cx = x + r
        path.cubicTo(QPointF(x, yc - k * r), QPointF(cx - k * r, top), QPointF(cx, top))
        path.cubicTo(QPointF(cx + k * r, top), QPointF(x + 2 * r, yc - k * r), QPointF(x + 2 * r, yc))
    path.lineTo(x + 2 * r, yb)
    return path


def slant_clip(s, yb, angle_deg):
    """Polygon keeping everything above a line through the baseline rising to the right."""
    t = math.tan(math.radians(angle_deg))
    cx = s / 2
    def y_at(x):
        return yb - (x - cx) * t
    return QPolygonF([QPointF(-s, -s), QPointF(2 * s, -s), QPointF(2 * s, y_at(2 * s)), QPointF(-s, y_at(-s))])


def make(w_f=0.105, r_f=0.15, yb_f=0.72, yc_f=0.50, seam=0.0, slant=0.0, square=0.0,
         overlap=0.0, cap=Qt.PenCapStyle.FlatCap, white=WHITE, blue=BLUE):
    def draw(p, s):
        w = s * w_f
        r = s * r_f
        x0 = s / 2 - 2 * r + overlap * r / 2
        yb = s * yb_f
        yc = s * yc_f
        today = stroke_outline(arch(x0, yb, yc, r, square), w, cap)
        tomorrow = stroke_outline(arch(x0 + 2 * r - overlap * r, yb, yc, r, square), w, cap)
        if slant:
            clip = QPainterPath()
            clip.addPolygon(slant_clip(s, yb, slant))
            today = today.intersected(clip)
            tomorrow = tomorrow.intersected(clip)
        if seam:
            knock = stroke_outline(arch(x0 + 2 * r - overlap * r, yb, yc, r, square), w + 2 * seam * s, cap)
            today = today.subtracted(knock)
        p.fillPath(today, white)
        p.fillPath(tomorrow, blue)
    return draw


VARIANTS = [
    ("A1  base", make()),
    ("A2  midnight seam", make(seam=0.022)),
    ("A3  seam + slant 12deg", make(seam=0.022, slant=12)),
    ("A4  squarer shoulders", make(seam=0.022, square=0.6)),
    ("A5  overlap 35%", make(seam=0.022, overlap=0.35)),
    ("A6  lighter + round", make(w_f=0.085, seam=0.02, cap=Qt.PenCapStyle.RoundCap)),
    ("A7  heavy, compact", make(w_f=0.125, r_f=0.145, seam=0.024)),
    ("A8  seam + square + slant", make(seam=0.022, square=0.6, slant=12)),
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
    for i, (name, fn) in enumerate(VARIANTS):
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
