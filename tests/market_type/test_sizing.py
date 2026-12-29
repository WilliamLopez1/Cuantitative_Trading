import numpy as np
import pandas as pd

from cuantitative_trading.market_type.sizing import (
    by_level,
    daily,
    daily_targets,
    max_drawdown,
    simulate,
)


def market(n=3000, seed=0, clustered=True):
    rng = np.random.default_rng(seed)
    wild = (np.arange(n) // 150) % 3 == 2
    sigma = np.where(wild & clustered, 0.03, 0.007)
    r = 0.0004 + sigma * rng.standard_normal(n)
    close = 100 * np.exp(np.cumsum(r))
    index = pd.bdate_range("2005-01-03", periods=n)
    opening = np.r_[100, close[:-1]] * np.exp(r / 3)
    return pd.DataFrame({"open": opening, "close": close, "adjclose": close}, index=index)


def test_targets_do_not_use_the_future():
    close = market()["adjclose"]
    full = daily_targets(close)
    for cut in (700, 1500, 2400):
        part = daily_targets(close.iloc[:cut])
        pd.testing.assert_frame_equal(part, full.loc[: part.index[-1]])


def test_full_investment_matches_buy_and_hold_and_cost_is_charged():
    p = market(300)
    night = (p["open"] / p["close"].shift(1) - 1).iloc[1:].to_numpy()
    day = (p["close"] / p["open"] - 1).iloc[1:].to_numpy()
    zero = np.zeros(len(day))
    returns, held = simulate(np.ones(len(day)), night, day, zero, 0.0)
    expected = p["close"].iloc[-1] / p["open"].iloc[1]
    assert np.isclose(np.prod(1 + returns), expected)
    assert np.allclose(held, 1)
    paid, _ = simulate(np.full(len(day), 0.5), night, day, zero, 0.001)
    free, _ = simulate(np.full(len(day), 0.5), night, day, zero, 0.0)
    assert np.isclose(free[0] - paid[0], 0.0005, atol=1e-5)


def test_order_waits_for_the_next_open():
    # La noche previa a la orden no le pertenece a la posición nueva.
    returns, _ = simulate(np.array([1.0]), np.array([0.5]), np.array([0.1]), np.zeros(1), 0.0)
    assert np.isclose(returns[0], 0.1)


def test_rule_helps_when_agitation_persists():
    bills = pd.Series(0.0, index=market().index)
    table, series = daily(market(), bills, 2e-4, 100, compare_samples=200)
    assert table.loc["dos_niveles", "d_worst20_low"] > 0
    assert (series.index < "2025-10-29").all()


def test_levels_respect_the_drawdown():
    bills = pd.Series(2.0, index=market().index)
    _, series = daily(market(), bills, 2e-4, 0, compare_samples=50)
    levels = by_level(series)
    assert (levels["drawdown"] <= levels["level"] + 1e-6).all()
    assert np.isclose(max_drawdown(np.array([0.1, -0.5, 0.2])), 0.5)
