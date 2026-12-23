"""Central configuration for LiveNet.

Every value can be changed here. A few can also be overridden with
environment variables (useful on Windows: ``set LIVENET_PORT=5050``).
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


class Config:
    # ---- Server -------------------------------------------------------
    # 127.0.0.1 means "this computer only". Do not change it to 0.0.0.0
    # unless you also set LIVENET_ADMIN_TOKEN (see README).
    HOST = os.environ.get("LIVENET_HOST", "127.0.0.1")
    PORT = int(os.environ.get("LIVENET_PORT", "5000"))
    MAX_CONTENT_LENGTH = 16 * 1024  # reject request bodies over 16 KB

    # ---- Database -----------------------------------------------------
    DATABASE_PATH = os.environ.get(
        "LIVENET_DB", str(BASE_DIR / "database" / "livenet.db")
    )
    DATABASE_URL = os.environ.get("DATABASE_URL")
    MAX_STORED_READINGS = 50_000   # oldest readings are deleted beyond this
    MAX_EXPORT_ROWS = 100_000      # safety limit for CSV export / reports

    # ---- Threshold rule -----------------------------------------------
    # A reading is "High Traffic" when traffic_mbps > threshold.
    DEFAULT_THRESHOLD_MBPS = 80.0
    MIN_THRESHOLD_MBPS = 1.0
    MAX_THRESHOLD_MBPS = 10_000.0

    # ---- Simulator (demo data only) ------------------------------------
    DATA_IS_SIMULATED = True
    START_SIMULATOR = True          # background thread; tests turn it off
    AUTO_START_MONITORING = True    # begin generating readings on launch
    SAMPLE_INTERVAL_SECONDS = 2.0
    SIM_BASE_MBPS = 45.0            # typical level
    SIM_WAVE_AMPLITUDE_MBPS = 12.0  # slow rise and fall
    SIM_WAVE_PERIOD_SAMPLES = 90    # samples per full wave
    SIM_NOISE_STD_MBPS = 4.0        # random jitter
    SIM_SPIKE_PROBABILITY = 0.04    # chance of a spike per reading
    SIM_SPIKE_MIN_MBPS = 40.0
    SIM_SPIKE_MAX_MBPS = 90.0
    SIMULATOR_SEED = None           # set an int for repeatable demo data

    # ---- Dashboard -----------------------------------------------------
    DASHBOARD_WINDOW = 500          # readings used for dashboard statistics
    CHART_POINTS = 60               # points drawn on the live chart

    # ---- Access control ------------------------------------------------
    # If set, PUT /api/settings and monitor start/pause need the header
    # "X-Admin-Token: <value>". If not set, those calls are accepted only
    # from the local computer.
    ADMIN_TOKEN = os.environ.get("LIVENET_ADMIN_TOKEN") or None
