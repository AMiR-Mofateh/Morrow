"""Round 4: refining the morning-star mark (proportions, blue, crescent finish, small sizes)."""
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from explore_v2 import crescent_path, flare, metal, star, tile  # noqa: E402

BLUES = {"ion": "#3E8BFF", "azure": "#4A9DFF", "cobalt": "#2F6BFF", "glacier": "#5AAEFF"}


def make(blue="#3E8BFF", thick=0.13, inner=0.92, star_a=0.075, star_b=0.105, streak_end=0.96, small_flat=True,
         sky=False):
    def draw(p, s):
        cx, cy, r1 = s * 0.43, s * 0.5, s * 0.30
        d = r1 * thick
        if small_flat and s <= 40:
            # pixel-friendly version: solid crescent, big crisp star, no glow or streak
            p.fillPath(crescent_path(cx, cy, r1 * 1.04, r1 * 0.22, r1 * 0.9), QColor("#C9D1DE"))
            star(p, cx + r1 * 0.24, cy, s * 0.13, s * 0.16, k=0.22, glow=0, color=QColor(blue))
            return
        if sky:
            from PySide6.QtGui import QRadialGradient
            rg = QRadialGradient(QPointF(cx + d, cy), s * 0.55)
            rg.setColorAt(0.0, QColor(30, 70, 160, 70))
            rg.setColorAt(1.0, QColor(0, 0, 0, 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(rg)
            p.drawRect(QRectF(0, 0, s, s))
        metal(p, crescent_path(cx, cy, r1, d, r1 * inner), cx - r1, cx + r1 * 0.75)
        sx = cx + d
        flare(p, cx + d - r1 * inner, s * streak_end, sx, cy, s * 0.0055, color=QColor(blue))
        star(p, sx, cy, s * star_a, s * star_b, color=QColor(blue))
    return draw


VARIANTS = [
    ("1  ion, balanced", make()),
    ("2  azure, thinner crescent", make("#4A9DFF", thick=0.10, inner=0.95)),
    ("3  cobalt, bolder crescent", make("#2F6BFF", thick=0.17, inner=0.89)),
    ("4  glacier, larger star", make("#5AAEFF", star_a=0.09, star_b=0.125)),
    ("5  ion + night-sky tile", make(sky=True)),
    ("6  ion, short streak", make(streak_end=0.84)),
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
