"""Realistic, deterministic sample data for exploring Morrow."""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta

from .dates import iso, iso_dt
from .store import Store

PROJECTS = [
    ("Thesis", "#2F62FF", "Final-year research on urban mobility."),
    ("Atlas Website", "#2FB5A6", "Client redesign — launch planned for next month."),
    ("Home & Life", "#E8A13A", ""),
    ("Learning Japanese", "#C25CD6", "JLPT N4 by summer."),
]

TASKS = [
    # (title, project index or None, when offset, due offset, priority, done days ago, estimate, tags)
    ("Outline chapter 3: methodology", 0, 0, 2, 3, None, 90, ["writing"]),
    ("Email Dr. Rahimi about survey ethics form", 0, 0, None, 2, None, 15, []),
    ("Clean the survey dataset", 0, 1, 4, 2, None, 120, ["data"]),
    ("Read: Sheller & Urry, The New Mobilities Paradigm", 0, 3, None, 1, None, 60, ["reading"]),
    ("Draft literature review section 2.4", 0, None, 9, 2, None, 120, ["writing"]),
    ("Book a meeting room for committee review", 0, 6, None, 0, None, None, []),
    ("Finalize homepage hero copy", 1, 0, 1, 3, None, 45, ["copy"]),
    ("Review accessibility audit with Sara", 1, -1, None, 2, None, 30, []),
    ("Export icon set for the dev handoff", 1, 2, None, 1, None, 30, ["design"]),
    ("Prepare launch checklist", 1, None, 12, 1, None, None, []),
    ("Pay internet bill", 2, 0, 0, 2, None, 5, ["errands"]),
    ("Renew gym membership", 2, 5, None, 0, None, None, ["errands"]),
    ("Plan weekend hike with Nima", 2, None, None, 0, None, None, []),
    ("Call the dentist", None, 1, None, 1, None, 5, []),
    ("Buy a birthday gift for Maryam", None, 2, 3, 2, None, None, []),
    ("Back up photos to the external drive", None, None, None, 0, None, 20, []),
    ("Genki II: chapter 14 grammar", 3, 0, None, 1, None, 40, ["study"]),
    ("Anki: review 50 cards", 3, 0, None, 0, None, 20, ["study"]),
    ("Shadowing practice — podcast ep. 32", 3, 4, None, 0, None, 30, ["listening"]),
    # done
    ("Submit ethics approval form", 0, None, None, 3, 1, 30, []),
    ("Interview transcription #4", 0, None, None, 2, 2, 90, ["data"]),
    ("Wireframes for the pricing page", 1, None, None, 2, 0, 90, ["design"]),
    ("Kick-off call with Atlas team", 1, None, None, 1, 5, 60, []),
    ("Fix the kitchen faucet", 2, None, None, 1, 3, None, []),
    ("Genki II: chapter 13 review", 3, None, None, 0, 1, 40, ["study"]),
    ("Set up citation manager", 0, None, None, 1, 8, 30, []),
    ("Mood board for brand refresh", 1, None, None, 1, 11, 60, ["design"]),
]

CHECKLISTS = {
    "Outline chapter 3: methodology": [("Research questions recap", True), ("Sampling strategy", True),
                                       ("Data collection instruments", False), ("Limitations", False)],
    "Prepare launch checklist": [("DNS & SSL", False), ("Analytics", False), ("Redirects", False)],
}

HABITS = [
    # name, color, cadence, weekdays mask, weekly target, consistency
    ("Read 20 pages", "#2F62FF", "daily", 127, 3, 0.86),
    ("Workout", "#EE6A4C", "weekly", 127, 3, 0.8),
    ("Meditate 10 minutes", "#2FB5A6", "daily", 127, 3, 0.72),
    ("Japanese practice", "#C25CD6", "daily", 0b0011111, 3, 0.9),
    ("No phone after 11 PM", "#8C93A3", "daily", 127, 3, 0.6),
]


def generate(store: Store, today: date | None = None, weeks: int = 10, seed: int = 7) -> None:
    """Fill an empty database with plausible projects, tasks, sessions, habits and goals."""
    today = today or date.today()
    rng = random.Random(seed)
    now = datetime.now().replace(microsecond=0)
    db = store.db
    with store.batch():
        # goals
        g_thesis = store.create_goal("Submit the thesis draft", kind="milestones",
                                     why="Graduate on time and start the new role in September.",
                                     start_date=today - timedelta(days=60), target_date=today + timedelta(days=75),
                                     color="#2F62FF")
        for title, done in [("Research proposal approved", True), ("Literature review", True),
                            ("Data collection", True), ("Analysis chapter", False),
                            ("Full first draft", False), ("Supervisor feedback round", False)]:
            mid = store.add_milestone(g_thesis, title)
            if done:
                store.set_milestone_done(mid, True)
        g_books = store.create_goal("Read 24 books this year", kind="numeric", target_value=24, unit="books",
                                    why="Read widely outside of work.", start_date=date(today.year, 1, 1),
                                    target_date=date(today.year, 12, 31), color="#E8A13A")
        books_read = max(1, min(23, round(24 * (today.timetuple().tm_yday / 365) * 0.95)))
        for i in range(books_read):
            day = date(today.year, 1, 1) + timedelta(days=int((i + 0.5) * (today.timetuple().tm_yday - 1)
                                                               / books_read))
            store.add_entry(g_books, 1, "", min(day, today))
        g_deep = store.create_goal("150 hours of deep work this quarter", kind="focus", target_value=150,
                                   why="Consistent focused time on what matters most.",
                                   start_date=today - timedelta(days=weeks * 7 - 1),
                                   target_date=today + timedelta(days=21), color="#2FB5A6")

        # projects
        project_ids = []
        for name, color, notes in PROJECTS:
            pid = store.create_project(name, color, notes, goal_id=g_deep if name in ("Thesis", "Atlas Website")
                                       else None)
            project_ids.append(pid)

        # tasks
        task_ids_by_project: dict[int | None, list[int]] = {}
        title_to_id = {}
        for title, pidx, when, due, prio, done_ago, est, tags in TASKS:
            pid = project_ids[pidx] if pidx is not None else None
            tid = store.create_task(
                title, project_id=pid, priority=prio,
                when_date=today + timedelta(days=when) if when is not None else None,
                due_date=today + timedelta(days=due) if due is not None else None,
                estimate_min=est, tags=tags)
            title_to_id[title] = tid
            task_ids_by_project.setdefault(pid, []).append(tid)
            if done_ago is not None:
                completed = now - timedelta(days=done_ago, hours=rng.randint(1, 6))
                db.execute("UPDATE tasks SET done = 1, completed_at = ?, updated_at = ? WHERE id = ?",
                           (iso_dt(completed), iso_dt(completed), tid))
        store.create_task("Water the plants", project_id=project_ids[2], when_date=today, repeat_rule="weekly",
                          tags=["home"])
        store.create_task("Weekly review", when_date=today + timedelta(days=(4 - today.weekday()) % 7),
                          repeat_rule="weekly", priority=1, estimate_min=30)
        for title, items in CHECKLISTS.items():
            tid = title_to_id[title]
            for text, done in items:
                cid = store.add_checklist_item(tid, text)
                if done:
                    store.update_checklist_item(cid, done=True)

        # historic completed tasks for analytics
        filler = ["Reply to supervisor comments", "Code interview batch", "Update reading notes",
                  "Design review", "QA pass on staging", "Groceries", "Kanji drills", "Refactor survey scripts",
                  "Write weekly update", "Sketch section layout"]
        for day_ago in range(1, weeks * 7):
            d = today - timedelta(days=day_ago)
            n = rng.choice([0, 1, 1, 2, 2, 3, 3, 4]) if d.weekday() < 5 else rng.choice([0, 0, 1, 1, 2])
            for _ in range(n):
                pidx = rng.choice([0, 0, 1, 1, 2, 3])
                completed = datetime.combine(d, datetime.min.time()) + timedelta(
                    hours=rng.randint(9, 21), minutes=rng.randint(0, 59))
                ts = iso_dt(completed)
                db.execute(
                    "INSERT INTO tasks(title, project_id, priority, done, completed_at, created_at, updated_at) "
                    "VALUES(?, ?, ?, 1, ?, ?, ?)",
                    (rng.choice(filler), project_ids[pidx], rng.choice([0, 1, 2]), ts,
                     iso_dt(completed - timedelta(days=rng.randint(1, 6))), ts))

        # focus sessions
        weights = [(project_ids[0], 0.45), (project_ids[1], 0.3), (project_ids[3], 0.15), (None, 0.1)]
        for day_ago in range(weeks * 7 - 1, -1, -1):
            d = today - timedelta(days=day_ago)
            weekend = d.weekday() >= 5
            if day_ago == 0:
                n = 2
            else:
                n = rng.choice([0, 1, 1, 2]) if weekend else rng.choice([2, 3, 3, 4, 4, 5, 6])
                if rng.random() < 0.08:
                    n = 0
            slots = sorted(rng.sample([8, 9, 10, 11, 13, 14, 15, 16, 17, 19, 20], k=min(n, 11)))
            for hour in slots:
                if day_ago == 0 and hour >= now.hour - 1:
                    continue
                r = rng.random()
                acc = 0.0
                pid = None
                for cand, w in weights:
                    acc += w
                    if r <= acc:
                        pid = cand
                        break
                tasks = task_ids_by_project.get(pid) or [None]
                tid = rng.choice(tasks) if rng.random() < 0.7 else None
                minutes = rng.choice([25, 25, 25, 30, 45, 50, 50, 60, 75, 90])
                start = datetime.combine(d, datetime.min.time()) + timedelta(hours=hour, minutes=rng.randint(0, 25))
                end = start + timedelta(minutes=minutes)
                db.execute(
                    "INSERT INTO focus_sessions(task_id, project_id, started_at, ended_at, seconds, source, "
                    "created_at) VALUES(?, ?, ?, ?, ?, 'timer', ?)",
                    (tid, pid, iso_dt(start), iso_dt(end), minutes * 60, iso_dt(end)))

        # habits
        for name, color, cadence, mask, target, rate in HABITS:
            hid = store.create_habit(name, color=color, cadence=cadence, weekdays=mask, weekly_target=target,
                                     start_date=today - timedelta(days=weeks * 7 + 10))
            streak_tail = rng.randint(3, 12)
            for day_ago in range(weeks * 7 + 10, 0, -1):
                d = today - timedelta(days=day_ago)
                if cadence == "daily" and not (mask & (1 << d.weekday())):
                    continue
                p = rate if cadence == "daily" else (target / 7) * 1.15
                if day_ago <= streak_tail and cadence == "daily":
                    p = 1.0
                if rng.random() < p:
                    db.execute("INSERT OR IGNORE INTO habit_checks(habit_id, day) VALUES(?, ?)", (hid, iso(d)))
            if name in ("Read 20 pages", "Japanese practice") and (mask & (1 << today.weekday())):
                db.execute("INSERT OR IGNORE INTO habit_checks(habit_id, day) VALUES(?, ?)", (hid, iso(today)))

        # today's plan
        top = [title_to_id["Outline chapter 3: methodology"], title_to_id["Finalize homepage hero copy"],
               title_to_id["Genki II: chapter 14 grammar"]]
        store.save_note(today, intention="Get chapter 3 into a shape I can share.", top_tasks=top, planned=True)
        store.save_note(today - timedelta(days=1), reflection="Good momentum on transcription. "
                        "Afternoon slump after 3 PM — schedule hard work earlier.")
