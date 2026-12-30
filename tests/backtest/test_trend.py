import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.backtest import trend
from cuantitative_trading.backtest.trend import (
    TrendCosts,
    TrendRule,
    decision_days,
    load_excess,
    shift_test,
    simulate,
    timing_excess,
)

FREE = TrendCosts(multiplier=0)


def market(n=1500, seed=0, columns=("a", "b")):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2000-01-03", periods=n, name="date")
    return pd.DataFrame(rng.normal(0, 0.01, (n, len(columns))), index, list(columns))


def persistent(n=5000, seed=0):
    """Tendencias reales: la media cambia de signo cada varios meses."""
    rng = np.random.default_rng(seed)
    drift = np.repeat(rng.choice([-1, 1], n // 250 + 1), 250)[:n] * 0.0015
    index = pd.bdate_range("2000-01-03", periods=n, name="date")
    return pd.DataFrame({"a": drift + rng.normal(0, 0.01, n)}, index)


def test_signal_averages_the_signs_and_can_avoid_shorts():
    excess = pd.DataFrame({"a": [0.01] * 10 + [-0.02] * 3}, pd.bdate_range("2020", periods=13))
    assert TrendRule((2, 12)).signal(excess)["a"].iloc[-1] == 0  # corto baja, largo sube
    assert TrendRule((2,)).signal(excess)["a"].iloc[-1] == -1
    assert TrendRule((2,), short=False).signal(excess)["a"].iloc[-1] == 0


def test_gross_exposure_is_at_most_one_when_rebalancing():
    weights = TrendRule().weights(market(columns=("a", "b", "c")))
    assert weights.abs().sum(axis=1).max() <= 1 + 1e-12


def test_past_results_do_not_change_when_the_future_changes():
    excess = market()
    other = excess.copy()
    other.iloc[1000:] *= -3
    before, after = simulate(excess, TrendRule())[0], simulate(other, TrendRule())[0]
    pd.testing.assert_series_equal(before.iloc[:1000], after.iloc[:1000])


def test_trades_one_session_after_the_last_day_of_the_month():
    excess = market(400)
    _, held, _ = simulate(excess, TrendRule((21,), half_life=5), FREE)
    first = held.index[(held != 0).any(axis=1)][0]
    decided = [d for d in decision_days(excess.index) if d >= 21][0]
    # Se decide en d, se compra al cierre de d+1 y se gana desde d+2.
    assert held.index.get_loc(first) == decided + 2


def test_costs_and_borrowing_reduce_returns():
    excess = market()
    free, _, _ = simulate(excess, TrendRule(), FREE)
    paid, _, _ = simulate(excess, TrendRule())
    assert (1 + paid).prod() < (1 + free).prod()


def test_buy_and_hold_has_no_timing_excess():
    excess = market() + 0.001
    held = pd.DataFrame(0.5, excess.index, excess.columns)
    net = (held * excess).sum(axis=1)
    assert timing_excess(net, held, excess).abs().max() == pytest.approx(0, abs=1e-12)


def test_shift_test_finds_real_trends_and_not_mere_drift():
    trending = persistent()
    held = simulate(trending, TrendRule(), FREE)[1]
    assert shift_test(held, trending)["p"] < 0.02
    rising = market(3000) + 0.001
    always = pd.DataFrame(1.0, rising.index, rising.columns)
    assert shift_test(always, rising)["p"] > 0.9


def test_shift_test_rejects_noise_about_as_often_as_it_should():
    found = [
        shift_test(simulate(m, TrendRule(), FREE)[1], m, step=20)["p"]
        for m in (market(1500, seed) for seed in range(60))
    ]
    assert np.mean(np.array(found) < 0.1) < 0.25


def test_load_joins_series_subtracts_cash_and_drops_the_reserved_period(tmp_path):
    def save(symbol, start, end, step):
        days = pd.bdate_range(start, end, name="date")
        close = 100 * (1 + step) ** np.arange(len(days))
        pd.DataFrame({"adjclose": close}, days).to_parquet(
            tmp_path / f"{trend.file_name(symbol)}.parquet"
        )

    save("OLD=F", "2020-01-01", "2020-06-30", 0.01)
    save("NEW", "2020-03-02", "2025-12-31", 0.02)
    save("^IRX", "2020-01-01", "2025-12-31", 0.0)  # interés constante del 100 %
    excess = load_excess(tmp_path, {"x": ("OLD=F", "NEW")})["x"]
    assert excess.index.max() < pd.Timestamp(trend.HOLDOUT_START)
    assert excess["2020-02-20"] == pytest.approx(0.01 - 1 / 252)
    assert excess["2020-04-20"] == pytest.approx(0.02 - 1 / 252)
