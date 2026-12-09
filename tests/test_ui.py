"""End-to-end UI test: builds the real main window (offscreen) and runs the smoke walkthrough."""
import time

import pytest


@pytest.fixture
def window(qapp, tmp_path):
    from morrow import paths
    paths.init_data_dir(tmp_path / "data")
    from morrow.core.db import open_with_recovery
    from morrow.core.settings import Settings
    from morrow.core.store import Store
    from morrow.ui import icons, theme
    from morrow.ui.context import AppContext
    from morrow.ui.main_window import MainWindow

    qss = paths.cache_dir() / "qss"
    icons.write_stylesheet_assets(qss)
    db, message = open_with_recovery(paths.db_path(), paths.backups_dir())
    assert message is None
    store = Store(db)
    settings = Settings(store)
    theme.apply(qapp, settings["accent"], str(qss))
    ctx = AppContext(db, store, settings)
    win = MainWindow(ctx, None, time.perf_counter())
    win.resize(1280, 800)
    win.show()
    yield win
    ctx.timer.discard()
    win._quitting = True
    win.tray.hide()
    win.overlay.close_all()
    win.close()
    db.close()


def test_smoke_walkthrough(window):
    from morrow.ui import smoke
    report = smoke.execute(window)
    failed = [s for s in report["steps"] if not s["ok"]]
    assert report["ok"], (failed, report["errors"][:2])
    assert report["worst_switch_ms"] < 400


def test_onboarding_shown_on_first_run(window, qapp):
    qapp.processEvents()
    top = window.overlay.top()
    assert top is not None and type(top).__name__ == "OnboardingModal"


def test_escape_closes_modal_and_shortcuts_are_guarded(window, qapp):
    window.overlay.close_all()
    window.open_shortcuts()
    assert window.overlay.is_active()
    # opening another modal while one is open is ignored
    window.open_palette()
    assert type(window.overlay.top()).__name__ == "ShortcutsModal"
    window.overlay.top().reject()
    qapp.processEvents()
    assert not window.overlay.is_active()
