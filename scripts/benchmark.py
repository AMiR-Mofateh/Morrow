"""Performance benchmark with a large, realistic dataset.

Creates ~20k tasks, ~60k focus sessions and two years of habit history in a
temporary data folder, then measures storage queries, analytics and real UI page
refreshes. Prints a JSON report.

    .venv\\Scripts\\python.exe scripts\\benchmark.py
"""
from __future__ import annotations

import json
import os
import random
import shutil
import statistics
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def timed(fn, repeat: int = 5) -> float:
    samples = []
    for _ in range(repeat):
        t0 = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - t0) * 1000)
    return round(statistics.median(samples), 2)


def populate(store, today: date, n_tasks=20000, n_sessions=60000, n_projects=40, n_habits=25) -> None:
    rng = random.Random(1)
    db = store.db
    ts = datetime.now().replace(microsecond=0).isoformat()
    with db.transaction():
        for i in range(n_projects):
            db.execute("INSERT INTO projects(name, color, sort_order, created_at, updated_at) VALUES(?,?,?,?,?)",
                       (f"Project {i}", "#2F62FF", i, ts, ts))
        rows = []
        for i in range(n_tasks):
            done = rng.random() < 0.75
            d = today - timedelta(days=rng.randint(0, 730))
            when = None if rng.random() < 0.4 else (today + timedelta(days=rng.randint(-10, 30))).isoformat()
            completed = (datetime.combine(d, datetime.min.time()) + timedelta(hours=rng.randint(8, 20))).isoformat() \
                if done else None
            rows.append((f"Task number {i} about {rng.choice(['report', 'design', 'email', 'review', 'plan'])}",
                         rng.randint(1, n_projects) if rng.random() < 0.8 else None, rng.randint(0, 3), when,
                         1 if done else 0, completed, ts, ts))
        db.conn.executemany("INSERT INTO tasks(title, project_id, priority, when_date, done, completed_at, "
                            "created_at, updated_at) VALUES(?,?,?,?,?,?,?,?)", rows)
        rows = []
        for i in range(n_sessions):
            d = today - timedelta(days=rng.randint(0, 730))
            start = datetime.combine(d, datetime.min.time()) + timedelta(hours=rng.randint(6, 22),
                                                                          minutes=rng.randint(0, 59))
            secs = rng.choice([1500, 1800, 2700, 3000, 3600])
            rows.append((rng.randint(1, n_tasks) if rng.random() < 0.6 else None, rng.randint(1, n_projects),
                         start.isoformat(), (start + timedelta(seconds=secs)).isoformat(), secs, ts))
        db.conn.executemany("INSERT INTO focus_sessions(task_id, project_id, started_at, ended_at, seconds, "
                            "created_at) VALUES(?,?,?,?,?,?)", rows)
        for h in range(n_habits):
            db.execute("INSERT INTO habits(name, color, start_date, sort_order, created_at, updated_at) "
                       "VALUES(?,?,?,?,?,?)", (f"Habit {h}", "#2FB5A6", (today - timedelta(days=730)).isoformat(),
                                               h, ts, ts))
            checks = [(h + 1, (today - timedelta(days=k)).isoformat()) for k in range(730) if rng.random() < 0.7]
            db.conn.executemany("INSERT INTO habit_checks(habit_id, day) VALUES(?,?)", checks)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="morrow-bench-"))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from morrow import paths
    paths.init_data_dir(tmp)
    from morrow.core import analytics
    from morrow.core.db import Database, connect
    from morrow.core.store import Store

    today = date.today()
    db = Database(paths.db_path(), paths.backups_dir())
    store = Store(db)
    t0 = time.perf_counter()
    populate(store, today)
    report: dict = {"dataset": {
        "tasks": db.scalar("SELECT COUNT(*) FROM tasks"), "sessions": db.scalar("SELECT COUNT(*) FROM focus_sessions"),
        "habit_checks": db.scalar("SELECT COUNT(*) FROM habit_checks"),
        "projects": db.scalar("SELECT COUNT(*) FROM projects"),
        "db_mb": round(paths.db_path().stat().st_size / 1e6, 1),
        "populate_s": round(time.perf_counter() - t0, 1)}}
    q = {}
    q["open_db_with_integrity_check"] = timed(lambda: Database(paths.db_path(), paths.backups_dir()).quick_check(), 3)
    q["sidebar_counts"] = timed(lambda: store.counts(today))
    q["list_today"] = timed(lambda: store.list_today(today))
    q["list_upcoming"] = timed(lambda: store.list_upcoming(today))
    q["list_inbox"] = timed(lambda: store.list_inbox(today))
    q["list_logbook_300"] = timed(lambda: store.list_logbook(300))
    q["list_projects"] = timed(lambda: store.list_projects())
    q["search_tasks"] = timed(lambda: store.search_tasks("design"))
    q["focus_today"] = timed(lambda: store.focus_seconds_between(today, today))
    q["checks_400_days"] = timed(lambda: store.checks_between(today - timedelta(days=400), today))
    q["create_task"] = timed(lambda: store.create_task("Benchmark task", when_date=today), 20)
    report["store_ms"] = q
    conn = connect(paths.db_path(), readonly=True)
    report["analytics_ms_worker"] = {k: timed(lambda k=k: analytics.compute(conn, k, today), 3) for k in analytics.RANGES}
    conn.close()

    # Real UI page refresh timings with the large dataset
    from PySide6.QtWidgets import QApplication
    app = QApplication(sys.argv[:1])
    from morrow.core.settings import Settings
    from morrow.ui import icons, theme
    from morrow.ui.context import AppContext
    from morrow.ui.main_window import MainWindow
    settings = Settings(store)
    settings.set("onboarded", True)
    icons.write_stylesheet_assets(paths.cache_dir() / "qss")
    theme.apply(app, "electric", str(paths.cache_dir() / "qss"))
    ctx = AppContext(db, store, settings)
    t0 = time.perf_counter()
    win = MainWindow(ctx, None, t0)
    win.resize(1400, 900)
    win.show()
    app.processEvents()
    report["ui_window_ready_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    pages = {}
    for route in ["today", "inbox", "upcoming", "logbook", "focus", "habits", "goals", "projects", "insights"]:
        t1 = time.perf_counter()
        win.navigate(route)
        app.processEvents()
        pages[route] = round((time.perf_counter() - t1) * 1000, 1)
    report["ui_first_open_ms"] = pages
    switches = []
    for _ in range(3):
        for route in ["today", "inbox", "upcoming", "logbook", "habits"]:
            store.emit("tasks", "habits")  # force refreshes, like after an edit
            t1 = time.perf_counter()
            win.navigate(route)
            app.processEvents()
            switches.append((time.perf_counter() - t1) * 1000)
    report["ui_refresh_after_edit_ms"] = {"median": round(statistics.median(switches), 1),
                                          "max": round(max(switches), 1)}
    win._quitting = True
    win.tray.hide()
    win.close()
    db.close()
    shutil.rmtree(tmp, ignore_errors=True)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
