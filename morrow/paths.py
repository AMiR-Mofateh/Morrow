"""Filesystem locations.

User data lives in ``%APPDATA%\\Morrow`` (database, backups, logs) so it survives
updates and uninstalls. ``--data-dir`` or ``MORROW_DATA_DIR`` override it, which is
used by tests and by portable/demo setups.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_data_dir: Path | None = None


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def package_dir() -> Path:
    return Path(__file__).resolve().parent


def assets_dir() -> Path:
    return package_dir() / "assets"


def default_data_dir() -> Path:
    base = os.environ.get("APPDATA")
    root = Path(base) if base else Path.home() / "AppData" / "Roaming"
    return root / "Morrow"


def init_data_dir(override: str | os.PathLike | None = None) -> Path:
    global _data_dir
    chosen = override or os.environ.get("MORROW_DATA_DIR")
    path = Path(chosen).expanduser() if chosen else default_data_dir()
    path.mkdir(parents=True, exist_ok=True)
    (path / "backups").mkdir(exist_ok=True)
    (path / "logs").mkdir(exist_ok=True)
    _data_dir = path.resolve()
    return _data_dir


def data_dir() -> Path:
    return _data_dir if _data_dir is not None else init_data_dir()


def db_path() -> Path:
    return data_dir() / "morrow.db"


def backups_dir() -> Path:
    return data_dir() / "backups"


def logs_dir() -> Path:
    return data_dir() / "logs"


def cache_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    root = Path(base) / "Morrow" / "cache" if base else data_dir() / "cache"
    if _data_dir is not None and _data_dir != default_data_dir().resolve():
        root = _data_dir / "cache"
    root.mkdir(parents=True, exist_ok=True)
    return root


def executable_path() -> Path:
    return Path(sys.executable).resolve()
