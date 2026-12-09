import json
import sqlite3
from datetime import date

import pytest

from morrow.core import analytics, exporter, sample_data
from morrow.core.db import (SCHEMA_VERSION, Database, DatabaseError, list_backups, open_with_recovery,
                            prune_backups, validate_backup)
from morrow.core.settings import Settings
from morrow.core.store import Store


def test_schema_created(db):
    assert db.user_version == SCHEMA_VERSION
    assert db.quick_check()
    assert db.scalar("PRAGMA journal_mode") == "wal"
    assert db.scalar("PRAGMA foreign_keys") == 1


def test_backup_and_restore(tmp_path, store, db):
    store.create_task("before backup")
    backup = db.backup(reason="manual")
    assert validate_backup(backup) == SCHEMA_VERSION
    store.create_task("after backup")
    db.restore(backup)
    titles = [t.title for t in store.search_tasks("backup")]
    assert titles == ["before backup"]
    # a pre-restore safety copy is kept
    assert any("pre-restore" in p.name for p in list_backups(db.backups_dir))


def test_validate_backup_rejects_garbage(tmp_path):
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not a database at all" * 100)
    with pytest.raises(DatabaseError):
        validate_backup(bad)
    other = tmp_path / "other.db"
    conn = sqlite3.connect(other)
    conn.execute("CREATE TABLE x(a)")
    conn.close()
    with pytest.raises(DatabaseError):
        validate_backup(other)


def test_recovery_restores_latest_backup(tmp_path):
    path = tmp_path / "morrow.db"
    backups = tmp_path / "backups"
    db = Database(path, backups)
    Store(db).create_task("precious")
    db.backup(reason="auto")
    db.close()
    for suffix in ("-wal", "-shm"):
        p = path.with_name(path.name + suffix)
        if p.exists():
            p.unlink()
    path.write_bytes(b"\x00garbage" * 4096)
    db2, message = open_with_recovery(path, backups)
    assert message and "restored" in message
    assert [t.title for t in Store(db2).search_tasks("precious")] == ["precious"]
    assert any(p.name.startswith("morrow.damaged-") for p in tmp_path.iterdir())
    db2.close()


def test_recovery_without_backup_starts_fresh(tmp_path):
    path = tmp_path / "morrow.db"
    path.write_bytes(b"garbage" * 1000)
    db, message = open_with_recovery(path, tmp_path / "backups")
    assert message and "started fresh" in message
    assert Store(db).is_empty()
    db.close()


def test_newer_schema_is_refused(tmp_path):
    path = tmp_path / "morrow.db"
    db = Database(path)
    db.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    db.close()
    with pytest.raises(DatabaseError):
        open_with_recovery(path, tmp_path / "backups")


def test_prune_backups(tmp_path, db):
    for _ in range(6):
        db.backup(reason="auto")
    prune_backups(db.backups_dir, keep=3)
    assert len([p for p in list_backups(db.backups_dir) if "-auto" in p.name]) == 3


def test_settings_validation(store):
    s = Settings(store)
    assert s["focus_minutes"] == 25
    s.set("focus_minutes", 50)
    assert Settings(store)["focus_minutes"] == 50
    with pytest.raises(ValueError):
        s.set("focus_minutes", 0)
    store.set_setting("week_start", 3)  # corrupt value in storage
    assert Settings(store)["week_start"] == 0


def test_sample_data_and_analytics(store, db):
    today = date.today()
    sample_data.generate(store, today)
    assert not store.is_empty()
    assert len(store.list_today(today)) >= 5
    for key in analytics.RANGES:
        ins = analytics.compute(db.conn, key, today, 0, 240)
        assert ins.buckets and ins.total_focus > 0
        assert sum(b.focus_seconds for b in ins.buckets) == ins.total_focus
        assert sum(sum(r) for r in ins.heatmap) == ins.total_focus
        assert ins.highlights
        assert ins.habits and ins.habit_overall is not None
        assert abs(sum(p.share for p in ins.by_project) - 1.0) < 1e-6


def test_analytics_empty(db):
    ins = analytics.compute(db.conn, "month", date.today())
    assert ins.total_focus == 0 and not ins.has_data and ins.highlights == []
    assert len(ins.buckets) == 30


def test_export_import_roundtrip(tmp_path, store, db):
    sample_data.generate(store, date.today())
    before = {t: db.scalar(f"SELECT COUNT(*) FROM {t}") for t in exporter.TABLES if t != "settings"}
    out = tmp_path / "export.json"
    exporter.export_json(db.conn, out, "1.0.0")
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["format"] == "morrow-export"
    store.wipe()
    exporter.import_json(db, out)
    after = {t: db.scalar(f"SELECT COUNT(*) FROM {t}") for t in exporter.TABLES if t != "settings"}
    assert before == after
    csvs = exporter.export_csv(db.conn, tmp_path / "csv")
    assert len(csvs) == 3 and all(p.stat().st_size > 0 for p in csvs)


def test_import_rejects_bad_files_atomically(tmp_path, store, db):
    store.create_task("keep me")
    bad = tmp_path / "bad.json"
    bad.write_text('{"format": "something-else"}', encoding="utf-8")
    with pytest.raises(exporter.ImportError_):
        exporter.import_json(db, bad)
    broken = tmp_path / "broken.json"
    broken.write_text(json.dumps({"format": "morrow-export", "format_version": 1, "data": {
        "tasks": [{"id": 1, "title": "x", "project_id": 99, "created_at": "2026-01-01T00:00:00",
                   "updated_at": "2026-01-01T00:00:00"}]}}), encoding="utf-8")
    with pytest.raises(exporter.ImportError_):
        exporter.import_json(db, broken)
    assert [t.title for t in store.search_tasks("keep")] == ["keep me"]
