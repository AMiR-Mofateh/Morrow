import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from morrow.core.db import Database  # noqa: E402
from morrow.core.store import Store  # noqa: E402


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "morrow.db", tmp_path / "backups")
    yield database
    database.close()


@pytest.fixture
def store(db):
    return Store(db)
