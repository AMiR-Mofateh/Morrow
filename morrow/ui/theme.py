"""Morrow visual language: palette, typography and the application stylesheet."""
from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

# -- palette -----------------------------------------------------------------------------
BG = "#08080A"
SIDEBAR = "#0C0C0F"
SURFACE = "#111115"
SURFACE_2 = "#16161B"
SURFACE_3 = "#1D1D23"
SURFACE_4 = "#25252D"
BORDER = "#1C1C22"
BORDER_STRONG = "#2A2A33"
TEXT = "#ECEEF3"
TEXT_2 = "#A2A5B0"
TEXT_3 = "#6B6E7A"
TEXT_4 = "#464954"
DANGER = "#FF5F57"
WARNING = "#F0B132"
SCRIM = (0, 0, 0, 150)

# Accent family (graphics colour; fills for text-bearing controls are derived deeper for contrast).
ACCENTS = {
    "ion": ("Ion", "#4C9EFF"),          # the Morrow blue - luminous azure of the morning star
    "cobalt": ("Cobalt", "#5A78FF"),
    "glacier": ("Glacier", "#5CB8FF"),
    "indigo": ("Indigo", "#8080FF"),
}
DEFAULT_ACCENT = "ion"

FONT_FAMILY = "Segoe UI"

_accent = ACCENTS[DEFAULT_ACCENT][1]
_reduce_motion = False


def accent() -> QColor:
    return QColor(_accent)


def accent_hex() -> str:
    return _accent


def accent_fill() -> tuple[QColor, QColor]:
    """Top/bottom stops for filled controls carrying white text (glossy, >= 4.5:1 contrast at the base)."""
    base = QColor(_accent)
    return mix(base, "#2F6BFF", 0.45), mix(base, "#1A4FE0", 0.72)


def accent_deep() -> QColor:
    return mix(QColor(_accent), "#1A4FE0", 0.6)


def accent_hover() -> QColor:
    return QColor(_accent).lighter(115)


def accent_soft(alpha: int = 36) -> QColor:
    c = QColor(_accent)
    c.setAlpha(alpha)
    return c


def reduce_motion() -> bool:
    return _reduce_motion


def set_reduce_motion(value: bool) -> None:
    global _reduce_motion
    _reduce_motion = bool(value)


def color(hex_or_qcolor, alpha: int | None = None) -> QColor:
    c = QColor(hex_or_qcolor)
    if alpha is not None:
        c.setAlpha(alpha)
    return c


def mix(a, b, t: float) -> QColor:
    ca, cb = QColor(a), QColor(b)
    t = max(0.0, min(1.0, t))
    return QColor(round(ca.red() + (cb.red() - ca.red()) * t),
                  round(ca.green() + (cb.green() - ca.green()) * t),
                  round(ca.blue() + (cb.blue() - ca.blue()) * t))


def font(size: float = 13, weight: QFont.Weight = QFont.Weight.Normal, *, tabular: bool = False,
         spacing: float | None = None) -> QFont:
    f = QFont(FONT_FAMILY)
    f.setPixelSize(int(round(size)))
    f.setWeight(weight)
    if tabular:
        f.setFeature(QFont.Tag("tnum"), 1)
    if spacing is not None:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def section_font() -> QFont:
    return font(11, QFont.Weight.DemiBold, spacing=0.7)


def stylesheet(icon_dir: str) -> str:
    a = _accent
    top, bottom = accent_fill()
    ft, fb = top.name(), bottom.name()
    ht, hb = top.lighter(110).name(), bottom.lighter(112).name()
    pt, pb = top.darker(108).name(), bottom.darker(108).name()
    fill = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {ft}, stop:1 {fb})"
    fill_hover = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {ht}, stop:1 {hb})"
    fill_pressed = f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {pt}, stop:1 {pb})"
    icon_dir = icon_dir.replace("\\", "/")
    return f"""
* {{ outline: none; }}
QWidget {{
    color: {TEXT};
    selection-background-color: {fb};
    selection-color: #FFFFFF;
}}
QMainWindow, #Root {{ background: {BG}; }}
#Sidebar {{ background: {SIDEBAR}; border-right: 1px solid {BORDER}; }}
#Inspector {{ background: {SIDEBAR}; border-left: 1px solid {BORDER}; }}
#Page, #PageBody {{ background: {BG}; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

QLabel {{ background: transparent; }}
QLabel#PageTitle {{ font-size: 24px; font-weight: 600; }}
QLabel#PageSubtitle, QLabel[tone="muted"] {{ color: {TEXT_2}; }}
QLabel[tone="faint"] {{ color: {TEXT_3}; }}
QLabel[tone="danger"] {{ color: {DANGER}; }}
QLabel[tone="accent"] {{ color: {a}; }}
QLabel#CardTitle {{ font-size: 13px; font-weight: 600; }}
QLabel#BigNumber {{ font-size: 26px; font-weight: 600; }}

#Card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 12px; }}
#Banner {{ background: {SURFACE}; border: 1px solid {BORDER_STRONG}; border-radius: 10px; }}
#ModalCard {{ background: #101014; border: 1px solid {BORDER_STRONG}; border-radius: 14px; }}
#Toast {{ background: #18181E; border: 1px solid {BORDER_STRONG}; border-radius: 10px; }}
#Divider {{ background: {BORDER}; }}

QPushButton {{
    background: {SURFACE_2};
    border: 1px solid {BORDER_STRONG};
    border-radius: 7px;
    padding: 6px 13px;
    color: {TEXT};
    font-weight: 500;
}}
QPushButton:hover {{ background: {SURFACE_3}; border-color: #34343E; }}
QPushButton:pressed {{ background: {SURFACE_2}; }}
QPushButton:disabled {{ color: {TEXT_4}; background: {SURFACE}; border-color: {BORDER}; }}
QPushButton:focus {{ border-color: {a}; }}
QPushButton[variant="primary"] {{ background: {fill}; border: 1px solid {fb}; border-top-color: {ht}; color: #FFFFFF; }}
QPushButton[variant="primary"]:hover {{ background: {fill_hover}; border-color: {hb}; border-top-color: {ht}; }}
QPushButton[variant="primary"]:pressed {{ background: {fill_pressed}; border-color: {pb}; }}
QPushButton[variant="primary"]:disabled {{ background: {SURFACE_3}; border-color: {SURFACE_3}; color: {TEXT_3}; }}
QPushButton[variant="primary"]:focus {{ border-color: #FFFFFF; }}
QPushButton[variant="ghost"] {{ background: transparent; border: 1px solid transparent; color: {TEXT_2}; }}
QPushButton[variant="ghost"]:hover {{ background: {SURFACE_2}; color: {TEXT}; }}
QPushButton[variant="ghost"]:focus {{ border-color: {BORDER_STRONG}; }}
QPushButton[variant="danger"] {{ background: transparent; border: 1px solid #3A2226; color: {DANGER}; }}
QPushButton[variant="danger"]:hover {{ background: rgba(255, 95, 87, 0.10); border-color: #5A2C2F; }}
QPushButton[variant="dangerFilled"] {{ background: #D9443D; border: 1px solid #D9443D; color: #FFFFFF; }}
QPushButton[variant="dangerFilled"]:hover {{ background: #E5544D; }}
QPushButton[variant="dangerFilled"]:disabled {{ background: {SURFACE_3}; border-color: {SURFACE_3}; color: {TEXT_3}; }}
QPushButton[variant="chip"] {{
    background: {SURFACE_2}; border: 1px solid {BORDER}; border-radius: 6px; padding: 4px 9px;
    color: {TEXT_2}; font-weight: 400; text-align: left;
}}
QPushButton[variant="chip"]:hover {{ background: {SURFACE_3}; color: {TEXT}; }}
QPushButton[variant="chip"][active="true"] {{ color: {TEXT}; }}
QPushButton[size="sm"] {{ padding: 4px 10px; font-size: 12px; border-radius: 6px; }}
QPushButton[size="lg"] {{ padding: 9px 20px; font-size: 14px; border-radius: 9px; }}

QToolButton {{ background: transparent; border: none; border-radius: 6px; padding: 4px; color: {TEXT_2}; }}
QToolButton:hover {{ background: {SURFACE_3}; color: {TEXT}; }}
QToolButton:pressed {{ background: {SURFACE_4}; }}
QToolButton:checked {{ background: {SURFACE_3}; color: {TEXT}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit {{
    background: {SURFACE_2};
    border: 1px solid {BORDER_STRONG};
    border-radius: 7px;
    padding: 6px 9px;
    color: {TEXT};
}}
QPlainTextEdit, QTextEdit {{ padding: 6px 6px; }}
QLineEdit:hover, QPlainTextEdit:hover, QTextEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover,
QComboBox:hover {{ border-color: #363640; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QComboBox:focus {{ border-color: {a}; }}
QLineEdit:disabled, QComboBox:disabled {{ color: {TEXT_4}; }}
QLineEdit[flat="true"], QPlainTextEdit[flat="true"] {{ background: transparent; border: 1px solid transparent; padding: 2px 0; }}
QLineEdit[flat="true"]:hover, QPlainTextEdit[flat="true"]:hover {{ border-color: transparent; }}
QLineEdit[flat="true"]:focus, QPlainTextEdit[flat="true"]:focus {{ border-color: transparent; }}
QLineEdit[invalid="true"] {{ border-color: {DANGER}; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    width: 0; border: none;
}}
QComboBox {{ padding-right: 28px; }}
QComboBox::drop-down {{ border: none; width: 26px; subcontrol-origin: padding; subcontrol-position: center right; }}
QComboBox::down-arrow {{ image: url("{icon_dir}/chevron-down.png"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    background: #141418; border: 1px solid {BORDER_STRONG}; padding: 4px; outline: none;
    selection-background-color: {SURFACE_3}; selection-color: {TEXT};
}}

QCheckBox {{ spacing: 9px; color: {TEXT}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid #3A3A45; background: {SURFACE_2}; }}
QCheckBox::indicator:hover {{ border-color: {a}; }}
QCheckBox::indicator:checked {{ background: {fb}; border-color: {fb}; image: url("{icon_dir}/check-white.png"); }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px 1px; }}
QScrollBar::handle:vertical {{ background: #2A2A33; border-radius: 3px; min-height: 36px; margin: 0 2px; }}
QScrollBar::handle:vertical:hover {{ background: #3A3A45; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 1px 2px; }}
QScrollBar::handle:horizontal {{ background: #2A2A33; border-radius: 3px; min-width: 36px; margin: 2px 0; }}
QScrollBar::handle:horizontal:hover {{ background: #3A3A45; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; background: none; border: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QMenu {{
    background: #121216;
    border: 1px solid {BORDER_STRONG};
    border-radius: 8px;
    padding: 5px;
}}
QMenu::item {{ padding: 6px 28px 6px 10px; border-radius: 5px; color: {TEXT}; background: transparent; }}
QMenu::item:selected {{ background: {SURFACE_3}; }}
QMenu::item:disabled {{ color: {TEXT_4}; }}
QMenu::item:checked {{ color: {a}; }}
QMenu::icon {{ padding-left: 10px; }}
QMenu::indicator {{ width: 0; }}
QMenu::separator {{ height: 1px; background: {BORDER}; margin: 5px 4px; }}
QMenu::right-arrow {{ image: url("{icon_dir}/chevron-right.png"); width: 10px; height: 10px; padding-right: 8px; }}

QToolTip {{
    background: #1A1A20; color: {TEXT}; border: 1px solid {BORDER_STRONG};
    padding: 5px 8px; border-radius: 6px; font-size: 12px;
}}
QListView, QTreeView, QTableView {{ background: transparent; border: none; }}
QListView#PlainList::item {{ padding: 6px 8px; border-radius: 6px; }}
QListView#PlainList::item:hover {{ background: {SURFACE_2}; }}
QListView#PlainList::item:selected {{ background: {SURFACE_3}; color: {TEXT}; }}
"""


def apply(app: QApplication, accent_key: str, icon_dir: str) -> None:
    global _accent
    _accent = ACCENTS.get(accent_key, ACCENTS[DEFAULT_ACCENT])[1]
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(BG))
    pal.setColor(QPalette.ColorRole.Base, QColor(SURFACE_2))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(SURFACE))
    pal.setColor(QPalette.ColorRole.Text, QColor(TEXT))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(TEXT))
    pal.setColor(QPalette.ColorRole.Button, QColor(SURFACE_2))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT))
    pal.setColor(QPalette.ColorRole.Highlight, accent_fill()[1])
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(TEXT_3))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#1A1A20"))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT))
    pal.setColor(QPalette.ColorRole.Link, QColor(_accent))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor(TEXT_4))
    app.setPalette(pal)
    base_font = font(13)
    app.setFont(base_font)
    app.setStyleSheet(stylesheet(icon_dir))
