"""Demo traffic simulator.

Readings are created ONLY here, by a background thread, and only while
monitoring is active. Refreshing the dashboard never creates data.

All values are SIMULATED. They are not measurements of a real network.
"""
import logging
import math
import threading

import numpy as np

from database import database as db
from services.analytics_service import classify

log = logging.getLogger(__name__)


class TrafficSimulator:
    def __init__(self, db_path, interval=2.0, base=45.0, amplitude=12.0,
                 period=90, noise_std=4.0, spike_probability=0.04,
                 spike_min=40.0, spike_max=90.0, seed=None,
                 max_stored=50_000, default_threshold=80.0):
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

    # ---------------------------------------------------------- generation
    def generate_value(self):
        """Next simulated value: slow wave + noise + occasional spike (Mbps)."""
        wave = self.amplitude * math.sin(2 * math.pi * self._step / self.period)
        value = self.base + wave + self._rng.normal(0.0, self.noise_std)
        if self._rng.random() < self.spike_probability:
            value += self._rng.uniform(self.spike_min, self.spike_max)
        self._step += 1
        return round(max(1.0, float(value)), 2)

    def tick(self):
        """Create and store exactly one simulated reading."""
        with self._lock:
            threshold = db.get_threshold(self.db_path, self.default_threshold)
            value = self.generate_value()
            reading = db.insert_reading(
                self.db_path, value, classify(value, threshold), simulated=True
            )
            if self._step % 100 == 0:
                db.prune_readings(self.db_path, self.max_stored)
        return reading

    # ------------------------------------------------------------- control
    @property
    def is_monitoring(self):
        return self._active.is_set()

    def start_monitoring(self):
        self._active.set()

    def pause_monitoring(self):
        self._active.clear()

    def start_thread(self):
        """Start the background loop once. Monitoring itself is separate."""
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="livenet-sim", daemon=True)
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
                except Exception:  # keep the loop alive; log for the developer
                    log.exception("Simulator failed to store a reading")
