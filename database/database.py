"""PostgreSQL storage for LiveNet using Supabase."""

import os
import psycopg2

from contextlib import contextmanager
from datetime import datetime, timezone
from psycopg2.extras import RealDictCursor

STATUS_NORMAL = "Normal"
STATUS_HIGH = "High Traffic"

SORT_OPTIONS = {
    "time_desc": "timestamp DESC, id DESC",
    "time_asc": "timestamp ASC, id ASC",
    "traffic_desc": "traffic_mbps DESC, id DESC",
}


def utc_now_text():
    return datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S"
    )


# ---------------- DATABASE CONNECTION ----------------

@contextmanager
def get_connection(db_path=None):

    database_url = os.environ.get("DATABASE_URL")

    if not database_url:
        raise RuntimeError("DATABASE_URL is not configured.")

    conn = psycopg2.connect(
        database_url,
        connect_timeout=10,
        sslmode="require",
        cursor_factory=RealDictCursor
    )

    try:
        yield conn
        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# ---------------- DATABASE INITIALIZATION ----------------

def init_db(db_path, default_threshold=80.0):

    with get_connection(db_path) as conn:
        with conn.cursor() as cur:

            cur.execute("""
                INSERT INTO settings
                    (key, value, updated_at)
                VALUES (%s, %s, %s)
                ON CONFLICT (key) DO NOTHING
            """, (
                "threshold_mbps",
                str(float(default_threshold)),
                utc_now_text()
            ))


# ---------------- ROW CONVERSION ----------------

def _row_to_dict(row):

    ts = row["timestamp"]

    if isinstance(ts, datetime):
        ts = ts.strftime("%Y-%m-%dT%H:%M:%S")
    else:
        ts = str(ts).rstrip("Z")

    return {
        "id": row["id"],
        "timestamp": ts + "Z",
        "traffic_mbps": float(row["traffic_mbps"]),
        "status": row["status"],
        "simulated": bool(row["is_simulated"])
    }


# ---------------- SETTINGS ----------------

def get_setting(db_path, key, default=None):

    with get_connection(db_path) as conn:
        with conn.cursor() as cur:

            cur.execute(
                "SELECT value FROM settings WHERE key = %s",
                (key,)
            )

            row = cur.fetchone()

    return row["value"] if row else default


def set_setting(db_path, key, value):

    with get_connection(db_path) as conn:
        with conn.cursor() as cur:

            cur.execute("""
                INSERT INTO settings
                    (key, value, updated_at)
                VALUES (%s, %s, %s)
                ON CONFLICT (key)
                DO UPDATE SET
                    value = EXCLUDED.value,
                    updated_at = EXCLUDED.updated_at
            """, (
                key,
                str(value),
                utc_now_text()
            ))


def get_threshold(db_path, default=80.0):

    raw = get_setting(db_path, "threshold_mbps")

    try:
        return float(raw)
    except (TypeError, ValueError):
        return float(default)


def set_threshold(db_path, value):

    set_setting(
        db_path,
        "threshold_mbps",
        float(value)
    )


# ---------------- INSERT READING ----------------

def insert_reading(
    db_path,
    traffic_mbps,
    status,
    simulated=True,
    timestamp=None
):

    ts = timestamp or utc_now_text()

    with get_connection(db_path) as conn:
        with conn.cursor() as cur:

            cur.execute("""
                INSERT INTO traffic_readings
                    (
                        timestamp,
                        traffic_mbps,
                        status,
                        is_simulated
                    )
                VALUES (%s, %s, %s, %s)
                RETURNING *
            """, (
                ts,
                float(traffic_mbps),
                status,
                1 if simulated else 0
            ))

            row = cur.fetchone()

    return _row_to_dict(row)


# ---------------- COUNT READINGS ----------------

def count_readings(db_path):

    with get_connection(db_path) as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SELECT COUNT(*) AS n
                FROM traffic_readings
            """)

            return cur.fetchone()["n"]


# ---------------- DELETE OLD READINGS ----------------

def prune_readings(db_path, keep):

    with get_connection(db_path) as conn:
        with conn.cursor() as cur:

            cur.execute("""
                DELETE FROM traffic_readings
                WHERE id NOT IN (
                    SELECT id
                    FROM traffic_readings
                    ORDER BY id DESC
                    LIMIT %s
                )
            """, (max(0, int(keep)),))


def clear_readings(db_path):

    with get_connection(db_path) as conn:
        with conn.cursor() as cur:

            cur.execute(
                "DELETE FROM traffic_readings"
            )


# ---------------- LATEST READING ----------------

def get_latest_reading(db_path):

    with get_connection(db_path) as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SELECT *
                FROM traffic_readings
                ORDER BY id DESC
                LIMIT 1
            """)

            row = cur.fetchone()

    return _row_to_dict(row) if row else None


# ---------------- RECENT READINGS ----------------

def fetch_recent(db_path, limit):

    with get_connection(db_path) as conn:
        with conn.cursor() as cur:

            cur.execute("""
                SELECT *
                FROM traffic_readings
                ORDER BY id DESC
                LIMIT %s
            """, (int(limit),))

            rows = cur.fetchall()

    return [
        _row_to_dict(row)
        for row in reversed(rows)
    ]


# ---------------- FILTERS ----------------

def _escape_like(value):

    return (
        value.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )


def _build_where(filters):

    clauses = []
    params = []

    filters = filters or {}

    if filters.get("status"):
        clauses.append("status = %s")
        params.append(filters["status"])

    if filters.get("start"):
        clauses.append("timestamp >= %s")
        params.append(filters["start"])

    if filters.get("end"):
        clauses.append("timestamp <= %s")
        params.append(filters["end"])

    if filters.get("search"):

        search = (
            "%" + _escape_like(filters["search"]) + "%"
        )

        clauses.append("""
            (
                CAST(timestamp AS TEXT) LIKE %s
                OR CAST(traffic_mbps AS TEXT) LIKE %s
            )
        """)

        params.extend([search, search])

    where = (
        " WHERE " + " AND ".join(clauses)
        if clauses else ""
    )

    return where, params


# ---------------- HISTORY ----------------

def get_history(
    db_path,
    page=1,
    per_page=25,
    filters=None,
    sort="time_desc"
):

    order_by = SORT_OPTIONS.get(
        sort, SORT_OPTIONS["time_desc"]
    )

    where, params = _build_where(filters)

    with get_connection(db_path) as conn:
        with conn.cursor() as cur:

            cur.execute(
                "SELECT COUNT(*) AS n "
                "FROM traffic_readings" + where,
                params
            )

            total = cur.fetchone()["n"]

            cur.execute(
                "SELECT * FROM traffic_readings"
                + where
                + " ORDER BY " + order_by
                + " LIMIT %s OFFSET %s",
                params + [
                    int(per_page),
                    (int(page) - 1) * int(per_page)
                ]
            )

            rows = cur.fetchall()

    return [
        _row_to_dict(row) for row in rows
    ], total


# ---------------- FILTERED READINGS ----------------

def fetch_filtered(
    db_path,
    filters=None,
    limit=100_000,
    sort="time_asc"
):

    order_by = SORT_OPTIONS.get(
        sort, SORT_OPTIONS["time_asc"]
    )

    where, params = _build_where(filters)

    with get_connection(db_path) as conn:
        with conn.cursor() as cur:

            cur.execute(
                "SELECT * FROM traffic_readings"
                + where
                + " ORDER BY " + order_by
                + " LIMIT %s",
                params + [int(limit)]
            )

            rows = cur.fetchall()

    return [_row_to_dict(row) for row in rows]


# ---------------- LOCAL TEST ----------------

if __name__ == "__main__":

    from config import Config

    init_db(
        Config.DATABASE_PATH,
        Config.DEFAULT_THRESHOLD_MBPS
    )

    print("Supabase PostgreSQL database ready.")
