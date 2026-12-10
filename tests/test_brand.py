"""The brand mark: geometry sanity, SVG validity and rendering at every icon size."""
import math
import xml.etree.ElementTree as ET

import pytest

from morrow.ui import brand


def test_star_sits_at_the_centre_of_tomorrows_circle():
    m = brand.mark(1000)
    rot = math.radians(brand.ROT)
    assert abs(m.ix - (m.cx + m.r1 * brand.D_REL * math.cos(rot))) < 1e-6
    assert abs(m.iy - (m.cy - m.r1 * brand.D_REL * math.sin(rot))) < 1e-6
    # the streak starts exactly at today's edge
    first = m.streak.ops[0]
    assert first[0] == "M" and abs(first[1] - (m.ix - m.r2)) < 1e-6


def test_crescent_tips_lie_on_both_circles():
    m = brand.mark(1000)
    tip = m.crescent.ops[0][1:3]
    assert abs(math.dist(tip, (m.cx, m.cy)) - m.r1) < 1e-6
    assert abs(math.dist(tip, (m.ix, m.iy)) - m.r2) < 1e-6


@pytest.mark.parametrize("size", [16, 24, 40, 41, 256, 1024])
def test_mark_stays_inside_the_canvas(qapp, size):
    m = brand.mark(size)
    assert m.small == (size <= brand.SMALL)
    for shape in (m.crescent, m.star):
        r = shape.to_path().boundingRect()
        assert r.left() >= 0 and r.top() >= 0 and r.right() <= size and r.bottom() <= size


@pytest.mark.parametrize("tile", [True, False])
def test_svg_is_well_formed(tile):
    doc = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">{brand.svg_body(512, tile=tile)}</svg>'
    root = ET.fromstring(doc)
    ns = "{http://www.w3.org/2000/svg}"
    assert len(root.findall(f"{ns}defs/{ns}linearGradient")) == 3
    assert len(root.findall(f"{ns}path")) == 4


def test_icon_renders_at_all_sizes(qapp):
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QImage, QPainter
    for size in (16, 20, 24, 32, 48, 64, 256):
        img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        brand.paint_app_icon(p, QRectF(0, 0, size, size))
        p.end()
        # the star is the brightest blue thing at its centre
        m = brand.mark(size)
        c = img.pixelColor(int(m.ix), int(m.iy))
        assert c.blue() > 200 and c.alpha() == 255
