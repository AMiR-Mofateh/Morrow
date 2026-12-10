# Testing report — Morrow 1.0.0

All numbers below were produced on the release build on **Windows-11-10.0.26300-SP0** (Windows 11 Enterprise,
build 26300), Python 3.14.7, Qt 6.12.1, Intel Core i9-14900HX, 16 GB RAM.

## 1. Automated test suite — 75 / 75 passed

`python -m pytest` (≈ 7 s):

| Area | What is verified |
|---|---|
| Natural-language parser (`tests/test_nlp.py`, 27 cases) | Relative and absolute dates, weekday rules, deadlines, projects (fuzzy), tags, priorities, estimates, repeats, *someday*; false positives such as “sat exam”, “Call Tom”, “Fix bug #123” and e-mail addresses are left alone. |
| Store (`tests/test_store.py`) | CRUD and validation, Today/Upcoming/Inbox/Logbook queries, archived projects, completion and reopening, repeating tasks (next occurrence created; removed again on undo), soft delete / restore / purge, checklists, sessions, goals progress for all three kinds, daily notes, search with SQL wildcards, change notifications, atomic batches. |
| Habits & recurrence | Streaks for daily, weekday-only and N-per-week habits (today never breaks a streak), consistency, month-end recurrence anchoring, weekday recurrence. |
| Database & data safety | WAL/foreign keys, backup + restore (with pre-restore safety copy), rejection of invalid/foreign files, **recovery from a corrupted data file** (damaged file kept, newest backup restored), refusal of data from a newer version, backup pruning, settings validation. |
| Analytics | All four ranges on sample data: bucket totals equal session totals, heatmap totals equal session totals, project shares sum to 100 %, highlights produced; empty database handled. |
| Export / import | Full JSON round-trip preserves every table; CSV export; invalid files and files with broken references are rejected **without changing existing data**. |
| Brand mark (`tests/test_brand.py`) | Star at the centre of tomorrow's circle, streak starting exactly at today's edge, crescent tips on both circles, mark inside the canvas at every size, well-formed SVG, icon renders at 16–256 px. |
| End-to-end UI (`tests/test_ui.py`) | Builds the real main window and runs the complete smoke walkthrough below; onboarding on first run; modal stacking and shortcut guarding. |

## 2. End-to-end smoke test of the installed application

`Morrow.exe --data-dir <temp> --smoke-test report.json` drives the real UI of the **installed** build and fails
on any exception anywhere in the interface. Result: **PASS — 16 / 16 steps, 0 errors.**

| Step | Result | Time |
|---|---|---|
| onboarding & sample data | ✅ pass | 207 ms |
| navigate every page | ✅ pass | 608 ms |
| quick add with natural language | ✅ pass | 263 ms |
| task inspector edits | ✅ pass | 227 ms |
| complete, reopen, delete and undo | ✅ pass | 57 ms |
| repeating task creates next occurrence | ✅ pass | 1 ms |
| focus timer start / pause / finish | ✅ pass | 1411 ms |
| habit check-in | ✅ pass | 110 ms |
| goal progress | ✅ pass | 173 ms |
| editors (project, habit, goal, log time) | ✅ pass | 300 ms |
| command palette search | ✅ pass | 210 ms |
| plan tomorrow ritual | ✅ pass | 146 ms |
| insights computed off the UI thread | ✅ pass | 126 ms |
| backup, restore point and export | ✅ pass | 16 ms |
| theme switch | ✅ pass | 807 ms |
| page switching performance | ✅ pass | 410 ms |

The same walkthrough runs as part of `scripts\build.ps1` against the freshly built executable; a failure stops
the build.

## 3. Performance

**Startup (installed build, process launch → window visible):** ≈ 0.3 s warm, 0.7–1.0 s on the very first launch
after installation (Windows Defender scans new files once).

**Large dataset benchmark** (`scripts\benchmark.py`): 20,000 tasks, 60,000 focus sessions,
12,851 habit check-ins, 40 projects — 12.1 MB database.

| Store operation (UI thread) | Median |
|---|---|
| `open_db_with_integrity_check` | 24.37 ms |
| `sidebar_counts` | 3.23 ms |
| `list_today` | 6.16 ms |
| `list_upcoming` | 17.74 ms |
| `list_inbox` | 7.27 ms |
| `list_logbook_300` | 8.75 ms |
| `list_projects` | 14.93 ms |
| `search_tasks` | 2.51 ms |
| `focus_today` | 0.02 ms |
| `checks_400_days` | 3.85 ms |
| `create_task` | 0.88 ms |

- Analytics on a worker thread: week **36 ms** · month **44 ms** · quarter **72 ms** · year **142 ms**. The UI stays interactive meanwhile.
- Window ready: **101 ms**. First opening of each page: today 0 ms · inbox 22 ms · upcoming 40 ms · logbook 18 ms · focus 42 ms · habits 60 ms · goals 4 ms · projects 62 ms · insights 10 ms.
- Refreshing the visible page after an edit: median **70 ms**, worst
  **82 ms**.
- Idle CPU: no timers run unless a focus session is active.

Profiling during development found two avoidable costs, both fixed: application-wide event filters (Escape
handling, popup styling) that ran on every UI event, and the Habits page rebuilding every row on refresh
(now updated in place: 110 ms → 19 ms with 25 habits × 2 years of history).

## 4. Installer, upgrade and uninstall (real system, not a VM)

| Test | Result |
|---|---|
| Silent per-user install (`/VERYSILENT /CURRENTUSER`) | ✅ exit 0; app in `%LOCALAPPDATA%\Programs\Morrow`; Start-menu shortcut; Apps & Features entry with name, version, publisher, icon; license and third-party notices installed |
| Interactive install wizard | ✅ dark branded wizard; “install for me only” recommended (no UAC); cancel leaves nothing behind |
| First launch on the default data folder | ✅ window in ≈ 0.3 s; `%APPDATA%\Morrow\morrow.db` created; onboarding shown; native dark title bar |
| Single instance | ✅ second launch exits in 155 ms and focuses the first; installer-detection mutex present |
| Hard kill during use (simulated crash) | ✅ restarts normally (window in 194 ms); `PRAGMA integrity_check` = ok |
| **Upgrade 1.0.0 → 1.0.1 while Morrow is running** (silent) | ✅ running app closed gracefully via `--quit` (exit 0); files replaced in 2.3 s; version updated to 1.0.1; user data preserved (marker row intact) |
| **Silent uninstall while running** | ✅ app closed gracefully; program files, shortcut, uninstall entry and launch-at-sign-in entry removed; **user data kept** |
| **Interactive uninstall, choosing “Yes, delete my data”** | ✅ confirmation → data prompt (default *No*) → data deleted → success; nothing left behind |

## 5. Visual and interaction review

Every screen was captured from the running application (`scripts\capture_screenshots.py`) and reviewed —
Today, task details, Upcoming, project, Focus (idle/running), Habits (+ details), Goals (+ details), Insights
(week/month), Settings, command palette, quick add, the three steps of *Plan tomorrow*, onboarding and empty
states — and the installed app and installer were captured from the real desktop. Issues found and fixed during
this review included: stylesheet rules overriding the type scale, word-wrapped text clipping in modals and empty
states, truncated project names, menus/popups without native rounded corners and an over-wide goal panel.

## 6. Bugs caught by the tests (all fixed)

1. **Recovery could not set a damaged file aside on Windows** — a failed open leaked an SQLite handle, locking
   the file; recovery would then have overwritten it. Connections are now always closed on failure, and the damaged
   file is never overwritten.
2. **Packaging regression** — excluding `urllib.request` from the build broke `Path.as_uri()` on Python 3.14, which
   disabled background connections (insights, backups) *only in the built exe*. Caught by the smoke test of the
   executable.
3. **Upgrades with Morrow running** needed the user to quit manually; added the `--quit` protocol so the installer
   and uninstaller close it gracefully, saving any focus session in progress.

## 7. Not covered / known limitations of testing

- Tested on Windows 11 (build 26300). Windows 10 (1809+) is supported by design (all Windows 11–only features
  degrade gracefully) but was not run on physical Windows 10 hardware.
- Windows notification toasts and sounds are exercised through their code paths; their on-screen appearance
  depends on Windows notification settings.
- The installer is not code-signed, so SmartScreen will warn on first run (see [PUBLISHING.md](PUBLISHING.md)).
