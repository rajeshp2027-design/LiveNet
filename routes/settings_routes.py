"""Settings endpoints: read and update the traffic threshold."""
from flask import Blueprint, current_app, jsonify, request

from database import database as db
from routes.security import require_admin
from services.analytics_service import validate_threshold

bp = Blueprint("settings", __name__)


def _settings_payload():
    cfg = current_app.config
    return {
        "threshold": db.get_threshold(cfg["DATABASE_PATH"], cfg["DEFAULT_THRESHOLD_MBPS"]),
        "threshold_limits": {
            "min": cfg["MIN_THRESHOLD_MBPS"], "max": cfg["MAX_THRESHOLD_MBPS"],
        },
        "unit": "Mbps",
        "rule": "A reading is 'High Traffic' when traffic_mbps > threshold.",
        "sample_interval_seconds": cfg["SAMPLE_INTERVAL_SECONDS"],
        "demo_mode": cfg["DATA_IS_SIMULATED"],
        "max_stored_readings": cfg["MAX_STORED_READINGS"],
        "admin_token_required": bool(cfg["ADMIN_TOKEN"]),
    }


@bp.get("/api/settings")
def get_settings():
    return jsonify(_settings_payload())


@bp.put("/api/settings")
@require_admin
def update_settings():
    cfg = current_app.config
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Send a JSON object such as {\"threshold\": 80}."), 400
    try:
        value = validate_threshold(
            data.get("threshold"), cfg["MIN_THRESHOLD_MBPS"], cfg["MAX_THRESHOLD_MBPS"]
        )
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    db.set_threshold(cfg["DATABASE_PATH"], value)
    payload = _settings_payload()
    payload["message"] = "Threshold updated. New readings use the new threshold."
    return jsonify(payload)
