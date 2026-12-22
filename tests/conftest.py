import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import create_app  # noqa: E402
from database import database as db  # noqa: E402


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "test.db")
    db.init_db(path, 80.0)
    return path


@pytest.fixture
def app(tmp_path):
    return create_app({
        "TESTING": True,
        "DATABASE_PATH": str(tmp_path / "api.db"),
        "START_SIMULATOR": False,   # no background thread in tests
        "ADMIN_TOKEN": None,
    })


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def seeded(app):
    """App with 5 known readings. Threshold is 80, so exactly 2 are High Traffic."""
    path = app.config["DATABASE_PATH"]
    sample = [
        ("2026-10-24T10:00:00", 20.0, "Normal"),
        ("2026-10-24T10:00:02", 40.0, "Normal"),
        ("2026-10-24T10:00:04", 95.5, "High Traffic"),
        ("2026-10-24T10:00:06", 60.0, "Normal"),
        ("2026-10-24T10:00:08", 120.0, "High Traffic"),
    ]
    for ts, value, status in sample:
        db.insert_reading(path, value, status, True, timestamp=ts)
    return app
