"""Build every Morrow brand asset from the geometry in ``morrow/ui/brand.py``.

Outputs (all regenerated on each run):
  branding/svg/*.svg            vector masters
  branding/png/*.png            raster exports (app icon 16-1024 px, symbol, wordmark, lockup)
  branding/morrow.ico           multi-resolution Windows icon (16-256 px, hinted small sizes)
  branding/installer/*.png      Inno Setup wizard images for every DPI scale
  branding/social-preview.png   1280x640 repository banner
  morrow/assets/                icon + logo files used by the application at runtime

Run:  .venv\\Scripts\\python.exe branding\\build_brand.py
"""
from __future__ import annotations

import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QImage, QPainter,  # noqa: E402
                           QPainterPath, QPen)

from morrow.ui import brand  # noqa: E402

OUT = ROOT / "branding"
SVG = OUT / "svg"
PNG = OUT / "png"
INST = OUT / "installer"
APP_ASSETS = ROOT / "morrow" / "assets"

ICO_SIZES = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
ICON_PNG_SIZES = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256, 512, 1024]


# ----------------------------------------------------------------------------- helpers
def new_image(w: int, h: int, fill: QColor | None = None) -> QImage:
    img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(fill if fill is not None else QColor(0, 0, 0, 0))
    return img


def painter(img: QImage) -> QPainter:
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    return p


def app_icon_image(size: int) -> QImage:
    img = new_image(size, size)
    p = painter(img)
    brand.paint_app_icon(p, QRectF(0, 0, size, size))
    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    buf.close()
    return bytes(data.data())


def write_ico(path: Path, sizes: list[int]) -> None:
    """Multi-image .ico: 32-bit DIB entries below 256 px, PNG for 256 px."""
    blobs: list[tuple[int, bytes]] = []
    for size in sizes:
        img = app_icon_image(size).convertToFormat(QImage.Format.Format_ARGB32)
        if size >= 256:
            blobs.append((size, png_bytes(img)))
            continue
        bpl = img.bytesPerLine()
        raw = bytes(img.constBits())
        rows = [raw[y * bpl:y * bpl + size * 4] for y in range(size - 1, -1, -1)]
        header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, size * size * 4, 0, 0, 0, 0)
        mask_row = ((size + 31) // 32) * 4
        blobs.append((size, header + b"".join(rows) + b"\x00" * (mask_row * size)))
    head = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    entries = b""
    for size, data in blobs:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    path.write_bytes(head + entries + b"".join(d for _, d in blobs))


def svg_doc(width: float, height: float, body: str, title: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}" '
        f'width="{width:g}" height="{height:g}" role="img" aria-label="{title}">\n'
        f"  <title>{title}</title>\n{body}</svg>\n"
    )


def svg_paths(shapes, color: str) -> str:
    return "".join(f'  <path fill="{color}" d="{s.to_svg()}"/>\n' for s in shapes)


# ----------------------------------------------------------------------------- SVG
def build_svgs() -> None:
    SVG.mkdir(parents=True, exist_ok=True)
    size = 1024
    geo = brand.symbol(size)
    b = brand.symbol_bounds(size)
    pad = 64
    # Standalone symbol, cropped to the mark with padding.
    shift = (-b.x() + pad, -b.y() + pad)
    w, h = b.width() + 2 * pad, b.height() + 2 * pad
    for name, today, tomorrow in (("morrow-symbol", brand.WHITE, brand.BLUE),
                                  ("morrow-symbol-light", brand.INK, brand.BLUE),
                                  ("morrow-symbol-mono", "#FFFFFF", "#FFFFFF")):
        t = geo.today.transformed(1, *shift)
        m = geo.tomorrow.transformed(1, *shift)
        body = svg_paths([t], today) + svg_paths([m], tomorrow)
        (SVG / f"{name}.svg").write_text(svg_doc(round(w, 2), round(h, 2), body, "Morrow"), encoding="utf-8")

    # App icon (tile + mark), 1024 artboard.
    rad = brand.tile_radius(size)
    body = (f'  <rect width="{size}" height="{size}" rx="{rad:g}" fill="{brand.INK}"/>\n'
            f'  <rect x="2" y="2" width="{size - 4}" height="{size - 4}" rx="{rad - 2:g}" fill="none" '
            f'stroke="#FFFFFF" stroke-opacity="0.1" stroke-width="4"/>\n'
            + svg_paths([geo.today], brand.WHITE) + svg_paths([geo.tomorrow], brand.BLUE))
    (SVG / "morrow-app-icon.svg").write_text(svg_doc(size, size, body, "Morrow app icon"), encoding="utf-8")

    # Wordmark.
    xh = 100.0
    wm = brand.wordmark(xh)
    pad = 24
    for name, fg, accent in (("morrow-wordmark", brand.WHITE, brand.BLUE),
                             ("morrow-wordmark-light", brand.INK, brand.BLUE)):
        body = (svg_paths([s.transformed(1, pad, pad) for s in wm.white], fg)
                + svg_paths([s.transformed(1, pad, pad) for s in wm.blue], accent))
        doc = svg_doc(round(wm.width + 2 * pad, 2), round(xh + 2 * pad, 2), body, "Morrow")
        (SVG / f"{name}.svg").write_text(doc, encoding="utf-8")


# ----------------------------------------------------------------------------- PNG
def build_pngs() -> None:
    PNG.mkdir(parents=True, exist_ok=True)
    for s in ICON_PNG_SIZES:
        app_icon_image(s).save(str(PNG / f"app-icon-{s}.png"))

    for s in (256, 512, 1024, 2048):
        b = brand.symbol_bounds(s)
        pad = round(s * 0.06)
        img = new_image(round(b.width()) + 2 * pad, round(b.height()) + 2 * pad)
        p = painter(img)
        p.translate(-b.x() + pad, -b.y() + pad)
        brand.paint_symbol(p, QRectF(0, 0, s, s), hint=False)
        p.end()
        img.save(str(PNG / f"symbol-{s}.png"))

    for xh, tag in ((48, "1x"), (96, "2x"), (192, "4x")):
        geo = brand.wordmark(xh)
        pad = round(xh * 0.3)
        for name, fg in (("wordmark", brand.WHITE), ("wordmark-light", brand.INK)):
            img = new_image(round(geo.width) + 2 * pad, round(xh) + 2 * pad)
            p = painter(img)
            brand.paint_wordmark(p, QPointF(pad, pad), xh, color=fg)
            p.end()
            img.save(str(PNG / f"{name}-{tag}.png"))

    # Horizontal lockup: app tile + wordmark, on transparent background.
    for scale, tag in ((1, "1x"), (2, "2x")):
        tile = 96 * scale
        xh = 34 * scale
        geo = brand.wordmark(xh)
        gap = 26 * scale
        pad = 8 * scale
        img = new_image(pad + tile + gap + round(geo.width) + pad, tile + 2 * pad)
        p = painter(img)
        brand.paint_app_icon(p, QRectF(pad, pad, tile, tile))
        brand.paint_wordmark(p, QPointF(pad + tile + gap, pad + (tile - xh) / 2), xh)
        p.end()
        img.save(str(PNG / f"lockup-{tag}.png"))


# ----------------------------------------------------------------------------- installer
# Inno Setup wizard image sizes for 100% ... 250% DPI.
LARGE = [(164, 314), (192, 386), (246, 459), (273, 556), (328, 628), (355, 707), (410, 797)]
SMALL = [(55, 55), (64, 68), (83, 80), (92, 97), (110, 106), (119, 123), (138, 140)]


def build_installer_images() -> None:
    """Transparent PNGs for Inno Setup's dark wizard (large: welcome/finish, small: page header)."""
    INST.mkdir(parents=True, exist_ok=True)
    for old in INST.glob("*.bmp"):
        old.unlink()
    for i, (w, h) in enumerate(LARGE):
        img = new_image(w, h)
        p = painter(img)
        k = w / 164.0
        mark = 84 * k
        top = h * 0.34
        brand.paint_app_icon(p, QRectF((w - mark) / 2, top, mark, mark))
        xh = 12.5 * k
        geo = brand.wordmark(xh)
        brand.paint_wordmark(p, QPointF((w - geo.width) / 2, top + mark + 18 * k), xh)
        p.end()
        img.save(str(INST / f"wizard-large-{i}.png"))
    for i, (w, h) in enumerate(SMALL):
        img = new_image(w, h)
        p = painter(img)
        s = min(w, h) * 0.9
        brand.paint_app_icon(p, QRectF((w - s) / 2, (h - s) / 2, s, s))
        p.end()
        img.save(str(INST / f"wizard-small-{i}.png"))


# ----------------------------------------------------------------------------- banner
def build_social_preview() -> None:
    w, h = 1280, 640
    img = new_image(w, h, QColor("#08080A"))
    p = painter(img)
    xh = 86
    geo = brand.wordmark(xh)
    x = (w - geo.width) / 2
    y = h / 2 - xh / 2 - 40
    brand.paint_wordmark(p, QPointF(x, y), xh)
    font = QFont("Segoe UI", 22)
    font.setWeight(QFont.Weight.Normal)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
    p.setFont(font)
    p.setPen(QColor("#8D909B"))
    p.drawText(QRectF(0, y + xh + 54, w, 40), Qt.AlignmentFlag.AlignHCenter, "Plan today. Shape tomorrow.")
    p.setPen(QPen(QColor(brand.BLUE), 3))
    p.drawLine(QPointF(w / 2 - 22, y + xh + 34), QPointF(w / 2 + 22, y + xh + 34))
    p.end()
    img.save(str(OUT / "social-preview.png"))


# ----------------------------------------------------------------------------- main
def main() -> None:
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QGuiApplication(sys.argv)  # noqa: F841 - required for font/painting support
    build_svgs()
    build_pngs()
    write_ico(OUT / "morrow.ico", ICO_SIZES)
    build_installer_images()
    build_social_preview()

    APP_ASSETS.mkdir(parents=True, exist_ok=True)
    shutil.copy2(OUT / "morrow.ico", APP_ASSETS / "morrow.ico")
    shutil.copy2(SVG / "morrow-symbol.svg", APP_ASSETS / "morrow-symbol.svg")
    print("Brand assets written to", OUT)


if __name__ == "__main__":
    main()
