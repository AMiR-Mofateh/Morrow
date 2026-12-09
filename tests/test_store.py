from datetime import date, datetime, timedelta

import pytest

from morrow.core.store import ValidationError

TODAY = date.today()


def test_create_and_get_task(store):
    pid = store.create_project("Thesis", "#2F62FF")
    tid = store.create_task("  Outline   chapter 3 ", project_id=pid, priority=3, when_date=TODAY,
                            tags=["writing", "@Writing", "deep"])
    task = store.get_task(tid)
    assert task.title == "Outline chapter 3"
    assert task.project_name == "Thesis"
    assert task.priority == 3 and task.when_date == TODAY
    assert task.tags == ["deep", "writing"]


def test_validation(store):
    with pytest.raises(ValidationError):
        store.create_task("   ")
    with pytest.raises(ValidationError):
        store.create_task("x", priority=5)
    with pytest.raises(ValidationError):
        store.create_task("x", project_id=999)
    with pytest.raises(ValidationError):
        store.create_task("x" * 600)
    with pytest.raises(ValidationError):
        store.create_task("x", estimate_min=5000)


def test_lists(store):
    pid = store.create_project("P")
    a = store.create_task("today", when_date=TODAY)
    b = store.create_task("overdue", due_date=TODAY - timedelta(days=2), project_id=pid)
    c = store.create_task("tomorrow", when_date=TODAY + timedelta(days=1))
    d = store.create_task("someday", project_id=pid)
    today_ids = [t.id for t in store.list_today(TODAY)]
    assert today_ids[0] == b  # overdue first
    assert set(today_ids) == {a, b}
    assert [t.id for t in store.list_upcoming(TODAY)] == [c]
    assert {t.id for t in store.list_inbox(TODAY)} == {a, c}
    assert {t.id for t in store.list_project_tasks(pid, TODAY)} == {b, d}
    counts = store.counts(TODAY)
    assert counts["today"] == 2 and counts["overdue"] == 1 and counts["inbox"] == 2
    assert counts["projects"][pid] == 2


def test_archived_project_tasks_hidden_from_today(store):
    pid = store.create_project("Old")
    store.create_task("x", project_id=pid, when_date=TODAY)
    store.update_project(pid, archived=True)
    assert store.list_today(TODAY) == []


def test_complete_and_reopen(store):
    tid = store.create_task("t", when_date=TODAY)
    store.set_task_done(tid, True)
    assert store.get_task(tid).done
    assert store.completed_count_on(TODAY) == 1
    assert [t.id for t in store.list_logbook()] == [tid]
    store.set_task_done(tid, False)
    assert not store.get_task(tid).done
    assert store.completed_count_on(TODAY) == 0


def test_repeating_task_spawns_next_and_undo_removes_it(store):
    tid = store.create_task("Water plants", when_date=TODAY, repeat_rule="weekly", tags=["home"])
    store.add_checklist_item(tid, "Balcony")
    new_id = store.set_task_done(tid, True)
    assert new_id is not None
    nxt = store.get_task(new_id)
    assert nxt.when_date == TODAY + timedelta(days=7)
    assert nxt.tags == ["home"] and not nxt.done
    assert store.list_checklist(new_id)[0].title == "Balcony"
    store.set_task_done(tid, False)
    assert store.get_task(new_id) is None


def test_soft_delete_restore_purge(store, db):
    tid = store.create_task("t", when_date=TODAY)
    store.delete_task(tid)
    assert store.list_today(TODAY) == []
    store.restore_task(tid)
    assert len(store.list_today(TODAY)) == 1
    store.delete_task(tid)
    db.execute("UPDATE tasks SET deleted_at = '2000-01-01T00:00:00' WHERE id = ?", (tid,))
    assert store.purge_deleted() == 1
    assert store.get_task(tid) is None


def test_checklist_counts(store):
    tid = store.create_task("t")
    a = store.add_checklist_item(tid, "a")
    store.add_checklist_item(tid, "b")
    store.update_checklist_item(a, done=True)
    task = store.get_task(tid)
    assert (task.checklist_done, task.checklist_total) == (1, 2)


def test_sessions_and_focus_totals(store):
    pid = store.create_project("P")
    tid = store.create_task("t", project_id=pid)
    day = TODAY - timedelta(days=1)  # always in the past, whatever the time of day
    start = datetime.combine(day, datetime.min.time()) + timedelta(hours=9)
    sid = store.add_session(started_at=start, seconds=1500, task_id=tid)
    store.add_session(started_at=start + timedelta(hours=1), seconds=600, source="manual")
    assert store.focus_seconds_between(day, day) == 2100
    assert store.get_task(tid).focus_seconds == 1500
    sessions = store.list_sessions(day, day)
    assert sessions[-1].project_name == "P"  # project derived from task
    data = store.delete_session(sid)
    assert store.focus_seconds_between(day, day) == 600
    store.restore_session(data)
    assert store.focus_seconds_between(day, day) == 2100
    with pytest.raises(ValidationError):
        store.add_session(started_at=datetime.now() + timedelta(hours=2), seconds=60)
    with pytest.raises(ValidationError):
        store.add_session(started_at=start, seconds=0)


def test_project_delete_keeps_sessions(store):
    pid = store.create_project("P")
    tid = store.create_task("t", project_id=pid)
    start = datetime.now() - timedelta(hours=2)
    store.add_session(started_at=start, seconds=600, task_id=tid)
    store.delete_project(pid)
    assert store.get_task(tid) is None
    assert store.focus_seconds_between(TODAY - timedelta(days=1), TODAY) == 600


def test_habits_checks(store):
    hid = store.create_habit("Read", cadence="daily", weekdays=127)
    assert store.toggle_check(hid, TODAY) is True
    assert TODAY in store.habit_checks(hid)
    assert store.toggle_check(hid, TODAY) is False
    with pytest.raises(ValidationError):
        store.set_check(hid, TODAY + timedelta(days=1), True)
    with pytest.raises(ValidationError):
        store.create_habit("x", weekdays=0)


def test_goals_progress(store):
    g1 = store.create_goal("Milestones", kind="milestones")
    m1 = store.add_milestone(g1, "a")
    store.add_milestone(g1, "b")
    store.set_milestone_done(m1, True)
    assert store.get_goal(g1).progress == 0.5
    g2 = store.create_goal("Books", kind="numeric", target_value=10, unit="books")
    store.add_entry(g2, 3)
    store.add_entry(g2, 2)
    assert store.get_goal(g2).progress == 0.5
    g3 = store.create_goal("Focus", kind="focus", target_value=2, start_date=TODAY - timedelta(days=3))
    pid = store.create_project("P", goal_id=g3)
    store.add_session(started_at=datetime.now() - timedelta(hours=3), seconds=3600, project_id=pid)
    assert store.get_goal(g3).progress == 0.5
    store.set_goal_status(g3, "achieved")
    assert store.get_goal(g3).progress == 1.0
    assert [g.id for g in store.list_goals()] == [g1, g2]
    with pytest.raises(ValidationError):
        store.create_goal("bad", kind="numeric", target_value=0)
    with pytest.raises(ValidationError):
        store.create_goal("bad", target_date=TODAY - timedelta(days=5), start_date=TODAY)


def test_daily_notes(store):
    store.save_note(TODAY, intention="  Ship   it ", top_tasks=[3, 3, 1, 2, 9])
    note = store.get_note(TODAY)
    assert note.intention == "Ship it"
    assert note.top_tasks == [3, 1, 2]
    store.save_note(TODAY, reflection="ok", planned=True)
    note = store.get_note(TODAY)
    assert note.intention == "Ship it" and note.reflection == "ok" and note.planned_at is not None


def test_search_and_tags(store):
    store.create_task("Draft 100% done_plan", tags=["work"])
    store.create_task("Other")
    assert [t.title for t in store.search_tasks("100%")] == ["Draft 100% done_plan"]
    assert [t.title for t in store.search_tasks("@wo")] == ["Draft 100% done_plan"]
    assert store.search_tasks("_") and len(store.search_tasks("_")) == 1
    assert store.all_tags() == ["work"]


def test_notifications_and_batch(store):
    seen = []
    store.subscribe(lambda topics: seen.append(topics))
    store.create_task("a")
    assert "tasks" in seen[-1]
    seen.clear()
    with store.batch():
        store.create_task("b")
        store.create_project("c")
    assert len(seen) == 1 and {"tasks", "projects"} <= seen[0]


def test_batch_rolls_back(store):
    with pytest.raises(RuntimeError):
        with store.batch():
            store.create_task("a")
            raise RuntimeError("boom")
    assert store.is_empty()


def test_wipe(store):
    store.create_task("a")
    store.set_setting("onboarded", True)
    store.wipe()
    assert store.is_empty() and store.get_setting("onboarded") is None
