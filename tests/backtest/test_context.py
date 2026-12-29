import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.backtest import context as mod


def make_bars(days=60, seed=3, minutes=15):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2024-01-02", periods=days, tz="America/New_York")
    per_day = 390 // minutes
    index = pd.DatetimeIndex(
        [d + pd.Timedelta(minutes=570 + minutes * i) for d in dates for i in range(per_day)]
    )
    close = 100 * np.exp(np.cumsum(rng.normal(0, 2e-3, len(index))))
    open_ = np.r_[100, close[:-1]]
    wick = rng.uniform(0, 0.05, len(index))
    high, low = np.maximum(open_, close) + wick, np.minimum(open_, close) - wick
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": 1.0}, index=index
    )


@pytest.mark.parametrize("cut", [700, 701, 702, 703, 727])
def test_nothing_sees_the_future_except_magic(cut):
    bars = make_bars()
    whole, part = mod.prepare(bars, 15), mod.prepare(bars.iloc[:cut], 15)
    keep = [c for c in whole if not c.startswith("magic")]
    pd.testing.assert_frame_equal(whole[keep].iloc[:cut], part[keep])


def test_divergence_is_known_five_bars_after_the_pivot():
    price = np.full(40, 100.0)
    osc = np.full(40, 50.0) + np.arange(40) * 1e-3
    price[10], osc[10] = 95, 20
    price[20], osc[20] = 94, 30
    bars = pd.DataFrame({"low": price, "high": price + 1})
    known, magic = mod.divergences(bars, pd.Series(osc))
    assert np.flatnonzero(magic == 1).tolist() == [20]
    assert np.flatnonzero(known == 1).tolist() == [25]


def test_no_divergence_if_oscillator_confirms_the_low():
    price, osc = np.full(40, 100.0), np.full(40, 50.0) + np.arange(40) * 1e-3
    price[10], osc[10], price[20], osc[20] = 95, 30, 94, 20
    known, _ = mod.divergences(pd.DataFrame({"low": price, "high": price + 1}), pd.Series(osc))
    assert not (known == 1).any()


def test_context_names():
    got = mod.context(np.array([1, 1, 1, -1]), np.array([1, -1, 0, 9]))
    assert got.tolist() == ["a favor", "en contra", "lateral", "indefinido"]


def fake_trades(means, n=200):
    rng = np.random.default_rng(0)
    dates = pd.bdate_range("2016-01-04", periods=n)
    parts = [
        pd.DataFrame({"date": dates, "net": rng.normal(m, 1e-3, n), "rule": r, "context": c})
        for (r, c), m in means.items()
    ]
    return pd.concat(parts)


def test_choose_keeps_best_and_skips_losers():
    t = fake_trades(
        {("rsi", "lateral"): 1e-3, ("macd", "lateral"): 3e-3, ("rsi", "a favor"): -1e-3}
    )
    picks = mod.choose(t)
    assert set(picks) == {"lateral"} and picks["lateral"][0] == "macd"


def test_learned_plan_only_trades_chosen_year_and_context():
    index = pd.DatetimeIndex(["2019-01-02", "2020-01-02", "2020-01-03"])
    ind = pd.DataFrame({r: 1.0 for r in mod.CANDIDATES}, index=index)
    for r in mod.CANDIDATES:
        ind[f"leave_{r}"] = 0.0
    ind["state"] = [0.0, 0.0, 1.0]
    signal, origin, _ = mod.learned_plan(ind, {2020: {"lateral": ("rsi", 2.0)}})
    assert signal.tolist() == [0, 1, 0]
    assert mod.CANDIDATES[origin[1]] == "rsi"


def test_shuffle_keeps_bars_valid_and_total_move():
    bars = make_bars()
    fake = mod.shuffle(bars, np.random.default_rng(1))
    assert (fake["high"] >= fake[["open", "close"]].max(axis=1) - 1e-9).all()
    assert fake["close"].iloc[-1] == pytest.approx(bars["close"].iloc[-1])
