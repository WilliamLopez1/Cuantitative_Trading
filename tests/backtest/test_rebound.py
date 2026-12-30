import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.backtest import rebound
from cuantitative_trading.backtest.rebound import ReboundRule, limit_slots, simulate, trade_returns
from cuantitative_trading.backtest.small_account import COSTS
from cuantitative_trading.strategies.pullback import TrendPullback

FREE = COSTS.scaled(0)


def walk(n=700, columns=3, seed=0):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2015-01-01", periods=n, name="date")
    close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.01, (n, columns)), axis=0))
    names = [f"S{k}" for k in range(columns)]
    close = pd.DataFrame(close, index, names)
    return close.shift(1).fillna(100.0) * (1 + rng.normal(0, 0.002, (n, columns))), close


def test_main_rule_is_the_one_already_tested():
    open_, close = walk()
    wanted = ReboundRule().wanted(close)
    for name in close:
        bars = pd.DataFrame({"open": open_[name], "close": close[name]})
        bars = bars.assign(high=bars.max(axis=1), low=bars.min(axis=1))
        assert wanted[name].tolist() == TrendPullback().targets(bars).tolist()
    assert wanted.to_numpy().sum() > 0


@pytest.mark.parametrize("rule", rebound.VARIANTS.values())
def test_rules_do_not_look_ahead(rule):
    _, close = walk()
    other = close.copy()
    other.iloc[500:] *= 0.7
    pd.testing.assert_frame_equal(rule.wanted(close).iloc[:500], rule.wanted(other).iloc[:500])


def test_buys_at_the_next_open_and_charges_both_orders():
    index = pd.bdate_range("2024-01-01", periods=5, name="date")
    open_ = pd.DataFrame({"a": [100.0, 100, 110, 121, 121]}, index)
    wanted = pd.DataFrame({"a": [1.0, 1, 0, 0, 0]}, index)
    net, position, market = simulate(open_, wanted, 0.5, FREE)
    assert net.tolist() == pytest.approx([0, 0.05, 0.05, 0])
    assert trade_returns(position, market).tolist() == pytest.approx([0.21])
    paid = net - simulate(open_, wanted, 0.5)[0]
    assert (paid > 0).tolist() == [False, True, False, True]


def test_slots_are_never_exceeded_and_a_missed_signal_does_not_enter_late():
    _, close = walk(columns=9)
    wanted = ReboundRule(trend=20, down_days=2).wanted(close)
    limited = limit_slots(wanted, close, 2)
    assert limited.sum(axis=1).max() == 2
    assert (limited <= wanted).all().all()
    entered = (limited == 1) & (limited.shift(fill_value=0) == 0)
    assert (wanted.shift(fill_value=0).to_numpy()[entered.to_numpy()] == 0).all()


def test_load_adjusts_opens_and_drops_the_reserved_period(tmp_path):
    index = pd.DatetimeIndex(["2025-10-27", "2025-10-28", "2025-10-29"], name="date")
    pd.DataFrame({"open": 10.0, "close": 20.0, "adjclose": 5.0}, index).to_parquet(
        tmp_path / "X.parquet"
    )
    open_, close = rebound.load(tmp_path, ("X",))
    assert len(open_) == len(close) == 2 and open_["X"].iloc[0] == 2.5
