"""Main window: sidebar, pages, inspector, overlays, tray and global shortcuts."""
from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QObject, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QMainWindow, QMenu,
                               QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__, paths
from ..core import db as dbmod
from ..core import exporter, sample_data
from ..core.dates import format_clock, format_duration
from . import icons, overlay, theme, winapi
from .focus_timer import FocusTimer
from .sidebar import Sidebar
from .widgets import Menu

log = logging.getLogger(__name__)


class InspectorHost(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Inspector")
        self.setFixedWidth(392)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self.current: QWidget | None = None
        self.hide()

    def show_widget(self, w: QWidget) -> None:
        if self.current is not None:
            self.current.setParent(None)
            self.current.deleteLater()
        self.current = w
        self._lay.addWidget(w)
        self.show()

    def close_current(self) -> None:
        if self.current is not None:
            self.current.setParent(None)
            self.current.deleteLater()
            self.current = None
        self.hide()


class MainWindow(QMainWindow):
    ROUTES = ["today", "inbox", "upcoming", "logbook", "focus", "habits", "goals", "insights"]

    def __init__(self, ctx, recovery_message: str | None = None, startup_t0: float | None = None):
        super().__init__()
        self.ctx = ctx
        ctx.window = self
        self._startup_t0 = startup_t0
        self.startup_ms: float | None = None
        self._recovery_message = recovery_message
        self._quitting = False
        self._styled = False
        self.timer = FocusTimer(ctx)
        ctx.timer = self.timer
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon(str(paths.assets_dir() / "morrow.ico")))
        self.setMinimumSize(960, 620)
        self.resize(1320, 840)

        root = QWidget()
        root.setObjectName("Root")
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.sidebar = Sidebar(ctx)
        self.sidebar.navigate.connect(self.navigate)
        lay.addWidget(self.sidebar)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack, 1)
        self.inspector = InspectorHost()
        lay.addWidget(self.inspector)
        self.setCentralWidget(root)

        self.overlay = overlay.OverlayHost(self)
        self.toasts = overlay.ToastHost(self)

        self.pages: dict[str, QWidget] = {}
        self.current_route = ""
        self._setup_tray()
        self._setup_shortcuts()
        self.timer.tick.connect(self._on_timer_tick)
        self.timer.changed.connect(self._on_timer_tick)
        ctx.dataChanged.connect(self._on_data)
        self._restore_geometry()
        self.navigate("today")
        # Housekeeping runs even when Morrow starts hidden in the tray (launch at sign-in).
        QTimer.singleShot(4000, self._maintenance)
        app = QApplication.instance()
        app.commitDataRequest.connect(self._session_ending)
        app.aboutToQuit.connect(self._about_to_quit)

    # ================================================================== lifecycle
    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        if not self._styled:
            self._styled = True
            winapi.style_title_bar(int(self.winId()), "#0A0A0C", theme.BORDER)
            QTimer.singleShot(0, self._after_first_show)

    def paintEvent(self, event):  # noqa: N802
        super().paintEvent(event)

    def _after_first_show(self) -> None:
        if self._startup_t0 is not None and self.startup_ms is None:
            self.startup_ms = (time.perf_counter() - self._startup_t0) * 1000
            self.shown_epoch = time.time()
            log.info("Window ready in %.0f ms", self.startup_ms)
        if self._recovery_message:
            overlay.info(self.overlay, "Your data was recovered", self._recovery_message)
        if not self.ctx.settings["onboarded"]:
            if self.ctx.store.is_empty():
                from .onboarding import OnboardingModal
                self.overlay.open(OnboardingModal(self.ctx))
            else:
                self.ctx.settings.set("onboarded", True, notify=False)
        else:
            self._offer_timer_recovery()

    def _offer_timer_recovery(self) -> None:
        data = self.timer.pending_recovery()
        if data:
            from .dialogs import TimerRecoveryModal
            self.overlay.open(TimerRecoveryModal(self.ctx, data))

    def _maintenance(self) -> None:
        """Deferred housekeeping so startup stays fast."""
        try:
            purged = self.ctx.store.purge_deleted(30)
            if purged:
                log.info("Purged %d deleted tasks", purged)
        except Exception:
            log.exception("Purge failed")
        s = self.ctx.settings
        if not s["auto_backup"]:
            return
        last = s["last_backup_at"]
        due = True
        if last:
            try:
                due = (datetime.now() - datetime.fromisoformat(last)).total_seconds() > 20 * 3600
            except ValueError:
                due = True
        if due and not self.ctx.store.is_empty():
            self._run_backup("auto", quiet=True)

    def _run_backup(self, reason: str, quiet: bool = False) -> None:
        db = self.ctx.db
        keep = self.ctx.settings["backup_keep"]

        def work():
            path = dbmod.backup_copy(db.path, db.backups_dir, reason)
            dbmod.prune_backups(db.backups_dir, keep)
            return path

        def done(path):
            self.ctx.settings.set("last_backup_at", datetime.now().replace(microsecond=0).isoformat())
            if not quiet:
                self.ctx.toast("Backup saved.", "Show", lambda: winapi.reveal_in_explorer(path))

        def failed(exc):
            log.error("Backup failed: %s", exc)
            if not quiet:
                self.ctx.toast(f"Backup failed: {exc}")

        self.ctx.run_async(work, done, failed)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self._quitting:
            event.accept()
            return
        self._save_geometry()
        if self.ctx.settings["close_to_tray"] and QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
            if not self.ctx.store.get_setting("tray_hint_shown"):
                self.ctx.store.set_setting("tray_hint_shown", True, notify=False)
                self.tray.showMessage("Morrow is still running",
                                      "Timers and reminders keep working. Quit from the tray icon menu.",
                                      self.windowIcon(), 5000)
            return
        event.ignore()
        self.quit_app()

    def _session_ending(self, manager=None) -> None:
        """Windows is signing out or shutting down: save state and let the session end."""
        if self._quitting:
            return
        log.info("Session ending; saving state")
        self._quitting = True
        try:
            self._save_geometry()
            self.timer.shutdown()
        except Exception:
            log.exception("Error while saving state at session end")

    def _about_to_quit(self) -> None:
        try:
            if self.timer.is_active:
                self.timer.shutdown()
        except Exception:
            log.exception("Error while saving the timer on quit")

    def quit_app(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        try:
            self._save_geometry()
            self.timer.shutdown()
        except Exception:
            log.exception("Error while shutting down")
        self.tray.hide()
        self.overlay.close_all()
        QApplication.instance().quit()

    def bring_to_front(self) -> None:
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def changeEvent(self, event):  # noqa: N802
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.ctx.check_day()
        super().changeEvent(event)

    def _save_geometry(self) -> None:
        try:
            geo = bytes(self.saveGeometry().toBase64()).decode("ascii")
            self.ctx.settings.set("window_geometry", geo, notify=False)
        except Exception:
            log.exception("Could not save window geometry")

    def _restore_geometry(self) -> None:
        geo = self.ctx.settings["window_geometry"]
        if geo:
            try:
                self.restoreGeometry(QByteArray.fromBase64(geo.encode("ascii")))
            except Exception:
                log.warning("Ignoring invalid window geometry")

    # ================================================================== navigation
    def _create_page(self, route: str) -> QWidget:
        from .pages import focus, goals, habits, insights, settings, tasks, today
        factory = {
            "today": today.TodayPage, "inbox": tasks.InboxPage, "upcoming": tasks.UpcomingPage,
            "logbook": tasks.LogbookPage, "project": tasks.ProjectPage, "projects": tasks.ProjectsPage,
            "focus": focus.FocusPage, "habits": habits.HabitsPage, "goals": goals.GoalsPage,
            "insights": insights.InsightsPage, "settings": settings.SettingsPage,
        }[route]
        page = factory(self.ctx)
        self.stack.addWidget(page)
        self.pages[route] = page
        return page

    def page(self, route: str):
        base = route.split(":")[0]
        return self.pages.get(base) or self._create_page(base)

    def navigate(self, route: str) -> None:
        base, _, arg = route.partition(":")
        if base not in ("today", "inbox", "upcoming", "logbook", "project", "projects", "focus", "habits",
                        "goals", "insights", "settings"):
            return
        page = self.page(base)
        if base == "project":
            try:
                page.set_project(int(arg))
            except ValueError:
                return
        if self.inspector.isVisible() and route != self.current_route:
            self.close_inspector()
        self.stack.setCurrentWidget(page)
        self.current_route = route
        self.sidebar.set_active(route)
        if self.isVisible():
            QTimer.singleShot(0, page.setFocus)

    def current_page(self):
        return self.stack.currentWidget()

    # ================================================================== inspector
    def inspector_visible(self) -> bool:
        return self.inspector.isVisible()

    def close_inspector(self) -> None:
        self.inspector.close_current()

    def close_inspector_for(self, kind: str, item_id: int) -> None:
        cur = self.inspector.current
        if cur is not None and getattr(cur, "kind", "") == kind and getattr(cur, "item_id", None) == item_id:
            self.close_inspector()

    def show_task(self, task_id: int) -> None:
        from .inspectors import TaskInspector
        task = self.ctx.store.get_task(task_id)
        if task is None or task.deleted:
            self.ctx.toast("That task no longer exists.")
            return
        page = self.current_page()
        lst = getattr(page, "list", None)
        if lst is None or not hasattr(lst, "select_task") or not lst.select_task(task_id):
            if task.done:
                home = "logbook"
            elif task.project_id:
                home = f"project:{task.project_id}"
            else:
                home = "inbox"
            self.navigate(home)
            page = self.current_page()
            lst = getattr(page, "list", None)
            if lst is not None and hasattr(lst, "select_task"):
                page._refresh_if_dirty()
                lst.select_task(task_id)
        cur = self.inspector.current
        if cur is not None and getattr(cur, "kind", "") == "task" and cur.item_id == task_id:
            self.inspector.show()
            return
        self.inspector.show_widget(TaskInspector(self.ctx, task_id))

    def show_habit(self, habit_id: int) -> None:
        from .inspectors import HabitInspector
        if self.current_route != "habits":
            self.navigate("habits")
        self.inspector.show_widget(HabitInspector(self.ctx, habit_id))

    def show_goal(self, goal_id: int) -> None:
        from .inspectors import GoalInspector
        if self.current_route != "goals":
            self.navigate("goals")
        self.inspector.show_widget(GoalInspector(self.ctx, goal_id))

    # ================================================================== modals
    def _modal_ok(self) -> bool:
        if self.overlay.is_active():
            return False
        self.bring_to_front()
        return True

    def open_palette(self) -> None:
        if not self._modal_ok():
            return
        from .palette import CommandPalette
        self.overlay.open(CommandPalette(self.ctx, self._commands()))

    def open_quick_add(self, defaults: dict | None = None) -> None:
        if not self._modal_ok():
            return
        from .dialogs import QuickAddModal
        if defaults is None:
            page = self.current_page()
            defaults = page.defaults() if hasattr(page, "defaults") else {}
            if self.current_route == "today":
                defaults = {"when_date": self.ctx.today()}
        self.overlay.open(QuickAddModal(self.ctx, defaults))

    def open_plan_tomorrow(self) -> None:
        if not self._modal_ok():
            return
        from .ritual import PlanTomorrowModal
        self.overlay.open(PlanTomorrowModal(self.ctx))

    def open_project_editor(self, project_id: int | None = None, assign_task: int | None = None) -> None:
        if not self._modal_ok():
            return
        from .dialogs import ProjectEditor
        self.overlay.open(ProjectEditor(self.ctx, project_id, assign_task))

    def open_habit_editor(self, habit_id: int | None = None) -> None:
        if not self._modal_ok():
            return
        from .dialogs import HabitEditor
        self.overlay.open(HabitEditor(self.ctx, habit_id))

    def open_goal_editor(self, goal_id: int | None = None) -> None:
        if not self._modal_ok():
            return
        from .dialogs import GoalEditor
        self.overlay.open(GoalEditor(self.ctx, goal_id))

    def open_log_time(self) -> None:
        if not self._modal_ok():
            return
        from .dialogs import LogTimeModal
        self.overlay.open(LogTimeModal(self.ctx))

    def open_shortcuts(self) -> None:
        if not self._modal_ok():
            return
        from .dialogs import ShortcutsModal
        self.overlay.open(ShortcutsModal(self.ctx))

    def open_restore(self) -> None:
        if not self._modal_ok():
            return
        from .dialogs import RestoreModal
        self.overlay.open(RestoreModal(self.ctx))

    def open_erase(self) -> None:
        if not self._modal_ok():
            return
        from .dialogs import EraseModal
        self.overlay.open(EraseModal(self.ctx))

    # ================================================================== destructive actions
    def archive_project(self, pid: int) -> None:
        p = self.ctx.store.get_project(pid)
        if p is None:
            return
        self.ctx.store.update_project(pid, archived=True)
        if self.current_route == f"project:{pid}":
            self.navigate("projects")
        self.ctx.toast(f"Archived “{p.name}”", "Undo", lambda: self.ctx.store.update_project(pid, archived=False))

    def delete_project(self, pid: int) -> None:
        p = self.ctx.store.get_project(pid)
        if p is None:
            return
        n = p.open_count + p.done_count

        def do():
            self._safety_backup("pre-delete")
            self.ctx.store.delete_project(pid)
            if self.current_route == f"project:{pid}":
                self.navigate("today")
            self.ctx.toast(f"Deleted “{p.name}”")

        self.ctx.confirm(f"Delete “{p.name}”?",
                         f"Its {n} task{'s' if n != 1 else ''} will be deleted too. Focus history is kept. "
                         "Tip: archive the project instead to keep everything.", "Delete project", on_ok=do,
                         force=True)

    def delete_habit(self, hid: int) -> None:
        h = self.ctx.store.get_habit(hid)
        if h is None:
            return

        def do():
            self._safety_backup("pre-delete")
            self.ctx.store.delete_habit(hid)
            self.close_inspector_for("habit", hid)
            self.ctx.toast(f"Deleted “{h.name}”")

        self.ctx.confirm(f"Delete “{h.name}”?", "Its streak and check-in history will be deleted. Archive it "
                         "instead to keep the history.", "Delete habit", on_ok=do, force=True)

    def delete_goal(self, gid: int) -> None:
        g = self.ctx.store.get_goal(gid)
        if g is None:
            return

        def do():
            self._safety_backup("pre-delete")
            self.ctx.store.delete_goal(gid)
            self.close_inspector_for("goal", gid)
            self.ctx.toast(f"Deleted “{g.title}”")

        self.ctx.confirm(f"Delete “{g.title}”?", "Milestones and progress entries will be deleted. Linked "
                         "projects are kept.", "Delete goal", on_ok=do, force=True)

    def _safety_backup(self, reason: str) -> None:
        try:
            self.ctx.db.backup(reason=reason)
        except Exception:
            log.exception("Safety backup failed")

    # ================================================================== data operations
    def backup_now(self) -> None:
        self._run_backup("manual")

    def restore_backup(self, path: Path) -> None:
        def do():
            try:
                self.timer.discard()
                self.close_inspector()
                self.ctx.db.restore(path)
            except Exception as exc:
                log.exception("Restore failed")
                overlay.info(self.overlay, "Couldn't restore", str(exc))
                return
            self._reload_everything()
            self.ctx.toast("Backup restored.")

        self.ctx.confirm("Restore this backup?", "Your current data will be replaced. A backup of it is made first, "
                         "so you can switch back.", "Restore", on_ok=do, danger=False, force=True)

    def export_json(self) -> None:
        default = str(Path.home() / "Documents" / f"Morrow-{datetime.now():%Y-%m-%d}.json")
        path, _ = QFileDialog.getSaveFileName(self, "Export Morrow data", default, "Morrow export (*.json)")
        if not path:
            return
        target = Path(path)

        def work(conn):
            return exporter.export_json(conn, target, __version__)

        self.ctx.run_with_connection(
            work, lambda counts: self.ctx.toast(f"Exported to {target.name}", "Show",
                                                lambda: winapi.reveal_in_explorer(target)),
            lambda e: self.ctx.toast(f"Export failed: {e}"))

    def export_csv(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder for the CSV files",
                                                  str(Path.home() / "Documents"))
        if not folder:
            return
        target = Path(folder)
        self.ctx.run_with_connection(
            lambda conn: exporter.export_csv(conn, target),
            lambda files: self.ctx.toast(f"Exported {len(files)} CSV files", "Show",
                                         lambda: winapi.reveal_in_explorer(files[0])),
            lambda e: self.ctx.toast(f"Export failed: {e}"))

    def import_json(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import Morrow data", str(Path.home() / "Documents"),
                                              "Morrow export (*.json)")
        if not path:
            return
        source = Path(path)
        try:
            payload = exporter.read_export(source)
        except exporter.ImportError_ as exc:
            overlay.info(self.overlay, "Can't import this file", str(exc))
            return
        n_tasks = len(payload["data"].get("tasks", []))

        def do():
            try:
                self.timer.discard()
                self.close_inspector()
                self.ctx.db.backup(reason="pre-import")
                exporter.import_json(self.ctx.db, source)
            except Exception as exc:
                log.exception("Import failed")
                overlay.info(self.overlay, "Import failed", f"{exc}\n\nNothing was changed.")
                return
            self._reload_everything()
            self.ctx.toast("Import complete.")

        self.ctx.confirm("Replace your data with this export?",
                         f"The file contains {n_tasks} task{'s' if n_tasks != 1 else ''} "
                         f"(exported {payload.get('exported_at', 'unknown')[:10]}). Your current data is backed up "
                         "first.", "Import", on_ok=do, danger=False, force=True)

    def load_sample_data(self, from_onboarding: bool = False) -> None:
        if not self.ctx.store.is_empty():
            self.ctx.toast("Sample data can only be loaded into an empty Morrow.")
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            sample_data.generate(self.ctx.store, self.ctx.today())
            self.ctx.settings.set("sample_data", True)
            self.ctx.settings.set("onboarded", True)
        finally:
            QApplication.restoreOverrideCursor()
        self.navigate("today")
        self.ctx.toast("Sample data loaded — have a look around.")

    def clear_sample_data(self) -> None:
        def do():
            self.timer.discard()
            self.close_inspector()
            self.ctx.store.wipe(keep_settings=True)
            self.ctx.settings.set("sample_data", False)
            self.navigate("today")
            self.ctx.toast("Sample data cleared. This is your fresh start.")

        self.ctx.confirm("Clear the sample data?", "All example projects, tasks, habits, goals and history are "
                         "removed so you can start fresh. Anything you added yourself is removed as well.",
                         "Clear sample data", on_ok=do, force=True)

    def erase_all(self) -> None:
        try:
            self.timer.discard()
            self.close_inspector()
            self.ctx.db.backup(reason="pre-erase")
            self.ctx.store.wipe(keep_settings=False)
        except Exception as exc:
            log.exception("Erase failed")
            overlay.info(self.overlay, "Couldn't erase data", str(exc))
            return
        self._reload_everything()
        from .onboarding import OnboardingModal
        self.overlay.open(OnboardingModal(self.ctx))

    def after_onboarding(self, sample: bool) -> None:
        self.navigate("today")
        page = self.current_page()
        QTimer.singleShot(50, page.focus_primary)

    def _reload_everything(self) -> None:
        self.ctx.settings.reload()
        self.apply_theme()
        self.ctx.store.emit("all")
        self.navigate("today")

    # ================================================================== appearance
    def set_accent(self, key: str) -> None:
        self.ctx.settings.set("accent", key)
        self.apply_theme()

    def apply_theme(self) -> None:
        theme.set_reduce_motion(self.ctx.settings["reduce_motion"])
        icons.clear_cache()
        theme.apply(QApplication.instance(), self.ctx.settings["accent"], str(paths.cache_dir() / "qss"))
        # Rebuild pages so painted accents and inline styles pick up the new colour.
        current = self.current_route or "today"
        for page in list(self.pages.values()):
            self.stack.removeWidget(page)
            page.deleteLater()
        self.pages.clear()
        self.close_inspector()
        self.sidebar.update()
        for b in self.sidebar.findChildren(QWidget):
            b.update()
        self.navigate(current)

    # ================================================================== tray & notifications
    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray.setToolTip(APP_NAME)
        menu = Menu()
        menu.addAction("Open Morrow").triggered.connect(self.bring_to_front)
        menu.addSeparator()
        self.tray_focus = menu.addAction("Start focus")
        self.tray_focus.triggered.connect(self._tray_focus)
        menu.addAction("Quick add task…").triggered.connect(lambda: self.open_quick_add())
        menu.addSeparator()
        menu.addAction("Quit Morrow").triggered.connect(self.quit_app)
        self._tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def _tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            if self.isVisible() and self.isActiveWindow():
                self.hide()
            else:
                self.bring_to_front()

    def _tray_focus(self) -> None:
        if self.timer.is_active:
            self.timer.toggle()
        else:
            self.timer.start()
            self.bring_to_front()
            self.navigate("focus")

    def show_notification(self, title: str, message: str) -> None:
        if self.tray.isVisible():
            self.tray.showMessage(title, message, self.windowIcon(), 6000)

    def _on_timer_tick(self) -> None:
        t = self.timer
        self.sidebar.mini.sync()
        if t.is_active:
            clock = format_clock(t.display_seconds())
            label = "Paused" if t.state == "paused" else t.phase_label()
            self.setWindowTitle(f"{clock} · {label} — {APP_NAME}")
            self.tray.setToolTip(f"{APP_NAME} — {label} {clock}" + (f"\n{t.task_title}" if t.task_title else ""))
            self.tray_focus.setText("Pause focus" if t.state == "running" else "Resume focus")
        else:
            self.setWindowTitle(APP_NAME)
            self.tray.setToolTip(APP_NAME)
            self.tray_focus.setText("Start focus")

    def _on_data(self, topics) -> None:
        if "settings" in topics or "all" in topics:
            self.timer.refresh_durations()

    # ================================================================== shortcuts & commands
    def _setup_shortcuts(self) -> None:
        def sc(keys: str, fn) -> None:
            s = QShortcut(QKeySequence(keys), self)
            s.setContext(Qt.ShortcutContext.WindowShortcut)
            s.activated.connect(lambda: None if self.overlay.is_active() else fn())

        sc("Ctrl+K", self.open_palette)
        sc("Ctrl+F", self.open_palette)
        sc("Ctrl+N", lambda: self.open_quick_add())
        sc("Ctrl+Shift+N", lambda: self.open_project_editor())
        sc("Ctrl+Shift+F", self._toggle_focus)
        sc("Ctrl+,", lambda: self.navigate("settings"))
        sc("F1", self.open_shortcuts)
        sc("Ctrl+Q", self.quit_app)
        for i, route in enumerate(self.ROUTES, start=1):
            sc(f"Ctrl+{i}", lambda r=route: self.navigate(r))
        esc = QShortcut(QKeySequence("Escape"), self)
        esc.activated.connect(lambda: None if self.overlay.is_active() else self.close_inspector())

    def _toggle_focus(self) -> None:
        if self.timer.is_active:
            self.timer.toggle()
        else:
            page = self.current_page()
            task = page.list.current_task() if hasattr(page, "list") and hasattr(page.list, "current_task") else None
            if task is not None and not task.done:
                self.timer.set_task(task.id)
            self.timer.start()
            self.ctx.toast("Focus started" + (f" on “{task.title}”" if task is not None and not task.done else "")
                           + ". Ctrl+Shift+F to pause.")

    def _commands(self):
        from .palette import PaletteItem
        t = self.timer
        cmds = [
            PaletteItem("New task", lambda: self.open_quick_add(), "plus", hint="Ctrl N", keywords="add create todo"),
            PaletteItem("New project", lambda: self.open_project_editor(), "folder", hint="Ctrl Shift N",
                        keywords="add create"),
            PaletteItem("New habit", lambda: self.open_habit_editor(), "habits", keywords="add create routine"),
            PaletteItem("New goal", lambda: self.open_goal_editor(), "goals", keywords="add create objective"),
            PaletteItem(("Pause focus" if t.state == "running" else "Resume focus") if t.is_active else "Start focus",
                        self._toggle_focus, "pause" if t.state == "running" else "play", hint="Ctrl Shift F",
                        keywords="timer pomodoro"),
            PaletteItem("Log focus time", self.open_log_time, "clock", keywords="manual session add time"),
            PaletteItem("Plan tomorrow", self.open_plan_tomorrow, "moon", keywords="review evening ritual shutdown"),
        ]
        names = {"today": ("Today", "Ctrl 1"), "inbox": ("Inbox", "Ctrl 2"), "upcoming": ("Upcoming", "Ctrl 3"),
                 "logbook": ("Logbook", "Ctrl 4"), "focus": ("Focus", "Ctrl 5"), "habits": ("Habits", "Ctrl 6"),
                 "goals": ("Goals", "Ctrl 7"), "insights": ("Insights", "Ctrl 8"), "projects": ("Projects", ""),
                 "settings": ("Settings", "Ctrl ,")}
        for route, (name, hint) in names.items():
            cmds.append(PaletteItem(f"Go to {name}", lambda r=route: self.navigate(r),
                                    route if route not in ("projects",) else "layers", hint=hint, kind="Navigate"))
        cmds += [
            PaletteItem("Back up now", self.backup_now, "download", keywords="backup save copy"),
            PaletteItem("Restore from backup", self.open_restore, "history", keywords="backup restore"),
            PaletteItem("Export data (JSON)", self.export_json, "download", keywords="export save"),
            PaletteItem("Export to CSV", self.export_csv, "download", keywords="export excel spreadsheet"),
            PaletteItem("Keyboard shortcuts", self.open_shortcuts, "keyboard", hint="F1", keywords="help keys"),
        ]
        return cmds
