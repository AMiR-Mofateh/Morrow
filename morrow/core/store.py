"""High-level data API used by the UI.

Every mutating method validates its input, runs inside a transaction and then
notifies subscribers with the set of affected topics so views can refresh
selectively: ``tasks``, ``projects``, ``sessions``, ``habits``, ``goals``,
``notes``, ``settings`` or ``all``.
"""
from __future__ import annotations

import json
import logging
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Callable, Iterable

from . import recurrence
from .dates import iso, iso_dt, now, parse_date, parse_dt
from .db import Database
from .models import (PALETTE, ChecklistItem, DailyNote, FocusSession, Goal, GoalEntry, Habit,
                     Milestone, Project, Task)

log = logging.getLogger(__name__)

MAX_TITLE = 500
MAX_NAME = 120
MAX_NOTES = 100_000

_TASK_SELECT = """
SELECT t.*, p.name AS project_name, p.color AS project_color,
       (SELECT COUNT(*) FROM checklist_items c WHERE c.task_id = t.id) AS cl_total,
       (SELECT COUNT(*) FROM checklist_items c WHERE c.task_id = t.id AND c.done = 1) AS cl_done,
       (SELECT COALESCE(SUM(s.seconds), 0) FROM focus_sessions s WHERE s.task_id = t.id) AS focus_sec,
       (SELECT group_concat(g.name, char(31)) FROM task_tags tt JOIN tags g ON g.id = tt.tag_id
         WHERE tt.task_id = t.id) AS tag_names
FROM tasks t
LEFT JOIN projects p ON p.id = t.project_id
"""

_OPEN_ORDER = """
ORDER BY (t.due_date IS NOT NULL AND t.due_date < :today) DESC,
         t.priority DESC,
         COALESCE(t.due_date, '9999-12-31') ASC,
         t.sort_order ASC, t.id ASC
"""

_SCHEDULED = ("((t.when_date IS NOT NULL AND t.when_date <= :today) "
              "OR (t.due_date IS NOT NULL AND t.due_date <= :today))")
_ACTIVE = "t.deleted_at IS NULL AND (p.id IS NULL OR p.archived = 0)"


class ValidationError(ValueError):
    """Raised for invalid user input; the message is safe to show to the user."""


def _clean_title(value, limit: int = MAX_TITLE, what: str = "Title") -> str:
    text = " ".join(str(value or "").split())
    if not text:
        raise ValidationError(f"{what} can't be empty.")
    if len(text) > limit:
        raise ValidationError(f"{what} is too long (max {limit} characters).")
    return text


def _clean_color(value: str | None) -> str:
    value = (value or "").strip()
    if len(value) == 7 and value.startswith("#"):
        try:
            int(value[1:], 16)
            return value.upper()
        except ValueError:
            pass
    return PALETTE[0]


def _date_or_none(value) -> str | None:
    if value is None or value == "":
        return None
    d = parse_date(value)
    if d is None:
        raise ValidationError("Invalid date.")
    return d.isoformat()


class Store:
    def __init__(self, db: Database):
        self.db = db
        self._listeners: list[Callable[[set[str]], None]] = []
        self._batch = 0
        self._pending: set[str] = set()

    # ------------------------------------------------------------------ notifications
    def subscribe(self, fn: Callable[[set[str]], None]) -> None:
        self._listeners.append(fn)

    def unsubscribe(self, fn: Callable[[set[str]], None]) -> None:
        if fn in self._listeners:
            self._listeners.remove(fn)

    def emit(self, *topics: str) -> None:
        if self._batch:
            self._pending.update(topics)
            return
        payload = set(topics)
        for fn in list(self._listeners):
            try:
                fn(payload)
            except Exception:  # a broken listener must never break a write
                log.exception("Store listener failed")

    @contextmanager
    def batch(self):
        """Group several writes into one transaction and one notification."""
        self._batch += 1
        try:
            with self.db.transaction():
                yield self
        finally:
            self._batch -= 1
            if self._batch == 0 and self._pending:
                topics, self._pending = self._pending, set()
                self.emit(*topics)

    def _now(self) -> str:
        return iso_dt(now())

    # ------------------------------------------------------------------ settings
    def get_setting(self, key: str, default=None):
        row = self.db.query_one("SELECT value FROM settings WHERE key = ?", (key,))
        if row is None:
            return default
        try:
            return json.loads(row[0])
        except (TypeError, ValueError):
            return default

    def set_setting(self, key: str, value, notify: bool = True) -> None:
        with self.db.transaction():
            self.db.execute("INSERT INTO settings(key, value) VALUES(?, ?) "
                            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                            (key, json.dumps(value)))
        if notify:
            self.emit("settings")

    def delete_setting(self, key: str) -> None:
        with self.db.transaction():
            self.db.execute("DELETE FROM settings WHERE key = ?", (key,))

    def all_settings(self) -> dict:
        out = {}
        for row in self.db.query("SELECT key, value FROM settings"):
            try:
                out[row[0]] = json.loads(row[1])
            except ValueError:
                continue
        return out

    # ------------------------------------------------------------------ projects
    @staticmethod
    def _project(row) -> Project:
        keys = row.keys()
        return Project(
            id=row["id"], name=row["name"], color=row["color"], notes=row["notes"],
            goal_id=row["goal_id"], archived=bool(row["archived"]), sort_order=row["sort_order"],
            created_at=parse_dt(row["created_at"]),
            open_count=row["open_count"] if "open_count" in keys else 0,
            done_count=row["done_count"] if "done_count" in keys else 0,
            focus_seconds=row["focus_sec"] if "focus_sec" in keys else 0,
        )

    def list_projects(self, include_archived: bool = False) -> list[Project]:
        where = "" if include_archived else "WHERE p.archived = 0"
        rows = self.db.query(f"""
            SELECT p.*,
              (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.done = 0
                 AND t.deleted_at IS NULL) AS open_count,
              (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.done = 1
                 AND t.deleted_at IS NULL) AS done_count,
              (SELECT COALESCE(SUM(s.seconds), 0) FROM focus_sessions s
                 WHERE s.project_id = p.id) AS focus_sec
            FROM projects p {where}
            ORDER BY p.archived ASC, p.sort_order ASC, p.id ASC""")
        return [self._project(r) for r in rows]

    def get_project(self, project_id: int) -> Project | None:
        row = self.db.query_one("""
            SELECT p.*,
              (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.done = 0
                 AND t.deleted_at IS NULL) AS open_count,
              (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.done = 1
                 AND t.deleted_at IS NULL) AS done_count,
              (SELECT COALESCE(SUM(s.seconds), 0) FROM focus_sessions s
                 WHERE s.project_id = p.id) AS focus_sec
            FROM projects p WHERE p.id = ?""", (project_id,))
        return self._project(row) if row else None

    def create_project(self, name: str, color: str | None = None, notes: str = "",
                       goal_id: int | None = None) -> int:
        name = _clean_title(name, MAX_NAME, "Project name")
        ts = self._now()
        with self.db.transaction():
            order = self.db.scalar("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM projects", default=1)
            cur = self.db.execute(
                "INSERT INTO projects(name, color, notes, goal_id, sort_order, created_at, updated_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?)",
                (name, _clean_color(color), (notes or "")[:MAX_NOTES], goal_id, order, ts, ts))
        self.emit("projects")
        return int(cur.lastrowid)

    def update_project(self, project_id: int, **fields) -> None:
        allowed = {}
        if "name" in fields:
            allowed["name"] = _clean_title(fields["name"], MAX_NAME, "Project name")
        if "color" in fields:
            allowed["color"] = _clean_color(fields["color"])
        if "notes" in fields:
            allowed["notes"] = str(fields["notes"] or "")[:MAX_NOTES]
        if "goal_id" in fields:
            allowed["goal_id"] = fields["goal_id"]
        if "archived" in fields:
            allowed["archived"] = 1 if fields["archived"] else 0
        if not allowed:
            return
        allowed["updated_at"] = self._now()
        sets = ", ".join(f"{k} = ?" for k in allowed)
        with self.db.transaction():
            self.db.execute(f"UPDATE projects SET {sets} WHERE id = ?", (*allowed.values(), project_id))
        self.emit("projects", "tasks", "goals")

    def delete_project(self, project_id: int) -> None:
        with self.db.transaction():
            self.db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        self.emit("projects", "tasks", "sessions", "goals")

    def move_project(self, project_id: int, direction: int) -> None:
        projects = [p for p in self.list_projects() if not p.archived]
        ids = [p.id for p in projects]
        if project_id not in ids:
            return
        i = ids.index(project_id)
        j = max(0, min(len(ids) - 1, i + direction))
        if i == j:
            return
        ids[i], ids[j] = ids[j], ids[i]
        with self.db.transaction():
            for order, pid in enumerate(ids, start=1):
                self.db.execute("UPDATE projects SET sort_order = ? WHERE id = ?", (order, pid))
        self.emit("projects")

    # ------------------------------------------------------------------ tasks
    @staticmethod
    def _task(row) -> Task:
        tags = row["tag_names"].split("\x1f") if row["tag_names"] else []
        return Task(
            id=row["id"], title=row["title"], notes=row["notes"], project_id=row["project_id"],
            priority=row["priority"], when_date=parse_date(row["when_date"]),
            due_date=parse_date(row["due_date"]), estimate_min=row["estimate_min"],
            repeat_rule=row["repeat_rule"], repeat_interval=row["repeat_interval"] or 1,
            done=bool(row["done"]), completed_at=parse_dt(row["completed_at"]),
            sort_order=row["sort_order"], created_at=parse_dt(row["created_at"]),
            updated_at=parse_dt(row["updated_at"]), deleted=row["deleted_at"] is not None,
            tags=sorted(tags, key=str.casefold), checklist_total=row["cl_total"],
            checklist_done=row["cl_done"], focus_seconds=row["focus_sec"],
            project_name=row["project_name"], project_color=row["project_color"],
        )

    def _tasks(self, where: str, params: dict, order: str = _OPEN_ORDER, limit: str = "") -> list[Task]:
        rows = self.db.query(f"{_TASK_SELECT} WHERE {where} {order} {limit}", params)
        return [self._task(r) for r in rows]

    def get_task(self, task_id: int) -> Task | None:
        rows = self.db.query(f"{_TASK_SELECT} WHERE t.id = :id", {"id": task_id})
        return self._task(rows[0]) if rows else None

    def create_task(self, title: str, *, project_id: int | None = None, when_date=None, due_date=None,
                    priority: int = 0, notes: str = "", estimate_min: int | None = None,
                    repeat_rule: str | None = None, repeat_interval: int = 1,
                    tags: Iterable[str] = ()) -> int:
        title = _clean_title(title)
        values = self._validate_task_fields({
            "project_id": project_id, "when_date": when_date, "due_date": due_date,
            "priority": priority, "notes": notes, "estimate_min": estimate_min,
            "repeat_rule": repeat_rule, "repeat_interval": repeat_interval,
        })
        ts = self._now()
        with self.db.transaction():
            order = self.db.scalar("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM tasks", default=1)
            cur = self.db.execute(
                "INSERT INTO tasks(title, notes, project_id, priority, when_date, due_date, estimate_min, "
                "repeat_rule, repeat_interval, sort_order, created_at, updated_at) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (title, values["notes"], values["project_id"], values["priority"], values["when_date"],
                 values["due_date"], values["estimate_min"], values["repeat_rule"],
                 values["repeat_interval"], order, ts, ts))
            task_id = int(cur.lastrowid)
            if tags:
                self._set_tags(task_id, tags)
        self.emit("tasks", "projects")
        return task_id

    def _validate_task_fields(self, fields: dict) -> dict:
        out: dict = {}
        for key, value in fields.items():
            if key == "title":
                out[key] = _clean_title(value)
            elif key == "notes":
                out[key] = str(value or "")[:MAX_NOTES]
            elif key == "project_id":
                if value is not None:
                    if self.db.scalar("SELECT id FROM projects WHERE id = ?", (value,)) is None:
                        raise ValidationError("That project no longer exists.")
                out[key] = value
            elif key == "priority":
                v = int(value or 0)
                if not 0 <= v <= 3:
                    raise ValidationError("Priority must be between 0 and 3.")
                out[key] = v
            elif key in ("when_date", "due_date"):
                out[key] = _date_or_none(value)
            elif key == "estimate_min":
                if value in (None, "", 0):
                    out[key] = None
                else:
                    v = int(value)
                    if not 1 <= v <= 24 * 60:
                        raise ValidationError("Estimate must be between 1 minute and 24 hours.")
                    out[key] = v
            elif key == "repeat_rule":
                if not recurrence.is_valid(value or None):
                    raise ValidationError("Unknown repeat rule.")
                out[key] = value or None
            elif key == "repeat_interval":
                out[key] = max(1, min(99, int(value or 1)))
            else:
                raise ValidationError(f"Unknown task field: {key}")
        return out

    def update_task(self, task_id: int, **fields) -> None:
        tags = fields.pop("tags", None)
        values = self._validate_task_fields(fields)
        if not values and tags is None:
            return
        with self.db.transaction():
            if values:
                values["updated_at"] = self._now()
                sets = ", ".join(f"{k} = ?" for k in values)
                self.db.execute(f"UPDATE tasks SET {sets} WHERE id = ?", (*values.values(), task_id))
            if tags is not None:
                self._set_tags(task_id, tags)
                self.db.execute("UPDATE tasks SET updated_at = ? WHERE id = ?", (self._now(), task_id))
        self.emit("tasks", "projects")

    def set_task_done(self, task_id: int, done: bool, today: date | None = None) -> int | None:
        """Complete or reopen a task. Returns the id of a newly created repeat occurrence."""
        today = today or date.today()
        row = self.db.query_one("SELECT * FROM tasks WHERE id = ?", (task_id,))
        if row is None:
            return None
        spawned = None
        ts = self._now()
        with self.db.transaction():
            if done and not row["done"]:
                self.db.execute("UPDATE tasks SET done = 1, completed_at = ?, updated_at = ? WHERE id = ?",
                                (ts, ts, task_id))
                if row["repeat_rule"]:
                    spawned = self._spawn_next(row, today, ts)
                    self.db.execute("UPDATE tasks SET spawned_id = ? WHERE id = ?", (spawned, task_id))
            elif not done and row["done"]:
                self.db.execute("UPDATE tasks SET done = 0, completed_at = NULL, updated_at = ?, "
                                "spawned_id = NULL WHERE id = ?", (ts, task_id))
                if row["spawned_id"]:
                    child = self.db.query_one(
                        "SELECT id, done, created_at, updated_at FROM tasks WHERE id = ?", (row["spawned_id"],))
                    has_sessions = self.db.scalar(
                        "SELECT COUNT(*) FROM focus_sessions WHERE task_id = ?", (row["spawned_id"],), 0)
                    if child and not child["done"] and child["created_at"] == child["updated_at"] \
                            and not has_sessions:
                        self.db.execute("DELETE FROM tasks WHERE id = ?", (child["id"],))
        self.emit("tasks", "projects", "goals")
        return spawned

    def _spawn_next(self, row, today: date, ts: str) -> int:
        when, due = parse_date(row["when_date"]), parse_date(row["due_date"])
        base = when or due or today
        nxt = recurrence.next_occurrence(base, row["repeat_rule"], row["repeat_interval"], today)
        delta = nxt - base
        new_when = (when + delta) if when else (None if due else nxt)
        new_due = (due + delta) if due else None
        cur = self.db.execute(
            "INSERT INTO tasks(title, notes, project_id, priority, when_date, due_date, estimate_min, "
            "repeat_rule, repeat_interval, sort_order, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (row["title"], row["notes"], row["project_id"], row["priority"], iso(new_when), iso(new_due),
             row["estimate_min"], row["repeat_rule"], row["repeat_interval"], row["sort_order"], ts, ts))
        new_id = int(cur.lastrowid)
        self.db.execute("INSERT INTO task_tags(task_id, tag_id) SELECT ?, tag_id FROM task_tags "
                        "WHERE task_id = ?", (new_id, row["id"]))
        self.db.execute("INSERT INTO checklist_items(task_id, title, done, sort_order) "
                        "SELECT ?, title, 0, sort_order FROM checklist_items WHERE task_id = ?",
                        (new_id, row["id"]))
        return new_id

    def delete_task(self, task_id: int) -> None:
        """Soft delete (undoable). Purged permanently after 30 days."""
        with self.db.transaction():
            self.db.execute("UPDATE tasks SET deleted_at = ? WHERE id = ?", (self._now(), task_id))
        self.emit("tasks", "projects")

    def restore_task(self, task_id: int) -> None:
        with self.db.transaction():
            self.db.execute("UPDATE tasks SET deleted_at = NULL WHERE id = ?", (task_id,))
        self.emit("tasks", "projects")

    def purge_deleted(self, older_than_days: int = 30) -> int:
        cutoff = iso_dt(now() - timedelta(days=older_than_days))
        with self.db.transaction():
            cur = self.db.execute("DELETE FROM tasks WHERE deleted_at IS NOT NULL AND deleted_at < ?", (cutoff,))
            self.db.execute("DELETE FROM tags WHERE id NOT IN (SELECT tag_id FROM task_tags)")
        return cur.rowcount

    def list_today(self, today: date) -> list[Task]:
        return self._tasks(f"{_ACTIVE} AND t.done = 0 AND {_SCHEDULED}", {"today": iso(today)})

    def list_completed_on(self, day: date) -> list[Task]:
        return self._tasks(
            f"{_ACTIVE} AND t.done = 1 AND t.completed_at >= :start AND t.completed_at < :end",
            {"start": iso(day), "end": iso(day + timedelta(days=1)), "today": iso(day)},
            order="ORDER BY t.completed_at DESC")

    def list_inbox(self, today: date) -> list[Task]:
        return self._tasks("t.deleted_at IS NULL AND t.done = 0 AND t.project_id IS NULL",
                           {"today": iso(today)})

    def list_upcoming(self, today: date) -> list[Task]:
        return self._tasks(
            f"{_ACTIVE} AND t.done = 0 AND NOT {_SCHEDULED} "
            "AND (t.when_date IS NOT NULL OR t.due_date IS NOT NULL)",
            {"today": iso(today)},
            order="ORDER BY min(COALESCE(t.when_date, '9999-12-31'), COALESCE(t.due_date, '9999-12-31')), "
                  "t.priority DESC, t.id")

    def list_project_tasks(self, project_id: int, today: date, done: bool = False,
                           limit: int = 300) -> list[Task]:
        if done:
            return self._tasks("t.deleted_at IS NULL AND t.done = 1 AND t.project_id = :pid",
                               {"pid": project_id, "today": iso(today)},
                               order="ORDER BY t.completed_at DESC", limit=f"LIMIT {int(limit)}")
        return self._tasks("t.deleted_at IS NULL AND t.done = 0 AND t.project_id = :pid",
                           {"pid": project_id, "today": iso(today)})

    def list_logbook(self, limit: int = 300, offset: int = 0) -> list[Task]:
        return self._tasks("t.deleted_at IS NULL AND t.done = 1", {"today": ""},
                           order="ORDER BY t.completed_at DESC, t.id DESC",
                           limit=f"LIMIT {int(limit)} OFFSET {int(offset)}")

    def count_logbook(self) -> int:
        return int(self.db.scalar("SELECT COUNT(*) FROM tasks WHERE deleted_at IS NULL AND done = 1", default=0))

    def search_tasks(self, query: str, limit: int = 30) -> list[Task]:
        q = query.strip()
        if not q:
            return []
        if q.startswith("@") and len(q) > 1:
            return self._tasks(
                "t.deleted_at IS NULL AND t.id IN (SELECT tt.task_id FROM task_tags tt JOIN tags g "
                "ON g.id = tt.tag_id WHERE g.name LIKE :q ESCAPE '\\')",
                {"q": _like(q[1:]) + "%", "today": iso(date.today())},
                order="ORDER BY t.done ASC, t.updated_at DESC", limit=f"LIMIT {int(limit)}")
        return self._tasks(
            "t.deleted_at IS NULL AND (t.title LIKE :q ESCAPE '\\' OR t.notes LIKE :q ESCAPE '\\')",
            {"q": "%" + _like(q) + "%", "today": iso(date.today())},
            order="ORDER BY t.done ASC, (t.title LIKE :q ESCAPE '\\') DESC, t.updated_at DESC",
            limit=f"LIMIT {int(limit)}")

    def counts(self, today: date) -> dict:
        """Badge counts for the sidebar."""
        row = self.db.query_one(f"""
            SELECT
              COALESCE(SUM(CASE WHEN {_SCHEDULED} THEN 1 ELSE 0 END), 0) AS today,
              COALESCE(SUM(CASE WHEN t.due_date IS NOT NULL AND t.due_date < :today THEN 1 ELSE 0 END), 0)
                AS overdue,
              COALESCE(SUM(CASE WHEN t.project_id IS NULL THEN 1 ELSE 0 END), 0) AS inbox
            FROM tasks t LEFT JOIN projects p ON p.id = t.project_id
            WHERE t.done = 0 AND {_ACTIVE}""", {"today": iso(today)})
        per_project = {r[0]: r[1] for r in self.db.query(
            "SELECT project_id, COUNT(*) FROM tasks WHERE done = 0 AND deleted_at IS NULL "
            "AND project_id IS NOT NULL GROUP BY project_id")}
        return {"today": row["today"], "overdue": row["overdue"], "inbox": row["inbox"],
                "projects": per_project}

    def completed_count_between(self, start: date, end: date) -> int:
        return int(self.db.scalar(
            "SELECT COUNT(*) FROM tasks WHERE done = 1 AND deleted_at IS NULL AND completed_at >= ? "
            "AND completed_at < ?", (iso(start), iso(end + timedelta(days=1))), 0))

    def completed_count_on(self, day: date) -> int:
        return int(self.db.scalar(
            "SELECT COUNT(*) FROM tasks WHERE done = 1 AND deleted_at IS NULL AND completed_at >= ? "
            "AND completed_at < ?", (iso(day), iso(day + timedelta(days=1))), 0))

    # -- tags
    def _set_tags(self, task_id: int, names: Iterable[str]) -> None:
        clean: list[str] = []
        seen = set()
        for name in names:
            n = " ".join(str(name).strip().lstrip("@#").split())[:40]
            if n and n.casefold() not in seen:
                seen.add(n.casefold())
                clean.append(n)
        self.db.execute("DELETE FROM task_tags WHERE task_id = ?", (task_id,))
        for n in clean:
            self.db.execute("INSERT OR IGNORE INTO tags(name) VALUES(?)", (n,))
            tag_id = self.db.scalar("SELECT id FROM tags WHERE name = ?", (n,))
            self.db.execute("INSERT OR IGNORE INTO task_tags(task_id, tag_id) VALUES(?, ?)", (task_id, tag_id))

    def all_tags(self) -> list[str]:
        return [r[0] for r in self.db.query(
            "SELECT g.name FROM tags g WHERE EXISTS (SELECT 1 FROM task_tags tt JOIN tasks t ON t.id = tt.task_id "
            "WHERE tt.tag_id = g.id AND t.deleted_at IS NULL) ORDER BY g.name COLLATE NOCASE")]

    # -- checklist
    def list_checklist(self, task_id: int) -> list[ChecklistItem]:
        return [ChecklistItem(r["id"], r["task_id"], r["title"], bool(r["done"]), r["sort_order"])
                for r in self.db.query("SELECT * FROM checklist_items WHERE task_id = ? "
                                       "ORDER BY sort_order, id", (task_id,))]

    def add_checklist_item(self, task_id: int, title: str) -> int:
        title = _clean_title(title, MAX_TITLE, "Item")
        with self.db.transaction():
            order = self.db.scalar("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM checklist_items "
                                   "WHERE task_id = ?", (task_id,), 1)
            cur = self.db.execute("INSERT INTO checklist_items(task_id, title, sort_order) VALUES(?, ?, ?)",
                                  (task_id, title, order))
            self.db.execute("UPDATE tasks SET updated_at = ? WHERE id = ?", (self._now(), task_id))
        self.emit("tasks")
        return int(cur.lastrowid)

    def update_checklist_item(self, item_id: int, *, title: str | None = None, done: bool | None = None) -> None:
        with self.db.transaction():
            if title is not None:
                self.db.execute("UPDATE checklist_items SET title = ? WHERE id = ?",
                                (_clean_title(title, MAX_TITLE, "Item"), item_id))
            if done is not None:
                self.db.execute("UPDATE checklist_items SET done = ? WHERE id = ?", (1 if done else 0, item_id))
            self.db.execute("UPDATE tasks SET updated_at = ? WHERE id = "
                            "(SELECT task_id FROM checklist_items WHERE id = ?)", (self._now(), item_id))
        self.emit("tasks")

    def delete_checklist_item(self, item_id: int) -> None:
        with self.db.transaction():
            self.db.execute("DELETE FROM checklist_items WHERE id = ?", (item_id,))
        self.emit("tasks")

    # ------------------------------------------------------------------ focus sessions
    @staticmethod
    def _session(row) -> FocusSession:
        keys = row.keys()
        return FocusSession(
            id=row["id"], task_id=row["task_id"], project_id=row["project_id"],
            started_at=parse_dt(row["started_at"]), ended_at=parse_dt(row["ended_at"]),
            seconds=row["seconds"], source=row["source"], note=row["note"],
            task_title=row["task_title"] if "task_title" in keys else None,
            project_name=row["project_name"] if "project_name" in keys else None,
            project_color=row["project_color"] if "project_color" in keys else None,
        )

    def add_session(self, *, started_at: datetime, seconds: int, task_id: int | None = None,
                    project_id: int | None = None, source: str = "timer", note: str = "") -> int:
        seconds = int(seconds)
        if seconds <= 0:
            raise ValidationError("A session must last at least one second.")
        if seconds > 24 * 3600:
            raise ValidationError("A session can't be longer than 24 hours.")
        if started_at > now() + timedelta(minutes=1):
            raise ValidationError("Sessions can't start in the future.")
        if source not in ("timer", "manual"):
            source = "manual"
        if task_id is not None:
            row = self.db.query_one("SELECT project_id FROM tasks WHERE id = ?", (task_id,))
            if row is None:
                task_id = None
            elif project_id is None:
                project_id = row["project_id"]
        if project_id is not None and self.db.scalar("SELECT id FROM projects WHERE id = ?", (project_id,)) is None:
            project_id = None
        start = started_at.replace(microsecond=0)
        end = start + timedelta(seconds=seconds)
        with self.db.transaction():
            cur = self.db.execute(
                "INSERT INTO focus_sessions(task_id, project_id, started_at, ended_at, seconds, source, note, "
                "created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
                (task_id, project_id, iso_dt(start), iso_dt(end), seconds, source, (note or "")[:2000],
                 self._now()))
        self.emit("sessions", "tasks", "projects", "goals")
        return int(cur.lastrowid)

    def delete_session(self, session_id: int) -> dict | None:
        row = self.db.query_one("SELECT * FROM focus_sessions WHERE id = ?", (session_id,))
        if row is None:
            return None
        with self.db.transaction():
            self.db.execute("DELETE FROM focus_sessions WHERE id = ?", (session_id,))
        self.emit("sessions", "tasks", "projects", "goals")
        return dict(row)

    def restore_session(self, data: dict) -> None:
        with self.db.transaction():
            self.db.execute(
                "INSERT OR REPLACE INTO focus_sessions(id, task_id, project_id, started_at, ended_at, seconds, "
                "source, note, created_at) VALUES(:id, :task_id, :project_id, :started_at, :ended_at, :seconds, "
                ":source, :note, :created_at)", data)
        self.emit("sessions", "tasks", "projects", "goals")

    def list_sessions(self, start: date, end: date) -> list[FocusSession]:
        rows = self.db.query("""
            SELECT s.*, t.title AS task_title, p.name AS project_name, p.color AS project_color
            FROM focus_sessions s
            LEFT JOIN tasks t ON t.id = s.task_id
            LEFT JOIN projects p ON p.id = s.project_id
            WHERE s.started_at >= ? AND s.started_at < ?
            ORDER BY s.started_at DESC""", (iso(start), iso(end + timedelta(days=1))))
        return [self._session(r) for r in rows]

    def focus_seconds_between(self, start: date, end: date) -> int:
        return int(self.db.scalar(
            "SELECT COALESCE(SUM(seconds), 0) FROM focus_sessions WHERE started_at >= ? AND started_at < ?",
            (iso(start), iso(end + timedelta(days=1))), 0))

    def focus_by_day(self, start: date, end: date) -> dict[date, int]:
        rows = self.db.query(
            "SELECT substr(started_at, 1, 10) AS d, SUM(seconds) FROM focus_sessions "
            "WHERE started_at >= ? AND started_at < ? GROUP BY d", (iso(start), iso(end + timedelta(days=1))))
        return {parse_date(r[0]): int(r[1]) for r in rows}

    def task_focus(self, task_id: int) -> tuple[int, int]:
        row = self.db.query_one("SELECT COALESCE(SUM(seconds), 0), COUNT(*) FROM focus_sessions "
                                "WHERE task_id = ?", (task_id,))
        return int(row[0]), int(row[1])

    # ------------------------------------------------------------------ habits
    @staticmethod
    def _habit(row) -> Habit:
        return Habit(id=row["id"], name=row["name"], color=row["color"], cadence=row["cadence"],
                     weekdays=row["weekdays"], weekly_target=row["weekly_target"],
                     start_date=parse_date(row["start_date"]), archived=bool(row["archived"]),
                     sort_order=row["sort_order"])

    def list_habits(self, include_archived: bool = False) -> list[Habit]:
        where = "" if include_archived else "WHERE archived = 0"
        return [self._habit(r) for r in self.db.query(
            f"SELECT * FROM habits {where} ORDER BY archived, sort_order, id")]

    def get_habit(self, habit_id: int) -> Habit | None:
        row = self.db.query_one("SELECT * FROM habits WHERE id = ?", (habit_id,))
        return self._habit(row) if row else None

    @staticmethod
    def _habit_fields(fields: dict) -> dict:
        out = {}
        if "name" in fields:
            out["name"] = _clean_title(fields["name"], MAX_NAME, "Habit name")
        if "color" in fields:
            out["color"] = _clean_color(fields["color"])
        if "cadence" in fields:
            if fields["cadence"] not in ("daily", "weekly"):
                raise ValidationError("Unknown habit schedule.")
            out["cadence"] = fields["cadence"]
        if "weekdays" in fields:
            mask = int(fields["weekdays"])
            if not 1 <= mask <= 127:
                raise ValidationError("Pick at least one day of the week.")
            out["weekdays"] = mask
        if "weekly_target" in fields:
            target = int(fields["weekly_target"])
            if not 1 <= target <= 7:
                raise ValidationError("Weekly target must be between 1 and 7.")
            out["weekly_target"] = target
        if "start_date" in fields:
            out["start_date"] = _date_or_none(fields["start_date"]) or iso(date.today())
        if "archived" in fields:
            out["archived"] = 1 if fields["archived"] else 0
        return out

    def create_habit(self, name: str, *, color: str | None = None, cadence: str = "daily",
                     weekdays: int = 127, weekly_target: int = 3, start_date=None) -> int:
        values = self._habit_fields({"name": name, "color": color, "cadence": cadence, "weekdays": weekdays,
                                     "weekly_target": weekly_target, "start_date": start_date or date.today()})
        ts = self._now()
        with self.db.transaction():
            order = self.db.scalar("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM habits", default=1)
            cur = self.db.execute(
                "INSERT INTO habits(name, color, cadence, weekdays, weekly_target, start_date, sort_order, "
                "created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (values["name"], values["color"], values["cadence"], values["weekdays"], values["weekly_target"],
                 values["start_date"], order, ts, ts))
        self.emit("habits")
        return int(cur.lastrowid)

    def update_habit(self, habit_id: int, **fields) -> None:
        values = self._habit_fields(fields)
        if not values:
            return
        values["updated_at"] = self._now()
        sets = ", ".join(f"{k} = ?" for k in values)
        with self.db.transaction():
            self.db.execute(f"UPDATE habits SET {sets} WHERE id = ?", (*values.values(), habit_id))
        self.emit("habits")

    def delete_habit(self, habit_id: int) -> None:
        with self.db.transaction():
            self.db.execute("DELETE FROM habits WHERE id = ?", (habit_id,))
        self.emit("habits")

    def move_habit(self, habit_id: int, direction: int) -> None:
        ids = [h.id for h in self.list_habits()]
        if habit_id not in ids:
            return
        i = ids.index(habit_id)
        j = max(0, min(len(ids) - 1, i + direction))
        if i == j:
            return
        ids[i], ids[j] = ids[j], ids[i]
        with self.db.transaction():
            for order, hid in enumerate(ids, start=1):
                self.db.execute("UPDATE habits SET sort_order = ? WHERE id = ?", (order, hid))
        self.emit("habits")

    def habit_checks(self, habit_id: int) -> set[date]:
        return {parse_date(r[0]) for r in self.db.query("SELECT day FROM habit_checks WHERE habit_id = ?",
                                                         (habit_id,))}

    def checks_between(self, start: date, end: date) -> dict[int, set[date]]:
        out: dict[int, set[date]] = {}
        parse = date.fromisoformat
        for hid, day in self.db.conn.execute("SELECT habit_id, day FROM habit_checks WHERE day >= ? AND day <= ?",
                                             (iso(start), iso(end))):
            out.setdefault(hid, set()).add(parse(day))
        return out

    def set_check(self, habit_id: int, day: date, checked: bool) -> None:
        if day > date.today():
            raise ValidationError("You can't check in for a future day.")
        with self.db.transaction():
            if checked:
                self.db.execute("INSERT OR IGNORE INTO habit_checks(habit_id, day) VALUES(?, ?)",
                                (habit_id, iso(day)))
            else:
                self.db.execute("DELETE FROM habit_checks WHERE habit_id = ? AND day = ?", (habit_id, iso(day)))
        self.emit("habits")

    def toggle_check(self, habit_id: int, day: date) -> bool:
        exists = self.db.scalar("SELECT 1 FROM habit_checks WHERE habit_id = ? AND day = ?",
                                (habit_id, iso(day))) is not None
        self.set_check(habit_id, day, not exists)
        return not exists

    # ------------------------------------------------------------------ goals
    _GOAL_SELECT = """
        SELECT g.*,
          (SELECT COUNT(*) FROM goal_milestones m WHERE m.goal_id = g.id) AS ms_total,
          (SELECT COUNT(*) FROM goal_milestones m WHERE m.goal_id = g.id AND m.done = 1) AS ms_done,
          (SELECT COALESCE(SUM(e.amount), 0) FROM goal_entries e WHERE e.goal_id = g.id) AS entries_sum,
          (SELECT COALESCE(SUM(s.seconds), 0) FROM focus_sessions s JOIN projects p ON p.id = s.project_id
             WHERE p.goal_id = g.id AND s.started_at >= g.start_date) AS focus_sec
        FROM goals g
    """

    @staticmethod
    def _goal(row) -> Goal:
        g = Goal(id=row["id"], title=row["title"], why=row["why"], kind=row["kind"],
                 target_value=row["target_value"], unit=row["unit"], start_date=parse_date(row["start_date"]),
                 target_date=parse_date(row["target_date"]), status=row["status"], color=row["color"],
                 sort_order=row["sort_order"], created_at=parse_dt(row["created_at"]),
                 achieved_at=parse_dt(row["achieved_at"]),
                 milestones_total=row["ms_total"], milestones_done=row["ms_done"])
        if g.kind == "numeric":
            g.current_value = float(row["entries_sum"])
        elif g.kind == "focus":
            g.current_value = round(row["focus_sec"] / 3600, 2)
        else:
            g.current_value = float(row["ms_done"])
        return g

    def list_goals(self, statuses: Iterable[str] = ("active",)) -> list[Goal]:
        statuses = tuple(statuses)
        marks = ",".join("?" * len(statuses))
        rows = self.db.query(f"{self._GOAL_SELECT} WHERE g.status IN ({marks}) "
                             "ORDER BY g.sort_order, g.id", statuses)
        return [self._goal(r) for r in rows]

    def get_goal(self, goal_id: int) -> Goal | None:
        row = self.db.query_one(f"{self._GOAL_SELECT} WHERE g.id = ?", (goal_id,))
        return self._goal(row) if row else None

    def _goal_fields(self, fields: dict, kind: str | None) -> dict:
        out = {}
        if "title" in fields:
            out["title"] = _clean_title(fields["title"], MAX_NAME, "Goal")
        if "why" in fields:
            out["why"] = str(fields["why"] or "")[:5000]
        if "kind" in fields:
            if fields["kind"] not in ("milestones", "numeric", "focus"):
                raise ValidationError("Unknown goal type.")
            out["kind"] = fields["kind"]
            kind = fields["kind"]
        if "target_value" in fields:
            value = fields["target_value"]
            if kind in ("numeric", "focus"):
                try:
                    value = float(value)
                except (TypeError, ValueError):
                    raise ValidationError("Enter a target number.") from None
                if value <= 0 or value > 1e9:
                    raise ValidationError("The target must be greater than zero.")
            else:
                value = None
            out["target_value"] = value
        if "unit" in fields:
            out["unit"] = " ".join(str(fields["unit"] or "").split())[:30]
        if "start_date" in fields:
            out["start_date"] = _date_or_none(fields["start_date"]) or iso(date.today())
        if "target_date" in fields:
            out["target_date"] = _date_or_none(fields["target_date"])
        if "color" in fields:
            out["color"] = _clean_color(fields["color"])
        return out

    def create_goal(self, title: str, *, kind: str = "milestones", why: str = "", target_value=None,
                    unit: str = "", start_date=None, target_date=None, color: str | None = None) -> int:
        values = self._goal_fields({"title": title, "kind": kind, "why": why, "target_value": target_value,
                                    "unit": unit, "start_date": start_date or date.today(),
                                    "target_date": target_date, "color": color}, kind)
        if values.get("target_date") and values["target_date"] < values["start_date"]:
            raise ValidationError("The target date is before the start date.")
        ts = self._now()
        with self.db.transaction():
            order = self.db.scalar("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM goals", default=1)
            cur = self.db.execute(
                "INSERT INTO goals(title, why, kind, target_value, unit, start_date, target_date, color, "
                "sort_order, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (values["title"], values["why"], values["kind"], values["target_value"], values["unit"],
                 values["start_date"], values["target_date"], values["color"], order, ts, ts))
        self.emit("goals")
        return int(cur.lastrowid)

    def update_goal(self, goal_id: int, **fields) -> None:
        current = self.db.query_one("SELECT kind, start_date FROM goals WHERE id = ?", (goal_id,))
        if current is None:
            return
        values = self._goal_fields(fields, fields.get("kind", current["kind"]))
        start = values.get("start_date", current["start_date"])
        if values.get("target_date") and values["target_date"] < start:
            raise ValidationError("The target date is before the start date.")
        if not values:
            return
        values["updated_at"] = self._now()
        sets = ", ".join(f"{k} = ?" for k in values)
        with self.db.transaction():
            self.db.execute(f"UPDATE goals SET {sets} WHERE id = ?", (*values.values(), goal_id))
        self.emit("goals")

    def set_goal_status(self, goal_id: int, status: str) -> None:
        if status not in ("active", "achieved", "archived"):
            raise ValidationError("Unknown goal status.")
        achieved_at = self._now() if status == "achieved" else None
        with self.db.transaction():
            self.db.execute("UPDATE goals SET status = ?, achieved_at = COALESCE(?, CASE WHEN ? = 'archived' "
                            "THEN achieved_at END), updated_at = ? WHERE id = ?",
                            (status, achieved_at, status, self._now(), goal_id))
        self.emit("goals")

    def delete_goal(self, goal_id: int) -> None:
        with self.db.transaction():
            self.db.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
        self.emit("goals", "projects")

    def goal_projects(self, goal_id: int) -> list[Project]:
        return [p for p in self.list_projects(include_archived=True) if p.goal_id == goal_id]

    def list_milestones(self, goal_id: int) -> list[Milestone]:
        return [Milestone(r["id"], r["goal_id"], r["title"], bool(r["done"]), parse_dt(r["done_at"]),
                          r["sort_order"])
                for r in self.db.query("SELECT * FROM goal_milestones WHERE goal_id = ? ORDER BY sort_order, id",
                                       (goal_id,))]

    def add_milestone(self, goal_id: int, title: str) -> int:
        title = _clean_title(title, MAX_TITLE, "Milestone")
        with self.db.transaction():
            order = self.db.scalar("SELECT COALESCE(MAX(sort_order), 0) + 1 FROM goal_milestones "
                                   "WHERE goal_id = ?", (goal_id,), 1)
            cur = self.db.execute("INSERT INTO goal_milestones(goal_id, title, sort_order) VALUES(?, ?, ?)",
                                  (goal_id, title, order))
        self.emit("goals")
        return int(cur.lastrowid)

    def set_milestone_done(self, milestone_id: int, done: bool) -> None:
        with self.db.transaction():
            self.db.execute("UPDATE goal_milestones SET done = ?, done_at = ? WHERE id = ?",
                            (1 if done else 0, self._now() if done else None, milestone_id))
        self.emit("goals")

    def rename_milestone(self, milestone_id: int, title: str) -> None:
        title = _clean_title(title, MAX_TITLE, "Milestone")
        with self.db.transaction():
            self.db.execute("UPDATE goal_milestones SET title = ? WHERE id = ?", (title, milestone_id))
        self.emit("goals")

    def delete_milestone(self, milestone_id: int) -> None:
        with self.db.transaction():
            self.db.execute("DELETE FROM goal_milestones WHERE id = ?", (milestone_id,))
        self.emit("goals")

    def list_entries(self, goal_id: int) -> list[GoalEntry]:
        return [GoalEntry(r["id"], r["goal_id"], r["amount"], r["note"], parse_date(r["day"]),
                          parse_dt(r["created_at"]))
                for r in self.db.query("SELECT * FROM goal_entries WHERE goal_id = ? ORDER BY day DESC, id DESC",
                                       (goal_id,))]

    def add_entry(self, goal_id: int, amount: float, note: str = "", day: date | None = None) -> int:
        try:
            amount = float(amount)
        except (TypeError, ValueError):
            raise ValidationError("Enter a number.") from None
        if amount == 0 or abs(amount) > 1e9:
            raise ValidationError("Enter a non-zero amount.")
        with self.db.transaction():
            cur = self.db.execute("INSERT INTO goal_entries(goal_id, amount, note, day, created_at) "
                                  "VALUES(?, ?, ?, ?, ?)",
                                  (goal_id, amount, (note or "").strip()[:500], iso(day or date.today()),
                                   self._now()))
        self.emit("goals")
        return int(cur.lastrowid)

    def delete_entry(self, entry_id: int) -> None:
        with self.db.transaction():
            self.db.execute("DELETE FROM goal_entries WHERE id = ?", (entry_id,))
        self.emit("goals")

    # ------------------------------------------------------------------ daily notes
    def get_note(self, day: date) -> DailyNote:
        row = self.db.query_one("SELECT * FROM daily_notes WHERE day = ?", (iso(day),))
        if row is None:
            return DailyNote(day=day)
        try:
            top = [int(x) for x in json.loads(row["top_tasks"] or "[]")][:3]
        except (ValueError, TypeError):
            top = []
        return DailyNote(day=day, intention=row["intention"], reflection=row["reflection"], top_tasks=top,
                         planned_at=parse_dt(row["planned_at"]))

    def save_note(self, day: date, *, intention: str | None = None, reflection: str | None = None,
                  top_tasks: list[int] | None = None, planned: bool | None = None) -> None:
        note = self.get_note(day)
        if intention is not None:
            note.intention = " ".join(intention.split())[:300]
        if reflection is not None:
            note.reflection = reflection.strip()[:10_000]
        if top_tasks is not None:
            note.top_tasks = list(dict.fromkeys(int(t) for t in top_tasks))[:3]
        planned_at = iso_dt(note.planned_at)
        if planned:
            planned_at = self._now()
        with self.db.transaction():
            self.db.execute(
                "INSERT INTO daily_notes(day, intention, reflection, top_tasks, planned_at, updated_at) "
                "VALUES(?, ?, ?, ?, ?, ?) ON CONFLICT(day) DO UPDATE SET intention = excluded.intention, "
                "reflection = excluded.reflection, top_tasks = excluded.top_tasks, "
                "planned_at = excluded.planned_at, updated_at = excluded.updated_at",
                (iso(day), note.intention, note.reflection, json.dumps(note.top_tasks), planned_at, self._now()))
        self.emit("notes")

    # ------------------------------------------------------------------ whole-database operations
    def is_empty(self) -> bool:
        for table in ("tasks", "projects", "habits", "goals", "focus_sessions"):
            if self.db.scalar(f"SELECT EXISTS(SELECT 1 FROM {table})"):
                return False
        return True

    def wipe(self, keep_settings: bool = False) -> None:
        tables = ["task_tags", "tags", "checklist_items", "focus_sessions", "tasks", "projects",
                  "habit_checks", "habits", "goal_milestones", "goal_entries", "goals", "daily_notes"]
        if not keep_settings:
            tables.append("settings")
        with self.db.transaction():
            for table in tables:
                self.db.execute(f"DELETE FROM {table}")
        self.emit("all")


def _like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
