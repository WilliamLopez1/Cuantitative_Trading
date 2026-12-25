import pandas as pd
import pytest
from synthetic_bars import day_bars

from cuantitative_trading.backtest import CostModel, RiskLimits, run_backtest
from cuantitative_trading.backtest.combine import core_and_active

FREE = CostModel().scaled(0)


def series(values, start="2024-12-30"):
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values)))


def test_gains_compound_and_weights_drift_within_the_year():
    core, active = series([0.10, 0.10], "2024-03-04"), series([0.0, 0.0], "2024-03-04")
    out = core_and_active(core, active, core * 0 + 100, 0.5, FREE, 1000)
    assert (1 + out).prod() == pytest.approx(0.5 * 1.1**2 + 0.5)


def test_rebalances_at_year_end_and_pays_for_it():
    core, active = series([0.0, 0.5, 0.5]), series([0.0, 0.0, 0.0])
    close = core * 0 + 100
    free = core_and_active(core, active, close, 0.5, FREE, 100_000)
    assert (1 + free).prod() == pytest.approx(1.25 * 1.25)  # 31 de diciembre: vuelve al 50 %
    paid = core_and_active(core, active, close, 0.5, CostModel(), 100_000)
    cost = CostModel().order(-125, 100.0).total
    assert (1 + paid).prod() == pytest.approx((1.25 - cost / 100_000) * 1.25)


def test_engine_reinvests_accumulated_capital():
    days = ["2024-01-02", "2024-01-03"]
    bars = pd.concat([day_bars(d, [100, 100, 100, 100], [100, 100, 100, 110]) for d in days])
    targets = pd.Series(1.0, index=bars.index)
    limits = RiskLimits(max_daily_loss=None)
    orders = run_backtest(bars, targets, FREE, limits, 100_000).orders
    buys = orders.loc[orders["shares"] > 0, "shares"].tolist()
    assert buys == [1000, 1100]  # el segundo día compra con la ganancia del primero
