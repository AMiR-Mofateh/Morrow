<p align="center">
  <img src="branding/png/lockup-2x.png" alt="Morrow" width="340">
</p>

<p align="center">
  <b>Plan today. Shape tomorrow.</b><br>
  A calm, fast, offline-first productivity app for Windows — tasks, focus sessions, habits, goals and honest
  insights in one place.
</p>

<p align="center">
  <img src="docs/screenshots/today.png" alt="Morrow — Today" width="920">
</p>

---

## Why Morrow

Most productivity tools are either a to-do list or a dashboard. Morrow is built around a simple daily rhythm:

1. **Morning** — open *Today*: your intention, your three starred priorities, what's due and the habits to keep.
2. **During the day** — *focus* on one task at a time. Morrow records what you worked on and for how long.
3. **Evening** — *Plan tomorrow* in two minutes: review the day, carry unfinished work forward, pick tomorrow's
   top three. Tomorrow starts already decided.

Everything lives on your computer. No account, no cloud, no telemetry.

## Highlights

| | |
|---|---|
| **Today** | Greeting, daily intention, overdue and scheduled tasks, starred priorities, focus progress, habits due today and the week at a glance. |
| **Smart quick add** | Type `Draft proposal friday #Atlas !high ~1h @writing` — Morrow understands dates, deadlines, projects, tags, priority, estimates and repeats, and shows you what it understood before you press Enter. |
| **Tasks & projects** | Inbox, Upcoming (grouped by day), Logbook, projects with progress and notes, checklists, tags, deadlines, estimates and repeating tasks. Deletions are undoable. |
| **Focus** | Pomodoro (countdown with breaks) or Flow (count-up) sessions linked to a task. Sounds, Windows notifications, a mini timer in the sidebar, manual time logging, sleep detection and recovery of a session interrupted by a crash. |
| **Habits** | Daily habits on chosen weekdays, or *N times per week*. Streaks that don't break on unscheduled days, 30-day consistency and a six-month history. |
| **Goals** | Measure by milestones, a number (books read, km run) or focus hours from linked projects. Morrow shows whether you're ahead of, on or behind pace. |
| **Insights** | Focus trend with your daily goal line, focus by project, a weekday × hour heatmap of when you focus best, tasks completed, habit consistency and plain-language highlights. |
| **Plan tomorrow** | A three-step evening ritual: review today → carry over → shape tomorrow (intention + top three). |
| **Keyboard first** | `Ctrl+K` command palette searches everything and runs any command. Every page has shortcuts. |
| **Data safety** | SQLite with write-ahead logging, daily automatic backups, one-click restore, JSON/CSV export, JSON import, automatic recovery from a damaged data file. |

## Screenshots

| | |
|---|---|
| ![Focus](docs/screenshots/focus.png) | ![Task details](docs/screenshots/task-details.png) |
| **Focus** — one task, one session | **Task details** — everything editable in place |
| ![Insights](docs/screenshots/insights-month.png) | ![Habits](docs/screenshots/habits.png) |
| **Insights** — trends, patterns, highlights | **Habits** — streaks and consistency |
| ![Goals](docs/screenshots/goal-details.png) | ![Upcoming](docs/screenshots/upcoming.png) |
| **Goals** — pace-aware progress | **Upcoming** — the next two weeks |
| ![Command palette](docs/screenshots/command-palette.png) | ![Quick add](docs/screenshots/quick-add.png) |
| **Command palette** — `Ctrl+K` | **Quick add** — natural language with live preview |
| ![Plan tomorrow](docs/screenshots/plan-tomorrow-3.png) | ![Welcome](docs/screenshots/first-run.png) |
| **Plan tomorrow** — the evening ritual | **First run** — the installed app on Windows 11 |

## Install

1. Download **`Morrow-Setup-1.0.0.exe`** (from the repository's Releases page once published).
2. Run it. Morrow installs **for your user only by default — no administrator rights needed** — into
   `%LOCALAPPDATA%\Programs\Morrow`, and adds a Start-menu shortcut. Optional: desktop shortcut, launch at sign-in.
3. On first launch, choose **Get started** or **Explore with sample data**.

> **Windows SmartScreen.** Until the installer is code-signed, Windows may show *"Windows protected your PC"*.
> Choose **More info → Run anyway**. See [Publishing](docs/PUBLISHING.md) for signing.

**Requirements:** Windows 10 (1809 or later) or Windows 11, 64-bit. About 65 MB of disk space.

**Updating:** run a newer installer. It closes a running Morrow gracefully (a focus session in progress is saved),
replaces the program files and keeps all your data.

**Uninstalling:** *Settings → Apps → Morrow → Uninstall*. You'll be asked whether to keep your data
(the default) or delete it.

## Using Morrow

### Quick add syntax

Works in every "Add a task" field, in quick add (`Ctrl+N`) and from the command palette. Turn it off in
*Settings → General → Smart quick add*.

| Type | Example | Result |
|---|---|---|
| Date | `today`, `tomorrow`, `friday`, `on mon`, `next week`, `this weekend`, `in 3 days`, `dec 24`, `2027-01-15` | Scheduled for that day |
| Deadline | `due friday`, `by dec 20`, `deadline next week` | Due date (shown in amber, red when overdue) |
| Project | `#thesis` (case and spaces ignored, prefixes work) | Moved into the project |
| Tag | `@writing` | Tagged |
| Priority | `!high` `!med` `!low`, `!!!` `!!`, `p1`–`p3` | Priority (colour of the check circle) |
| Estimate | `~25m`, `~1h30m`, `~1.5h` | Time estimate |
| Repeat | `every day`, `every weekday`, `every monday`, `every 2 weeks`, `monthly`, `yearly` | Repeating task |
| Someday | `someday` | No date |

Bare abbreviations like `sat` or names like `Tom` are deliberately *not* treated as dates.

### Keyboard shortcuts

| Anywhere | | Task lists | |
|---|---|---|---|
| `Ctrl+K` | Search & commands | `↑` `↓` | Move selection |
| `Ctrl+N` | New task | `Enter` | Open details |
| `Ctrl+Shift+N` | New project | `Space` | Complete |
| `Ctrl+Shift+F` | Start / pause focus | `T` / `M` / `S` | Today / tomorrow (**M**orrow) / someday |
| `Ctrl+1`…`Ctrl+8` | Today, Inbox, Upcoming, Logbook, Focus, Habits, Goals, Insights | `0`–`3` | Priority |
| `Ctrl+,` | Settings | `F` | Focus on task |
| `F1` | Shortcut list | `Delete` | Delete (undo available) |
| `Esc` | Close dialog or panel | | |

### Your data

- Stored in `%APPDATA%\Morrow` (`morrow.db`, `backups\`, `logs\`). *Settings → Data & backups → Open folder*.
- A backup is made automatically once a day (the last 14 are kept), before every import, restore, migration and
  deletion of a project, habit or goal.
- *Restore…* lists every backup; restoring first backs up your current data, so it can be undone.
- *Export JSON* is a complete copy you can import on another computer; *Export CSV* opens in Excel or Sheets.
- If the data file is ever damaged, Morrow sets it aside and restores the newest good backup automatically.

## Build from source

Requirements: Windows 10/11, Python 3.11+ (developed with 3.14), Git, and Inno Setup 6.6+ for the installer.

```powershell
git clone https://github.com/AMiR-Mofateh/Morrow.git
cd Morrow
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt

# run from source
.venv\Scripts\python run_morrow.py

# run the tests (core + end-to-end UI)
.venv\Scripts\python -m pytest

# build everything: tests -> brand assets -> app (PyInstaller) -> smoke test of the exe -> installer
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

Outputs: `dist\Morrow\Morrow.exe` (the app) and `dist\installer\Morrow-Setup-<version>.exe` (+ SHA-256).

Useful flags: `--data-dir <folder>` (use a separate data folder), `--minimized` (start in the tray),
`--smoke-test report.json` (automated end-to-end self-test; requires `--data-dir`), `--quit` (ask a running
Morrow to save and exit — used by the installer).

## Project layout

```
morrow/            application package
  core/            storage, scheduling, analytics — pure Python, no Qt (fully unit-tested)
  ui/              Qt interface: theme, icons, widgets, pages, inspectors, dialogs, timer, tray
  assets/          app icon, logo, notification sounds
branding/          logo geometry exports (SVG/PNG/ICO), installer art, concept exploration
installer/         Inno Setup script
packaging/         PyInstaller spec
scripts/           build, benchmark, screenshot capture, sound generation
tests/             pytest suite (core logic, database, recovery, import/export, end-to-end UI)
docs/              architecture, testing report, branding, publishing, screenshots
```

## Documentation

- [Architecture & technical notes](docs/ARCHITECTURE.md)
- [Testing report](docs/TESTING.md)
- [Brand guide](docs/BRANDING.md)
- [Publishing checklist](docs/PUBLISHING.md)
- [Changelog](CHANGELOG.md) · [Third-party notices](THIRD-PARTY-NOTICES.md)

## Credits

**Created by Amir Mohammad Mofateh.**

Built with [Qt for Python (PySide6)](https://doc.qt.io/qtforpython-6/) and SQLite. Copyright © 2026
Amir Mohammad Mofateh — all rights reserved; see [LICENSE](LICENSE).
