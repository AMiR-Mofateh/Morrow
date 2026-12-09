"""Export and import of user data (JSON full backup, CSV for spreadsheets)."""
from __future__ import annotations

import csv
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .db import Database

FORMAT = "morrow-export"
FORMAT_VERSION = 1

# Ordered so that parents are inserted before children on import.
TABLES = [
    "settings", "goals", "projects", "tasks", "checklist_items", "tags", "task_tags", "focus_sessions",
    "habits", "habit_checks", "goal_milestones", "goal_entries", "daily_notes",
]
SKIP_SETTINGS = {"window_geometry", "last_backup_at"}


class ImportError_(Exception):
    """Raised when an import file is not usable; message is user-facing."""


def _columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]


def export_json(conn: sqlite3.Connection, path: Path, app_version: str) -> dict:
    data = {}
    counts = {}
    for table in TABLES:
        cols = _columns(conn, table)
        rows = conn.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall()
        items = [dict(zip(cols, tuple(r))) for r in rows]
        if table == "settings":
            items = [i for i in items if i["key"] not in SKIP_SETTINGS]
        data[table] = items
        counts[table] = len(items)
    payload = {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "app_version": app_version,
        "exported_at": datetime.now().replace(microsecond=0).isoformat(),
        "data": data,
    }
    tmp = path.with_suffix(path.suffix + ".part")
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=1)
    tmp.replace(path)
    return counts


def read_export(path: Path) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            payload = json.load(fh)
    except (OSError, ValueError) as exc:
        raise ImportError_(f"Couldn't read the file: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("format") != FORMAT:
        raise ImportError_("This file isn't a Morrow export.")
    if int(payload.get("format_version", 0)) > FORMAT_VERSION:
        raise ImportError_("This export was made by a newer version of Morrow.")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ImportError_("The export file is incomplete.")
    for table in TABLES:
        rows = data.get(table, [])
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise ImportError_(f"The export file has invalid data in “{table}”.")
    return payload


def import_json(db: Database, path: Path) -> dict:
    """Replace all data with the export's contents. Atomic: on failure nothing changes."""
    payload = read_export(path)
    data = payload["data"]
    counts = {}
    conn = db.conn
    with db.transaction():
        conn.execute("PRAGMA defer_foreign_keys = ON")
        for table in reversed(TABLES):
            conn.execute(f"DELETE FROM {table}")
        for table in TABLES:
            cols = set(_columns(conn, table))
            rows = data.get(table, [])
            n = 0
            for row in rows:
                keys = [k for k in row if k in cols]
                if not keys:
                    continue
                if table == "settings" and row.get("key") in SKIP_SETTINGS:
                    continue
                marks = ", ".join("?" * len(keys))
                try:
                    conn.execute(f"INSERT INTO {table} ({', '.join(keys)}) VALUES ({marks})",
                                 [row[k] for k in keys])
                except sqlite3.IntegrityError as exc:
                    raise ImportError_(f"The export contains inconsistent data ({table}: {exc}).") from exc
                n += 1
            counts[table] = n
        problems = conn.execute("PRAGMA foreign_key_check").fetchall()
        if problems:
            raise ImportError_("The export contains references to missing items.")
    return counts


def export_csv(conn: sqlite3.Connection, folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d")
    outputs = []
    queries = {
        f"morrow-tasks-{stamp}.csv": """
            SELECT t.id, t.title, COALESCE(p.name, 'Inbox') AS project, t.priority, t.when_date, t.due_date,
                   t.estimate_min, t.repeat_rule, CASE WHEN t.done = 1 THEN 'yes' ELSE 'no' END AS done,
                   t.completed_at, t.created_at,
                   (SELECT group_concat(g.name, ' ') FROM task_tags tt JOIN tags g ON g.id = tt.tag_id
                     WHERE tt.task_id = t.id) AS tags,
                   (SELECT COALESCE(SUM(s.seconds), 0) / 60 FROM focus_sessions s WHERE s.task_id = t.id)
                     AS focus_minutes,
                   t.notes
            FROM tasks t LEFT JOIN projects p ON p.id = t.project_id
            WHERE t.deleted_at IS NULL ORDER BY t.created_at""",
        f"morrow-focus-sessions-{stamp}.csv": """
            SELECT s.id, s.started_at, s.ended_at, ROUND(s.seconds / 60.0, 1) AS minutes, s.source,
                   COALESCE(p.name, '') AS project, COALESCE(t.title, '') AS task, s.note
            FROM focus_sessions s LEFT JOIN projects p ON p.id = s.project_id
            LEFT JOIN tasks t ON t.id = s.task_id ORDER BY s.started_at""",
        f"morrow-habit-checkins-{stamp}.csv": """
            SELECT h.name AS habit, c.day FROM habit_checks c JOIN habits h ON h.id = c.habit_id
            ORDER BY c.day, h.name""",
    }
    for name, sql in queries.items():
        cur = conn.execute(sql)
        headers = [d[0] for d in cur.description]
        path = folder / name
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(headers)
            for row in cur:
                writer.writerow(tuple(row))
        outputs.append(path)
    return outputs
