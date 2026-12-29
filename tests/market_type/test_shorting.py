import numpy as np
import pandas as pd

from cuantitative_trading.market_type.shorting import evaluate, legs, plans, prepare, synthetic
from cuantitative_trading.market_type.shorting import simulate_pair as simulate


def market(drift_wild, n=3000, seed=0):
    rng = np.random.default_rng(seed)
    wild = (np.arange(n) // 150) % 4 == 3
    r = np.where(wild, drift_wild + 0.025 * rng.standard_normal(n), 0.0004)
    r = r + 0.006 * rng.standard_normal(n)
    close = 100 * np.exp(np.cumsum(r))
    opening = np.r_[100, close[:-1]] * np.exp(r / 3)
    index = pd.bdate_range("2005-01-03", periods=n)
    return pd.DataFrame({"open": opening, "close": close, "adjclose": close}, index=index)


def run(prices):
    index, close, cash = prepare(prices, pd.Series(2.0, index=prices.index))
    return evaluate(index, synthetic(index, cash), close, cash, (2e-4, 3e-4), samples=200)[0]


def test_plans_do_not_use_the_future():
    close = market(0.0)["adjclose"]
    full = plans(close)
    for cut in (800, 1700):
        for name, weights in plans(close.iloc[:cut]).items():
            assert np.array_equal(weights, full[name][:cut])


def test_synthetic_mirrors_the_index():
    index = legs(market(0.0)).iloc[1:]
    cash = pd.Series(0.0001, index=index.index)
    inverse = synthetic(index, cash)
    total = (1 + index["night"]) * (1 + index["day"]) - 1
    mirror = (1 + inverse["night"]) * (1 + inverse["day"]) - 1
    assert np.allclose(mirror, -total + 0.0002 - 0.009 / 252)


def test_two_assets_match_by_hand():
    night, day = np.array([[0.5, 0.5]]), np.array([[0.1, -0.2]])
    got = simulate(np.array([[0.5, 0.5]]), night, day, np.zeros(1), np.zeros(2))
    assert np.isclose(got[0], 0.5 * 0.1 - 0.5 * 0.2)


def test_short_helps_only_when_agitation_falls():
    down, up = run(market(-0.004)), run(market(0.004))
    assert down.loc["corto", "d_sharpe"] > 0 > up.loc["corto", "d_sharpe"]
