import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.backtest import hours
from cuantitative_trading.backtest.vectors import Trades


def fake(days=1300, seed=0, columns=("SPY", "GLD", "SLV")):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2016-01-04", periods=days)
    index = pd.DatetimeIndex([d + pd.Timedelta(hours=h) for d in dates for h in range(6)])
    shape = (len(index), len(columns))
    first = (np.arange(len(index)) % 6 == 0)[:, None]
    night = pd.DataFrame(rng.normal(0, 0.006, shape) * first, index, columns)
    session = pd.DataFrame(rng.normal(0, 0.004, shape), index, columns)
    return {"night": night, "session": session}


def test_bars_of_65_minutes_and_holdout(tmp_path):
    times = pd.date_range("2025-10-27 09:30", periods=78, freq="5min", tz="America/New_York")
    later = times + pd.Timedelta(days=1)
    reserved = times + pd.Timedelta(days=2)
    index = times.append(later).append(reserved)
    price = pd.Series(np.arange(len(index)) + 100.0, index)
    frame = pd.DataFrame({"open": price, "close": price + 0.5})
    frame.to_parquet(tmp_path / "SPY.parquet")
    frame.drop(index[26:39]).to_parquet(tmp_path / "GLD.parquet")
    out = hours.load_bars(tmp_path, ("SPY", "GLD"))
    assert len(out["night"]) == 12
    assert out["night"].index[-1] < pd.Timestamp("2025-10-29")
    # Segunda barra: abre en 113 y cierra en 125,5; la anterior cerró en 112,5.
    assert out["night"]["SPY"].iloc[1] == pytest.approx(0.5 / 112.5)
    assert out["session"]["SPY"].iloc[1] == pytest.approx(12.5 / 112.5)
    assert out["session"]["GLD"].iloc[2] == 0
    assert out["night"]["GLD"].iloc[3] == pytest.approx(139 / 125.5 - 1)


def test_cash_is_charged_once_per_night():
    changes = fake(5)
    cash = pd.Series(5.04, pd.bdate_range("2015-12-28", periods=20))
    paid = changes["night"] - hours.subtract_cash(changes, cash)["night"]
    np.testing.assert_allclose(paid["SPY"].to_numpy().reshape(5, 6)[:, 0], 0.0002)
    assert paid["SPY"].to_numpy().reshape(5, 6)[:, 1:].sum() == pytest.approx(0)


def test_days_add_up_and_keep_the_closing_day():
    daily = np.arange(12.0).reshape(6, 2)
    trades = Trades(daily, np.array([0, 1]), np.array([1, 4]), np.array([3.0, 4.0]), daily)
    out = hours.to_days(trades, np.array([0, 0, 0, 1, 1, 1]))
    np.testing.assert_array_equal(out.daily, [[6, 9], [24, 27]])
    np.testing.assert_array_equal(out.units, [[4, 5], [10, 11]])
    assert out.closed.tolist() == [0, 1]


def test_process_only_uses_the_past(monkeypatch):
    monkeypatch.setattr("cuantitative_trading.backtest.team.MIN_FACTOR", 1.0)
    changes = fake()
    altered = {k: v.copy() for k, v in changes.items()}
    altered["session"].loc["2020":] *= -3
    first, second = (
        hours.process(*hours.daily_evidence(hours.universe(c))) for c in (changes, altered)
    )
    assert first.returns[:"2019"].abs().sum() > 0
    pd.testing.assert_series_equal(first.returns[:"2019"], second.returns[:"2019"])
    pd.testing.assert_series_equal(first.weights[2020].dropna(), second.weights[2020].dropna())


def test_shuffle_keeps_each_bar_in_its_hour():
    changes = fake()
    mixed = hours.shuffled(changes, 1)
    night = mixed["night"]["SPY"].to_numpy().reshape(-1, 6)
    assert (night[:, 1:] == 0).all() and night[:, 0].std() > 0
    assert not np.allclose(mixed["session"].iloc[600:700], changes["session"].iloc[600:700])
    np.testing.assert_allclose(mixed["session"].corr(), changes["session"].corr(), atol=0.05)


def test_small_account_never_borrows_or_sells_short(monkeypatch):
    monkeypatch.setattr("cuantitative_trading.backtest.team.MIN_FACTOR", 0.5)
    u, found = hours.daily_evidence(hours.universe(fake()))
    seen = {}

    def spy(universe, evidence):
        seen["book"] = book = original(universe, evidence)
        return book

    original = hours.process
    monkeypatch.setattr(hours, "process", spy)
    hours.only_buys(u, found)
    chosen = [u.names[v] for v in seen["book"].weights.dropna(how="all").index]
    assert chosen and all(side == "largo" and market in hours.ETFS for market, _, side in chosen)
