"""Build every Morrow brand asset from the geometry in ``morrow/ui/brand.py``.

Outputs (regenerated on each run; stale files from older brand versions are removed):
  branding/svg/        morrow-app-icon.svg, morrow-symbol.svg, morrow-symbol-flat.svg, morrow-symbol-mono.svg
  branding/png/        app-icon-{16..1024}.png, symbol-{256..2048}.png, hero-{1x,2x}.png
  branding/morrow.ico  multi-resolution Windows icon (simplified mark at 16-40 px)
  branding/installer/  Inno Setup wizard art for every DPI scale
  branding/social-preview.png  1280x640 repository banner
  morrow/assets/       icon + symbol used by the application at runtime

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
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPen  # noqa: E402

from morrow import APP_TAGLINE  # noqa: E402
from morrow.ui import brand  # noqa: E402

OUT = ROOT / "branding"
SVG = OUT / "svg"
PNG = OUT / "png"
INST = OUT / "installer"
APP_ASSETS = ROOT / "morrow" / "assets"

ICO_SIZES = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
ICON_PNG_SIZES = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256, 512, 1024]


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


def svg_doc(size: float, body: str, title: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size:g} {size:g}" width="{size:g}" '
            f'height="{size:g}" role="img" aria-label="{title}">\n<title>{title}</title>\n{body}\n</svg>\n')


# ----------------------------------------------------------------------------- SVG
def build_svgs() -> None:
    SVG.mkdir(parents=True, exist_ok=True)
    size = 1024
    (SVG / "morrow-app-icon.svg").write_text(svg_doc(size, brand.svg_body(size, tile=True), "Morrow"),
                                             encoding="utf-8")
    (SVG / "morrow-symbol.svg").write_text(svg_doc(size, brand.svg_body(size, tile=False), "Morrow"),
                                           encoding="utf-8")
    # flat (single-tone pieces) and mono versions for print, favicons and small reproductions
    m = brand.mark(size, small=True)
    flat = (f'<path fill="{brand.SILVER_HI}" d="{m.crescent.to_svg()}"/>\n'
            f'<path fill="{brand.ION}" d="{m.star.to_svg()}"/>')
    (SVG / "morrow-symbol-flat.svg").write_text(svg_doc(size, flat, "Morrow"), encoding="utf-8")
    mono = (f'<path fill="#FFFFFF" d="{m.crescent.to_svg()}"/>\n<path fill="#FFFFFF" d="{m.star.to_svg()}"/>')
    (SVG / "morrow-symbol-mono.svg").write_text(svg_doc(size, mono, "Morrow"), encoding="utf-8")


# ----------------------------------------------------------------------------- PNG
def hero_image(scale: float) -> QImage:
    """Symbol with the spaced product name below - for the README header, not the logo itself."""
    w, h = int(520 * scale), int(340 * scale)
    img = new_image(w, h)
    p = painter(img)
    s = 250 * scale
    brand.paint_symbol(p, QRectF((w - s) / 2 + 18 * scale, 0, s, s))
    px = 17 * scale
    nw = brand.name_width(px)
    brand.paint_name(p, (w - nw) / 2, 292 * scale, px)
    p.end()
    return img


def build_pngs() -> None:
    PNG.mkdir(parents=True, exist_ok=True)
    for s in ICON_PNG_SIZES:
        app_icon_image(s).save(str(PNG / f"app-icon-{s}.png"))
    for s in (256, 512, 1024, 2048):
        img = new_image(s, s)
        p = painter(img)
        brand.paint_symbol(p, QRectF(0, 0, s, s))
        p.end()
        img.save(str(PNG / f"symbol-{s}.png"))
    for scale, tag in ((1, "1x"), (2, "2x")):
        hero_image(scale).save(str(PNG / f"hero-{tag}.png"))


# ----------------------------------------------------------------------------- installer
LARGE = [(164, 314), (192, 386), (246, 459), (273, 556), (328, 628), (355, 707), (410, 797)]
SMALL = [(55, 55), (64, 68), (83, 80), (92, 97), (110, 106), (119, 123), (138, 140)]


def build_installer_images() -> None:
    INST.mkdir(parents=True, exist_ok=True)
    for old in list(INST.glob("*.bmp")) + list(INST.glob("*.png")):
        old.unlink()
    for i, (w, h) in enumerate(LARGE):
        img = new_image(w, h)
        p = painter(img)
        k = w / 164.0
        s = 150 * k
        top = h * 0.30
        brand.paint_symbol(p, QRectF((w - s) / 2 + 8 * k, top, s, s))
        px = 10.5 * k
        nw = brand.name_width(px)
        brand.paint_name(p, (w - nw) / 2, top + s + 14 * k, px)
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
    img = new_image(w, h, QColor("#050608"))
    p = painter(img)
    s = 380
    brand.paint_symbol(p, QRectF((w - s) / 2 + 30, 70, s, s))
    px = 24
    nw = brand.name_width(px)
    brand.paint_name(p, (w - nw) / 2, 492, px, "#A3ACBE")
    f = QFont("Segoe UI")
    f.setPixelSize(19)
    f.setWeight(QFont.Weight.Light)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.8)
    p.setFont(f)
    p.setPen(QColor("#6B7385"))
    p.drawText(QRectF(0, 520, w, 30), Qt.AlignmentFlag.AlignHCenter, APP_TAGLINE)
    p.end()
    img.save(str(OUT / "social-preview.png"))


# ----------------------------------------------------------------------------- main
STALE = ["png/wordmark-1x.png", "png/wordmark-2x.png", "png/wordmark-4x.png", "png/wordmark-light-1x.png",
         "png/wordmark-light-2x.png", "png/wordmark-light-4x.png", "png/lockup-1x.png", "png/lockup-2x.png",
         "svg/morrow-wordmark.svg", "svg/morrow-wordmark-light.svg", "svg/morrow-symbol-light.svg"]


def main() -> None:
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QGuiApplication(sys.argv)  # noqa: F841 - required for font/painting support
    for rel in STALE:
        (OUT / rel).unlink(missing_ok=True)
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
