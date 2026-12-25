from dataclasses import replace

import numpy as np
import pytest

from cuantitative_trading.paper import Baseline, Monitor, MonitorConfig
from cuantitative_trading.paper.monitor import cusum, drawdown, drift

FAST = MonitorConfig(simulations=300)


def make_baseline(rng, days=400, edge=0.1, status="example"):
    return Baseline(
        strategy="prueba",
        status=status,
        validated_from="2023-01-02",
        validated_to="2024-08-01",
        daily_returns=(0.005 * (rng.normal(size=days) + edge)).tolist(),
        feature_names=["A", "B"],
        features=rng.normal(size=(days, 2)).tolist(),
    )


def live(rng, days=252, edge=0.1, shift=0.0):
    returns = (0.005 * (rng.normal(size=days) + edge)).tolist()
    return returns, (rng.normal(size=(days, 2)) + shift).tolist()


def test_cusum_and_drawdown_by_hand():
    np.testing.assert_allclose(cusum(np.array([-1.0, -1.0, 3.0]), 0, 1, 0.5), [[0.5, 1.0, 0.0]])
    np.testing.assert_allclose(drawdown(np.array([-0.1, 0.2, -0.5])), [[0.1, 0.0, 0.5]])


def test_drift_needs_persistence():
    rng = np.random.default_rng(0)
    reference = rng.normal(size=(300, 1))
    shifted = np.r_[rng.normal(size=(40, 1)), rng.normal(size=(30, 1)) + 5]
    stat = drift(reference, shifted, window=20, persistence=5)
    assert stat.shape == (47, 1)
    assert stat[0, 0] < 0.5 < 0.9 < stat[-1, 0]
    assert drift(reference, shifted[:23], 20, 5).shape == (0, 1)


def test_false_alarm_rate_is_close_to_the_target():
    """Referencia y periodo nuevo son independientes y del mismo proceso."""
    alarms = []
    for seed in range(120):
        rng = np.random.default_rng(seed)
        monitor = Monitor(make_baseline(rng), FAST)
        cal = monitor.calibration
        returns, features = live(rng)
        stat = drift(np.array(monitor.baseline.features), np.array(features), 40, 5).max()
        alarms.append(
            cusum(np.array(returns), cal.mean, cal.sd, cal.slack).max() > cal.alarm["rendimiento"]
            or drawdown(np.array(returns)).max() > cal.alarm["caida"]
            or stat > cal.alarm["datos"]
        )
    # Objetivo 10 %; con 120 repeticiones, 20 % queda a más de 3 errores estándar.
    assert np.mean(alarms) < 0.20


@pytest.mark.parametrize(
    "change, check", [({"edge": -0.6}, "rendimiento"), ({"shift": 2.0}, "datos")]
)
def test_detects_changes(change, check):
    rng = np.random.default_rng(5)
    result = Monitor(make_baseline(rng), FAST).evaluate(*live(rng, **change))
    assert result["level"] == "reentrenar"
    assert result["checks"][check]["level"] == "reentrenar"


def test_short_and_expired_periods():
    rng = np.random.default_rng(1)
    monitor = Monitor(make_baseline(rng), FAST)
    early = monitor.evaluate(*live(rng, days=10))
    assert early["checks"]["datos"]["level"] == "sin datos" and early["level"] == "ok"
    late = monitor.evaluate([0.0005] * 260, live(rng, days=260)[1])
    assert late["expired"] and late["level"] != "ok"


def test_no_edge_means_no_detection_estimate():
    rng = np.random.default_rng(2)
    assert Monitor(make_baseline(rng, edge=-0.3), FAST).calibration.detection is None
    assert Monitor(make_baseline(rng, edge=0.3), FAST).calibration.detection > 0.2


def test_rejects_weak_references():
    rng = np.random.default_rng(3)
    with pytest.raises(ValueError, match="al menos"):
        Monitor(make_baseline(rng, days=50), FAST)
    with pytest.raises(ValueError, match="no varían"):
        Monitor(replace(make_baseline(rng), daily_returns=[0.0] * 400), FAST)
    with pytest.raises(ValueError, match="status"):
        make_baseline(rng, status="buena")
