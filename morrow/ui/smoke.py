"""End-to-end self test of the real UI (``Morrow.exe --data-dir X --smoke-test report.json``).

Drives the actual windows and widgets through the main workflows, measures timings
and records any exception raised anywhere in the UI. Refuses to run against the
default data folder so it can never touch a user's real data.
"""
from __future__ import annotations

import json
import platform
import sys
import tempfile
import time
import traceback
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import qVersion
from PySide6.QtWidgets import QApplication

from .. import __version__, paths


class SmokeFailure(AssertionError):
    pass


def _pump(seconds: float = 0.05) -> None:
    app = QApplication.instance()
    end = time.perf_counter() + seconds
    while True:
        app.processEvents()
        if time.perf_counter() >= end:
            break
        time.sleep(0.005)


def _check(cond, message: str) -> None:
    if not cond:
        raise SmokeFailure(message)


def execute(window) -> dict:
    ctx = window.ctx
    store = ctx.store
    report: dict = {"ok": True, "steps": [], "errors": [], "version": __version__,
                    "python": sys.version.split()[0], "qt": qVersion(), "frozen": paths.is_frozen(),
                    "platform": platform.platform(), "data_dir": str(paths.data_dir())}
    errors: list[str] = []
    previous_hook = sys.excepthook

    def hook(exc_type, exc, tb):
        errors.append("".join(traceback.format_exception(exc_type, exc, tb))[-2000:])
        previous_hook(exc_type, exc, tb)

    sys.excepthook = hook

    def step(name: str):
        def deco(fn):
            t0 = time.perf_counter()
            before = len(errors)
            try:
                detail = fn()
                ok = len(errors) == before
                if not ok:
                    detail = errors[-1].splitlines()[-1]
            except Exception as exc:  # noqa: BLE001 - recorded in the report
                ok = False
                detail = f"{type(exc).__name__}: {exc}"
                errors.append(traceback.format_exc()[-2000:])
            report["steps"].append({"name": name, "ok": ok, "ms": round((time.perf_counter() - t0) * 1000, 1),
                                    "detail": detail})
            if not ok:
                report["ok"] = False
            return fn
        return deco

    today = ctx.today()
    tomorrow = today + timedelta(days=1)
    _pump(0.3)
    report["startup_ms"] = round(window.startup_ms or 0, 1)
    report["window_shown_epoch"] = getattr(window, "shown_epoch", None)

    @step("onboarding & sample data")
    def _():
        top = window.overlay.top()
        if top is not None and type(top).__name__ == "OnboardingModal":
            top._sample()
        elif store.is_empty():
            window.load_sample_data()
        _pump(0.2)
        _check(not store.is_empty(), "sample data was not created")
        _check(len(store.list_projects()) >= 3, "expected sample projects")
        return f"{len(store.list_projects())} projects, {len(store.list_habits())} habits"

    timings = {}

    @step("navigate every page")
    def _():
        for route in ["today", "inbox", "upcoming", "logbook", "focus", "habits", "goals", "insights",
                      "projects", "settings"]:
            t0 = time.perf_counter()
            window.navigate(route)
            _pump(0.02)
            timings[route] = round((time.perf_counter() - t0) * 1000, 1)
            _check(window.current_route == route, f"navigation to {route} failed")
        for p in store.list_projects():
            window.navigate(f"project:{p.id}")
            _pump(0.02)
        report["page_ms"] = timings
        return timings

    state: dict = {}

    @step("quick add with natural language")
    def _():
        window.navigate("today")
        window.open_quick_add()
        modal = window.overlay.top()
        _check(modal is not None and type(modal).__name__ == "QuickAddModal", "quick add did not open")
        modal.edit.setText("Smoke test task tomorrow #thesis !high ~30m @smoke")
        _pump(0.15)
        modal._submit()
        _pump(0.1)
        found = [t for t in store.search_tasks("Smoke test task") if not t.done]
        _check(found, "task was not created")
        t = found[0]
        _check(t.when_date == tomorrow, f"when_date {t.when_date} != tomorrow")
        _check(t.project_name == "Thesis", f"project {t.project_name}")
        _check(t.priority == 3 and t.estimate_min == 30 and t.tags == ["smoke"], "parsed fields wrong")
        state["task"] = t.id
        return f"task {t.id}"

    @step("task inspector edits")
    def _():
        tid = state["task"]
        window.show_task(tid)
        _pump(0.1)
        insp = window.inspector.current
        _check(insp is not None and insp.kind == "task" and insp.item_id == tid, "inspector not showing task")
        store.add_checklist_item(tid, "First step")
        store.update_task(tid, due_date=today + timedelta(days=3), notes="Notes from the smoke test")
        _pump(0.1)
        t = store.get_task(tid)
        _check(t.checklist_total == 1 and t.due_date == today + timedelta(days=3), "edits not saved")
        window.close_inspector()
        return "ok"

    @step("complete, reopen, delete and undo")
    def _():
        tid = state["task"]
        window.navigate("today")
        lst = window.current_page().list
        lst.actions.set_done(tid, True)
        _check(store.get_task(tid).done, "not completed")
        lst.actions.set_done(tid, False)
        _check(not store.get_task(tid).done, "not reopened")
        lst.actions.delete(tid)
        _check(store.get_task(tid).deleted, "not deleted")
        store.restore_task(tid)
        _check(not store.get_task(tid).deleted, "undo failed")
        _pump(0.05)
        return "ok"

    @step("repeating task creates next occurrence")
    def _():
        tid = store.create_task("Smoke repeat", when_date=today, repeat_rule="daily")
        spawned = store.set_task_done(tid, True, today)
        nxt = store.get_task(spawned)
        _check(nxt is not None and nxt.when_date == tomorrow, "next occurrence wrong")
        return f"next on {nxt.when_date}"

    @step("focus timer start / pause / finish")
    def _():
        timer = ctx.timer
        before = len(store.list_sessions(today - timedelta(days=1), today))
        window.navigate("focus")
        timer.discard()
        timer.set_phase("focus")
        timer.start(state["task"])
        _pump(1.3)
        _check(timer.state == "running" and timer.elapsed() >= 1.0, "timer not running")
        timer.pause()
        _check(timer.state == "paused", "pause failed")
        timer.resume()
        timer._accum = 125
        sid = timer.finish()
        _pump(0.1)
        after = len(store.list_sessions(today - timedelta(days=1), today))
        _check(sid is not None and after == before + 1, "session not saved")
        timer.discard()
        return f"session {sid}"

    @step("habit check-in")
    def _():
        window.navigate("habits")
        h = store.list_habits()[0]
        was = today in store.habit_checks(h.id)
        store.toggle_check(h.id, today)
        _check((today in store.habit_checks(h.id)) != was, "toggle failed")
        store.toggle_check(h.id, today)
        window.show_habit(h.id)
        _pump(0.1)
        window.close_inspector()
        return "ok"

    @step("goal progress")
    def _():
        gid = store.create_goal("Smoke goal", kind="numeric", target_value=4, unit="things")
        window.show_goal(gid)
        _pump(0.1)
        store.add_entry(gid, 1)
        _pump(0.05)
        g = store.get_goal(gid)
        _check(abs(g.progress - 0.25) < 1e-9, f"progress {g.progress}")
        window.close_inspector()
        return "25%"

    @step("editors (project, habit, goal, log time)")
    def _():
        from .dialogs import GoalEditor, HabitEditor, LogTimeModal, ProjectEditor
        window.open_project_editor()
        m = window.overlay.top()
        _check(isinstance(m, ProjectEditor), "project editor did not open")
        m.name.setText("Smoke project")
        m._save()
        _pump(0.1)
        _check(any(p.name == "Smoke project" for p in store.list_projects()), "project not created")
        window.open_habit_editor()
        m = window.overlay.top()
        _check(isinstance(m, HabitEditor), "habit editor did not open")
        m.name.setText("Smoke habit")
        m._save()
        _check(any(h.name == "Smoke habit" for h in store.list_habits()), "habit not created")
        window.open_goal_editor()
        m = window.overlay.top()
        _check(isinstance(m, GoalEditor), "goal editor did not open")
        m.title_edit.setText("Smoke milestone goal")
        m._save()
        _pump(0.1)
        _check(any(g.title == "Smoke milestone goal" for g in store.list_goals()), "goal not created")
        window.close_inspector()
        window.open_log_time()
        m = window.overlay.top()
        _check(isinstance(m, LogTimeModal), "log time did not open")
        m.day.value = today - timedelta(days=1)
        m._save()
        _pump(0.05)
        window.overlay.close_all()
        return "ok"

    @step("command palette search")
    def _():
        window.open_palette()
        m = window.overlay.top()
        _check(m is not None and type(m).__name__ == "CommandPalette", "palette did not open")
        m.edit.setText("smoke")
        _pump(0.2)
        n = m.list.count()
        _check(n > 0, "no palette results")
        window.overlay.close_all()
        return f"{n} results"

    @step("plan tomorrow ritual")
    def _():
        window.open_plan_tomorrow()
        m = window.overlay.top()
        _check(m is not None and type(m).__name__ == "PlanTomorrowModal", "ritual did not open")
        m._next()
        m._next()
        m.intention.setText("Smoke intention")
        m._finish()
        _pump(0.1)
        note = store.get_note(tomorrow)
        _check(note.planned_at is not None and note.intention == "Smoke intention", "plan not saved")
        return "ok"

    @step("insights computed off the UI thread")
    def _():
        window.navigate("insights")
        page = window.current_page()
        results = {}
        for key in ("week", "month", "quarter", "year"):
            page.last_compute_ms = 0.0
            page.range.set_value(key, emit=True)
            deadline = time.perf_counter() + 15
            while page.last_compute_ms == 0.0 and time.perf_counter() < deadline:
                _pump(0.02)
            _check(page.last_compute_ms > 0, f"insights {key} did not finish")
            results[key] = round(page.last_compute_ms, 1)
        report["insights_ms"] = results
        return results

    @step("backup, restore point and export")
    def _():
        from ..core import db as dbmod, exporter
        path = dbmod.backup_copy(ctx.db.path, ctx.db.backups_dir, "manual")
        dbmod.validate_backup(path)
        out = Path(tempfile.mkdtemp(prefix="morrow-smoke-")) / "export.json"
        exporter.export_json(ctx.db.conn, out, __version__)
        _check(out.stat().st_size > 1000, "export too small")
        return path.name

    @step("theme switch")
    def _():
        window.set_accent("azure")
        _pump(0.1)
        window.set_accent("electric")
        _pump(0.1)
        return "ok"

    @step("page switching performance")
    def _():
        worst = 0.0
        for _ in range(3):
            for route in ["today", "inbox", "upcoming", "logbook", "habits", "goals", "focus"]:
                t0 = time.perf_counter()
                window.navigate(route)
                _pump(0.0)
                worst = max(worst, (time.perf_counter() - t0) * 1000)
        report["worst_switch_ms"] = round(worst, 1)
        _check(worst < 400, f"slow page switch: {worst:.0f} ms")
        return f"worst {worst:.0f} ms"

    window.navigate("today")
    sys.excepthook = previous_hook
    report["errors"] = errors
    if errors:
        report["ok"] = False
    return report


def run(window, report_path: str) -> None:
    app = QApplication.instance()
    if paths.data_dir() == paths.default_data_dir().resolve():
        Path(report_path).write_text(json.dumps({"ok": False, "errors": [
            "Refusing to run the smoke test on the default data folder. Pass --data-dir."]}, indent=2),
            encoding="utf-8")
        app.exit(3)
        return
    try:
        report = execute(window)
    except Exception:  # noqa: BLE001
        report = {"ok": False, "errors": [traceback.format_exc()]}
    Path(report_path).write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    window.ctx.timer.discard()
    window._quitting = True
    window.tray.hide()
    window.overlay.close_all()
    app.exit(0 if report.get("ok") else 1)
