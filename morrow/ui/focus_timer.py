"""Focus timer service: Pomodoro (countdown) and Flow (count-up) sessions.

The timer ticks only while running, persists its state so an interrupted session
can be recovered after a crash or restart, and detects system sleep so time spent
asleep is not counted as focus.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta

from PySide6.QtCore import QObject, QTimer, Signal

from ..core.dates import format_duration, iso_dt, parse_dt
from ..core.store import ValidationError

log = logging.getLogger(__name__)

STATE_KEY = "timer.active"
MIN_SESSION_SECONDS = 60
SLEEP_GAP_SECONDS = 90


class FocusTimer(QObject):
    tick = Signal()
    changed = Signal()                 # phase / state / task changed
    sessionSaved = Signal(int, int)    # session id, seconds

    PHASES = ("focus", "short_break", "long_break")

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.phase = "focus"
        self.state = "idle"            # idle | running | paused
        self.task_id: int | None = None
        self.task_title: str | None = None
        self.project_id: int | None = None
        self.completed_focus = 0       # focus sessions completed in the current cycle
        self._planned = self._phase_seconds("focus")
        self._accum = 0.0
        self._seg_start: float | None = None
        self._seg_wall: datetime | None = None
        self._started_wall: datetime | None = None
        self._last_tick = 0.0
        self._last_second = -1
        self._qtimer = QTimer(self)
        self._qtimer.setInterval(250)
        self._qtimer.timeout.connect(self._on_tick)

    # ------------------------------------------------------------------ properties
    @property
    def style(self) -> str:
        return self.ctx.settings["timer_style"]

    @property
    def counts_down(self) -> bool:
        return self.phase != "focus" or self.style == "pomodoro"

    @property
    def is_active(self) -> bool:
        return self.state != "idle"

    @property
    def planned(self) -> int:
        return self._planned

    def elapsed(self) -> float:
        extra = (time.monotonic() - self._seg_start) if self._seg_start is not None else 0.0
        return self._accum + extra

    def remaining(self) -> float:
        return max(0.0, self._planned - self.elapsed())

    def display_seconds(self) -> int:
        if self.counts_down:
            return int(round(self.remaining() + 0.49)) if self.state != "idle" else self._planned
        return int(self.elapsed())

    def progress(self) -> float:
        if self._planned <= 0:
            return 0.0
        return min(1.0, self.elapsed() / self._planned)

    def _phase_seconds(self, phase: str) -> int:
        s = self.ctx.settings
        minutes = {"focus": s["focus_minutes"], "short_break": s["short_break_minutes"],
                   "long_break": s["long_break_minutes"]}[phase]
        return int(minutes) * 60

    def phase_label(self, phase: str | None = None) -> str:
        return {"focus": "Focus", "short_break": "Short break", "long_break": "Long break"}[phase or self.phase]

    # ------------------------------------------------------------------ control
    def set_phase(self, phase: str) -> None:
        if phase not in self.PHASES or self.state != "idle":
            return
        self.phase = phase
        self._planned = self._phase_seconds(phase)
        self.changed.emit()
        self.tick.emit()

    def refresh_durations(self) -> None:
        """Settings changed: update the planned length if nothing is running."""
        if self.state == "idle":
            self._planned = self._phase_seconds(self.phase)
            self.changed.emit()
            self.tick.emit()

    def set_task(self, task_id: int | None) -> None:
        self.task_id = task_id
        self.task_title = None
        self.project_id = None
        if task_id is not None:
            task = self.ctx.store.get_task(task_id)
            if task is None:
                self.task_id = None
            else:
                self.task_title = task.title
                self.project_id = task.project_id
        self._persist()
        self.changed.emit()

    def start(self, task_id: int | None = ..., phase: str | None = None) -> None:  # type: ignore[assignment]
        if task_id is not ...:
            self.set_task(task_id)
        if self.state == "running":
            return
        if self.state == "paused":
            self.resume()
            return
        if phase:
            self.phase = phase
        self._planned = self._phase_seconds(self.phase)
        self._accum = 0.0
        self._started_wall = datetime.now().replace(microsecond=0)
        self._begin_segment()
        self.state = "running"
        self._qtimer.start()
        self._persist()
        self.changed.emit()
        self.tick.emit()

    def _begin_segment(self) -> None:
        self._seg_start = time.monotonic()
        self._seg_wall = datetime.now()
        self._last_tick = self._seg_start

    def pause(self) -> None:
        if self.state != "running":
            return
        self._accum = self.elapsed()
        self._seg_start = None
        self._seg_wall = None
        self.state = "paused"
        self._qtimer.stop()
        self._persist()
        self.changed.emit()
        self.tick.emit()

    def resume(self) -> None:
        if self.state != "paused":
            return
        self._begin_segment()
        self.state = "running"
        self._qtimer.start()
        self._persist()
        self.changed.emit()

    def toggle(self) -> None:
        if self.state == "running":
            self.pause()
        elif self.state == "paused":
            self.resume()
        else:
            self.start()

    def finish(self) -> int | None:
        """Stop now. Focus time is saved (if at least a minute); breaks are simply ended."""
        if self.state == "idle":
            return None
        seconds = int(self.elapsed())
        saved = None
        if self.phase == "focus":
            saved = self._save(seconds)
            if saved is not None and self.style == "pomodoro":
                self.completed_focus += 1
                self._reset_to(self._next_break())
            else:
                self._reset_to("focus")
        else:
            if self.phase == "long_break":
                self.completed_focus = 0
            self._reset_to("focus")
        return saved

    def discard(self) -> None:
        self._reset_to(self.phase)

    def skip(self) -> None:
        """Skip the current break (or move from focus to the break without saving)."""
        if self.phase == "focus":
            self._reset_to(self._next_break())
        else:
            self._reset_to("focus")

    def _next_break(self) -> str:
        every = self.ctx.settings["long_break_every"]
        return "long_break" if self.completed_focus and self.completed_focus % every == 0 else "short_break"

    def _reset_to(self, phase: str) -> None:
        self._qtimer.stop()
        self.state = "idle"
        self.phase = phase
        self._planned = self._phase_seconds(phase)
        self._accum = 0.0
        self._seg_start = None
        self._seg_wall = None
        self._started_wall = None
        self._persist()
        self.changed.emit()
        self.tick.emit()

    def _save(self, seconds: int, started: datetime | None = None) -> int | None:
        if seconds < MIN_SESSION_SECONDS:
            self.ctx.toast("Sessions shorter than a minute aren't saved.")
            return None
        start = started or self._started_wall or (datetime.now() - timedelta(seconds=seconds))
        try:
            sid = self.ctx.store.add_session(started_at=start, seconds=seconds, task_id=self.task_id,
                                             project_id=self.project_id, source="timer")
        except ValidationError as exc:
            self.ctx.toast(str(exc))
            return None
        self.sessionSaved.emit(sid, seconds)
        return sid

    # ------------------------------------------------------------------ ticking
    def _on_tick(self) -> None:
        if self.state != "running":
            self._qtimer.stop()
            return
        now = time.monotonic()
        gap = now - self._last_tick
        self._last_tick = now
        if gap > SLEEP_GAP_SECONDS:
            # The computer slept: don't count that time.
            self._accum = self.elapsed() - gap
            self._seg_start = None
            self.state = "paused"
            self._qtimer.stop()
            self._persist()
            self.changed.emit()
            self.tick.emit()
            self.ctx.toast(f"Timer paused while your PC was asleep ({format_duration(gap)}).")
            return
        if self.counts_down and self.remaining() <= 0:
            self._complete_phase()
            return
        second = int(self.elapsed())
        if second != self._last_second:
            self._last_second = second
            self.tick.emit()

    def _complete_phase(self) -> None:
        s = self.ctx.settings
        if self.phase == "focus":
            seconds = self._planned
            self._save(seconds)
            self.completed_focus += 1
            nxt = self._next_break()
            title = self.task_title or "Focus session"
            self.ctx.play("focus-complete")
            self.ctx.notify("Focus session complete",
                            f"{format_duration(seconds)} on {title}. Time for a "
                            f"{'long' if nxt == 'long_break' else 'short'} break.")
            self._reset_to(nxt)
            if s["auto_start_breaks"]:
                self.start()
        else:
            self.ctx.play("break-complete")
            self.ctx.notify("Break's over", "Ready for the next focus session?")
            if self.phase == "long_break":
                self.completed_focus = 0
            self._reset_to("focus")
            if s["auto_start_focus"]:
                self.start()

    # ------------------------------------------------------------------ persistence & recovery
    def _persist(self) -> None:
        store = self.ctx.store
        try:
            if self.state == "idle" or self.phase != "focus":
                store.delete_setting(STATE_KEY)
                return
            store.set_setting(STATE_KEY, {
                "state": self.state,
                "style": self.style,
                "task_id": self.task_id,
                "project_id": self.project_id,
                "planned": self._planned,
                "accum": self._accum,
                "segment_wall": iso_dt(self._seg_wall) if self._seg_wall else None,
                "started": iso_dt(self._started_wall),
                "completed_focus": self.completed_focus,
            }, notify=False)
        except Exception:
            log.exception("Could not persist timer state")

    def pending_recovery(self) -> dict | None:
        """A focus session that was in progress when Morrow last closed unexpectedly."""
        data = self.ctx.store.get_setting(STATE_KEY)
        if not isinstance(data, dict):
            return None
        accum = float(data.get("accum") or 0)
        seg = parse_dt(data.get("segment_wall"))
        if data.get("state") == "running" and seg is not None:
            accum += max(0.0, (datetime.now() - seg).total_seconds())
        if data.get("style") == "pomodoro":
            accum = min(accum, float(data.get("planned") or accum))
        accum = min(accum, 12 * 3600)
        data["elapsed"] = int(accum)
        task = self.ctx.store.get_task(data["task_id"]) if data.get("task_id") else None
        data["task_title"] = task.title if task else None
        if data["elapsed"] < MIN_SESSION_SECONDS:
            self.ctx.store.delete_setting(STATE_KEY)
            return None
        return data

    def recover(self, data: dict, action: str) -> None:
        """action: 'save' | 'resume' | 'discard'."""
        self.ctx.store.delete_setting(STATE_KEY)
        if action == "discard":
            return
        self.task_id = data.get("task_id")
        self.project_id = data.get("project_id")
        if self.task_id:
            self.set_task(self.task_id)
        started = parse_dt(data.get("started"))
        if action == "save":
            self._save(int(data["elapsed"]), started)
            return
        # resume as paused so the user decides when to continue
        self.phase = "focus"
        self._planned = int(data.get("planned") or self._phase_seconds("focus"))
        self._accum = float(data["elapsed"])
        self._started_wall = started
        self.completed_focus = int(data.get("completed_focus") or 0)
        self.state = "paused"
        self._persist()
        self.changed.emit()
        self.tick.emit()

    def shutdown(self) -> None:
        """Called on quit: save a running focus session rather than losing it."""
        if self.state != "idle" and self.phase == "focus":
            seconds = int(self.elapsed())
            if seconds >= MIN_SESSION_SECONDS:
                self._save(seconds)
        self._qtimer.stop()
        try:
            self.ctx.store.delete_setting(STATE_KEY)
        except Exception:
            pass
