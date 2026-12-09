"""First-run welcome."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QFont, QPainter
from PySide6.QtWidgets import QSizePolicy, QHBoxLayout, QLabel, QLineEdit, QStackedWidget, QVBoxLayout, QWidget

from .. import APP_TAGLINE
from . import brand, icons, theme
from .overlay import Modal
from .widgets import Button, SegmentedControl, Stepper, label


class _Hero(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(118)

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        size = 72
        brand.paint_app_icon(p, QRectF((self.width() - size) / 2, 4, size, size))
        geo = brand.wordmark(20)
        brand.paint_wordmark(p, QPointF((self.width() - geo.width) / 2, 92), 20)


class OnboardingModal(Modal):
    def __init__(self, ctx):
        self.ctx = ctx
        super().__init__(None, 600, closable=False, dismiss_on_outside=False, padding=30)
        self.stack = QStackedWidget()
        self.body.addWidget(self.stack)
        self.stack.addWidget(self._welcome())
        self.stack.addWidget(self._setup())
        self._set_page(0)

    def _set_page(self, k: int) -> None:
        self.stack.setCurrentIndex(k)
        for i in range(self.stack.count()):
            page = self.stack.widget(i)
            policy = QSizePolicy.Policy.Preferred if i == k else QSizePolicy.Policy.Ignored
            page.setSizePolicy(policy, policy)
        self.stack.adjustSize()
        if self.host:
            QTimer.singleShot(0, self.host.relayout)
        if k == 1:
            QTimer.singleShot(0, self.name.setFocus)

    def _welcome(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(_Hero())
        tag = label(APP_TAGLINE, tone="muted", size=15)
        tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(tag)
        lay.addSpacing(14)
        feats = [
            ("today", "Plan your day in a minute",
             "Capture tasks in plain language — “Call Sara tomorrow #work !high” — and pick what matters today."),
            ("focus", "Focus without the noise",
             "A calm timer that remembers what you worked on and when you work best."),
            ("insights", "See your progress add up",
             "Habits, goals and honest insights. Everything stays on this computer."),
        ]
        for icon, title, text in feats:
            row = QHBoxLayout()
            row.setSpacing(14)
            ic = QLabel()
            ic.setFixedSize(36, 36)
            ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ic.setPixmap(icons.icon(icon, theme.accent().lighter(125)).pixmap(QSize(18, 18), self.devicePixelRatioF()))
            ic.setStyleSheet(f"background: {theme.SURFACE_2}; border: 1px solid {theme.BORDER}; border-radius: 9px;")
            row.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)
            col = QVBoxLayout()
            col.setSpacing(2)
            col.addWidget(label(title, size=14, weight=QFont.Weight.DemiBold))
            col.addWidget(label(text, tone="muted", wrap=True))
            row.addLayout(col, 1)
            lay.addLayout(row)
        lay.addSpacing(18)
        btns = QHBoxLayout()
        btns.setSpacing(10)
        sample = Button("Explore with sample data", None, "secondary", "lg")
        sample.clicked.connect(self._sample)
        start = Button("Get started", "arrow-right", "primary", "lg")
        start.clicked.connect(lambda: self._set_page(1))
        btns.addWidget(sample, 1)
        btns.addWidget(start, 1)
        lay.addLayout(btns)
        self._start_btn = start
        return w

    def initial_focus(self):
        return self._start_btn

    def _setup(self) -> QWidget:
        s = self.ctx.settings
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)
        lay.addWidget(label("Make it yours", size=20, weight=QFont.Weight.DemiBold))
        lay.addWidget(label("You can change all of this later in Settings.", tone="muted"))

        def field(title, widget):
            col = QVBoxLayout()
            col.setSpacing(6)
            col.addWidget(label(title, tone="muted"))
            col.addWidget(widget)
            lay.addLayout(col)

        self.name = QLineEdit()
        self.name.setPlaceholderText("What should Morrow call you? (optional)")
        self.name.setMaxLength(40)
        field("Your name", self.name)
        self.week = SegmentedControl([(0, "Monday"), (5, "Saturday"), (6, "Sunday")], s["week_start"], compact=True)
        field("Your week starts on", self.week)
        row = QHBoxLayout()
        row.setSpacing(24)
        self.focus = SegmentedControl([(25, "25 min"), (45, "45 min"), (50, "50 min"), (90, "90 min")],
                                      s["focus_minutes"] if s["focus_minutes"] in (25, 45, 50, 90) else 25,
                                      compact=True)
        c1 = QVBoxLayout()
        c1.setSpacing(6)
        c1.addWidget(label("Focus session length", tone="muted"))
        c1.addWidget(self.focus)
        row.addLayout(c1)
        self.goal = Stepper(s["daily_focus_goal_minutes"], 30, 12 * 60, 30,
                            lambda v: f"{v // 60}h {v % 60}m" if v % 60 else f"{v // 60}h")
        c2 = QVBoxLayout()
        c2.setSpacing(6)
        c2.addWidget(label("Daily focus goal", tone="muted"))
        c2.addWidget(self.goal)
        row.addLayout(c2)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addSpacing(10)
        btns = QHBoxLayout()
        back = Button("Back", None, "ghost", "lg")
        back.clicked.connect(lambda: self._set_page(0))
        btns.addWidget(back)
        btns.addStretch(1)
        go = Button("Start using Morrow", "arrow-right", "primary", "lg")
        go.clicked.connect(self._finish)
        btns.addWidget(go)
        lay.addLayout(btns)
        self.name.returnPressed.connect(self._finish)
        return w

    def _finish(self) -> None:
        s = self.ctx.settings
        s.set("user_name", self.name.text(), notify=False)
        s.set("week_start", self.week.value(), notify=False)
        s.set("focus_minutes", self.focus.value(), notify=False)
        s.set("daily_focus_goal_minutes", self.goal.value(), notify=False)
        s.set("onboarded", True)
        self.ctx.timer.refresh_durations()
        self.accept()
        self.ctx.window.after_onboarding(sample=False)

    def _sample(self) -> None:
        self.ctx.settings.set("onboarded", True, notify=False)
        self.accept()
        self.ctx.window.load_sample_data(from_onboarding=True)
