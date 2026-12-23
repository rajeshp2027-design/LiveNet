"""LiveNet - Smart Network Traffic Monitoring System."""

import os
import logging

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from config import Config
from database.database import init_db
from routes.settings_routes import bp as settings_bp
from routes.traffic_routes import bp as traffic_bp
from services.traffic_service import TrafficSimulator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)


def create_app(test_config=None):

    app = Flask(__name__)
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    cfg = app.config

    # Initialize Supabase database
    init_db(
        cfg["DATABASE_PATH"],
        cfg["DEFAULT_THRESHOLD_MBPS"]
    )

    # Detect Vercel environment
    is_vercel = bool(os.environ.get("VERCEL"))

    # Create simulator
    simulator = TrafficSimulator(
        db_path=cfg["DATABASE_PATH"],
        interval=cfg["SAMPLE_INTERVAL_SECONDS"],
        base=cfg["SIM_BASE_MBPS"],
        amplitude=cfg["SIM_WAVE_AMPLITUDE_MBPS"],
        period=cfg["SIM_WAVE_PERIOD_SAMPLES"],
        noise_std=cfg["SIM_NOISE_STD_MBPS"],
        spike_probability=cfg["SIM_SPIKE_PROBABILITY"],
        spike_min=cfg["SIM_SPIKE_MIN_MBPS"],
        spike_max=cfg["SIM_SPIKE_MAX_MBPS"],
        seed=cfg["SIMULATOR_SEED"],
        max_stored=cfg["MAX_STORED_READINGS"],
        default_threshold=cfg["DEFAULT_THRESHOLD_MBPS"],
    )

    app.extensions["simulator"] = simulator
        @app.before_request
    def update_simulation():

        if (
            is_vercel
            and request.method == "GET"
            and request.path == "/api/dashboard"
        ):
            simulator.poll()

    # Background simulator for local execution only
    if cfg["START_SIMULATOR"] and not is_vercel:

        if cfg["AUTO_START_MONITORING"]:
            simulator.start_monitoring()

        simulator.start_thread()

    # Register routes
    app.register_blueprint(traffic_bp)
    app.register_blueprint(settings_bp)

    # ---------------- Pages ----------------

    @app.get("/")
    def page_dashboard():
        return render_template(
            "index.html",
            active="dashboard"
        )

    @app.get("/history")
    def page_history():
        return render_template(
            "history.html",
            active="history"
        )

    @app.get("/reports")
    def page_reports():
        return render_template(
            "reports.html",
            active="reports"
        )

    @app.get("/settings")
    def page_settings():
        return render_template(
            "settings.html",
            active="settings"
        )

    @app.get("/favicon.ico")
    def favicon():
        return "", 204

    # ---------------- Response headers ----------------

    @app.after_request
    def add_headers(response):

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"

        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:"
        )

        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"

        return response

    # ---------------- Error handling ----------------

    @app.errorhandler(HTTPException)
    def handle_http_error(err):

        if request.path.startswith("/api/"):
            return jsonify(
                error=err.description or err.name
            ), err.code

        return err

    @app.errorhandler(Exception)
    def handle_unexpected(err):

        app.logger.exception("Unhandled error")

        if request.path.startswith("/api/"):
            return jsonify(
                error="Something went wrong on the server."
            ), 500

        return "Something went wrong on the server.", 500

    return app


# Vercel entry point
app = create_app()
application = app


# Local execution
if __name__ == "__main__":

    app.run(
        host=Config.HOST,
        port=Config.PORT,
        debug=False,
        use_reloader=False,
        threaded=True
    )
