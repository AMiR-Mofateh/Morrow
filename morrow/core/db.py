"""SQLite storage: connection management, schema migrations, backup and recovery."""
from __future__ import annotations

import logging
import shutil
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

SCHEMA_V1 = """
CREATE TABLE settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE goals (
    id           INTEGER PRIMARY KEY,
    title        TEXT NOT NULL,
    why          TEXT NOT NULL DEFAULT '',
    kind         TEXT NOT NULL DEFAULT 'milestones' CHECK (kind IN ('milestones', 'numeric', 'focus')),
    target_value REAL,
    unit         TEXT NOT NULL DEFAULT '',
    start_date   TEXT NOT NULL,
    target_date  TEXT,
    status       TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'achieved', 'archived')),
    color        TEXT NOT NULL DEFAULT '#2F62FF',
    sort_order   REAL NOT NULL DEFAULT 0,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL,
    achieved_at  TEXT
);

CREATE TABLE projects (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    color       TEXT NOT NULL,
    notes       TEXT NOT NULL DEFAULT '',
    goal_id     INTEGER REFERENCES goals(id) ON DELETE SET NULL,
    archived    INTEGER NOT NULL DEFAULT 0,
    sort_order  REAL NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX idx_projects_goal ON projects(goal_id);

CREATE TABLE tasks (
    id               INTEGER PRIMARY KEY,
    title            TEXT NOT NULL,
    notes            TEXT NOT NULL DEFAULT '',
    project_id       INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    priority         INTEGER NOT NULL DEFAULT 0 CHECK (priority BETWEEN 0 AND 3),
    when_date        TEXT,
    due_date         TEXT,
    estimate_min     INTEGER,
    repeat_rule      TEXT,
    repeat_interval  INTEGER NOT NULL DEFAULT 1,
    spawned_id       INTEGER,
    done             INTEGER NOT NULL DEFAULT 0,
    completed_at     TEXT,
    sort_order       REAL NOT NULL DEFAULT 0,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL,
    deleted_at       TEXT
);
CREATE INDEX idx_tasks_open ON tasks(done, deleted_at, when_date, due_date);
CREATE INDEX idx_tasks_project ON tasks(project_id, done);
CREATE INDEX idx_tasks_completed ON tasks(completed_at) WHERE done = 1;

CREATE TABLE checklist_items (
    id          INTEGER PRIMARY KEY,
    task_id     INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    done        INTEGER NOT NULL DEFAULT 0,
    sort_order  REAL NOT NULL DEFAULT 0
);
CREATE INDEX idx_checklist_task ON checklist_items(task_id);

CREATE TABLE tags (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE COLLATE NOCASE
);

CREATE TABLE task_tags (
    task_id  INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    tag_id   INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (task_id, tag_id)
) WITHOUT ROWID;
CREATE INDEX idx_task_tags_tag ON task_tags(tag_id);

CREATE TABLE focus_sessions (
    id          INTEGER PRIMARY KEY,
    task_id     INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
    project_id  INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    started_at  TEXT NOT NULL,
    ended_at    TEXT NOT NULL,
    seconds     INTEGER NOT NULL CHECK (seconds > 0),
    source      TEXT NOT NULL DEFAULT 'timer' CHECK (source IN ('timer', 'manual')),
    note        TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);
CREATE INDEX idx_sessions_started ON focus_sessions(started_at);
CREATE INDEX idx_sessions_task ON focus_sessions(task_id);
CREATE INDEX idx_sessions_project ON focus_sessions(project_id);

CREATE TABLE habits (
    id             INTEGER PRIMARY KEY,
    name           TEXT NOT NULL,
    color          TEXT NOT NULL,
    cadence        TEXT NOT NULL DEFAULT 'daily' CHECK (cadence IN ('daily', 'weekly')),
    weekdays       INTEGER NOT NULL DEFAULT 127,
    weekly_target  INTEGER NOT NULL DEFAULT 3,
    start_date     TEXT NOT NULL,
    archived       INTEGER NOT NULL DEFAULT 0,
    sort_order     REAL NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL,
    updated_at     TEXT NOT NULL
);

CREATE TABLE habit_checks (
    habit_id  INTEGER NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
    day       TEXT NOT NULL,
    PRIMARY KEY (habit_id, day)
) WITHOUT ROWID;
CREATE INDEX idx_habit_checks_day ON habit_checks(day);

CREATE TABLE goal_milestones (
    id          INTEGER PRIMARY KEY,
    goal_id     INTEGER NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    done        INTEGER NOT NULL DEFAULT 0,
    done_at     TEXT,
    sort_order  REAL NOT NULL DEFAULT 0
);
CREATE INDEX idx_milestones_goal ON goal_milestones(goal_id);

CREATE TABLE goal_entries (
    id          INTEGER PRIMARY KEY,
    goal_id     INTEGER NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
    amount      REAL NOT NULL,
    note        TEXT NOT NULL DEFAULT '',
    day         TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE INDEX idx_goal_entries_goal ON goal_entries(goal_id);

CREATE TABLE daily_notes (
    day         TEXT PRIMARY KEY,
    intention   TEXT NOT NULL DEFAULT '',
    reflection  TEXT NOT NULL DEFAULT '',
    top_tasks   TEXT NOT NULL DEFAULT '[]',
    planned_at  TEXT,
    updated_at  TEXT NOT NULL
);
"""

MIGRATIONS: list[str] = [SCHEMA_V1]
SCHEMA_VERSION = len(MIGRATIONS)
REQUIRED_TABLES = {"settings", "projects", "tasks", "focus_sessions", "habits", "habit_checks",
                   "goals", "goal_milestones", "goal_entries", "daily_notes", "tags", "task_tags",
                   "checklist_items"}


class DatabaseError(Exception):
    """Raised when the data file cannot be used."""


def connect(path: Path | str, readonly: bool = False) -> sqlite3.Connection:
    """Open a configured SQLite connection (autocommit; explicit transactions)."""
    if readonly:
        uri = Path(path).resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True, isolation_level=None, check_same_thread=False)
    else:
        conn = sqlite3.connect(str(path), isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        if not readonly:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA temp_store = MEMORY")
        conn.execute("PRAGMA cache_size = -16000")
    except BaseException:
        conn.close()  # never leak a handle: Windows would keep the file locked
        raise
    return conn


class Database:
    """Owns the main (UI-thread) connection to the Morrow data file."""

    def __init__(self, path: Path | str, backups_dir: Path | str | None = None):
        self.path = Path(path)
        self.backups_dir = Path(backups_dir) if backups_dir else self.path.parent / "backups"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        existed = self.path.exists() and self.path.stat().st_size > 0
        self.conn = connect(self.path)
        try:
            self._check_header()
            self.migrate(backup_first=existed)
        except Exception:
            self.conn.close()
            raise

    # -- basics --------------------------------------------------------------------
    def _check_header(self) -> None:
        # Touch the schema so a non-database file fails fast with DatabaseError.
        self.conn.execute("SELECT count(*) FROM sqlite_master").fetchone()

    @property
    def user_version(self) -> int:
        return int(self.conn.execute("PRAGMA user_version").fetchone()[0])

    def execute(self, sql: str, params=()) -> sqlite3.Cursor:
        return self.conn.execute(sql, params)

    def query(self, sql: str, params=()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, params).fetchall()

    def query_one(self, sql: str, params=()) -> sqlite3.Row | None:
        return self.conn.execute(sql, params).fetchone()

    def scalar(self, sql: str, params=(), default=None):
        row = self.conn.execute(sql, params).fetchone()
        return default if row is None or row[0] is None else row[0]

    @contextmanager
    def transaction(self):
        """BEGIN IMMEDIATE ... COMMIT, rolled back on any exception. Re-entrant."""
        with self._lock:
            if self.conn.in_transaction:
                yield self.conn
                return
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
            except BaseException:
                self.conn.execute("ROLLBACK")
                raise
            else:
                self.conn.execute("COMMIT")

    def close(self) -> None:
        try:
            self.conn.execute("PRAGMA optimize")
        except sqlite3.Error:
            pass
        self.conn.close()

    # -- schema ----------------------------------------------------------------------
    def migrate(self, backup_first: bool = True) -> None:
        version = self.user_version
        if version > SCHEMA_VERSION:
            raise DatabaseError(
                f"This data file was created by a newer version of Morrow (schema {version}). "
                "Please update Morrow to open it.")
        if version == SCHEMA_VERSION:
            return
        if backup_first and version > 0:
            self.backup(reason=f"pre-migration-v{version}")
        for target in range(version + 1, SCHEMA_VERSION + 1):
            log.info("Applying schema migration v%d", target)
            with self.transaction():
                for statement in _split_sql(MIGRATIONS[target - 1]):
                    self.conn.execute(statement)
                self.conn.execute(f"PRAGMA user_version = {target}")

    def quick_check(self) -> bool:
        try:
            row = self.conn.execute("PRAGMA quick_check").fetchone()
            return bool(row) and row[0] == "ok"
        except sqlite3.DatabaseError:
            return False

    # -- backups ---------------------------------------------------------------------
    def backup(self, dest: Path | str | None = None, reason: str = "auto") -> Path:
        """Consistent online copy of the database (SQLite backup API)."""
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        if dest is None:
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            dest = self.backups_dir / f"morrow-{stamp}-{reason}.db"
            n = 1
            while Path(dest).exists():
                dest = self.backups_dir / f"morrow-{stamp}-{reason}-{n}.db"
                n += 1
        dest = Path(dest)
        tmp = dest.with_suffix(dest.suffix + ".part")
        target = sqlite3.connect(str(tmp))
        try:
            with self._lock:
                self.conn.backup(target)
        finally:
            target.close()
        tmp.replace(dest)
        log.info("Backup written: %s", dest)
        return dest

    def restore(self, source: Path | str) -> None:
        """Replace all data with the contents of ``source`` (validated first)."""
        source = Path(source)
        validate_backup(source)
        self.backup(reason="pre-restore")
        src = sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            with self._lock:
                src.backup(self.conn)
        finally:
            src.close()
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.migrate(backup_first=False)


def backup_copy(db_path: Path, backups_dir: Path, reason: str = "auto") -> Path:
    """Backup using a private read-only connection (safe to call from a worker thread)."""
    backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = backups_dir / f"morrow-{stamp}-{reason}.db"
    n = 1
    while dest.exists():
        dest = backups_dir / f"morrow-{stamp}-{reason}-{n}.db"
        n += 1
    tmp = dest.with_suffix(dest.suffix + ".part")
    src = connect(db_path, readonly=True)
    target = sqlite3.connect(str(tmp))
    try:
        src.backup(target)
    finally:
        target.close()
        src.close()
    tmp.replace(dest)
    log.info("Backup written: %s", dest)
    return dest


def _split_sql(script: str) -> list[str]:
    return [s.strip() for s in script.split(";") if s.strip()]


def validate_backup(path: Path) -> int:
    """Return the schema version of a backup file, raising DatabaseError if unusable."""
    if not path.exists() or path.stat().st_size == 0:
        raise DatabaseError("The backup file is missing or empty.")
    try:
        conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            ok = conn.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            version = int(conn.execute("PRAGMA user_version").fetchone()[0])
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
    except sqlite3.DatabaseError as exc:
        raise DatabaseError(f"The backup file is not a valid Morrow database ({exc}).") from exc
    if not ok:
        raise DatabaseError("The backup file is damaged.")
    if version < 1 or not REQUIRED_TABLES.issubset(tables):
        raise DatabaseError("The file is not a Morrow backup.")
    if version > SCHEMA_VERSION:
        raise DatabaseError("The backup was made by a newer version of Morrow.")
    return version


def list_backups(backups_dir: Path) -> list[Path]:
    if not backups_dir.exists():
        return []
    return sorted(backups_dir.glob("morrow-*.db"), key=lambda p: p.stat().st_mtime, reverse=True)


def prune_backups(backups_dir: Path, keep: int) -> int:
    """Keep the newest ``keep`` automatic backups; safety backups are kept for 30 days."""
    removed = 0
    autos = [p for p in list_backups(backups_dir) if "-auto" in p.name or "-manual" in p.name]
    for old in autos[max(1, keep):]:
        try:
            old.unlink()
            removed += 1
        except OSError:
            pass
    cutoff = datetime.now().timestamp() - 30 * 86400
    for p in list_backups(backups_dir):
        if ("-pre-" in p.name) and p.stat().st_mtime < cutoff:
            try:
                p.unlink()
                removed += 1
            except OSError:
                pass
    return removed


def open_with_recovery(path: Path, backups_dir: Path) -> tuple[Database, str | None]:
    """Open the data file; if it is damaged, set it aside and restore the newest good backup.

    Returns the database and a user-facing message when recovery happened.
    """
    try:
        db = Database(path, backups_dir)
        if db.quick_check():
            return db, None
        db.close()
        raise DatabaseError("integrity check failed")
    except DatabaseError as exc:
        if "newer version" in str(exc):
            raise
        reason = str(exc)
    except sqlite3.DatabaseError as exc:
        reason = str(exc)

    log.error("Data file unusable (%s); attempting recovery", reason)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    damaged = path.with_name(f"morrow.damaged-{stamp}.db")
    for suffix in ("", "-wal", "-shm"):
        src = Path(str(path) + suffix)
        if not src.exists():
            continue
        dst = Path(str(damaged) + suffix)
        try:
            src.replace(dst)
        except OSError:
            # Keep a copy at least; never overwrite the only copy of the user's data.
            try:
                shutil.copy2(src, dst)
                src.unlink()
            except OSError as exc:
                raise DatabaseError(
                    f"Morrow's data file is damaged and could not be set aside ({exc}). "
                    "Close other programs that may be using it and try again.") from exc

    for candidate in list_backups(backups_dir):
        try:
            validate_backup(candidate)
        except DatabaseError:
            continue
        shutil.copy2(candidate, path)
        db = Database(path, backups_dir)
        when = datetime.fromtimestamp(candidate.stat().st_mtime).strftime("%b %d, %H:%M")
        return db, (f"Morrow found a problem with its data file and restored your most recent "
                    f"backup ({when}). The damaged file was kept as {damaged.name}.")

    db = Database(path, backups_dir)
    return db, (f"Morrow could not read its data file and no backup was available, so it started "
                f"fresh. The damaged file was kept as {damaged.name}.")
