import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.strategies import assert_causal
from cuantitative_trading.strategies.pullback import TrendPullback, pullback_variants


def daily(close, open_=None):
    close = np.asarray(close, dtype=float)
    open_ = close if open_ is None else np.asarray(open_, dtype=float)
    return pd.DataFrame(
        {
            "open": open_,
            "high": np.maximum(open_, close) + 1,
            "low": np.minimum(open_, close) - 1,
            "close": close,
        },
        index=pd.bdate_range("2020-01-01", periods=len(close), name="date"),
    )


def test_buys_after_three_falls_and_sells_above_the_short_mean():
    rule = TrendPullback(trend=5)
    # Al tercer descenso el cierre, 112, está por debajo de la media de 5, 112,8: no compra.
    bars = daily([100, 105, 110, 115, 114, 113, 112, 111, 115, 116])
    assert rule.targets(bars).tolist() == [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    bars = daily([100, 101, 102, 103, 115, 114, 113, 112, 111, 115, 116])
    # Aquí la media es 111,4 y sí compra; vende tras el cierre de 115.
    assert rule.targets(bars).tolist() == [0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 0]


def test_trend_filter_blocks_falling_markets():
    bars = daily(np.linspace(200, 100, 40))
    assert TrendPullback(trend=20).targets(bars).sum() == 0
    assert TrendPullback(trend=None).targets(bars).sum() > 0


def test_stop_is_measured_from_the_purchase_price():
    close = [100.0] * 16 + [99, 98, 97, 96, 90, 89]
    rule = TrendPullback(trend=None, stop_atr=2.5)
    held = rule.targets(daily(close)).tolist()
    # Compra a 96 con ATR cercano a 2: el límite ronda 91 y lo rompe el cierre de 90.
    assert held[18:21] == [1, 1, 0]
    assert TrendPullback(trend=None).targets(daily(close)).tolist()[18:21] == [1, 1, 1]


def test_every_variant_is_causal():
    rng = np.random.default_rng(3)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.01, 700)))
    bars = daily(close, close * np.exp(rng.normal(0, 0.004, 700)))
    cuts = sorted(rng.choice(np.arange(1, 700), 80, replace=False))
    for rule in pullback_variants():
        assert_causal(rule, bars, cuts)
        assert rule.targets(bars).sum() > 0


def test_rejects_invalid_parameters():
    for bad in ({"down_days": 0}, {"trend": 1}, {"stop_atr": 0}, {"exit_mean": 1}):
        with pytest.raises(ValueError):
            TrendPullback(**bad)
