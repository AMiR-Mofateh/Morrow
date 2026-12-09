"""Capture real screenshots of Morrow (used for the README and for visual review).

Runs the actual application UI with sample data in a temporary data folder.

    .venv\\Scripts\\python.exe scripts\\capture_screenshots.py --out docs\\screenshots
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs" / "screenshots"))
    ap.add_argument("--size", default="1440x900")
    ap.add_argument("--only", default="")
    ap.add_argument("--scale", default="1")
    args = ap.parse_args()
    os.environ["QT_SCALE_FACTOR"] = args.scale
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="morrow-shots-"))

    from morrow import paths
    paths.init_data_dir(tmp)
    from morrow import log as logsetup
    logsetup.setup(paths.logs_dir())

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)

    from morrow.core import sample_data
    from morrow.core.db import open_with_recovery
    from morrow.core.settings import Settings
    from morrow.core.store import Store
    from morrow.ui import icons, theme
    from morrow.ui.context import AppContext
    from morrow.ui.main_window import MainWindow

    qss_dir = paths.cache_dir() / "qss"
    icons.write_stylesheet_assets(qss_dir)
    db, _ = open_with_recovery(paths.db_path(), paths.backups_dir())
    store = Store(db)
    settings = Settings(store)
    settings.set("onboarded", True)
    settings.set("user_name", "Amir")
    settings.set("plan_reminder_hour", -1)
    theme.apply(app, settings["accent"], str(qss_dir))
    ctx = AppContext(db, store, settings)
    sample_data.generate(store)
    # Focus sessions from earlier today (only times already in the past), so Today/Focus look lived-in.
    from datetime import datetime, timedelta
    now = datetime.now()
    day_start = datetime.combine(now.date(), datetime.min.time())
    first_task = store.list_today(ctx.today())[0].id
    for minutes_ago, minutes in ((175, 50), (95, 45), (40, 25)):
        start = now - timedelta(minutes=minutes_ago)
        if start >= day_start:
            store.add_session(started_at=start, seconds=minutes * 60, task_id=first_task)
    window = MainWindow(ctx)
    w, h = (int(x) for x in args.size.split("x"))
    window.resize(w, h)
    window.show()

    def pump(seconds: float = 0.35) -> None:
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            app.processEvents()
            time.sleep(0.01)

    def shot(name: str) -> None:
        if args.only and name not in args.only.split(","):
            return
        pump()
        window.grab().save(str(out / f"{name}.png"))
        print("captured", name)

    pump(0.8)
    shot("today")
    page = window.current_page()
    tasks = page.list.model_.tasks()
    if tasks:
        window.show_task(tasks[1].id if len(tasks) > 1 else tasks[0].id)
        shot("task-details")
        window.close_inspector()
    window.navigate("upcoming")
    shot("upcoming")
    proj = store.list_projects()[0]
    window.navigate(f"project:{proj.id}")
    shot("project")
    window.navigate("focus")
    ctx.timer.set_task(store.list_today(ctx.today())[0].id)
    ctx.timer.start()
    pump(1.2)
    ctx.timer._accum = 14 * 60 + 23  # show a session in progress
    pump(0.3)
    shot("focus")
    ctx.timer.discard()
    window.navigate("habits")
    shot("habits")
    habit = store.list_habits()[0]
    window.show_habit(habit.id)
    shot("habit-details")
    window.close_inspector()
    window.navigate("goals")
    shot("goals")
    goal = store.list_goals()[0]
    window.show_goal(goal.id)
    shot("goal-details")
    window.close_inspector()
    window.navigate("insights")
    pump(1.5)
    shot("insights")
    page = window.current_page()
    page.range.set_value("month", emit=True)
    pump(1.2)
    shot("insights-month")
    window.navigate("settings")
    shot("settings")
    window.navigate("today")
    window.open_palette()
    pump(0.2)
    pal = window.overlay.top()
    pal.edit.setText("chap")
    pump(0.4)
    shot("command-palette")
    window.overlay.close_all()
    window.open_quick_add({"when_date": ctx.today()})
    qa = window.overlay.top()
    qa.edit.setText("Draft the methodology section friday #thesis !high ~1h30m @writing")
    pump(0.4)
    shot("quick-add")
    window.overlay.close_all()
    window.open_plan_tomorrow()
    pump(0.2)
    shot("plan-tomorrow-1")
    m = window.overlay.top()
    m._next()
    shot("plan-tomorrow-2")
    m._next()
    shot("plan-tomorrow-3")
    window.overlay.close_all()
    # onboarding on a clean slate
    store.wipe()
    settings.reload()
    from morrow.ui.onboarding import OnboardingModal
    window.navigate("today")
    window.overlay.open(OnboardingModal(ctx))
    shot("onboarding")
    window.overlay.close_all()
    window.navigate("today")
    shot("today-empty")

    ctx.timer.discard()
    window.tray.hide()
    db.close()
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
