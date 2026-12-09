"""Focus: the timer, task selection and today's session log."""
from __future__ import annotations

from datetime import timedelta

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

from .. import icons, theme
from ...core.dates import format_clock, format_duration
from ..widgets import Button, Card, ElidedLabel, IconButton, SegmentedControl, clear_layout, label, section_label
from .base import Page


class TimerRing(QWidget):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setMinimumSize(240, 240)
        self.setMaximumHeight(360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.f_digits = theme.font(64, QFont.Weight.Light, tabular=True)
        self.f_label = theme.font(12, QFont.Weight.DemiBold, spacing=1.2)

    def sizeHint(self):  # noqa: N802
        return QSize(320, 320)

    def paintEvent(self, event):  # noqa: N802
        timer = self.ctx.timer
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height(), 340) - 16
        r = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        is_focus = timer.phase == "focus"
        main = theme.accent() if is_focus else QColor("#9AA0AE")
        # track
        pen = QPen(QColor(theme.SURFACE_3), 3)
        p.setPen(pen)
        p.drawEllipse(r)
        # progress
        if timer.counts_down:
            prog = timer.progress() if timer.is_active else 0.0
        else:
            prog = (timer.elapsed() % 3600) / 3600 if timer.is_active else 0.0
        if prog > 0:
            pen = QPen(main, 7)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(r, 90 * 16, -int(round(360 * 16 * prog)))
            # leading dot
            import math
            ang = math.radians(90 - 360 * prog)
            cx = r.center().x() + side / 2 * math.cos(ang)
            cy = r.center().y() - side / 2 * math.sin(ang)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QRectF(cx - 3, cy - 3, 6, 6))
        # digits
        scale = side / 320
        f = QFont(self.f_digits)
        f.setPixelSize(max(36, int(64 * scale)))
        p.setFont(f)
        paused = timer.state == "paused"
        p.setPen(QColor(theme.TEXT_2 if paused else theme.TEXT))
        text = format_clock(timer.display_seconds())
        p.drawText(r.adjusted(0, -side * 0.06, 0, -side * 0.06), Qt.AlignmentFlag.AlignCenter, text)
        # label
        p.setFont(self.f_label)
        lab = ("PAUSED" if paused else timer.phase_label().upper())
        if timer.phase == "focus" and timer.style == "flow":
            lab = "PAUSED" if paused else "FLOW"
        p.setPen(QColor(theme.TEXT_3 if not timer.is_active else (theme.TEXT_2 if paused else main.name())))
        p.drawText(QRectF(r.left(), r.center().y() + side * 0.13, r.width(), 20), Qt.AlignmentFlag.AlignHCenter, lab)
        # cycle dots (pomodoro)
        if timer.style == "pomodoro":
            every = self.ctx.settings["long_break_every"]
            done = timer.completed_focus % every if timer.completed_focus % every or timer.phase != "long_break" \
                else every
            n = every
            dot_y = r.center().y() + side * 0.13 + 32
            total_w = n * 8 + (n - 1) * 6
            x0 = r.center().x() - total_w / 2
            for i in range(n):
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.accent() if i < done else QColor(theme.SURFACE_4))
                p.drawEllipse(QRectF(x0 + i * 14, dot_y, 8, 8))


class TaskPickerPopup(QFrame):
    picked = Signal(object)   # task id or None

    def __init__(self, ctx, parent=None):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.ctx = ctx
        self.setObjectName("Picker")
        self.setStyleSheet(f"#Picker {{ background: #121216; border: 1px solid {theme.BORDER_STRONG};"
                           f" border-radius: 10px; }}"
                           f"#Picker QListWidget::item {{ padding: 7px 8px; border-radius: 6px; }}"
                           f"#Picker QListWidget::item:selected {{ background: {theme.SURFACE_3}; }}"
                           f"#Picker QListWidget::item:hover {{ background: {theme.SURFACE_2}; }}")
        self.setFixedWidth(420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search tasks…")
        self.search.addAction(icons.icon("search", theme.TEXT_3), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(self._fill)
        self.search.installEventFilter(self)
        lay.addWidget(self.search)
        self.list = QListWidget()
        self.list.setFixedHeight(300)
        self.list.itemActivated.connect(self._choose)
        self.list.itemClicked.connect(self._choose)
        lay.addWidget(self.list)
        self._fill("")

    def eventFilter(self, obj, event):  # noqa: N802
        from PySide6.QtCore import QEvent
        if obj is self.search and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                row = self.list.currentRow() + (1 if event.key() == Qt.Key.Key_Down else -1)
                self.list.setCurrentRow(max(0, min(self.list.count() - 1, row)))
                return True
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                item = self.list.currentItem()
                if item:
                    self._choose(item)
                return True
        return False

    def _add(self, text: str, tid, sub: str = "", color: str | None = None) -> None:
        item = QListWidgetItem(text if not sub else f"{text}    ·  {sub}")
        item.setData(Qt.ItemDataRole.UserRole, tid)
        item.setIcon(icons.icon("dot" if color else ("close" if tid is None else "logbook"), color or theme.TEXT_3))
        self.list.addItem(item)

    def _fill(self, query: str) -> None:
        self.list.clear()
        store = self.ctx.store
        q = query.strip()
        if q:
            tasks = [t for t in store.search_tasks(q, 40) if not t.done]
        else:
            tasks = store.list_today(self.ctx.today())
            seen = {t.id for t in tasks}
            tasks += [t for t in store.list_upcoming(self.ctx.today())[:15] if t.id not in seen]
        self._add("No task — just focus", None)
        for t in tasks:
            self._add(t.title, t.id, t.project_name or "Inbox", t.project_color)
        self.list.setCurrentRow(1 if self.list.count() > 1 else 0)

    def _choose(self, item) -> None:
        self.picked.emit(item.data(Qt.ItemDataRole.UserRole))
        self.close()

    def showEvent(self, event):  # noqa: N802
        from ..widgets import round_native
        round_native(self)
        super().showEvent(event)

    def popup_at(self, widget: QWidget) -> None:
        self.adjustSize()
        pos = widget.mapToGlobal(QPoint((widget.width() - self.width()) // 2, widget.height() + 6))
        screen = widget.screen().availableGeometry()
        if pos.y() + self.height() > screen.bottom():
            pos = widget.mapToGlobal(QPoint((widget.width() - self.width()) // 2, -self.height() - 6))
        self.move(pos)
        self.show()
        self.search.setFocus()


class FocusPage(Page):
    route = "focus"
    TOPICS = {"sessions", "tasks", "settings", "projects"}

    def __init__(self, ctx):
        super().__init__(ctx)
        head, _, self.subtitle = self.make_header("Focus", "Deep work, one session at a time")
        self.style_ctl = SegmentedControl([("pomodoro", "Pomodoro"), ("flow", "Flow")],
                                          ctx.settings["timer_style"], compact=True)
        self.style_ctl.setToolTip("Pomodoro counts down with breaks · Flow counts up until you stop")
        self.style_ctl.changed.connect(self._set_style)
        head.addWidget(self.style_ctl, 0, Qt.AlignmentFlag.AlignTop)
        log_btn = Button("Log time", "plus", "secondary")
        log_btn.setToolTip("Add focus time you tracked elsewhere")
        log_btn.clicked.connect(lambda: ctx.window.open_log_time())
        head.addWidget(log_btn, 0, Qt.AlignmentFlag.AlignTop)

        cols = QHBoxLayout()
        cols.setSpacing(24)
        self.root.addLayout(cols, 1)

        left = QVBoxLayout()
        left.setSpacing(14)
        cols.addLayout(left, 1)
        left.addStretch(1)
        self.phase_ctl = SegmentedControl([("focus", "Focus"), ("short_break", "Short break"),
                                           ("long_break", "Long break")], "focus", compact=True)
        self.phase_ctl.changed.connect(lambda v: ctx.timer.set_phase(v))
        left.addWidget(self.phase_ctl, 0, Qt.AlignmentFlag.AlignHCenter)
        self.ring = TimerRing(ctx)
        left.addWidget(self.ring, 6)
        self.task_btn = Button("", None, "chip")
        self.task_btn.setProperty("variant", "chip")
        self.task_btn.setMinimumWidth(260)
        self.task_btn.setMaximumWidth(460)
        self.task_btn.clicked.connect(self._pick_task)
        left.addWidget(self.task_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        controls = QHBoxLayout()
        controls.setSpacing(10)
        controls.addStretch(1)
        self.primary = Button("Start focus", "play", "primary", "lg")
        self.primary.setMinimumWidth(170)
        self.primary.clicked.connect(self._primary)
        controls.addWidget(self.primary)
        self.finish_btn = Button("Finish", "check", "secondary", "lg")
        self.finish_btn.setToolTip("Stop now and save the session")
        self.finish_btn.clicked.connect(self._finish)
        controls.addWidget(self.finish_btn)
        self.skip_btn = Button("Skip break", "skip", "secondary", "lg")
        self.skip_btn.clicked.connect(lambda: ctx.timer.skip())
        controls.addWidget(self.skip_btn)
        self.discard_btn = IconButton("close", "Discard this session", 40, 16)
        self.discard_btn.clicked.connect(self._discard)
        controls.addWidget(self.discard_btn)
        controls.addStretch(1)
        left.addLayout(controls)
        self.hint = label("", tone="faint")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        left.addWidget(self.hint)
        left.addStretch(1)

        # sessions panel
        self.side = Card(padding=16, spacing=10)
        self.side.setFixedWidth(330)
        cols.addWidget(self.side)
        self.side.body.addWidget(section_label("Today"))
        self.today_total = label("", size=24, weight=QFont.Weight.DemiBold)
        self.today_total.setFont(theme.font(24, QFont.Weight.DemiBold, tabular=True))
        self.side.body.addWidget(self.today_total)
        self.today_meta = label("", tone="muted")
        self.side.body.addWidget(self.today_meta)
        self.side.body.addSpacing(4)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        holder = QWidget()
        self.sessions_box = QVBoxLayout(holder)
        self.sessions_box.setContentsMargins(0, 0, 0, 0)
        self.sessions_box.setSpacing(2)
        self.sessions_box.addStretch(1)
        scroll.setWidget(holder)
        self.side.body.addWidget(scroll, 1)

        ctx.timer.tick.connect(self.ring.update)
        ctx.timer.changed.connect(self._sync_controls)
        self._sync_controls()

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self.side.setVisible(self.width() >= 820)

    def focus_primary(self) -> None:
        self.primary.setFocus()

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() == Qt.Key.Key_Space:
            self._primary()
            return
        super().keyPressEvent(event)

    # ------------------------------------------------------------------ actions
    def _set_style(self, style: str) -> None:
        timer = self.ctx.timer
        if timer.is_active:
            self.style_ctl.set_value(self.ctx.settings["timer_style"])
            self.ctx.toast("Finish or discard the current session to switch modes.")
            return
        self.ctx.settings.set("timer_style", style)
        timer.refresh_durations()
        self._sync_controls()

    def _primary(self) -> None:
        timer = self.ctx.timer
        if timer.state == "running":
            timer.pause()
        elif timer.state == "paused":
            timer.resume()
        else:
            timer.start()

    def _finish(self) -> None:
        timer = self.ctx.timer
        secs = int(timer.elapsed())
        sid = timer.finish()
        if sid:
            self.ctx.toast(f"Saved {format_duration(secs)} of focus.")

    def _discard(self) -> None:
        timer = self.ctx.timer
        if timer.phase == "focus" and timer.elapsed() >= 60:
            self.ctx.confirm("Discard this session?",
                             f"{format_duration(timer.elapsed())} of focus will not be recorded.",
                             "Discard", on_ok=timer.discard, force=True)
        else:
            timer.discard()

    def _pick_task(self) -> None:
        pop = TaskPickerPopup(self.ctx, self)
        pop.picked.connect(lambda tid: self.ctx.timer.set_task(tid))
        pop.popup_at(self.task_btn)

    def _sync_controls(self) -> None:
        timer = self.ctx.timer
        self.phase_ctl.set_value(timer.phase)
        self.phase_ctl.setEnabled(timer.state == "idle")
        self.style_ctl.set_value(self.ctx.settings["timer_style"])
        is_focus = timer.phase == "focus"
        if timer.state == "running":
            self.primary.setText("Pause")
            self.primary.setIcon(icons.icon("pause", "#FFFFFF"))
        elif timer.state == "paused":
            self.primary.setText("Resume")
            self.primary.setIcon(icons.icon("play", "#FFFFFF"))
        else:
            self.primary.setText("Start focus" if is_focus else "Start break")
            self.primary.setIcon(icons.icon("play" if is_focus else "coffee", "#FFFFFF"))
        self.finish_btn.setVisible(timer.is_active and is_focus)
        self.skip_btn.setVisible(not is_focus)
        self.discard_btn.setVisible(timer.is_active)
        title = timer.task_title
        self.task_btn.setText(("  " + title) if title else "  Choose a task (optional)")
        self.task_btn.setIcon(icons.icon("logbook" if title else "plus", theme.accent().lighter(120) if title
                                         else theme.TEXT_3))
        self.task_btn.setProperty("active", "true" if title else "false")
        self.task_btn.style().unpolish(self.task_btn)
        self.task_btn.style().polish(self.task_btn)
        s = self.ctx.settings
        if not is_focus:
            self.hint.setText("Step away from the screen — stretch, breathe, drink some water.")
        elif timer.style == "flow":
            self.hint.setText("Flow mode counts up. Stop whenever you reach a natural break.")
        else:
            self.hint.setText(f"{s['focus_minutes']} min focus · {s['short_break_minutes']} min break · "
                              f"long break every {s['long_break_every']} sessions")
        self.ring.update()

    # ------------------------------------------------------------------ data
    def refresh(self) -> None:
        store = self.ctx.store
        today = self.ctx.today()
        sessions = store.list_sessions(today, today)
        total = sum(s.seconds for s in sessions)
        goal = self.ctx.settings["daily_focus_goal_minutes"] * 60
        self.today_total.setText(format_duration(total))
        self.today_meta.setText(f"{len(sessions)} session{'s' if len(sessions) != 1 else ''} · "
                                f"{round(total / goal * 100) if goal else 0}% of your daily goal")
        while self.sessions_box.count() > 1:
            item = self.sessions_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if not sessions:
            empty = label("Your completed sessions will appear here.", tone="faint", wrap=True)
            self.sessions_box.insertWidget(0, empty)
        shown = sessions[:40]
        for i, s in enumerate(shown):
            self.sessions_box.insertWidget(i, _SessionRow(self.ctx, s))
        if len(sessions) > len(shown):
            more = label(f"and {len(sessions) - len(shown)} earlier sessions — see Insights", tone="faint")
            self.sessions_box.insertWidget(len(shown), more)
        self.ctx.timer.refresh_durations()
        self._sync_controls()


class _SessionRow(QWidget):
    def __init__(self, ctx, s):
        super().__init__()
        self.ctx = ctx
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 6)
        lay.setSpacing(10)
        bar = QFrame()
        bar.setFixedSize(3, 30)
        bar.setStyleSheet(f"background: {s.project_color or theme.TEXT_4}; border-radius: 1px;")
        lay.addWidget(bar)
        col = QVBoxLayout()
        col.setSpacing(1)
        title = ElidedLabel(s.task_title or (s.project_name or "Focus session"))
        col.addWidget(title)
        when = f"{s.started_at:%H:%M} – {s.ended_at:%H:%M}"
        if s.source == "manual":
            when += " · logged"
        if s.project_name and s.task_title:
            when += f" · {s.project_name}"
        col.addWidget(label(when, tone="faint"))
        lay.addLayout(col, 1)
        dur = label(format_duration(s.seconds))
        dur.setFont(theme.font(13, QFont.Weight.DemiBold, tabular=True))
        lay.addWidget(dur)
        rm = IconButton("trash", "Delete session", 26, 14)
        rm.clicked.connect(lambda: self._delete(s.id))
        lay.addWidget(rm)

    def _delete(self, sid: int) -> None:
        data = self.ctx.store.delete_session(sid)
        if data:
            self.ctx.toast("Session deleted", "Undo", lambda: self.ctx.store.restore_session(data))
