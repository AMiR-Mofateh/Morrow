# Architecture & technical notes

## Technology choices

| Decision | Why |
|---|---|
| **Python 3 + Qt 6 (PySide6 Widgets)** | Qt renders natively in C++ (raster painting, DirectWrite text, per-monitor DPI), so the UI is as fast as a C++ app while the product logic stays small, readable and testable. Widgets (not QML) keep the footprint small: no QML engine, no OpenGL/Direct3D dependency. |
| **Custom-painted UI** | Task rows, charts, rings, toggles, icons and the logo are painted with `QPainter`. Nothing is a bitmap, so everything is crisp at any scaling, and there is no charting/icon library to load. |
| **SQLite (stdlib `sqlite3`)** | Single-file, transactional, crash-safe local storage. WAL journal + `synchronous=NORMAL`, foreign keys on, explicit `BEGIN IMMEDIATE` transactions. |
| **PyInstaller one-folder build** | Fast startup (no unpacking to a temp folder on every launch, unlike one-file builds); Qt DLLs stay replaceable (LGPL). Unused Qt modules, plugins, translations, the 20 MB software-OpenGL fallback and OpenSSL are stripped: **58–63 MB installed, 20 MB installer**. |
| **Inno Setup 6.7** | Mature Windows installer: per-user install without admin, dark wizard matching the brand, in-place upgrades, clean uninstaller. |

## Module map

```
morrow/
  app.py              entry point: arguments, logging, single instance, data recovery, window
  paths.py            %APPDATA%\Morrow (data, backups, logs) and %LOCALAPPDATA%\Morrow\cache
  log.py              rotating log, faulthandler crash log, global exception hook
  core/               — no Qt imports; covered by unit tests —
    db.py             connection setup, schema migrations, backup/restore, integrity check, recovery
    store.py          the data API used by the UI (validation, transactions, change notifications)
    models.py         dataclasses: Project, Task, Habit, Goal, FocusSession, DailyNote …
    nlp.py            natural-language quick-add parser
    recurrence.py     repeating-task rules
    habits.py         streaks and consistency for weekday and N-per-week habits
    analytics.py      insights (buckets, heatmap, project shares, highlights)
    exporter.py       JSON export/import (atomic), CSV export
    sample_data.py    deterministic sample workspace
    settings.py       typed, validated settings with defaults
  ui/
    context.py        AppContext: store, settings, worker pool, toasts/modals, day-change detection
    main_window.py    sidebar + lazily created pages + inspector + overlays + tray + shortcuts
    theme.py icons.py brand.py widgets.py charts.py overlay.py datepicker.py
    tasks_ui.py       task list model / painted delegate / view, quick add, task actions
    focus_timer.py    timer state machine (Pomodoro / Flow), persistence, sleep detection
    inspectors.py     task / habit / goal detail panels
    dialogs.py palette.py ritual.py onboarding.py
    pages/            today, tasks (inbox/upcoming/logbook/project/projects), focus, habits, goals,
                      insights, settings
    smoke.py          built-in end-to-end self test (used for the installed app)
```

## Data model

`projects`, `tasks` (soft-deletable; `when_date` = planned day, `due_date` = deadline; repeat rule + interval),
`checklist_items`, `tags` / `task_tags`, `focus_sessions` (keep `project_id` even if the task is purged),
`habits` / `habit_checks` (one row per habit per day), `goals` / `goal_milestones` / `goal_entries`,
`daily_notes` (intention, reflection, top-three task ids, planned-at) and `settings` (JSON values).
All dates are ISO strings in local time; indexes cover every list and analytics query.

The schema version is stored in `PRAGMA user_version`. Migrations run in a transaction at startup, after an
automatic backup. A data file from a *newer* Morrow is refused instead of being modified.

## Responsiveness

- **Main-thread work is bounded**: list queries and writes are 1–20 ms even with 20 000 tasks and 60 000
  sessions (see [TESTING.md](TESTING.md)).
- **Heavy work runs on worker threads** with their own read-only SQLite connection: insights, exports, backups.
  Results come back through a queued signal; stale results are discarded.
- **Pages are created lazily** and refresh only when visible. Data changes are published as topics
  (`tasks`, `habits`, …); hidden pages just mark themselves dirty. Multiple changes in one event-loop pass are
  coalesced into one refresh.
- **Virtualised lists**: task lists use a model/view with a painted delegate, so only visible rows are drawn.
- **No idle CPU**: the focus timer ticks only while running; there are no polling loops. A single-shot timer
  handles the day change at midnight.
- **No global event filters on the hot path**: Escape handling is installed only while a modal is open; native
  rounded corners are applied when a menu or popup is shown.

## Reliability

- Every write is validated (`ValidationError` messages are shown to the user) and runs in a transaction;
  batched operations (sample data, carry-over, import) are atomic.
- Daily automatic backups (SQLite online-backup API, written to a `.part` file then renamed); safety backups
  before import, restore, migration, erase and deletion of projects/habits/goals.
- Startup integrity check. A damaged data file is moved aside (`morrow.damaged-<time>.db`, never overwritten)
  and the newest valid backup is restored; the user is told what happened.
- Focus-timer state is persisted on every state change, so a session interrupted by a crash or power loss can
  be saved or resumed on the next start. Time the PC spends asleep is not counted.
- Uncaught exceptions are logged (`logs\morrow.log`) and surfaced as a non-blocking message; native crashes are
  captured by `faulthandler` in `logs\crash.log`.
- On Windows sign-out/shutdown and on quit, a running focus session is saved.

## Windows integration

- Dark title bar (DWM immersive dark mode + caption/border colours on Windows 11), native rounded menus.
- AppUserModelID `Morrow.Desktop` shared by the process and the Start-menu shortcut (taskbar grouping,
  notifications).
- Single instance per user and data folder (`QLocalServer`); a second launch focuses the first window.
  A named mutex lets the installer detect a running copy; `Morrow.exe --quit` asks it to save and exit.
- System tray with timer status, quick add and quit; notifications for finished sessions and breaks.
- Launch at sign-in via `HKCU\…\Run` (toggled in Settings, cleaned up by the uninstaller).

## Installer behaviour

| Scenario | Behaviour |
|---|---|
| Install | Per-user into `%LOCALAPPDATA%\Programs\Morrow` (no UAC); "all users" offered as an option. Start-menu shortcut, optional desktop shortcut and launch at sign-in. |
| Upgrade | Same AppId → same folder. A running Morrow is closed via `--quit` (session saved). The old runtime folder is removed before copying, so no stale DLLs remain. Data is untouched; schema migrations run on first start with a backup first. |
| Uninstall | Closes a running Morrow, removes program files, shortcuts, the Run entry and the cache. Asks whether to delete user data — **default No**. Silent uninstalls always keep data. |
