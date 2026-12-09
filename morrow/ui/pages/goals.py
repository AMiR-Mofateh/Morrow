"""Goals: progress towards outcomes, with pace tracking."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import icons, theme
from ...core.dates import humanize_date, short_date
from ..widgets import Button, ElidedLabel, EmptyState, ProgressBar, clear_layout, label, section_label
from .base import ScrollPage

PACE = {
    "ahead": ("Ahead of pace", "accent"),
    "on_track": ("On track", "muted"),
    "behind": ("Behind pace", "warning"),
    "overdue": ("Past target date", "danger"),
}


def goal_value_text(g) -> str:
    if g.kind == "milestones":
        return f"{g.milestones_done} of {g.milestones_total} milestones" if g.milestones_total else "No milestones yet"
    target = g.target_value or 0
    cur = g.current_value
    unit = g.unit if g.kind == "numeric" else "hours"
    fmt = (lambda v: f"{v:,.1f}".rstrip("0").rstrip(".")) if g.kind == "focus" or cur % 1 or target % 1 \
        else (lambda v: f"{int(v):,}")
    return f"{fmt(cur)} of {fmt(target)} {unit}".strip()


def time_left_text(g, today) -> str:
    if g.status == "achieved":
        return f"Achieved {humanize_date(g.achieved_at.date(), today).lower()}" if g.achieved_at else "Achieved"
    if not g.target_date:
        return "No deadline"
    days = (g.target_date - today).days
    if days < 0:
        return f"Ended {short_date(g.target_date, today)}"
    if days == 0:
        return "Due today"
    return f"{days} day{'s' if days != 1 else ''} left"


class GoalCard(QFrame):
    def __init__(self, ctx, g, today):
        super().__init__()
        self.ctx = ctx
        self.gid = g.id
        self.setObjectName("GoalCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"#GoalCard {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER};"
                           f" border-radius: 12px; }} #GoalCard:hover {{ border-color: {theme.BORDER_STRONG};"
                           f" background: #131318; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(10)
        dot = QLabel()
        dot.setPixmap(icons.icon("goals", g.color).pixmap(QSize(18, 18), self.devicePixelRatioF()))
        top.addWidget(dot)
        title = ElidedLabel(g.title)
        title.setFont(theme.font(15, QFont.Weight.DemiBold))
        top.addWidget(title, 1)
        pct = label(f"{round(g.progress * 100)}%")
        pct.setFont(theme.font(15, QFont.Weight.DemiBold, tabular=True))
        top.addWidget(pct)
        lay.addLayout(top)
        lay.addWidget(label(goal_value_text(g), tone="muted"))
        bar = ProgressBar(g.progress, g.color, 6)
        expected = g.expected_progress(today) if g.status == "active" else None
        bar.set_value(g.progress, g.color, expected)
        lay.addWidget(bar)
        foot = QHBoxLayout()
        pace = g.pace(today)
        if pace:
            text, tone = PACE[pace]
            pl = label(text)
            col = {"accent": theme.accent().lighter(130).name(), "muted": theme.TEXT_2,
                   "warning": theme.WARNING, "danger": theme.DANGER}[tone]
            pl.setStyleSheet(f"color: {col};")
            foot.addWidget(pl)
        elif g.status == "active":
            foot.addWidget(label("Active", tone="faint"))
        foot.addStretch(1)
        foot.addWidget(label(time_left_text(g, today), tone="faint"))
        lay.addLayout(foot)

    def mousePressEvent(self, event):  # noqa: N802
        event.accept()

    def mouseReleaseEvent(self, event):  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.ctx.window.show_goal(self.gid)


class GoalsPage(ScrollPage):
    route = "goals"
    TOPICS = {"goals", "projects", "sessions"}

    def __init__(self, ctx):
        super().__init__(ctx, max_width=1100)
        head, _, self.subtitle = self.make_header("Goals", "The outcomes your work adds up to")
        b = Button("New goal", "plus", "primary")
        b.clicked.connect(lambda: ctx.window.open_goal_editor())
        head.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        self.grid_host = QVBoxLayout()
        self.grid_host.setSpacing(14)
        self.body.addLayout(self.grid_host)
        self.body.addStretch(1)
        self._show = {"achieved": False, "archived": False}
        self._cols = 2

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        cols = 1 if self.width() < 760 else (3 if self.width() > 1500 else 2)
        if cols != self._cols:
            self._cols = cols
            self.mark_dirty()

    def _grid(self, goals, today) -> QWidget:
        w = QWidget()
        grid = QGridLayout(w)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(14)
        for i, g in enumerate(goals):
            grid.addWidget(GoalCard(self.ctx, g, today), i // self._cols, i % self._cols)
        for c in range(self._cols):
            grid.setColumnStretch(c, 1)
        return w

    def refresh(self) -> None:
        clear_layout(self.grid_host)
        store = self.ctx.store
        today = self.ctx.today()
        active = store.list_goals(("active",))
        achieved = store.list_goals(("achieved",))
        archived = store.list_goals(("archived",))
        if not (active or achieved or archived):
            self.subtitle.setText("The outcomes your work adds up to")
            self.grid_host.addWidget(EmptyState(
                "goals", "Set your first goal",
                "Goals give your projects a reason. Track milestones, a number (books read, kilometres run) "
                "or focus hours from linked projects — Morrow shows whether you're on pace.",
                "New goal", lambda: self.ctx.window.open_goal_editor()))
            return
        on_pace = sum(1 for g in active if g.pace(today) in ("ahead", "on_track"))
        tracked = sum(1 for g in active if g.pace(today))
        self.subtitle.setText(f"{len(active)} active" + (f" · {on_pace} of {tracked} on pace" if tracked else "")
                              + (f" · {len(achieved)} achieved" if achieved else ""))
        if active:
            self.grid_host.addWidget(self._grid(active, today))
        else:
            self.grid_host.addWidget(label("No active goals. Reopen one below or create a new goal.", tone="muted"))
        for key, goals, title in (("achieved", achieved, "Achieved"), ("archived", archived, "Archived")):
            if not goals:
                continue
            shown = self._show[key]
            t = Button(f"{title} ({len(goals)})", "chevron-down" if shown else "chevron-right", "ghost", "sm")
            t.clicked.connect(lambda _=False, k=key: self._toggle(k))
            self.grid_host.addWidget(t, 0, Qt.AlignmentFlag.AlignLeft)
            if shown:
                self.grid_host.addWidget(self._grid(goals, today))

    def _toggle(self, key: str) -> None:
        self._show[key] = not self._show[key]
        self.mark_dirty()
