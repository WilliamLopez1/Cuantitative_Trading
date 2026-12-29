import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.backtest import indicators as mod


def make_bars(days=30, seed=1):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2024-01-02", periods=days, tz="America/New_York")
    index = pd.DatetimeIndex(
        [d + pd.Timedelta(minutes=570 + 5 * i) for d in dates for i in range(78)]
    )
    close = 100 * np.exp(np.cumsum(rng.normal(0, 1e-3, len(index))))
    open_ = np.r_[100, close[:-1]]
    wick = rng.uniform(0, 0.05, len(index))
    high, low = np.maximum(open_, close) + wick, np.minimum(open_, close) - wick
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": 1.0}, index=index
    )


def test_indicators_do_not_see_the_future():
    bars = make_bars()
    whole = mod.indicators(bars)
    cut = mod.indicators(bars.iloc[:1500])
    pd.testing.assert_frame_equal(whole.iloc[:1500], cut)


@pytest.mark.parametrize("rule", mod.RULES)
def test_trades_are_flat_overnight_and_ordered(rule):
    bars = make_bars()
    t = mod.simulate(bars, mod.indicators(bars), rule, 5)
    assert len(t) > 5
    assert (t["minutes"] <= 390).all() and (t["minutes"] > 0).all()
    assert (t["cost"] > 0).all()
    assert set(t["side"]) == {1.0, -1.0}


def one_signal(side, prices):
    """Una sesión con señal en la barra 10; `prices` cambia (columna, barra) por un valor."""
    bars = make_bars(1)
    for column in ("open", "high", "low", "close"):
        bars[column] = 100.0
    for (column, i), value in prices.items():
        bars.iloc[i, bars.columns.get_loc(column)] = value
    ind = pd.DataFrame({"atr": 1.0, "state": 0.0, "rsi": 0.0, "leave_rsi": 0.0}, index=bars.index)
    ind.iloc[10, ind.columns.get_loc("rsi")] = side
    return bars, ind


def test_stop_and_gap():
    bars, ind = one_signal(1.0, {("low", 15): 97.0})
    t = mod.simulate(bars, ind, "rsi", 5)
    assert t.loc[0, "why"] == "stop" and t.loc[0, "gross"] == pytest.approx(-0.02)
    bars, ind = one_signal(1.0, {("open", 15): 96.0, ("low", 15): 95.0})
    assert mod.simulate(bars, ind, "rsi", 5).loc[0, "gross"] == pytest.approx(-0.04)


def test_short_gains_when_price_falls_and_closes_at_end():
    bars, ind = one_signal(-1.0, {("close", 77): 99.0, ("low", 77): 99.0})
    t = mod.simulate(bars, ind, "rsi", 5)
    assert t.loc[0, "why"] == "cierre" and t.loc[0, "gross"] == pytest.approx(0.01)


def test_signal_exit_uses_next_open():
    bars, ind = one_signal(1.0, {("open", 21): 101.0, ("high", 21): 101.0})
    ind.iloc[20, ind.columns.get_loc("leave_rsi")] = 1.0
    t = mod.simulate(bars, ind, "rsi", 5)
    assert t.loc[0, "why"] == "señal" and t.loc[0, "gross"] == pytest.approx(0.01)
    assert t.loc[0, "minutes"] == 50


def test_no_entries_in_last_half_hour():
    bars, ind = one_signal(0.0, {})
    ind.iloc[73, ind.columns.get_loc("rsi")] = 1.0
    assert mod.simulate(bars, ind, "rsi", 5).empty


def test_combined_follows_trend_and_fades_range():
    ind = pd.DataFrame(
        {
            "state": [1.0, 1.0, 0.0, 0.0, 9.0],
            "seguir": [1.0, 0.0, 0.0, 0.0, 0.0],
            "rsi": [0.0, 1.0, 0.0, -1.0, 1.0],
            "leave_medias": 0.0,
            "leave_rsi": 0.0,
        }
    )
    signal, origin, leaves = mod.orders(ind, "combinada")
    assert signal.tolist() == [1, 0, 0, -1, 0]
    assert origin[0] == 0 and origin[3] == 1
    assert leaves[0].tolist() == [-1, -1, 0, 0, 0]


def test_holm_raises_p():
    p = mod.holm(pd.Series([3.0, 1.0, 0.1]))
    assert p.iloc[0] == pytest.approx(0.0081, abs=1e-3) and (p <= 1).all()
