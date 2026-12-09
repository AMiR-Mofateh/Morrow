"""In-window modals (scrim + card stack) and toast notifications."""
from __future__ import annotations

from PySide6.QtCore import (QEasingCurve, QEvent, QObject, QPropertyAnimation, QRect, QRectF, QSize, Qt,
                            QTimer, Signal, Property)
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import (QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QVBoxLayout, QWidget)

from . import theme
from .widgets import Button, IconButton, label


class Modal(QFrame):
    """A card shown above a dimmed window. Use ``OverlayHost.open(modal)``."""
    accepted = Signal()
    rejected = Signal()
    finished = Signal(bool)

    def __init__(self, title: str | None = None, width: int = 460, *, closable: bool = True,
                 dismiss_on_outside: bool = True, position: str = "center", subtitle: str | None = None,
                 padding: int = 22):
        super().__init__()
        self.setObjectName("ModalCard")
        self.preferred_width = width
        self.closable = closable
        self.dismiss_on_outside = dismiss_on_outside
        self.position = position
        self.host: OverlayHost | None = None
        self._done_called = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(padding, padding - 2, padding, padding)
        outer.setSpacing(14)
        self.header = QHBoxLayout()
        self.header.setSpacing(8)
        if title:
            head = QVBoxLayout()
            head.setSpacing(3)
            self.title_label = label(title, size=16, weight=QFont.Weight.DemiBold)
            head.addWidget(self.title_label)
            if subtitle:
                self.subtitle_label = label(subtitle, tone="muted", wrap=True)
                head.addWidget(self.subtitle_label)
            self.header.addLayout(head, 1)
            if closable:
                close = IconButton("close", "Close (Esc)", 28, 14)
                close.clicked.connect(self.reject)
                self.header.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
            outer.addLayout(self.header)
        self.body = QVBoxLayout()
        self.body.setSpacing(12)
        outer.addLayout(self.body, 1)
        self.footer = QHBoxLayout()
        self.footer.setSpacing(8)
        self._footer_added = False
        self._outer = outer

    def add_footer(self, widget: QWidget, stretch_before: bool = False) -> None:
        if not self._footer_added:
            self.footer.addStretch(1)
            self._outer.addLayout(self.footer)
            self._footer_added = True
        self.footer.addWidget(widget)

    def add_button(self, text: str, variant: str = "secondary", slot=None, icon: str | None = None) -> QPushButton:
        b = Button(text, icon, variant)
        if slot is not None:
            b.clicked.connect(slot)
        self.add_footer(b)
        return b

    def accept(self) -> None:
        self._done(True)

    def reject(self) -> None:
        if self.closable:
            self._done(False)

    def force_close(self) -> None:
        self._done(False)

    def _done(self, ok: bool) -> None:
        if self._done_called:
            return
        self._done_called = True
        (self.accepted if ok else self.rejected).emit()
        self.finished.emit(ok)
        if self.host is not None:
            self.host.close_modal(self)

    def initial_focus(self) -> QWidget | None:
        """Override to choose which child gets focus when the modal opens."""
        return None

    def focusNextPrevChild(self, forward: bool) -> bool:  # noqa: N802 - keep Tab inside the modal
        current = self.focusWidget()
        w = current
        for _ in range(500):
            w = w.nextInFocusChain() if forward else w.previousInFocusChain()
            if w is None or w is current:
                break
            if self.isAncestorOf(w) and w.isVisible() and w.isEnabled() and \
                    w.focusPolicy() & Qt.FocusPolicy.TabFocus:
                w.setFocus(Qt.FocusReason.TabFocusReason if forward else Qt.FocusReason.BacktabFocusReason)
                return True
        return True


class OverlayHost(QWidget):
    """Covers the whole window; dims it and stacks modal cards."""

    def __init__(self, window: QWidget):
        super().__init__(window)
        self._window = window
        self._stack: list[Modal] = []
        self._opacity = 0.0
        self._prev_focus: list[QWidget | None] = []
        self._anim = QPropertyAnimation(self, b"opacity", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hide()
        window.installEventFilter(self)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._escape = _EscapeCatcher(self)

    # property for fade animation
    def _get_opacity(self) -> float:
        return self._opacity

    def _set_opacity(self, v: float) -> None:
        self._opacity = v
        self.update()

    opacity = Property(float, _get_opacity, _set_opacity)

    def is_active(self) -> bool:
        return bool(self._stack)

    def top(self) -> Modal | None:
        return self._stack[-1] if self._stack else None

    def open(self, modal: Modal) -> Modal:
        if not self._stack:
            QApplication.instance().installEventFilter(self._escape)
        self._prev_focus.append(self._window.focusWidget())
        modal.host = self
        modal.setParent(self)
        self._stack.append(modal)
        self.setGeometry(self._window.rect())
        self.show()
        self.raise_()
        self._relayout()
        modal.show()
        modal.raise_()
        target = modal.initial_focus()
        if target is None:
            target = next((w for w in modal.findChildren(QWidget)
                           if w.focusPolicy() & Qt.FocusPolicy.StrongFocus and w.isVisible()
                           and w.isEnabled() and w.metaObject().className() in
                           ("QLineEdit", "QPlainTextEdit", "AutoTextEdit")), None)
        (target or modal).setFocus(Qt.FocusReason.PopupFocusReason)
        if len(self._stack) == 1:
            if theme.reduce_motion():
                self._set_opacity(1.0)
            else:
                self._anim.stop()
                self._anim.setStartValue(self._opacity)
                self._anim.setEndValue(1.0)
                self._anim.start()
        return modal

    def close_modal(self, modal: Modal) -> None:
        if modal not in self._stack:
            return
        self._stack.remove(modal)
        modal.hide()
        modal.deleteLater()
        prev = self._prev_focus.pop() if self._prev_focus else None
        if not self._stack:
            QApplication.instance().removeEventFilter(self._escape)
            self._anim.stop()
            self._set_opacity(0.0)
            self.hide()
        else:
            self._relayout()
        if prev is not None:
            try:
                prev.setFocus(Qt.FocusReason.OtherFocusReason)
            except RuntimeError:
                pass

    def close_all(self) -> None:
        for m in list(self._stack):
            m.force_close()

    def _relayout(self) -> None:
        area = self.rect()
        for m in self._stack:
            w = min(m.preferred_width, area.width() - 48)
            width = max(280, w)
            m.setFixedWidth(width)
            lay = m.layout()
            if lay is not None and lay.hasHeightForWidth():
                want = lay.totalHeightForWidth(width)
            else:
                want = m.sizeHint().height()
            h = min(want, area.height() - 48)
            m.setFixedHeight(max(120, h))
            x = (area.width() - m.width()) // 2
            if m.position == "top":
                y = max(24, int(area.height() * 0.12))
            else:
                y = max(24, (area.height() - m.height()) // 2)
            m.move(x, y)

    def relayout(self) -> None:
        if self._stack:
            self._relayout()

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self._window and event.type() == QEvent.Type.Resize and self.isVisible():
            self.setGeometry(self._window.rect())
            self._relayout()
        return False

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r, g, b, a = theme.SCRIM
        p.fillRect(self.rect(), QColor(r, g, b, int(a * self._opacity)))
        for m in self._stack[-1:]:
            geo = QRectF(m.geometry())
            for i in range(6):
                spread = 2 + i * 4
                c = QColor(0, 0, 0, int(26 * self._opacity * (1 - i / 6)))
                path = QPainterPath()
                path.addRoundedRect(geo.adjusted(-spread, -spread + 6, spread, spread + 6), 14 + spread, 14 + spread)
                p.fillPath(path, c)

    def mousePressEvent(self, event):  # noqa: N802
        top = self.top()
        if top is not None and not top.geometry().contains(event.position().toPoint()) and top.dismiss_on_outside:
            top.reject()
        event.accept()

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key.Key_Escape and self.top() is not None:
            self.top().reject()
            event.accept()
            return
        super().keyPressEvent(event)


class _EscapeCatcher(QObject):
    """Application-level filter so Esc closes the top modal even when a child has focus."""

    def __init__(self, host: OverlayHost):
        super().__init__(host)
        self.host = host

    def eventFilter(self, obj, event):  # noqa: N802
        if event.type() == QEvent.Type.ShortcutOverride and self.host.is_active():
            if event.key() == Qt.Key.Key_Escape:
                top = self.host.top()
                if top is not None and isinstance(obj, QWidget) and top.isAncestorOf(obj):
                    event.accept()
                    return False
        if event.type() == QEvent.Type.KeyPress and self.host.is_active() and event.key() == Qt.Key.Key_Escape:
            top = self.host.top()
            if top is not None and isinstance(obj, QWidget) and (top.isAncestorOf(obj) or obj is top):
                if not getattr(obj, "consumes_escape", False):
                    top.reject()
                    return True
        return False


# ---------------------------------------------------------------------------- confirm
def confirm(host: OverlayHost, title: str, text: str, ok_text: str = "Delete", *, danger: bool = True,
            on_ok=None, cancel_text: str = "Cancel") -> Modal:
    m = Modal(title, 420)
    body = label(text, tone="muted", wrap=True)
    m.body.addWidget(body)
    m.add_button(cancel_text, "ghost", m.reject)
    ok = m.add_button(ok_text, "dangerFilled" if danger else "primary", m.accept)
    ok.setDefault(True)
    if on_ok:
        m.accepted.connect(on_ok)
    m.initial_focus = lambda: ok  # type: ignore[method-assign]
    host.open(m)
    return m


def info(host: OverlayHost, title: str, text: str, button: str = "OK") -> Modal:
    m = Modal(title, 460)
    m.body.addWidget(label(text, tone="muted", wrap=True, selectable=True))
    ok = m.add_button(button, "primary", m.accept)
    m.initial_focus = lambda: ok  # type: ignore[method-assign]
    host.open(m)
    return m


# ---------------------------------------------------------------------------- toasts
class Toast(QFrame):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("Toast")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 8, 8)
        lay.setSpacing(10)
        self.text = QLabel()
        self.text.setWordWrap(False)
        lay.addWidget(self.text, 1)
        self.action = QPushButton()
        self.action.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action.setStyleSheet(
            f"QPushButton {{ background: transparent; border: none; color: {theme.accent().lighter(125).name()};"
            f" font-weight: 600; padding: 4px 8px; border-radius: 6px; }}"
            f"QPushButton:hover {{ background: {theme.SURFACE_3}; }}")
        lay.addWidget(self.action)
        self.close_btn = IconButton("close", "Dismiss", 24, 12)
        lay.addWidget(self.close_btn)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(1.0)
        self.setGraphicsEffect(self._effect)
        self._effect.setEnabled(False)


class ToastHost(QObject):
    def __init__(self, window: QWidget):
        super().__init__(window)
        self._window = window
        self._toast = Toast(window)
        self._toast.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self._callback = None
        self._toast.action.clicked.connect(self._on_action)
        self._toast.close_btn.clicked.connect(self.hide)
        self._toast.installEventFilter(self)
        window.installEventFilter(self)
        self._fade = QPropertyAnimation(self._toast._effect, b"opacity", self)
        self._fade.setDuration(160)
        self._fade.finished.connect(self._fade_done)
        self._hiding = False

    def show(self, text: str, action_text: str | None = None, action=None, timeout: int = 5000) -> None:
        t = self._toast
        t.text.setText(text)
        self._callback = action
        t.action.setVisible(bool(action_text and action))
        if action_text:
            t.action.setText(action_text)
        t.adjustSize()
        t.resize(min(max(t.sizeHint().width(), 260), self._window.width() - 80), t.sizeHint().height())
        self._place()
        self._hiding = False
        self._fade.stop()
        if theme.reduce_motion():
            t._effect.setEnabled(False)
        else:
            t._effect.setEnabled(True)
            self._fade.setStartValue(0.0)
            self._fade.setEndValue(1.0)
            self._fade.start()
        t.show()
        t.raise_()
        self._timer.start(timeout)

    def hide(self) -> None:
        self._timer.stop()
        if not self._toast.isVisible():
            return
        if theme.reduce_motion():
            self._toast.hide()
            return
        self._hiding = True
        self._toast._effect.setEnabled(True)
        self._fade.stop()
        self._fade.setStartValue(self._toast._effect.opacity())
        self._fade.setEndValue(0.0)
        self._fade.start()

    def _fade_done(self) -> None:
        if self._hiding:
            self._toast.hide()
            self._hiding = False
        self._toast._effect.setEnabled(False)

    def _on_action(self) -> None:
        cb = self._callback
        self._callback = None
        self.hide()
        if cb:
            cb()

    def _place(self) -> None:
        t = self._toast
        w = self._window
        t.move((w.width() - t.width()) // 2, w.height() - t.height() - 26)

    def eventFilter(self, obj, event):  # noqa: N802
        if obj is self._window and event.type() == QEvent.Type.Resize and self._toast.isVisible():
            self._place()
        elif obj is self._toast:
            if event.type() == QEvent.Type.Enter:
                self._timer.stop()
            elif event.type() == QEvent.Type.Leave and self._toast.isVisible() and not self._hiding:
                self._timer.start(2500)
        return False
