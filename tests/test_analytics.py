"""NumPy statistics, empty data, threshold rule, threshold validation.

Sample data: [10, 20, 30, 40, 100]
  mean = 40, max = 100, min = 10
  population std = sqrt(1000) = 31.62
  with threshold 50 -> only 100 is above -> 1 high reading (20%)
"""
import pytest

from services.analytics_service import (
    classify, compute_statistics, validate_threshold, values_above_threshold,
)

SAMPLE = [10, 20, 30, 40, 100]
TIMES = ["t1", "t2", "t3", "t4", "t5"]


def test_statistics_expected_values():
    s = compute_statistics(SAMPLE, TIMES, threshold=50)
    assert s["count"] == 5
    assert s["mean"] == 40.0
    assert s["max"] == 100.0
    assert s["min"] == 10.0
    assert s["std"] == 31.62
    assert s["peak_time"] == "t5"
    assert s["high_count"] == 1
    assert s["high_percent"] == 20.0


def test_empty_dataset_is_safe():
    s = compute_statistics([], [], threshold=50)
    assert s["count"] == 0
    assert s["mean"] is None and s["max"] is None and s["min"] is None
    assert s["std"] is None and s["peak_time"] is None
    assert s["high_count"] == 0


def test_threshold_rule_is_strictly_greater_than():
    assert classify(80.0, 80.0) == "Normal"        # equal is NOT high
    assert classify(80.01, 80.0) == "High Traffic"
    assert classify(10, 80) == "Normal"


def test_values_above_threshold():
    assert values_above_threshold(SAMPLE, 30) == [40.0, 100.0]
    assert values_above_threshold([], 30) == []


@pytest.mark.parametrize("bad", [[1, "x"], [1, float("nan")], [float("inf")], [[1, 2], [3, 4]]])
def test_invalid_values_raise(bad):
    with pytest.raises(ValueError):
        compute_statistics(bad)


def test_timestamp_length_mismatch_raises():
    with pytest.raises(ValueError):
        compute_statistics([1, 2], ["only-one"])


@pytest.mark.parametrize("raw,expected", [(80, 80.0), ("55.5", 55.5), (1, 1.0), (10000, 10000.0)])
def test_valid_thresholds(raw, expected):
    assert validate_threshold(raw) == expected


@pytest.mark.parametrize("bad", [None, "", "abc", True, -5, 0, 0.5, 10001, float("nan"), float("inf"), [1], {"a": 1}])
def test_invalid_thresholds(bad):
    with pytest.raises(ValueError):
        validate_threshold(bad)
