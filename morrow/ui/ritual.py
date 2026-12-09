"""Plan tomorrow: a short evening ritual - review today, carry over, shape tomorrow."""
from __future__ import annotations

from datetime import timedelta

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QSizePolicy, QComboBox, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QStackedWidget,
                               QVBoxLayout, QWidget)

from . import icons, theme
from ..core import habits as habit_logic
from ..core.dates import format_duration, long_date, next_week
from .overlay import Modal
from .tasks_ui import TaskActions
from .widgets import AutoTextEdit, ElidedLabel, IconButton, clear_layout, label, section_label

CARRY_OPTIONS = [("tomorrow", "Move to tomorrow"), ("next_week", "Move to next week"),
                 ("someday", "Someday (no date)"), ("done", "It's actually done"), ("keep", "Leave as is")]


class _Steps(QWidget):
    def __init__(self, names: list[str]):
        super().__init__()
        self.labels: list[QLabel] = []
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(16)
        for i, n in enumerate(names):
            lab = QLabel(f"{i + 1}  {n}")
            lab.setFont(theme.font(12, QFont.Weight.DemiBold))
            self.labels.append(lab)
            lay.addWidget(lab)
        lay.addStretch(1)

    def set_step(self, k: int) -> None:
        for i, lab in enumerate(self.labels):
            col = theme.accent().lighter(130).name() if i == k else (theme.TEXT_2 if i < k else theme.TEXT_4)
            lab.setStyleSheet(f"color: {col};")


class PlanTomorrowModal(Modal):
    def __init__(self, ctx):
        self.ctx = ctx
        self.today = ctx.today()
        self.tomorrow = self.today + timedelta(days=1)
        super().__init__("Plan tomorrow", 640, subtitle=f"Close today, set up {long_date(self.tomorrow)}.",
                         dismiss_on_outside=False)
        self.steps = _Steps(["Review today", "Carry over", "Shape tomorrow"])
        self.body.addWidget(self.steps)
        self.stack = QStackedWidget()
        self.body.addWidget(self.stack)
        self.stack.addWidget(self._page_review())
        self.stack.addWidget(self._page_carry())
        self.stack.addWidget(self._page_tomorrow())
        self.back_btn = self.add_button("Back", "ghost", self._back)
        self.next_btn = self.add_button("Next", "primary", self._next)
        self._go(0)

    # ------------------------------------------------------------------ pages
    def _page_review(self) -> QWidget:
        store = self.ctx.store
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)
        focus = store.focus_seconds_between(self.today, self.today)
        done = store.list_completed_on(self.today)
        habits = store.list_habits()
        checks = store.checks_between(self.today - timedelta(days=400), self.today)
        due = done_h = 0
        for h in habits:
            st = habit_logic.compute(h, checks.get(h.id, set()), self.today, self.ctx.first_weekday)
            if habit_logic.is_due_today(h, st, self.today):
                due += 1
                done_h += 1 if st.done_today else 0
        stats = QHBoxLayout()
        stats.setSpacing(12)
        for title, value in (("Focused", format_duration(focus)), ("Tasks done", str(len(done))),
                             ("Habits", f"{done_h}/{due}" if due else "—")):
            box = QWidget()
            box.setObjectName("Card")
            box.setStyleSheet(f"#Card {{ background: {theme.SURFACE}; border: 1px solid {theme.BORDER};"
                              f" border-radius: 10px; }}")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(14, 10, 14, 10)
            bl.setSpacing(2)
            bl.addWidget(label(title, tone="faint"))
            v = label(value)
            v.setFont(theme.font(20, QFont.Weight.DemiBold, tabular=True))
            bl.addWidget(v)
            stats.addWidget(box, 1)
        lay.addLayout(stats)
        if done:
            lay.addWidget(section_label("Completed today"))
            for t in done[:5]:
                row = QHBoxLayout()
                ic = QLabel()
                ic.setPixmap(icons.icon("check", theme.accent()).pixmap(QSize(14, 14), self.devicePixelRatioF()))
                row.addWidget(ic)
                row.addWidget(ElidedLabel(t.title), 1)
                lay.addLayout(row)
            if len(done) > 5:
                lay.addWidget(label(f"and {len(done) - 5} more", tone="faint"))
        else:
            lay.addWidget(label("Nothing checked off today — rest days and messy days count too.", tone="muted",
                                wrap=True))
        lay.addWidget(section_label("Reflection"))
        self.reflection = AutoTextEdit("What went well? What would you do differently tomorrow?", 3, 8)
        self.reflection.setPlainText(store.get_note(self.today).reflection)
        lay.addWidget(self.reflection)
        return w

    def _page_carry(self) -> QWidget:
        store = self.ctx.store
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(8)
        self.unfinished = store.list_today(self.today)
        self.carry_boxes: dict[int, QComboBox] = {}
        if not self.unfinished:
            lay.addWidget(label("Nothing left over from today. Clean slate.", tone="muted"))
            lay.addStretch(1)
            return w
        lay.addWidget(label(f"{len(self.unfinished)} task{'s' if len(self.unfinished) != 1 else ''} didn't get done. "
                            "Decide where each one goes:", tone="muted", wrap=True))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        holder = QWidget()
        rows = QVBoxLayout(holder)
        rows.setContentsMargins(0, 0, 6, 0)
        rows.setSpacing(6)
        for t in self.unfinished:
            r = QHBoxLayout()
            r.setSpacing(10)
            col = QVBoxLayout()
            col.setSpacing(0)
            col.addWidget(ElidedLabel(t.title))
            sub = (t.project_name or "Inbox") + (" · overdue" if t.due_date and t.due_date < self.today else "")
            col.addWidget(label(sub, tone="faint"))
            r.addLayout(col, 1)
            box = QComboBox()
            for key, text in CARRY_OPTIONS:
                box.addItem(text, key)
            box.setFixedWidth(190)
            r.addWidget(box)
            self.carry_boxes[t.id] = box
            rows.addLayout(r)
        rows.addStretch(1)
        scroll.setWidget(holder)
        scroll.setMinimumHeight(min(320, 52 * len(self.unfinished) + 10))
        lay.addWidget(scroll)
        return w

    def _page_tomorrow(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)
        lay.addWidget(section_label("Intention for tomorrow"))
        self.intention = QLineEdit(self.ctx.store.get_note(self.tomorrow).intention)
        self.intention.setPlaceholderText("If tomorrow goes well, what will you have done?")
        self.intention.setMaxLength(300)
        lay.addWidget(self.intention)
        head = QHBoxLayout()
        head.addWidget(section_label("Tomorrow's tasks"), 1)
        self.star_hint = label("Star up to three priorities", tone="faint")
        head.addWidget(self.star_hint)
        lay.addLayout(head)
        self.tomorrow_box = QVBoxLayout()
        self.tomorrow_box.setSpacing(2)
        lay.addLayout(self.tomorrow_box)
        self.add_edit = QLineEdit()
        self.add_edit.setPlaceholderText("Add a task for tomorrow")
        self.add_edit.addAction(icons.icon("plus", theme.accent()), QLineEdit.ActionPosition.LeadingPosition)
        self.add_edit.returnPressed.connect(self._add_task)
        lay.addWidget(self.add_edit)
        self.stars: list[int] = list(self.ctx.store.get_note(self.tomorrow).top_tasks)
        return w

    # ------------------------------------------------------------------ tomorrow list
    def _tomorrow_tasks(self) -> list:
        store = self.ctx.store
        moving = {tid for tid, box in self.carry_boxes.items() if box.currentData() == "tomorrow"}
        tasks = [t for t in store.list_upcoming(self.today) if t.effective_date == self.tomorrow]
        ids = {t.id for t in tasks}
        tasks += [t for t in self.unfinished if t.id in moving and t.id not in ids]
        keep = [t for t in self.unfinished if self.carry_boxes.get(t.id) is not None
                and self.carry_boxes[t.id].currentData() == "keep" and t.id not in ids]
        return tasks + keep

    def _fill_tomorrow(self) -> None:
        clear_layout(self.tomorrow_box)
        tasks = self._tomorrow_tasks()
        valid = {t.id for t in tasks}
        self.stars = [s for s in self.stars if s in valid][:3]
        if not tasks:
            self.tomorrow_box.addWidget(label("No tasks yet. Add a couple below — keep it realistic.", tone="faint"))
        for t in tasks:
            r = QHBoxLayout()
            r.setSpacing(8)
            starred = t.id in self.stars
            star = IconButton("star-filled" if starred else "star", "Top priority for tomorrow", 26, 15,
                              color=theme.accent_hex() if starred else theme.TEXT_3)
            star.clicked.connect(lambda _=False, tid=t.id: self._toggle_star(tid))
            r.addWidget(star)
            r.addWidget(ElidedLabel(t.title), 1)
            r.addWidget(label(t.project_name or "Inbox", tone="faint"))
            self.tomorrow_box.addLayout(r)
        self.star_hint.setText(f"{len(self.stars)}/3 priorities starred")
        if self.host:
            QTimer.singleShot(0, self.host.relayout)

    def _toggle_star(self, tid: int) -> None:
        if tid in self.stars:
            self.stars.remove(tid)
        elif len(self.stars) < 3:
            self.stars.append(tid)
        else:
            self.ctx.toast("Three priorities is plenty — unstar one first.")
            return
        self._fill_tomorrow()

    def _add_task(self) -> None:
        tid = TaskActions(self.ctx).create_from_text(self.add_edit.text(), {"when_date": self.tomorrow})
        if tid:
            self.add_edit.clear()
            self._fill_tomorrow()

    # ------------------------------------------------------------------ navigation
    def _go(self, k: int) -> None:
        self.stack.setCurrentIndex(k)
        self.steps.set_step(k)
        self.back_btn.setVisible(k > 0)
        self.next_btn.setText("Finish" if k == 2 else "Next")
        if k == 2:
            self._fill_tomorrow()
            self.intention.setFocus()
        for i in range(self.stack.count()):
            page = self.stack.widget(i)
            policy = QSizePolicy.Policy.Preferred if i == k else QSizePolicy.Policy.Ignored
            page.setSizePolicy(policy, policy)
        self.stack.adjustSize()
        if self.host:
            QTimer.singleShot(0, self.host.relayout)

    def _back(self) -> None:
        self._go(max(0, self.stack.currentIndex() - 1))

    def _next(self) -> None:
        k = self.stack.currentIndex()
        if k < 2:
            self._go(k + 1)
        else:
            self._finish()

    def _finish(self) -> None:
        store = self.ctx.store
        actions = TaskActions(self.ctx)
        with store.batch():
            for tid, box in self.carry_boxes.items():
                choice = box.currentData()
                if choice == "tomorrow":
                    store.update_task(tid, when_date=self.tomorrow)
                elif choice == "next_week":
                    store.update_task(tid, when_date=next_week(self.today, self.ctx.first_weekday))
                elif choice == "someday":
                    store.update_task(tid, when_date=None)
            store.save_note(self.today, reflection=self.reflection.toPlainText())
            store.save_note(self.tomorrow, intention=self.intention.text(), top_tasks=self.stars, planned=True)
        for tid, box in self.carry_boxes.items():
            if box.currentData() == "done":
                actions.set_done(tid, True)
        self.ctx.toast("Tomorrow is ready. Rest well.")
        self.accept()
