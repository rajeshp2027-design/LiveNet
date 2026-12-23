"""LiveNet demo traffic simulator."""

import os
import logging
import math
import threading
from datetime import datetime, timezone

import numpy as np

from database import database as db
from services.analytics_service import classify

log = logging.getLogger(__name__)


class TrafficSimulator:

    def __init__(
        self, db_path, interval=2.0, base=45.0,
        amplitude=12.0, period=90, noise_std=4.0,
        spike_probability=0.04, spike_min=40.0,
        spike_max=90.0, seed=None,
        max_stored=50_000, default_threshold=80.0
    ):

        self.db_path = db_path
        self.interval = float(interval)
        self.base = base
        self.amplitude = amplitude
        self.period = max(int(period), 1)
        self.noise_std = noise_std
        self.spike_probability = spike_probability
        self.spike_min = spike_min
        self.spike_max = spike_max
        self.max_stored = max_stored
        self.default_threshold = default_threshold

        self._rng = np.random.default_rng(seed)
        self._step = 0

        self._active = threading.Event()
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()

        self.serverless = bool(os.environ.get("VERCEL"))

    # ---------------- Generate value ----------------

    def generate_value(self):

        wave = self.amplitude * math.sin(
            2 * math.pi * self._step / self.period
        )

        value = (
            self.base
            + wave
            + self._rng.normal(0.0, self.noise_std)
        )

        if self._rng.random() < self.spike_probability:
            value += self._rng.uniform(
                self.spike_min, self.spike_max
            )

        self._step += 1

        return round(max(1.0, float(value)), 2)

    # ---------------- Store reading ----------------

    def tick(self):

        with self._lock:

            threshold = db.get_threshold(
                self.db_path,
                self.default_threshold
            )

            value = self.generate_value()

            reading = db.insert_reading(
                self.db_path,
                value,
                classify(value, threshold),
                simulated=True
            )

            if self._step % 100 == 0:
                db.prune_readings(
                    self.db_path,
                    self.max_stored
                )

        return reading

    # ---------------- Monitoring status ----------------

    @property
    def is_monitoring(self):

        if self.serverless:
            return db.get_setting(
                self.db_path,
                "monitoring_active",
                "1"
            ) == "1"

        return self._active.is_set()

    def start_monitoring(self):

        if self.serverless:
            db.set_setting(
                self.db_path,
                "monitoring_active",
                "1"
            )
        else:
            self._active.set()

    def pause_monitoring(self):

        if self.serverless:
            db.set_setting(
                self.db_path,
                "monitoring_active",
                "0"
            )
        else:
            self._active.clear()

    # ---------------- Vercel request mode ----------------

    def poll(self):

        if not self.serverless:
            return

        if not self.is_monitoring:
            return

        latest = db.get_latest_reading(self.db_path)

        if latest:

            last_time = datetime.fromisoformat(
                latest["timestamp"].replace("Z", "+00:00")
            )

            elapsed = (
                datetime.now(timezone.utc) - last_time
            ).total_seconds()

            if elapsed < self.interval:
                return

        self.tick()

    # ---------------- Local background thread ----------------

    def start_thread(self):

        if self.serverless:
            return

        if self._thread and self._thread.is_alive():
            return

        self._stop.clear()

        self._thread = threading.Thread(
            target=self._run,
            name="livenet-sim",
            daemon=True
        )

        self._thread.start()

    def shutdown(self):

        self._stop.set()
        self._active.clear()

        if self._thread:
            self._thread.join(timeout=self.interval + 1)

    def _run(self):

        while not self._stop.wait(self.interval):

            if self._active.is_set():

                try:
                    self.tick()

                except Exception:
                    log.exception(
                        "Simulator failed to store a reading"
                    )
