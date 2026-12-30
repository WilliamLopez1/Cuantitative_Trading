import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.backtest import cash_team as ct


def prices(days=900, seed=0, columns=ct.MARKETS):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2014-01-01", periods=days)
    close = np.exp(np.cumsum(rng.normal(0.0004, 0.01, (days, len(columns))), axis=0)) * 100
    return pd.DataFrame(close, index, list(columns)), pd.Series(0.0, index)


def test_rotation_holds_the_best_four_and_changes_at_month_end():
    close, cash = prices()
    held = ct.rotation(close, cash)
    assert held.sum(axis=1).max() <= 1
    end = np.flatnonzero(close.index.month[1:] != close.index.month[:-1])[-1]
    row = ct.scores(close, cash).iloc[end]
    assert set(held.columns[held.iloc[end] > 0]) == set(row[row > 0].nlargest(4).index)


def test_decisions_do_not_see_the_future():
    close, cash = prices()
    altered = close.copy()
    altered.iloc[700:] *= np.linspace(0.3, 2, len(ct.MARKETS))
    sectors = list(ct.SECTORS)
    pd.testing.assert_frame_equal(ct.rotation(close, cash)[:700], ct.rotation(altered, cash)[:700])
    pd.testing.assert_frame_equal(
        ct.rebound(close[sectors])[:700], ct.rebound(altered[sectors])[:700]
    )


def test_stop_sends_the_position_to_cash_until_the_next_month():
    close, cash = prices(seed=1)
    held = ct.rotation(close, cash)
    end = np.flatnonzero(close.index.month[1:] != close.index.month[:-1])[-2]
    name = held.columns[held.iloc[end] > 0][0]
    close.loc[close.index[end + 3] :, name] *= 0.5
    after = ct.rotation(close, cash)[name].iloc[end : end + 8]
    assert after.iloc[2] > 0 and (after.iloc[3:] == 0).all()


def test_swing_pays_costs_and_earns_from_the_next_open():
    index = pd.bdate_range("2020-01-01", periods=5)
    open_ = pd.DataFrame({"XLK": [100.0, 100, 110, 121, 121]}, index)
    wanted = pd.DataFrame({"XLK": [1.0, 1, 0, 0, 0]}, index)
    out = ct.swing(wanted, open_, pd.Series(0.0, index))
    np.testing.assert_allclose(out.returns, [0, 0.1 - 2.5e-4, 0.1, -2.5e-4])
    assert out.sold.tolist() == [0, 0, 0, 1]
    assert out.trades["result"].iloc[0] == pytest.approx(0.2 - 6e-4)


def fake_system(index, returns, invested=0.0, sold=0.0):
    r = pd.Series(returns, index)
    trades = pd.DataFrame({"day": index, "result": r.to_numpy()})
    return ct.System(r, r, trades, r * 0 + invested, r * 0 + sold)


def test_unsettled_and_invested_money_is_not_used_during_the_day():
    index = pd.bdate_range("2017-01-02", periods=10)
    parts = {
        "rebote": fake_system(index, 0.0, invested=0.3, sold=0.2),
        "momentum": fake_system(index, 0.0),
        "cruce": fake_system(index, 0.0),
    }
    share = ct.tactical(parts, index)
    assert share.iloc[0].to_dict() == pytest.approx({"rebote": 1, "momentum": 0.25, "cruce": 0.25})


def test_a_failing_system_is_switched_off_until_january():
    index = pd.bdate_range("2017-01-02", "2020-12-31")
    rng = np.random.default_rng(0)
    returns = rng.normal(0.001, 0.01, len(index))
    returns[(index >= "2019-03-01") & (index < "2019-08-31")] = -0.01
    on = ct.active_days(fake_system(index, returns), index)
    assert on[:"2019-03-05"].all() and not on["2019-06-01":"2019-12-31"].any()
    assert on["2020-01-02":].all()


def test_pocket_weights_only_use_past_years():
    index = pd.bdate_range("2016-01-04", "2019-12-31")
    rng = np.random.default_rng(1)
    made = {
        k: fake_system(index, rng.normal(0, s, len(index)))
        for k, s in {"rotacion": 0.01, "rebote": 0.002, "momentum": 0.01, "cruce": 0.01}.items()
    }
    first = ct.build(made)
    made["rotacion"].returns["2018-01-01":] *= 4
    second = ct.build(made)
    pd.testing.assert_frame_equal(first.weights[:"2018"], second.weights[:"2018"])
    assert second.weights["rotacion"].iloc[-1] < first.weights["rotacion"].iloc[-1]
    only = ct.build(made, ("rotacion",)).weights
    assert (only["cruce"] == 1).all()
