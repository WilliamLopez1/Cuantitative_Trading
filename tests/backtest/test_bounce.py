import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.backtest import bounce as mod


def bars_from(rows):
    index = pd.date_range(
        "2024-01-02 09:30", periods=len(rows), freq="15min", tz="America/New_York"
    )
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index, dtype=float)


ROWS = [(102, 103, 101, 102), (102, 102, 99.5, 101), (100.5, 102, 99.5, 101)]


@pytest.mark.parametrize("state,expected", [(1.0, [0, 1]), (0.0, [0, 0]), (9.0, [0, 0])])
def test_bounce_needs_trend_and_a_turn(state, expected):
    bars = bars_from(ROWS)
    level, trend = pd.Series(100.0, bars.index), pd.Series(state, bars.index)
    touch, signal = mod.touches(bars, level, trend)
    # La barra 1 toca pero cierra bajo su apertura; la 2 toca y se gira.
    assert signal.iloc[1:].tolist() == expected
    assert touch.iloc[1:].tolist() == ([1, 1] if state == 1 else [0, 0])


def test_short_is_the_mirror():
    bars = bars_from(ROWS)
    flipped = pd.DataFrame(
        {"open": 200 - bars["open"], "high": 200 - bars["low"], "low": 200 - bars["high"]}
    ).assign(close=200 - bars["close"])
    level = pd.Series(100.0, bars.index)
    _, long = mod.touches(bars, level, pd.Series(1.0, bars.index))
    _, short = mod.touches(flipped, level, pd.Series(-1.0, bars.index))
    assert (short == -long).all()


def test_plan_does_not_see_the_future():
    rng = np.random.default_rng(2)
    dates = pd.bdate_range("2024-01-02", periods=80, tz="America/New_York")
    index = pd.DatetimeIndex(
        [d + pd.Timedelta(minutes=570 + 15 * i) for d in dates for i in range(26)]
    )
    close = 100 * np.exp(np.cumsum(rng.normal(3e-4, 2e-3, len(index))))
    open_ = np.r_[100, close[:-1]]
    bars = pd.DataFrame(
        {
            "open": open_,
            "high": np.maximum(open_, close) + 0.1,
            "low": np.minimum(open_, close) - 0.1,
        }
    ).assign(close=close, volume=1.0)
    bars.index = index
    signal, _, leave = mod.plan(bars, mod.slow_view(bars, 15), "ema20")
    assert (signal != 0).sum() > 5
    for cut in (1500, 1501, 1503):
        part = bars.iloc[:cut]
        s, _, q = mod.plan(part, mod.slow_view(part, 15), "ema20")
        assert (s == signal[:cut]).all() and (q == leave[:, :cut]).all()


def test_compare_finds_a_special_level():
    rng = np.random.default_rng(0)
    dates = pd.bdate_range("2020-01-01", periods=300)
    parts = [
        pd.DataFrame({"date": dates, "offset": o, "bps": rng.normal(5 * (o == 0), 1, 300)})
        for o in (-1.0, 0.0, 1.0)
    ]
    assert mod.compare(pd.concat(parts), "bps")["t"] > 10
