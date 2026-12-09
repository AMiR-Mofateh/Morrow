"""Typed application settings persisted in the database."""
from __future__ import annotations

from typing import Any, Callable

from .store import Store


def _int_range(lo: int, hi: int) -> Callable[[Any], int]:
    def check(v):
        v = int(v)
        if not lo <= v <= hi:
            raise ValueError(f"must be between {lo} and {hi}")
        return v
    return check


def _choice(*options):
    def check(v):
        if v not in options:
            raise ValueError(f"must be one of {options}")
        return v
    return check


def _bool(v) -> bool:
    return bool(v)


def _opt_str(v):
    return None if v is None else str(v)


DEFAULTS: dict[str, Any] = {
    "onboarded": False,
    "user_name": "",
    "week_start": 0,                  # 0 = Monday, 5 = Saturday, 6 = Sunday
    "focus_minutes": 25,
    "short_break_minutes": 5,
    "long_break_minutes": 15,
    "long_break_every": 4,
    "auto_start_breaks": False,
    "auto_start_focus": False,
    "timer_style": "pomodoro",        # 'pomodoro' (countdown) or 'flow' (count up)
    "sound_enabled": True,
    "notifications_enabled": True,
    "daily_focus_goal_minutes": 240,
    "close_to_tray": True,
    "plan_reminder_hour": 18,         # -1 disables the evening "Plan tomorrow" prompt
    "confirm_delete": True,
    "accent": "electric",
    "reduce_motion": False,
    "smart_parsing": True,
    "auto_backup": True,
    "backup_keep": 14,
    "last_backup_at": None,
    "sample_data": False,
    "show_done_today": True,
    "window_geometry": None,
    "insights_range": "week",
}

VALIDATORS: dict[str, Callable[[Any], Any]] = {
    "onboarded": _bool,
    "user_name": lambda v: " ".join(str(v or "").split())[:40],
    "week_start": _choice(0, 5, 6),
    "focus_minutes": _int_range(1, 180),
    "short_break_minutes": _int_range(1, 60),
    "long_break_minutes": _int_range(1, 90),
    "long_break_every": _int_range(2, 12),
    "auto_start_breaks": _bool,
    "auto_start_focus": _bool,
    "timer_style": _choice("pomodoro", "flow"),
    "sound_enabled": _bool,
    "notifications_enabled": _bool,
    "daily_focus_goal_minutes": _int_range(15, 16 * 60),
    "close_to_tray": _bool,
    "plan_reminder_hour": _choice(-1, *range(12, 24)),
    "confirm_delete": _bool,
    "accent": _choice("electric", "cobalt", "azure", "indigo"),
    "reduce_motion": _bool,
    "smart_parsing": _bool,
    "auto_backup": _bool,
    "backup_keep": _int_range(3, 60),
    "last_backup_at": _opt_str,
    "sample_data": _bool,
    "show_done_today": _bool,
    "window_geometry": _opt_str,
    "insights_range": _choice("week", "month", "quarter", "year"),
}


class Settings:
    """Cached, validated access to settings. Invalid stored values fall back to defaults."""

    def __init__(self, store: Store):
        self._store = store
        self._cache: dict[str, Any] = {}
        self.reload()

    def reload(self) -> None:
        stored = self._store.all_settings()
        self._cache = {}
        for key, default in DEFAULTS.items():
            value = stored.get(key, default)
            try:
                self._cache[key] = VALIDATORS[key](value) if value is not None or default is None else default
            except (TypeError, ValueError):
                self._cache[key] = default

    def get(self, key: str):
        if key not in DEFAULTS:
            raise KeyError(key)
        return self._cache.get(key, DEFAULTS[key])

    def set(self, key: str, value, notify: bool = True) -> None:
        if key not in DEFAULTS:
            raise KeyError(key)
        value = VALIDATORS[key](value)
        if self._cache.get(key) == value:
            return
        self._cache[key] = value
        self._store.set_setting(key, value, notify=notify)

    def __getitem__(self, key: str):
        return self.get(key)
