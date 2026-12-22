"""SQLite storage for LiveNet. All queries are parameterized.

Timestamps are stored as UTC text in the form ``YYYY-MM-DDTHH:MM:SS`` which
sorts correctly as plain text. The API adds a trailing ``Z`` when returning
them so browsers know they are UTC.
"""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

STATUS_NORMAL = "Normal"
STATUS_HIGH = "High Traffic"

SCHEMA = """
CREATE TABLE IF NOT EXISTS traffic_readings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp    TEXT    NOT NULL,
    traffic_mbps REAL    NOT NULL,
    status       TEXT    NOT NULL CHECK (status IN ('Normal', 'High Traffic')),
    is_simulated INTEGER NOT NULL DEFAULT 1 CHECK (is_simulated IN (0, 1))
);
CREATE INDEX IF NOT EXISTS idx_readings_timestamp ON traffic_readings (timestamp);

CREATE TABLE IF NOT EXISTS settings (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

# Whitelist: user input only picks a key, never becomes SQL text.
SORT_OPTIONS = {
    "time_desc": "timestamp DESC, id DESC",
    "time_asc": "timestamp ASC, id ASC",
    "traffic_desc": "traffic_mbps DESC, id DESC",
}


def utc_now_text():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


@contextmanager
def get_connection(db_path):
    """Open a connection, commit on success, roll back on error, always close."""
    conn = sqlite3.connect(db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path, default_threshold=80.0):
    """Create tables if missing and store the default threshold once."""
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA)
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
            ("threshold_mbps", str(float(default_threshold)), utc_now_text()),
        )


def _row_to_dict(row):
    return {
        "id": row["id"],
        "timestamp": row["timestamp"] + "Z",
        "traffic_mbps": row["traffic_mbps"],
        "status": row["status"],
        "simulated": bool(row["is_simulated"]),
    }


# ---------------------------------------------------------------- settings
def get_setting(db_path, key, default=None):
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(db_path, key, value):
    with get_connection(db_path) as conn:
        conn.execute(
            "INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
            "updated_at = excluded.updated_at",
            (key, str(value), utc_now_text()),
        )


def get_threshold(db_path, default=80.0):
    raw = get_setting(db_path, "threshold_mbps")
    try:
        return float(raw)
    except (TypeError, ValueError):
        return float(default)


def set_threshold(db_path, value):
    set_setting(db_path, "threshold_mbps", float(value))


# ---------------------------------------------------------------- readings
def insert_reading(db_path, traffic_mbps, status, simulated=True, timestamp=None):
    """Store one reading and return it as a dict."""
    ts = timestamp or utc_now_text()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO traffic_readings (timestamp, traffic_mbps, status, is_simulated) "
            "VALUES (?, ?, ?, ?)",
            (ts, float(traffic_mbps), status, 1 if simulated else 0),
        )
        row = conn.execute(
            "SELECT * FROM traffic_readings WHERE id = ?", (cur.lastrowid,)
        ).fetchone()
    return _row_to_dict(row)


def count_readings(db_path):
    with get_connection(db_path) as conn:
        return conn.execute("SELECT COUNT(*) AS n FROM traffic_readings").fetchone()["n"]


def prune_readings(db_path, keep):
    """Delete the oldest readings so that at most ``keep`` remain."""
    with get_connection(db_path) as conn:
        conn.execute(
            "DELETE FROM traffic_readings WHERE id NOT IN "
            "(SELECT id FROM traffic_readings ORDER BY id DESC LIMIT ?)",
            (int(keep),),
        )


def clear_readings(db_path):
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM traffic_readings")


def get_latest_reading(db_path):
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM traffic_readings ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return _row_to_dict(row) if row else None


def fetch_recent(db_path, limit):
    """Newest ``limit`` readings, returned oldest-first (good for charts)."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM traffic_readings ORDER BY id DESC LIMIT ?", (int(limit),)
        ).fetchall()
    return [_row_to_dict(r) for r in reversed(rows)]


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_where(filters):
    """Return (where_sql, params) from validated filters. Values are bound, never inlined."""
    clauses, params = [], []
    filters = filters or {}
    if filters.get("status"):
        clauses.append("status = ?")
        params.append(filters["status"])
    if filters.get("start"):
        clauses.append("timestamp >= ?")
        params.append(filters["start"])
    if filters.get("end"):
        clauses.append("timestamp <= ?")
        params.append(filters["end"])
    if filters.get("search"):
        like = "%" + _escape_like(filters["search"]) + "%"
        clauses.append(
            "(timestamp LIKE ? ESCAPE '\\' OR CAST(traffic_mbps AS TEXT) LIKE ? ESCAPE '\\')"
        )
        params.extend([like, like])
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


def get_history(db_path, page=1, per_page=25, filters=None, sort="time_desc"):
    """Return (items, total_matching) for one page of history."""
    order_by = SORT_OPTIONS.get(sort, SORT_OPTIONS["time_desc"])
    where, params = _build_where(filters)
    with get_connection(db_path) as conn:
        total = conn.execute(
            "SELECT COUNT(*) AS n FROM traffic_readings" + where, params
        ).fetchone()["n"]
        rows = conn.execute(
            "SELECT * FROM traffic_readings" + where
            + " ORDER BY " + order_by + " LIMIT ? OFFSET ?",
            params + [int(per_page), (int(page) - 1) * int(per_page)],
        ).fetchall()
    return [_row_to_dict(r) for r in rows], total


def fetch_filtered(db_path, filters=None, limit=100_000, sort="time_asc"):
    """All matching readings (up to ``limit``) for export and reports."""
    order_by = SORT_OPTIONS.get(sort, SORT_OPTIONS["time_asc"])
    where, params = _build_where(filters)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM traffic_readings" + where + " ORDER BY " + order_by + " LIMIT ?",
            params + [int(limit)],
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


if __name__ == "__main__":
    # Run with:  python -m database.database
    from config import Config

    init_db(Config.DATABASE_PATH, Config.DEFAULT_THRESHOLD_MBPS)
    print("Database ready at", Config.DATABASE_PATH)
