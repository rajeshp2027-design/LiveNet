"""Traffic, dashboard, history, export and monitoring endpoints."""
import csv
import io
from datetime import datetime, timezone

from flask import Blueprint, Response, current_app, jsonify, request

from database import database as db
from routes.security import require_admin
from services.analytics_service import compute_statistics
from services.validation import parse_filters, parse_history_args, parse_range

bp = Blueprint("traffic", __name__)


def _db_path():
    return current_app.config["DATABASE_PATH"]


def _simulator():
    return current_app.extensions["simulator"]


def _bad_request(message):
    return jsonify(error=message), 400


@bp.get("/api/health")
def health():
    try:
        db.count_readings(_db_path())
        database_ok = True
    except Exception:
        current_app.logger.exception("Health check: database error")
        database_ok = False
    body = {
        "status": "ok" if database_ok else "degraded",
        "application": "LiveNet",
        "database": "ok" if database_ok else "error",
        "demo_mode": current_app.config["DATA_IS_SIMULATED"],
        "monitoring": _simulator().is_monitoring,
        "time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    return jsonify(body), (200 if database_ok else 503)


@bp.get("/api/dashboard")
def dashboard():
    """Statistics for the dashboard (recent window) or a date range (reports)."""
    cfg = current_app.config
    try:
        start, end = parse_range(request.args)
    except ValueError as exc:
        return _bad_request(str(exc))

    threshold = db.get_threshold(_db_path(), cfg["DEFAULT_THRESHOLD_MBPS"])
    if start or end:
        rows = db.fetch_filtered(
            _db_path(), {"start": start, "end": end}, limit=cfg["MAX_EXPORT_ROWS"]
        )
        scope = "range"
    else:
        rows = db.fetch_recent(_db_path(), cfg["DASHBOARD_WINDOW"])
        scope = "recent"

    stats = compute_statistics(
        [r["traffic_mbps"] for r in rows], [r["timestamp"] for r in rows], threshold
    )
    series = db.fetch_recent(_db_path(), cfg["CHART_POINTS"])
    return jsonify(
        stats=stats,
        scope=scope,
        latest=series[-1] if series else None,
        series=series,
        threshold=threshold,
        threshold_limits={
            "min": cfg["MIN_THRESHOLD_MBPS"], "max": cfg["MAX_THRESHOLD_MBPS"],
        },
        monitoring=_simulator().is_monitoring,
        demo_mode=cfg["DATA_IS_SIMULATED"],
    )


@bp.get("/api/traffic")
def latest_traffic():
    """Return the most recent stored reading. Never creates a new one."""
    reading = db.get_latest_reading(_db_path())
    return jsonify(
        reading=reading,
        monitoring=_simulator().is_monitoring,
        demo_mode=current_app.config["DATA_IS_SIMULATED"],
        message=None if reading else "No readings yet. Start monitoring to collect demo data.",
    )


@bp.get("/api/history")
def history():
    try:
        args = parse_history_args(request.args)
    except ValueError as exc:
        return _bad_request(str(exc))
    items, total = db.get_history(
        _db_path(), args["page"], args["per_page"], args["filters"], args["sort"]
    )
    pages = max(1, -(-total // args["per_page"]))
    return jsonify(
        items=items, page=args["page"], per_page=args["per_page"],
        total=total, pages=pages,
        demo_mode=current_app.config["DATA_IS_SIMULATED"],
    )


@bp.get("/api/export")
def export_csv():
    try:
        filters = parse_filters(request.args)
    except ValueError as exc:
        return _bad_request(str(exc))
    rows = db.fetch_filtered(
        _db_path(), filters, limit=current_app.config["MAX_EXPORT_ROWS"], sort="time_asc"
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "timestamp_utc", "traffic_mbps", "status", "simulated"])
    for r in rows:
        writer.writerow([
            r["id"], r["timestamp"], r["traffic_mbps"], r["status"],
            "yes" if r["simulated"] else "no",
        ])
    filename = "livenet_traffic_" + datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S") + ".csv"
    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ------------------------------------------------------------- monitoring
@bp.get("/api/monitor")
def monitor_status():
    return jsonify(monitoring=_simulator().is_monitoring)


@bp.post("/api/monitor/start")
@require_admin
def monitor_start():
    _simulator().start_monitoring()
    return jsonify(monitoring=True, message="Monitoring started.")


@bp.post("/api/monitor/pause")
@require_admin
def monitor_pause():
    _simulator().pause_monitoring()
    return jsonify(monitoring=False, message="Monitoring paused.")
