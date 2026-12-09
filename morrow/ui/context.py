"""Application context shared by all views: data access, background work, notifications."""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal, Slot

from .. import paths
from ..core import db as dbmod
from ..core.db import Database
from ..core.settings import Settings
from ..core.store import Store

log = logging.getLogger(__name__)


class _Bridge(QObject):
    """Lives on the UI thread; delivers worker results there via a queued signal."""
    result = Signal(object, object, object)

    def __init__(self):
        super().__init__()
        self.result.connect(self._deliver)

    @Slot(object, object, object)
    def _deliver(self, callbacks, value, error):
        on_done, on_error = callbacks
        if error is None:
            if on_done:
                on_done(value)
        elif on_error:
            on_error(error)
        else:
            log.error("Background task failed: %s", error)


class _Job(QRunnable):
    def __init__(self, fn, bridge: _Bridge, on_done, on_error):
        super().__init__()
        self.setAutoDelete(True)
        self._fn, self._bridge, self._cbs = fn, bridge, (on_done, on_error)

    def run(self):
        try:
            value = self._fn()
        except Exception as exc:  # noqa: BLE001 - reported to the UI
            log.exception("Background task raised")
            self._bridge.result.emit(self._cbs, None, exc)
            return
        self._bridge.result.emit(self._cbs, value, None)


class AppContext(QObject):
    dataChanged = Signal(object)   # set[str] of topics
    dayChanged = Signal()

    def __init__(self, db: Database, store: Store, settings: Settings):
        super().__init__()
        self.db = db
        self.store = store
        self.settings = settings
        self.window = None        # MainWindow, set once created
        self.timer = None         # FocusTimer, set by the window
        self._bridge = _Bridge()
        self._pool = QThreadPool.globalInstance()
        self._pool.setMaxThreadCount(max(2, min(4, self._pool.maxThreadCount())))
        self._today = date.today()
        store.subscribe(self._on_store)
        self._midnight = QTimer(self)
        self._midnight.setSingleShot(True)
        self._midnight.timeout.connect(self._check_day)
        self._schedule_midnight()

    # ------------------------------------------------------------------ data events
    def _on_store(self, topics: set[str]) -> None:
        if "settings" in topics or "all" in topics:
            self.settings.reload()
        self.dataChanged.emit(topics)

    def today(self) -> date:
        return date.today()

    @property
    def first_weekday(self) -> int:
        return int(self.settings["week_start"])

    def _schedule_midnight(self) -> None:
        now = datetime.now()
        tomorrow = datetime.combine(now.date() + timedelta(days=1), datetime.min.time())
        ms = int((tomorrow - now).total_seconds() * 1000) + 1500
        self._midnight.start(max(1000, min(ms, 3_600_000)))

    def _check_day(self) -> None:
        if date.today() != self._today:
            self._today = date.today()
            log.info("Day changed to %s", self._today)
            self.dayChanged.emit()
            self.dataChanged.emit({"all"})
        self._schedule_midnight()

    def check_day(self) -> None:
        """Call after the system resumes or the window regains focus."""
        if date.today() != self._today:
            self._check_day()

    # ------------------------------------------------------------------ background work
    def run_async(self, fn, on_done=None, on_error=None) -> None:
        self._pool.start(_Job(fn, self._bridge, on_done, on_error))

    def run_with_connection(self, fn, on_done=None, on_error=None, readonly: bool = True) -> None:
        """Run ``fn(conn)`` on a worker thread with its own SQLite connection."""
        path = self.db.path

        def job():
            conn = dbmod.connect(path, readonly=readonly)
            try:
                return fn(conn)
            finally:
                conn.close()

        self.run_async(job, on_done, on_error)

    # ------------------------------------------------------------------ UI helpers
    def toast(self, text: str, action_text: str | None = None, action=None, timeout: int = 5000) -> None:
        if self.window is not None:
            self.window.toasts.show(text, action_text, action, timeout)

    def open_modal(self, modal):
        if self.window is not None:
            return self.window.overlay.open(modal)
        return None

    def confirm(self, title: str, text: str, ok_text: str = "Delete", on_ok=None, danger: bool = True,
                force: bool = False) -> None:
        """Ask before destructive actions (unless the user turned confirmations off)."""
        from .overlay import confirm
        if not force and not self.settings["confirm_delete"]:
            if on_ok:
                on_ok()
            return
        confirm(self.window.overlay, title, text, ok_text, danger=danger, on_ok=on_ok)

    def notify(self, title: str, message: str) -> None:
        if self.settings["notifications_enabled"] and self.window is not None:
            self.window.show_notification(title, message)

    def play(self, sound: str) -> None:
        if self.settings["sound_enabled"]:
            from .winapi import play_sound
            play_sound(paths.assets_dir() / "sounds" / f"{sound}.wav")

    def show_error(self, message: str) -> None:
        if self.window is not None:
            self.toast(message, timeout=6000)
