"""Reusable Morrow widgets."""
from __future__ import annotations

from PySide6.QtCore import (Property, QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize,
                            Qt, QTimer, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QLayout, QMenu, QPlainTextEdit,
                               QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget, QWidgetItem)

from . import icons, theme
from ..core.models import PALETTE


# ------------------------------------------------------------------------------ helpers
def clear_layout(layout: QLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def round_native(w: QWidget) -> None:
    """Windows 11 rounded corners and a subtle border for a popup window (no-op elsewhere)."""
    if not w.property("_morrow_rounded"):
        w.setProperty("_morrow_rounded", True)
        from . import winapi
        winapi.round_popup(int(w.winId()), theme.BORDER_STRONG)


class Menu(QMenu):
    """QMenu with native rounded corners; submenus created through it get them too."""

    def showEvent(self, event):  # noqa: N802
        round_native(self)
        super().showEvent(event)

    def addMenu(self, *args):  # noqa: N802
        if len(args) == 2 and isinstance(args[1], str):
            sub = Menu(args[1], self)
            sub.setIcon(args[0])
            super().addMenu(sub)
            return sub
        if len(args) == 1 and isinstance(args[0], str):
            sub = Menu(args[0], self)
            super().addMenu(sub)
            return sub
        return super().addMenu(*args)


def label(text: str = "", tone: str | None = None, size: int | None = None,
          weight: QFont.Weight | None = None, wrap: bool = False, selectable: bool = False) -> QLabel:
    lab = QLabel(text)
    if tone:
        lab.setProperty("tone", tone)
    if size is not None or weight is not None:
        lab.setFont(theme.font(size or 13, weight or QFont.Weight.Normal))
    lab.setWordWrap(wrap)
    if selectable:
        lab.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return lab


def section_label(text: str) -> QLabel:
    lab = QLabel(text.upper())
    lab.setFont(theme.section_font())
    lab.setProperty("tone", "faint")
    return lab


def hline() -> QFrame:
    line = QFrame()
    line.setObjectName("Divider")
    line.setFixedHeight(1)
    return line


def repolish(w: QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


class ColorDot(QWidget):
    """A crisp filled circle (project / habit colour)."""

    def __init__(self, color: str, size: int = 10, box: int | None = None, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self._size = size
        side = box or size + 4
        self.setFixedSize(side, side)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._color)
        r = QRectF((self.width() - self._size) / 2, (self.height() - self._size) / 2, self._size, self._size)
        p.drawEllipse(r)


class BulletDot(QWidget):
    """Bullet that lines up with the first line of an adjacent label."""

    def __init__(self, color=None, line_height: int = 20, parent=None):
        super().__init__(parent)
        self._color = QColor(color) if color else None
        self.setFixedSize(12, line_height)

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._color or theme.accent())
        p.drawEllipse(QRectF(3, self.height() / 2 - 3, 6, 6))


class Card(QFrame):
    def __init__(self, parent=None, padding: int = 16, spacing: int = 10):
        super().__init__(parent)
        self.setObjectName("Card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(padding, padding, padding, padding)
        self.body.setSpacing(spacing)


class Button(QPushButton):
    def __init__(self, text: str = "", icon: str | None = None, variant: str = "secondary",
                 size: str = "md", parent=None, icon_color: str | None = None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if variant != "secondary":
            self.setProperty("variant", variant)
        if size != "md":
            self.setProperty("size", size)
        if icon:
            col = icon_color or ("#FFFFFF" if variant in ("primary", "dangerFilled") else
                                 theme.DANGER if variant == "danger" else theme.TEXT_2)
            self.setIcon(icons.icon(icon, col, theme.TEXT if variant in ("ghost", "secondary", "chip") else None))
            s = 14 if size != "lg" else 16
            self.setIconSize(QSize(s, s))


class IconButton(QToolButton):
    def __init__(self, icon: str, tooltip: str = "", size: int = 28, icon_size: int = 16,
                 color: str | None = None, parent=None):
        super().__init__(parent)
        self._icon_name = icon
        self._color = color or theme.TEXT_2
        self.setIcon(icons.icon(icon, self._color, theme.TEXT))
        self.setIconSize(QSize(icon_size, icon_size))
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAutoRaise(True)
        if tooltip:
            self.setToolTip(tooltip)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def set_icon(self, icon: str, color: str | None = None) -> None:
        self._icon_name = icon
        if color:
            self._color = color
        self.setIcon(icons.icon(icon, self._color, theme.TEXT))


class ElidedLabel(QLabel):
    def __init__(self, text: str = "", parent=None, mode=Qt.TextElideMode.ElideRight):
        super().__init__(parent)
        self._full = text
        self._mode = mode
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt naming
        self._full = text or ""
        self.setToolTip(self._full if len(self._full) > 40 else "")
        self._update()

    def full_text(self) -> str:
        return self._full

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._update()

    def _update(self) -> None:
        fm = QFontMetrics(self.font())
        super().setText(fm.elidedText(self._full, self._mode, max(10, self.width())))

    def minimumSizeHint(self):  # noqa: N802
        return QSize(20, super().minimumSizeHint().height())


# ------------------------------------------------------------------------------ toggle
class ToggleSwitch(QAbstractButton):
    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(36, 20)
        self._offset = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _animate(self, on: bool) -> None:
        self._anim.stop()
        if theme.reduce_motion() or not self.isVisible():
            self._offset = 1.0 if on else 0.0
            self.update()
            return
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def get_offset(self) -> float:
        return self._offset

    def set_offset(self, v: float) -> None:
        self._offset = v
        self.update()

    offset = Property(float, get_offset, set_offset)

    def sizeHint(self):  # noqa: N802
        return QSize(36, 20)

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        off = theme.mix(theme.SURFACE_4, theme.SURFACE_4, 0)
        track = theme.mix(off, theme.accent(), self._offset)
        if not self.isEnabled():
            track = QColor(theme.SURFACE_3)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        d = r.height() - 6
        x = r.x() + 3 + (r.width() - d - 6) * self._offset
        p.setBrush(QColor("#FFFFFF") if self.isEnabled() else QColor(theme.TEXT_4))
        p.drawEllipse(QRectF(x, r.y() + 3, d, d))
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(theme.accent_soft(160), 1.5))
            p.drawRoundedRect(r.adjusted(-1, -1, 1, 1), r.height() / 2 + 1, r.height() / 2 + 1)


# ------------------------------------------------------------------------------ segmented
class SegmentedControl(QFrame):
    changed = Signal(object)

    def __init__(self, options: list[tuple[object, str]], value=None, parent=None, compact: bool = False):
        super().__init__(parent)
        self._options = options
        self._value = value if value is not None else (options[0][0] if options else None)
        self._buttons: list[tuple[object, QPushButton]] = []
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.setObjectName("Segmented")
        pad = "3px 10px" if compact else "5px 13px"
        self.setStyleSheet(
            f"#Segmented {{ background: {theme.SURFACE_2}; border: 1px solid {theme.BORDER_STRONG};"
            f" border-radius: 8px; }}"
            f"#Segmented QPushButton {{ background: transparent; border: 1px solid transparent; border-radius: 6px;"
            f" padding: {pad}; color: {theme.TEXT_2}; font-weight: 500; }}"
            f"#Segmented QPushButton:hover {{ color: {theme.TEXT}; }}"
            f"#Segmented QPushButton:checked {{ background: {theme.SURFACE_4}; color: {theme.TEXT}; }}"
            f"#Segmented QPushButton:focus {{ border-color: {theme.BORDER_STRONG}; }}")
        for val, text in options:
            b = QPushButton(text)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setChecked(val == self._value)
            b.clicked.connect(lambda _=False, v=val: self.set_value(v, emit=True))
            lay.addWidget(b)
            self._buttons.append((val, b))
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def value(self):
        return self._value

    def set_value(self, value, emit: bool = False) -> None:
        changed = value != self._value
        self._value = value
        for val, b in self._buttons:
            b.setChecked(val == value)
        if emit and changed:
            self.changed.emit(value)


# ------------------------------------------------------------------------------ stepper
class Stepper(QFrame):
    """Compact − value + control for bounded integers."""
    changed = Signal(int)

    def __init__(self, value: int, minimum: int, maximum: int, step: int = 1, fmt=None, parent=None):
        super().__init__(parent)
        self._value, self._min, self._max, self._step = value, minimum, maximum, step
        self._fmt = fmt or (lambda v: str(v))
        self.setObjectName("Stepper")
        self.setStyleSheet(f"#Stepper {{ background: {theme.SURFACE_2}; border: 1px solid {theme.BORDER_STRONG};"
                           f" border-radius: 7px; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(0)
        self._minus = IconButton("minus", "Decrease", 26, 12)
        self._plus = IconButton("plus", "Increase", 26, 12)
        self._label = QLabel()
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setMinimumWidth(64)
        self._label.setFont(theme.font(13, QFont.Weight.Medium, tabular=True))
        lay.addWidget(self._minus)
        lay.addWidget(self._label, 1)
        lay.addWidget(self._plus)
        self._minus.clicked.connect(lambda: self.set_value(self._value - self._step, emit=True))
        self._plus.clicked.connect(lambda: self.set_value(self._value + self._step, emit=True))
        self._minus.setAutoRepeat(True)
        self._plus.setAutoRepeat(True)
        self._refresh()

    def value(self) -> int:
        return self._value

    def set_value(self, v: int, emit: bool = False) -> None:
        v = max(self._min, min(self._max, int(v)))
        changed = v != self._value
        self._value = v
        self._refresh()
        if emit and changed:
            self.changed.emit(v)

    def _refresh(self) -> None:
        self._label.setText(self._fmt(self._value))
        self._minus.setEnabled(self._value > self._min)
        self._plus.setEnabled(self._value < self._max)

    def wheelEvent(self, event):  # noqa: N802
        delta = event.angleDelta().y()
        if delta:
            self.set_value(self._value + (self._step if delta > 0 else -self._step), emit=True)
        event.accept()


# ------------------------------------------------------------------------------ colors
class ColorSwatches(QWidget):
    changed = Signal(str)

    def __init__(self, value: str | None = None, palette: list[str] | None = None, parent=None):
        super().__init__(parent)
        self._palette = palette or PALETTE
        self._value = (value or self._palette[0]).upper()
        self._hover = -1
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(28)
        self.setMinimumWidth(len(self._palette) * 26)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def value(self) -> str:
        return self._value

    def set_value(self, v: str) -> None:
        self._value = v.upper()
        self.update()

    def _rect(self, i: int) -> QRectF:
        return QRectF(i * 26 + 2, 2, 24, 24)

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i, c in enumerate(self._palette):
            r = self._rect(i)
            selected = c.upper() == self._value
            if selected:
                p.setPen(QPen(QColor(c), 1.6))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(r.adjusted(1, 1, -1, -1))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(c) if (selected or i == self._hover) else QColor(c).darker(115))
            inset = 5 if selected else 4
            p.drawEllipse(r.adjusted(inset, inset, -inset, -inset))

    def mouseMoveEvent(self, event):  # noqa: N802
        i = int(event.position().x() // 26)
        self._hover = i if 0 <= i < len(self._palette) else -1
        self.update()

    def leaveEvent(self, event):  # noqa: N802
        self._hover = -1
        self.update()

    def mousePressEvent(self, event):  # noqa: N802
        i = int(event.position().x() // 26)
        if 0 <= i < len(self._palette):
            self._value = self._palette[i].upper()
            self.update()
            self.changed.emit(self._value)

    def keyPressEvent(self, event):  # noqa: N802
        idx = [c.upper() for c in self._palette].index(self._value) if self._value in [
            c.upper() for c in self._palette] else 0
        if event.key() in (Qt.Key.Key_Right, Qt.Key.Key_Down):
            idx = (idx + 1) % len(self._palette)
        elif event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            idx = (idx - 1) % len(self._palette)
        else:
            return super().keyPressEvent(event)
        self._value = self._palette[idx].upper()
        self.update()
        self.changed.emit(self._value)


# ------------------------------------------------------------------------------ progress
class ProgressBar(QWidget):
    def __init__(self, value: float = 0.0, color: str | QColor | None = None, height: int = 6, parent=None):
        super().__init__(parent)
        self._value = value
        self._color = QColor(color) if color else None
        self._marker: float | None = None
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_value(self, v: float, color=None, marker: float | None = None) -> None:
        self._value = max(0.0, min(1.0, v))
        if color is not None:
            self._color = QColor(color)
        self._marker = marker
        self.update()

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        rad = r.height() / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.SURFACE_3))
        p.drawRoundedRect(r, rad, rad)
        if self._value > 0:
            w = max(r.height(), r.width() * self._value)
            p.setBrush(self._color or theme.accent())
            p.drawRoundedRect(QRectF(r.x(), r.y(), w, r.height()), rad, rad)
        if self._marker is not None and 0 < self._marker < 1:
            x = r.x() + r.width() * self._marker
            p.setPen(QPen(QColor(theme.TEXT_2), 1.5))
            p.drawLine(QPointF(x, r.y() - 2), QPointF(x, r.bottom() + 2))


class Ring(QWidget):
    """Circular progress with optional centre text."""

    def __init__(self, size: int = 64, thickness: float = 5, parent=None):
        super().__init__(parent)
        self._value = 0.0
        self._thickness = thickness
        self._color: QColor | None = None
        self._text = ""
        self._subtext = ""
        self._font_size = max(11, size // 5)
        self.setFixedSize(size, size)

    def set_value(self, v: float, text: str = "", subtext: str = "", color=None) -> None:
        self._value = max(0.0, v)
        self._text = text
        self._subtext = subtext
        self._color = QColor(color) if color else None
        self.update()

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = self._thickness
        r = QRectF(self.rect()).adjusted(t / 2 + 1, t / 2 + 1, -t / 2 - 1, -t / 2 - 1)
        pen = QPen(QColor(theme.SURFACE_3), t)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawEllipse(r)
        v = min(1.0, self._value)
        if v > 0:
            pen.setColor(self._color or theme.accent())
            p.setPen(pen)
            p.drawArc(r, 90 * 16, -int(round(360 * 16 * v)))
        if self._text:
            p.setPen(QColor(theme.TEXT))
            p.setFont(theme.font(self._font_size, QFont.Weight.DemiBold, tabular=True))
            if self._subtext:
                top = QRectF(self.rect()).adjusted(0, 0, 0, -self._font_size * 0.55)
                p.drawText(top, Qt.AlignmentFlag.AlignCenter, self._text)
                p.setPen(QColor(theme.TEXT_3))
                p.setFont(theme.font(max(9, self._font_size * 0.55)))
                bottom = QRectF(self.rect()).adjusted(0, self._font_size * 1.1, 0, 0)
                p.drawText(bottom, Qt.AlignmentFlag.AlignCenter, self._subtext)
            else:
                p.drawText(QRectF(self.rect()), Qt.AlignmentFlag.AlignCenter, self._text)


# ------------------------------------------------------------------------------ check circle
class CheckCircle(QAbstractButton):
    """Round checkbox used for habits, milestones and checklist items."""

    def __init__(self, checked: bool = False, color: str | None = None, size: int = 18, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self._color = QColor(color) if color else None
        self._size = size
        self._hover = False
        self.setFixedSize(size + 4, size + 4)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def enterEvent(self, event):  # noqa: N802
        self._hover = True
        self.update()

    def leaveEvent(self, event):  # noqa: N802
        self._hover = False
        self.update()

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_check_circle(p, QRectF(2, 2, self._size, self._size), self.isChecked(),
                           self._color or theme.accent(), self._hover)


def paint_check_circle(p: QPainter, r: QRectF, checked: bool, color: QColor, hover: bool = False,
                       ring: QColor | None = None) -> None:
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if checked:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawEllipse(r)
        pen = QPen(QColor("#FFFFFF"), max(1.4, r.width() * 0.1))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        path = QPainterPath(QPointF(r.x() + r.width() * 0.29, r.y() + r.height() * 0.52))
        path.lineTo(r.x() + r.width() * 0.44, r.y() + r.height() * 0.66)
        path.lineTo(r.x() + r.width() * 0.72, r.y() + r.height() * 0.36)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
    else:
        base = ring or QColor(theme.TEXT_3)
        p.setPen(QPen(color if hover else base, 1.5))
        p.setBrush(theme.color(color, 30) if hover else Qt.BrushStyle.NoBrush)
        p.drawEllipse(r.adjusted(0.75, 0.75, -0.75, -0.75))
    p.restore()


# ------------------------------------------------------------------------------ text edit
class AutoTextEdit(QPlainTextEdit):
    """Plain text editor that grows with its content (no inner scrollbar)."""
    committed = Signal()

    def __init__(self, placeholder: str = "", min_lines: int = 1, max_lines: int = 40,
                 single_line: bool = False, parent=None):
        super().__init__(parent)
        self._min_lines = min_lines
        self._max_lines = max_lines
        self._single = single_line
        self.setPlaceholderText(placeholder)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.setTabChangesFocus(True)
        self.document().contentsChanged.connect(self._fit)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        QTimer.singleShot(0, self._fit)

    def _fit(self) -> None:
        doc = self.document()
        fm = QFontMetrics(self.font())
        lines = 0
        block = doc.begin()
        while block.isValid():
            layout = block.layout()
            lines += max(1, layout.lineCount() if layout else 1)
            block = block.next()
        lines = max(self._min_lines, min(self._max_lines, lines))
        margins = self.contentsMargins()
        h = int(lines * fm.lineSpacing() + doc.documentMargin() * 2 + margins.top() + margins.bottom() + 2)
        if self.height() != h:
            self.setFixedHeight(h)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if lines >= self._max_lines
                                        else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._fit()

    def keyPressEvent(self, event):  # noqa: N802
        if self._single and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.committed.emit()
            self.clearFocus()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.clearFocus()
            self.committed.emit()
            return
        super().keyPressEvent(event)

    def insertFromMimeData(self, source):  # noqa: N802
        if self._single and source.hasText():
            self.insertPlainText(" ".join(source.text().split()))
            return
        super().insertFromMimeData(source)

    def focusOutEvent(self, event):  # noqa: N802
        super().focusOutEvent(event)
        self.committed.emit()


# ------------------------------------------------------------------------------ empty state
class EmptyState(QWidget):
    def __init__(self, icon: str, title: str, text: str, action_text: str | None = None, action=None,
                 parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 32, 24, 32)
        outer.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        inner_w = QWidget()
        inner_w.setMaximumWidth(420)
        inner_w.setMinimumWidth(260)
        inner = QVBoxLayout(inner_w)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(8)
        ic = QLabel()
        ic.setFixedSize(46, 46)
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ic.setPixmap(icons.icon(icon, theme.TEXT_3).pixmap(QSize(22, 22), self.devicePixelRatioF()))
        ic.setStyleSheet(f"background: {theme.SURFACE}; border: 1px solid {theme.BORDER}; border-radius: 12px;")
        inner.addWidget(ic, 0, Qt.AlignmentFlag.AlignHCenter)
        inner.addSpacing(6)
        t = label(title, size=16, weight=QFont.Weight.DemiBold)
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inner.addWidget(t)
        self.text_label = label(text, tone="muted", wrap=True)
        self.text_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        inner.addWidget(self.text_label)
        if action_text and action:
            inner.addSpacing(8)
            b = Button(action_text, "plus", "primary")
            b.clicked.connect(action)
            inner.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
        row.addWidget(inner_w, 4)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(2)


# ------------------------------------------------------------------------------ flow layout
class FlowLayout(QLayout):
    def __init__(self, parent=None, spacing: int = 6):
        super().__init__(parent)
        self._items: list = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):  # noqa: N802
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):  # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):  # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self):  # noqa: N802
        return True

    def heightForWidth(self, width):  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):  # noqa: N802
        return self.minimumSize()

    def minimumSize(self):  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return size + QSize(m.left() + m.right(), m.top() + m.bottom())

    def _do_layout(self, rect: QRect, test: bool) -> int:
        m = self.contentsMargins()
        eff = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        x, y, line_h = eff.x(), eff.y(), 0
        for item in self._items:
            if item.widget() is not None and not item.widget().isVisible() and not test:
                pass
            hint = item.sizeHint()
            nx = x + hint.width() + self._spacing
            if nx - self._spacing > eff.right() + 1 and line_h > 0:
                x = eff.x()
                y += line_h + self._spacing
                nx = x + hint.width() + self._spacing
                line_h = 0
            if not test:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = nx
            line_h = max(line_h, hint.height())
        return y + line_h - rect.y() + m.bottom()


class Chip(QLabel):
    """Small read-only pill."""

    def __init__(self, text: str, kind: str = "default", parent=None):
        super().__init__(text, parent)
        colors = {
            "default": (theme.SURFACE_3, theme.TEXT_2),
            "accent": (theme.accent_soft(40).name(QColor.NameFormat.HexArgb), theme.accent().lighter(130).name()),
            "warning": ("#2A2212", theme.WARNING),
            "danger": ("#2B1414", theme.DANGER),
        }
        bg, fg = colors.get(kind, colors["default"])
        self.setStyleSheet(f"background: {bg}; color: {fg}; border-radius: 6px; padding: 2px 8px; font-size: 12px;")
