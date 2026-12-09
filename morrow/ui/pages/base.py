"""Base class for pages: lazy, coalesced refresh driven by data-change topics."""
from __future__ import annotations

import logging
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from .. import theme
from ..widgets import label

log = logging.getLogger(__name__)


class Page(QWidget):
    route = ""
    TOPICS: set[str] = {"all"}

    def __init__(self, ctx, margins=(36, 26, 36, 18)):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("Page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._dirty = True
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(0)
        self._refresh_timer.timeout.connect(self._refresh_if_dirty)
        ctx.dataChanged.connect(self._on_data)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(*margins)
        self.root.setSpacing(14)
        self.last_refresh_ms = 0.0

    # ----------------------------------------------------------------- header helper
    def make_header(self, title: str, subtitle: str | None = None) -> tuple[QHBoxLayout, QLabel, QLabel]:
        row = QHBoxLayout()
        row.setSpacing(8)
        col = QVBoxLayout()
        col.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("PageTitle")
        t.setFont(theme.font(24, QFont.Weight.DemiBold))
        col.addWidget(t)
        sub = label(subtitle or "", tone="muted")
        sub.setObjectName("PageSubtitle")
        sub.setVisible(bool(subtitle))
        col.addWidget(sub)
        row.addLayout(col, 1)
        self.root.addLayout(row)
        return row, t, sub

    # ----------------------------------------------------------------- refresh plumbing
    def _on_data(self, topics: set[str]) -> None:
        if "all" in topics or topics & self.TOPICS:
            self._dirty = True
            if self.isVisible():
                self._refresh_timer.start()

    def mark_dirty(self) -> None:
        self._dirty = True
        if self.isVisible():
            self._refresh_timer.start()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if self._dirty:
            self._refresh_if_dirty()

    def _refresh_if_dirty(self) -> None:
        if not self._dirty:
            return
        self._dirty = False
        t0 = time.perf_counter()
        try:
            self.refresh()
        except Exception:
            log.exception("Refreshing %s failed", type(self).__name__)
            self.ctx.show_error("Something went wrong while loading this view. Details were logged.")
        self.last_refresh_ms = (time.perf_counter() - t0) * 1000

    def refresh(self) -> None:  # pragma: no cover - overridden
        pass

    def focus_primary(self) -> None:
        """Give keyboard focus to the page's main control (used by shortcuts)."""
        self.setFocus()


class ScrollPage(Page):
    """A page whose body scrolls (settings, insights, goals...)."""

    def __init__(self, ctx, margins=(36, 26, 36, 18), max_width: int | None = None):
        super().__init__(ctx, margins=(0, 0, 0, 0))
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.verticalScrollBar().setSingleStep(20)
        inner = QWidget()
        inner.setObjectName("PageBody")
        outer = QHBoxLayout(inner)
        outer.setContentsMargins(*margins)
        self.body_widget = QWidget()
        if max_width:
            self.body_widget.setMaximumWidth(max_width)
            outer.addStretch(1)
        outer.addWidget(self.body_widget, 100)
        if max_width:
            outer.addStretch(1)
        self.body = QVBoxLayout(self.body_widget)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(16)
        self.scroll.setWidget(inner)
        self.root.addWidget(self.scroll)
        self._header_target = self.body

    def make_header(self, title: str, subtitle: str | None = None):
        row = QHBoxLayout()
        row.setSpacing(8)
        col = QVBoxLayout()
        col.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("PageTitle")
        t.setFont(theme.font(24, QFont.Weight.DemiBold))
        col.addWidget(t)
        sub = label(subtitle or "", tone="muted")
        sub.setObjectName("PageSubtitle")
        sub.setVisible(bool(subtitle))
        col.addWidget(sub)
        row.addLayout(col, 1)
        self.body.addLayout(row)
        return row, t, sub
