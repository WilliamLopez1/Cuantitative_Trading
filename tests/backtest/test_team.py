from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.backtest import team
from cuantitative_trading.backtest.futures import CONTRACTS, load_changes, roll_days
from cuantitative_trading.backtest.vectors import LIBRARY, hold, long_signals, settle, volatility


def fake_changes(sessions=2600, seed=0):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2000-09-18", periods=sessions)
    names = ["ES=F", "GC=F", "SI=F"]
    night = pd.DataFrame(rng.normal(0, 5, (sessions, 3)), index, names)
    session = pd.DataFrame(rng.normal(0.2, 10, (sessions, 3)), index, names)
    roll = pd.DataFrame(0.0, index, names)
    roll.iloc[60::63] = 1
    return {"night": night, "session": session, "roll": roll}


def one(values):
    return np.array(values, float)[:, None]


def test_trade_accounting():
    """Decide en el cierre 1, compra en la apertura 2, decide salir en el 3 y vende en la 4."""
    position = np.array([0, 1, 1, 0, 0], bool)[:, None]
    night, session = one([9, 9, 7, 2, 3]), one([9, 9, 4, 5, 9])
    roll = one([0, 0, 0, 1, 0])
    trades = settle(position, one([2, 2, 2, 2, 2]), night, session, roll, 0.1)
    np.testing.assert_allclose(trades.daily[:, 0] * 2, [0, 0, 4 - 0.1, 7 - 0.2, 3 - 0.1])
    assert trades.closed.tolist() == [4]
    assert trades.result * 2 == pytest.approx([14 - 0.4])


def test_late_execution_skips_the_first_session():
    position = np.array([0, 1, 1, 0, 0, 0], bool)[:, None]
    move = one([9, 9, 9, 4, 5, 9])
    trades = settle(position, one([1] * 6), move * 0, move, move * 0, 0.1, late=True)
    np.testing.assert_allclose(trades.daily[:, 0], [0, 0, 0, 3.9, 4.9, 0])
    assert trades.result == pytest.approx([8.8])


def test_stop_and_limit_close_the_position():
    path = one([0, 0, -3, -3, -3, -3, -3])
    enter = one([1, 0, 0, 1, 0, 0, 0]).astype(bool)
    never = np.zeros_like(enter)
    position, _ = hold(path, one([1] * 7), enter, never, np.array([2.0]), np.array([2]))
    assert position[:, 0].tolist() == [True, True, False, True, True, False, False]


@pytest.mark.parametrize("name", LIBRARY)
def test_signals_do_not_see_the_future(name):
    changes = np.random.default_rng(3).normal(size=(500, 2))
    altered = changes.copy()
    altered[400:] *= -7
    for a, b in zip(
        long_signals(changes, volatility(changes), LIBRARY[name]),
        long_signals(altered, volatility(altered), LIBRARY[name]),
        strict=True,
    ):
        np.testing.assert_array_equal(a[:400], b[:400])
    assert long_signals(changes, volatility(changes), LIBRARY[name])[0].any()


def test_process_only_uses_the_past(monkeypatch):
    monkeypatch.setattr(team, "MIN_FACTOR", 1.0)
    changes = fake_changes()
    cut = changes["night"].index.searchsorted(pd.Timestamp("2009-01-01"))
    altered = {k: v.copy() for k, v in changes.items()}
    altered["session"].iloc[cut:] *= -3
    books = []
    for data in (changes, altered):
        u = team.universe(data)
        books.append(team.run_process(u, team.evidence(u)))
    first, second = (b.returns[:"2008-12-31"] for b in books)
    assert first.abs().sum() > 0
    pd.testing.assert_series_equal(first, second)
    pd.testing.assert_series_equal(*(b.weights[2009].dropna() for b in books))


def test_shuffle_keeps_days_together_and_finds_a_planted_pattern(monkeypatch):
    changes = fake_changes()
    mixed = team.shuffled(changes, 1)
    a = (changes["night"] + changes["session"]).corr().to_numpy()
    b = (mixed["night"] + mixed["session"]).corr().to_numpy()
    np.testing.assert_allclose(a, b, atol=0.05)
    # Un mercado que rebota siempre: el proceso debe ganar, y dejar de ganar al barajar.
    session = changes["session"]
    for t in range(1, len(session)):
        session.iloc[t] -= 0.6 * session.iloc[t - 1]
    sharpes = []
    for data in (changes, team.shuffled(changes, 2)):
        u = team.universe(data)
        r = team.run_process(u, team.evidence(u)).returns
        sharpes.append(r.mean() / r.std() * 252**0.5)
    assert sharpes[0] > 1.5 > 0.8 > sharpes[1]


def test_switch_off_after_thirty_bad_trades():
    u = team.universe(fake_changes())
    trades = team.simulate(u)
    vector = int(np.bincount(trades.owner).argmax())
    mine = np.nonzero(trades.owner == vector)[0]
    start = int(trades.closed[mine[len(mine) // 2]])
    result = trades.result.copy()
    later = mine[trades.closed[mine] >= start]
    result[later] = -20
    rng = np.random.default_rng(0)
    end = len(u.index)
    off = team.switched_off(replace(trades, result=result), vector, start, end, rng)
    assert start < off < end


def test_roll_days_follow_the_expiry_rules():
    days = pd.bdate_range("2024-01-01", "2024-12-31")
    es = roll_days("ES=F", days)
    assert es[es].index.strftime("%m-%d").tolist() == ["03-18", "06-24", "09-23", "12-23"]
    assert roll_days("CL=F", days).sum() == 12


def test_roll_gap_is_removed_and_holdout_is_never_loaded(tmp_path):
    days = pd.bdate_range("2024-01-01", "2025-12-31")
    price = np.where(days < "2024-03-18", 100.0, 150.0) + np.arange(len(days)) * 0.01
    frame = pd.DataFrame({k: price for k in ("open", "high", "low", "close")}, index=days)
    for symbol in [*CONTRACTS, "VIXY"]:
        frame.to_parquet(tmp_path / f"{symbol.replace('=', '_')}.parquet")
    changes = load_changes(tmp_path)
    assert changes["night"].index[-1] < pd.Timestamp("2025-10-29")
    assert changes["night"].loc["2024-03-18", "ES=F"] == 0
    assert (changes["night"]["ES=F"].abs() < 1).all()
