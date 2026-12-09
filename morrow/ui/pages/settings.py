"""Settings and About."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from ... import APP_TAGLINE, CREATOR, __version__, paths
from .. import brand, theme, winapi
from ..widgets import Button, Card, SegmentedControl, Stepper, ToggleSwitch, label, section_label
from .base import ScrollPage


def _fmt_minutes(v: int) -> str:
    return f"{v} min"


def _fmt_hours(v: int) -> str:
    h, m = divmod(v, 60)
    if h and m:
        return f"{h}h {m}m"
    return f"{h}h" if h else f"{m}m"


class _Section(Card):
    def __init__(self, title: str):
        super().__init__(padding=0, spacing=0)
        head = QHBoxLayout()
        head.setContentsMargins(20, 16, 20, 6)
        head.addWidget(section_label(title))
        self.body.addLayout(head)

    def row(self, title: str, desc: str | None, control: QWidget | None) -> QWidget:
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(20, 10, 20, 10)
        lay.setSpacing(20)
        col = QVBoxLayout()
        col.setSpacing(2)
        t = label(title)
        t.setFont(theme.font(13, QFont.Weight.Medium))
        col.addWidget(t)
        if desc:
            d = label(desc, tone="muted", wrap=True)
            col.addWidget(d)
        lay.addLayout(col, 1)
        if control is not None:
            lay.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        self.body.addWidget(w)
        return w

    def finish(self) -> None:
        self.body.addSpacing(8)


class _Wordmark(QWidget):
    def __init__(self, x_height: float = 26):
        super().__init__()
        self._xh = x_height
        geo = brand.wordmark(x_height)
        self._w = geo.width
        self.setFixedSize(int(geo.width + 4), int(x_height + 6))

    def paintEvent(self, event):  # noqa: N802
        p = QPainter(self)
        brand.paint_wordmark(p, QPointF(2, 3), self._xh)


class SettingsPage(ScrollPage):
    route = "settings"
    TOPICS = {"settings"}

    def __init__(self, ctx):
        super().__init__(ctx, max_width=860)
        self.make_header("Settings", "Make Morrow work the way you do")
        s = ctx.settings

        # ---------------------------------------------------------------- general
        g = _Section("General")
        self.name = QLineEdit(s["user_name"])
        self.name.setPlaceholderText("Optional")
        self.name.setFixedWidth(220)
        self.name.setMaxLength(40)
        self.name.editingFinished.connect(lambda: s.set("user_name", self.name.text()))
        g.row("Your name", "Used for the greeting on Today.", self.name)
        self.week = SegmentedControl([(0, "Monday"), (5, "Saturday"), (6, "Sunday")], s["week_start"], compact=True)
        self.week.changed.connect(lambda v: s.set("week_start", v))
        g.row("Week starts on", "Affects calendars, weekly habits and insights.", self.week)
        self.autostart = ToggleSwitch(winapi.autostart_enabled())
        self.autostart.toggled.connect(self._set_autostart)
        frozen = paths.is_frozen()
        self.autostart.setEnabled(frozen)
        g.row("Launch at sign-in", "Start Morrow quietly in the system tray when you sign in to Windows."
              + ("" if frozen else " (Available in the installed app.)"), self.autostart)
        self.close_mode = SegmentedControl([(True, "Keep in tray"), (False, "Quit")], s["close_to_tray"],
                                           compact=True)
        self.close_mode.changed.connect(lambda v: s.set("close_to_tray", v))
        g.row("Closing the window", "Keep Morrow running in the tray so timers and reminders keep working.",
              self.close_mode)
        self.reminder = QComboBox()
        self.reminder.addItem("Off", -1)
        for h in range(12, 24):
            self.reminder.addItem(datetime(2000, 1, 1, h).strftime("%I:00 %p").lstrip("0"), h)
        self.reminder.setCurrentIndex(max(0, self.reminder.findData(s["plan_reminder_hour"])))
        self.reminder.currentIndexChanged.connect(
            lambda i: s.set("plan_reminder_hour", self.reminder.itemData(i)))
        self.reminder.setFixedWidth(130)
        g.row("Evening wrap-up", "From this time, Today suggests reviewing the day and planning tomorrow.",
              self.reminder)
        self.smart = ToggleSwitch(s["smart_parsing"])
        self.smart.toggled.connect(lambda v: s.set("smart_parsing", v))
        g.row("Smart quick add", "Understand dates, #projects, @tags, !priority and ~estimates as you type.",
              self.smart)
        self.done_today = ToggleSwitch(s["show_done_today"])
        self.done_today.toggled.connect(lambda v: s.set("show_done_today", v))
        g.row("Show completed tasks on Today", None, self.done_today)
        self.confirm = ToggleSwitch(s["confirm_delete"])
        self.confirm.toggled.connect(lambda v: s.set("confirm_delete", v))
        g.row("Confirm before deleting", "Deleted tasks can always be restored with Undo.", self.confirm)
        g.finish()
        self.body.addWidget(g)

        # ---------------------------------------------------------------- focus
        f = _Section("Focus")
        self.focus_len = Stepper(s["focus_minutes"], 5, 180, 5, _fmt_minutes)
        self.focus_len.changed.connect(lambda v: self._set_timer("focus_minutes", v))
        f.row("Focus session", None, self.focus_len)
        self.short_len = Stepper(s["short_break_minutes"], 1, 60, 1, _fmt_minutes)
        self.short_len.changed.connect(lambda v: self._set_timer("short_break_minutes", v))
        f.row("Short break", None, self.short_len)
        self.long_len = Stepper(s["long_break_minutes"], 5, 90, 5, _fmt_minutes)
        self.long_len.changed.connect(lambda v: self._set_timer("long_break_minutes", v))
        f.row("Long break", None, self.long_len)
        self.long_every = Stepper(s["long_break_every"], 2, 12, 1, lambda v: f"every {v}")
        self.long_every.changed.connect(lambda v: self._set_timer("long_break_every", v))
        f.row("Long break after", "Number of focus sessions before a long break.", self.long_every)
        self.goal = Stepper(s["daily_focus_goal_minutes"], 30, 16 * 60, 30, _fmt_hours)
        self.goal.changed.connect(lambda v: s.set("daily_focus_goal_minutes", v))
        f.row("Daily focus goal", "Shown on Today and as the goal line in Insights.", self.goal)
        self.auto_breaks = ToggleSwitch(s["auto_start_breaks"])
        self.auto_breaks.toggled.connect(lambda v: s.set("auto_start_breaks", v))
        f.row("Start breaks automatically", None, self.auto_breaks)
        self.auto_focus = ToggleSwitch(s["auto_start_focus"])
        self.auto_focus.toggled.connect(lambda v: s.set("auto_start_focus", v))
        f.row("Start the next focus session automatically", None, self.auto_focus)
        sound_row = QHBoxLayout()
        preview = Button("Preview", None, "ghost", "sm")
        preview.clicked.connect(lambda: winapi.play_sound(paths.assets_dir() / "sounds" / "focus-complete.wav"))
        self.sound = ToggleSwitch(s["sound_enabled"])
        self.sound.toggled.connect(lambda v: s.set("sound_enabled", v))
        sw = QWidget()
        sound_row.setContentsMargins(0, 0, 0, 0)
        sound_row.addWidget(preview)
        sound_row.addWidget(self.sound)
        sw.setLayout(sound_row)
        f.row("Sound", "A soft chime when a session or break ends.", sw)
        self.notify = ToggleSwitch(s["notifications_enabled"])
        self.notify.toggled.connect(lambda v: s.set("notifications_enabled", v))
        f.row("Desktop notifications", "Windows notifications when sessions and breaks end.", self.notify)
        f.finish()
        self.body.addWidget(f)

        # ---------------------------------------------------------------- appearance
        a = _Section("Appearance")
        self.accent = SegmentedControl([(k, v[0]) for k, v in theme.ACCENTS.items()], s["accent"], compact=True)
        self.accent.changed.connect(lambda v: ctx.window.set_accent(v))
        a.row("Accent", "The blue that highlights progress and actions.", self.accent)
        self.motion = ToggleSwitch(s["reduce_motion"])
        self.motion.toggled.connect(self._set_motion)
        a.row("Reduce motion", "Turn off fades and transitions.", self.motion)
        a.finish()
        self.body.addWidget(a)

        # ---------------------------------------------------------------- data
        d = _Section("Data & backups")
        folder = Button("Open folder", None, "secondary", "sm")
        folder.clicked.connect(lambda: winapi.reveal_in_explorer(paths.data_dir()))
        path_label = label(str(paths.data_dir()), tone="muted", wrap=True, selectable=True)
        d.row("Data location", None, folder)
        holder = QHBoxLayout()
        holder.setContentsMargins(20, 0, 20, 8)
        holder.addWidget(path_label)
        d.body.addLayout(holder)
        self.auto_backup = ToggleSwitch(s["auto_backup"])
        self.auto_backup.toggled.connect(lambda v: s.set("auto_backup", v))
        d.row("Daily automatic backup", "A copy of your data is saved once a day.", self.auto_backup)
        self.keep = Stepper(s["backup_keep"], 3, 60, 1, lambda v: f"{v} copies")
        self.keep.changed.connect(lambda v: s.set("backup_keep", v))
        d.row("Keep", "Older automatic backups are removed.", self.keep)
        self.last_backup = label("", tone="faint")
        bk = QWidget()
        bl = QHBoxLayout(bk)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(8)
        b1 = Button("Back up now", None, "secondary", "sm")
        b1.clicked.connect(lambda: ctx.window.backup_now())
        b2 = Button("Restore…", None, "secondary", "sm")
        b2.clicked.connect(lambda: ctx.window.open_restore())
        bl.addWidget(b1)
        bl.addWidget(b2)
        d.row("Backups", None, bk)
        lb = QHBoxLayout()
        lb.setContentsMargins(20, 0, 20, 8)
        lb.addWidget(self.last_backup)
        d.body.addLayout(lb)
        ex = QWidget()
        el = QHBoxLayout(ex)
        el.setContentsMargins(0, 0, 0, 0)
        el.setSpacing(8)
        e1 = Button("Export JSON…", "download", "secondary", "sm")
        e1.clicked.connect(lambda: ctx.window.export_json())
        e2 = Button("Export CSV…", "download", "secondary", "sm")
        e2.clicked.connect(lambda: ctx.window.export_csv())
        el.addWidget(e1)
        el.addWidget(e2)
        d.row("Export", "JSON is a complete copy you can import later. CSV opens in Excel or Sheets.", ex)
        imp = Button("Import JSON…", "upload", "secondary", "sm")
        imp.clicked.connect(lambda: ctx.window.import_json())
        d.row("Import", "Replace your data with a Morrow JSON export. A backup is made first.", imp)
        self.sample_btn = Button("", None, "secondary", "sm")
        self.sample_btn.clicked.connect(self._sample_action)
        self.sample_row = d.row("Sample data", "Explore Morrow with realistic example projects, habits and history.",
                                self.sample_btn)
        erase = Button("Erase all data…", None, "danger", "sm")
        erase.clicked.connect(lambda: ctx.window.open_erase())
        d.row("Erase everything", "Permanently delete all tasks, projects, habits, goals and history.", erase)
        d.finish()
        self.body.addWidget(d)

        # ---------------------------------------------------------------- shortcuts
        k = _Section("Keyboard")
        kb = Button("View shortcuts", "keyboard", "secondary", "sm")
        kb.clicked.connect(lambda: ctx.window.open_shortcuts())
        k.row("Keyboard shortcuts", "Morrow is fully usable from the keyboard. Press F1 anytime.", kb)
        k.finish()
        self.body.addWidget(k)

        # ---------------------------------------------------------------- about
        about = Card(padding=24, spacing=10)
        about.body.addWidget(_Wordmark(26))
        about.body.addSpacing(4)
        about.body.addWidget(label(APP_TAGLINE, tone="muted"))
        about.body.addWidget(label(f"Version {__version__}", tone="faint"))
        about.body.addSpacing(8)
        credit = label("")
        credit.setTextFormat(Qt.TextFormat.RichText)
        credit.setText(f"<span style='color:{theme.TEXT_3}'>Created by</span> "
                       f"<span style='color:{theme.TEXT}; font-weight:600'>{CREATOR}</span>")
        about.body.addWidget(credit)
        about.body.addWidget(label("Built with Qt for Python (PySide6, LGPLv3) and SQLite. Your data never leaves "
                                   "this computer.", tone="faint", wrap=True))
        row = QHBoxLayout()
        row.setSpacing(8)
        logs = Button("Open logs", None, "ghost", "sm")
        logs.clicked.connect(lambda: winapi.reveal_in_explorer(paths.logs_dir()))
        row.addWidget(logs)
        row.addStretch(1)
        about.body.addLayout(row)
        self.body.addWidget(about)
        self.body.addStretch(1)

    # ------------------------------------------------------------------ helpers
    def _set_timer(self, key: str, value: int) -> None:
        self.ctx.settings.set(key, value)
        self.ctx.timer.refresh_durations()

    def _set_motion(self, v: bool) -> None:
        self.ctx.settings.set("reduce_motion", v)
        theme.set_reduce_motion(v)

    def _set_autostart(self, enabled: bool) -> None:
        try:
            winapi.set_autostart(enabled, paths.executable_path())
        except OSError as exc:
            self.ctx.toast(f"Couldn't change the startup setting: {exc}")
            self.autostart.blockSignals(True)
            self.autostart.setChecked(winapi.autostart_enabled())
            self.autostart.blockSignals(False)

    def _sample_action(self) -> None:
        if self.ctx.settings["sample_data"]:
            self.ctx.window.clear_sample_data()
        else:
            self.ctx.window.load_sample_data()

    def refresh(self) -> None:
        s = self.ctx.settings
        last = s["last_backup_at"]
        if last:
            try:
                dt = datetime.fromisoformat(last)
                self.last_backup.setText(f"Last backup: {dt:%b} {dt.day}, {dt:%H:%M}")
            except ValueError:
                self.last_backup.setText("")
        else:
            self.last_backup.setText("No backups yet")
        if s["sample_data"]:
            self.sample_btn.setText("Clear sample data")
            self.sample_row.setVisible(True)
        else:
            self.sample_btn.setText("Load sample data")
            self.sample_row.setVisible(self.ctx.store.is_empty())
        for w, key in ((self.week, "week_start"), (self.close_mode, "close_to_tray"), (self.accent, "accent")):
            w.set_value(s[key])
        self.autostart.blockSignals(True)
        self.autostart.setChecked(winapi.autostart_enabled())
        self.autostart.blockSignals(False)
