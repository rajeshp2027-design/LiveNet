"""Traffic statistics and the threshold rule, calculated with NumPy.

DETECTION RULE (documented on purpose, so it is easy to change):

    A reading is "High Traffic" when  traffic_mbps > threshold.
    Otherwise it is "Normal".

"High Traffic" only means the number is above the line you chose. It does
NOT mean an attack, a fault, or any wrongdoing.
"""
import math
from numbers import Real

import numpy as np

STATUS_NORMAL = "Normal"
STATUS_HIGH = "High Traffic"


def classify(value, threshold):
    """Return 'High Traffic' if value is strictly above threshold, else 'Normal'."""
    return STATUS_HIGH if float(value) > float(threshold) else STATUS_NORMAL


def validate_threshold(raw, minimum=1.0, maximum=10_000.0):
    """Convert user input to a float threshold or raise ValueError with a clear message."""
    if raw is None or isinstance(raw, bool):
        raise ValueError("Threshold is required and must be a number.")
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            raise ValueError("Threshold is required and must be a number.")
        try:
            value = float(text)
        except ValueError:
            raise ValueError("Threshold must be a number, for example 80.") from None
    elif isinstance(raw, Real):
        value = float(raw)
    else:
        raise ValueError("Threshold must be a number, for example 80.")
    if not math.isfinite(value):
        raise ValueError("Threshold must be a finite number.")
    if value < minimum or value > maximum:
        raise ValueError(f"Threshold must be between {minimum:g} and {maximum:g} Mbps.")
    return round(value, 2)


def _to_array(values):
    try:
        arr = np.asarray(values, dtype=float)
    except (TypeError, ValueError):
        raise ValueError("Traffic values must all be numbers.") from None
    if arr.ndim != 1:
        raise ValueError("Traffic values must be a flat list of numbers.")
    if arr.size and not np.all(np.isfinite(arr)):
        raise ValueError("Traffic values must be finite numbers (no NaN or infinity).")
    return arr


def compute_statistics(values, timestamps=None, threshold=80.0):
    """Return summary statistics for a list of Mbps values.

    - std is the population standard deviation (NumPy default, ddof=0).
    - peak_time is the timestamp of the first maximum reading.
    - high_count / high_percent use the *given* threshold.
    - An empty list returns count 0 and None for every statistic.
    """
    arr = _to_array(values)
    if timestamps is not None and len(timestamps) != arr.size:
        raise ValueError("timestamps and values must have the same length.")

    if arr.size == 0:
        return {
            "count": 0, "mean": None, "max": None, "min": None, "std": None,
            "peak_time": None, "threshold": float(threshold),
            "high_count": 0, "high_percent": 0.0,
        }

    peak_index = int(np.argmax(arr))
    high_count = int(np.count_nonzero(arr > threshold))
    return {
        "count": int(arr.size),
        "mean": round(float(np.mean(arr)), 2),
        "max": round(float(np.max(arr)), 2),
        "min": round(float(np.min(arr)), 2),
        "std": round(float(np.std(arr)), 2),
        "peak_time": timestamps[peak_index] if timestamps is not None else None,
        "threshold": float(threshold),
        "high_count": high_count,
        "high_percent": round(100.0 * high_count / arr.size, 1),
    }


def values_above_threshold(values, threshold):
    """Return the values strictly greater than the threshold, as a list."""
    arr = _to_array(values)
    return arr[arr > threshold].tolist()
