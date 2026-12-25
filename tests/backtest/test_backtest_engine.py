import numpy as np
import pandas as pd
import pytest
from synthetic_bars import day_bars, random_walk

from cuantitative_trading.backtest import CostModel, RiskLimits, run_backtest, validate_bars

FREE = CostModel().scaled(0)
NO_LIMITS = RiskLimits(max_daily_loss=None, max_drawdown=None, max_orders_per_day=None)


def series(bars, values):
    return pd.Series(np.asarray(values, float), index=bars.index)


def test_costs_by_hand():
    c = CostModel().order(-1000, 500.0)
    assert c.commission == pytest.approx(5.0)
    assert c.regulatory == pytest.approx(500_000 * 20.60 / 1e6 + 0.195)
    assert c.spread == pytest.approx(5.0)
    assert c.slippage == pytest.approx(25.0)
    buy = CostModel().order(10, 500.0)
    assert buy.commission == 1.0 and buy.regulatory == 0.0
    assert CostModel().order(1, 20.0).commission == pytest.approx(0.20)  # tope del 1 %
    assert CostModel().order(0, 20.0).total == 0
    assert CostModel().scaled(3).order(10, 500.0).total == pytest.approx(3 * buy.total)


def test_fills_at_next_open_and_closes_at_session_end():
    bars = day_bars("2024-01-02", [100, 102, 103, 104], [101, 102.5, 103.5, 110])
    result = run_backtest(bars, series(bars, [1, 1, 1, 1]), FREE, NO_LIMITS, 10_100)
    assert list(result.orders["shares"]) == [100, -100]  # tamaño con el cierre de 101
    assert list(result.orders["price"]) == [102, 110]  # apertura siguiente y cierre final
    assert result.daily["gross_pnl"].iloc[0] == pytest.approx(800)
    assert result.returns.iloc[0] == pytest.approx(800 / 10_100)


def test_short_and_reversal_with_costs_reconcile():
    bars = day_bars("2024-01-02", [100, 100, 98, 97], [100, 99, 98, 96])
    result = run_backtest(bars, series(bars, [-1, 1, 1, 1]), CostModel(), NO_LIMITS, 10_000)
    assert result.orders["shares"].sum() == 0 and len(result.orders) == 3
    o, d = result.orders, result.daily.iloc[0]
    cash_flow = -(o["shares"] * o["price"]).sum()
    costs = o[["commission", "regulatory", "spread", "slippage"]].to_numpy().sum()
    assert d["gross_pnl"] == pytest.approx(cash_flow)
    assert d["equity"] == pytest.approx(10_000 + cash_flow - costs)


def test_never_overnight_and_last_bar_signal_ignored():
    bars = pd.concat([day_bars("2024-01-02", [100] * 4), day_bars("2024-01-03", [200] * 4)])
    result = run_backtest(bars, series(bars, [0, 0, 0, 1, 0, 0, 0, 0]), FREE, NO_LIMITS)
    assert result.orders.empty
    result = run_backtest(bars, series(bars, [1] * 8), FREE, NO_LIMITS)
    assert (result.returns == 0).all()  # el salto nocturno de 100 a 200 no se gana
    by_day = result.orders.groupby(result.orders["timestamp"].dt.date)["shares"].sum()
    assert (by_day == 0).all()


def test_future_bars_do_not_change_past_orders():
    bars = random_walk(12, seed=3)
    rng = np.random.default_rng(1)
    targets = series(bars, rng.choice([-1, 0, 1], len(bars)))
    cut = bars.index.get_loc(pd.Timestamp("2024-01-10 12:00", tz="America/New_York"))
    changed = bars.copy()
    changed.iloc[cut:, :4] *= 1.5
    limits = RiskLimits()
    a = run_backtest(bars, targets, limits=limits).orders
    b = run_backtest(changed, targets, limits=limits).orders
    past = bars.index[cut]
    pd.testing.assert_frame_equal(a[a["timestamp"] < past], b[b["timestamp"] < past])
    assert not a.equals(b)


def test_daily_loss_stops_until_next_session():
    first = day_bars("2024-01-02", [100, 100, 97, 97, 97], [100, 98, 97, 97, 97])
    second = day_bars("2024-01-03", [97] * 5)
    bars = pd.concat([first, second])
    result = run_backtest(bars, series(bars, [1] * 10), FREE, RiskLimits(max_daily_loss=0.01))
    day1 = result.orders[result.orders["timestamp"].dt.day == 2]
    assert list(day1["price"]) == [100, 97]  # detecta en 98, ejecuta en la apertura de 97
    assert list(day1["reason"]) == ["signal", "risk"]
    assert list(result.daily["daily_stop"]) == [True, False]
    assert (result.orders["timestamp"].dt.day == 3).sum() == 2


def test_drawdown_halts_for_good():
    bars = pd.concat(
        [
            day_bars("2024-01-02", [100, 100, 80, 80], [100, 80, 80, 80]),
            day_bars("2024-01-03", [80] * 4),
        ]
    )
    limits = RiskLimits(max_daily_loss=None, max_drawdown=0.1)
    result = run_backtest(bars, series(bars, [1] * 8), FREE, limits)
    assert result.halted_on.day == 2
    assert result.daily["orders"].iloc[1] == 0


def test_order_cap_still_allows_closing():
    bars = day_bars("2024-01-02", [100] * 8)
    limits = RiskLimits(max_orders_per_day=1, max_daily_loss=None)
    result = run_backtest(bars, series(bars, [1, -1, 1, -1, 1, -1, 1, 1]), FREE, limits)
    assert list(result.orders["shares"]) == [1000, -1000]


def test_exposure_limit():
    bars = day_bars("2024-01-02", [100] * 4)
    result = run_backtest(bars, series(bars, [1] * 4), FREE, RiskLimits(max_exposure=0.5))
    assert result.orders["shares"].iloc[0] == 500


def test_random_signal_loses_its_costs():
    bars = random_walk(120, seed=5)
    rng = np.random.default_rng(2)
    targets = series(bars, np.repeat(rng.choice([-1, 1], len(bars) // 6), 6))
    free = run_backtest(bars, targets, FREE, NO_LIMITS).daily["equity"].iloc[-1]
    paid = run_backtest(bars, targets, CostModel(), NO_LIMITS)
    d = paid.daily
    costs = d[["commission", "regulatory", "spread", "slippage"]].to_numpy().sum()
    assert d["equity"].iloc[-1] < free
    assert d["equity"].iloc[-1] == pytest.approx(100_000 + d["gross_pnl"].sum() - costs)


def test_rejects_bad_input():
    bars = day_bars("2024-01-02", [100] * 4)
    with pytest.raises(ValueError, match="NaN"):
        run_backtest(bars, series(bars, [1, np.nan, 0, 0]))
    with pytest.raises(ValueError, match="índice"):
        run_backtest(bars, series(bars, [0] * 4).iloc[:3])
    with pytest.raises(ValueError, match="New_York"):
        validate_bars(bars.tz_convert("UTC"))
    with pytest.raises(ValueError, match="sesión regular"):
        validate_bars(day_bars("2024-01-02", [100] * 4, start="08:00"))
    with pytest.raises(ValueError, match="duplicados"):
        validate_bars(pd.concat([bars, bars]))
