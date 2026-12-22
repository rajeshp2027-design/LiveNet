"""Database operations: tables, insert, filters, pagination, settings, pruning."""
import sqlite3

from database import database as db


def test_tables_created(db_path):
    conn = sqlite3.connect(db_path)
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert {"traffic_readings", "settings"} <= names


def test_default_threshold_and_update(db_path):
    assert db.get_threshold(db_path) == 80.0
    db.set_threshold(db_path, 65.5)
    assert db.get_threshold(db_path) == 65.5
    db.init_db(db_path, 80.0)               # re-init must not overwrite the saved value
    assert db.get_threshold(db_path) == 65.5


def test_insert_and_latest(db_path):
    assert db.get_latest_reading(db_path) is None
    r = db.insert_reading(db_path, 42.5, "Normal", simulated=True)
    assert r["traffic_mbps"] == 42.5 and r["simulated"] is True
    assert r["timestamp"].endswith("Z")
    assert db.get_latest_reading(db_path)["id"] == r["id"]
    assert db.count_readings(db_path) == 1


def test_filters_pagination_sort(seeded):
    path = seeded.config["DATABASE_PATH"]
    items, total = db.get_history(path, 1, 2)
    assert total == 5 and len(items) == 2
    assert items[0]["traffic_mbps"] == 120.0            # newest first
    items, total = db.get_history(path, 1, 10, {"status": "High Traffic"})
    assert total == 2
    items, total = db.get_history(path, 1, 10, {"start": "2026-10-24T10:00:04", "end": "2026-10-24T10:00:06"})
    assert total == 2
    items, _ = db.get_history(path, 1, 1, sort="traffic_desc")
    assert items[0]["traffic_mbps"] == 120.0
    _, total = db.get_history(path, 1, 10, {"search": "95.5"})
    assert total == 1


def test_sql_injection_text_is_just_text(seeded):
    path = seeded.config["DATABASE_PATH"]
    _, total = db.get_history(path, 1, 10, {"search": "'; DROP TABLE traffic_readings; --"})
    assert total == 0
    assert db.count_readings(path) == 5               # table still intact


def test_like_wildcards_are_escaped(seeded):
    path = seeded.config["DATABASE_PATH"]
    _, total = db.get_history(path, 1, 10, {"search": "%"})
    assert total == 0


def test_prune_and_clear(db_path):
    for i in range(10):
        db.insert_reading(db_path, float(i + 1), "Normal")
    db.prune_readings(db_path, 4)
    assert db.count_readings(db_path) == 4
    assert [r["traffic_mbps"] for r in db.fetch_recent(db_path, 10)] == [7.0, 8.0, 9.0, 10.0]
    db.clear_readings(db_path)
    assert db.count_readings(db_path) == 0
