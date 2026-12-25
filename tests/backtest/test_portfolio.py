import json

import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.backtest import portfolio
from cuantitative_trading.backtest.costs import CostModel
from cuantitative_trading.backtest.portfolio import (
    System,
    add_noise,
    build_systems,
    combine,
    drawdown_quantiles,
    equal_weights,
    position_risk,
    risk_weights,
    sharpe_difference,
)

from .synthetic_bars import random_walk

DAYS = pd.bdate_range("2024-01-01", periods=300, name="date")


def system(volatility, resize=True, returns=0.001):
    def series(value):
        return pd.Series(value, index=DAYS)

    return System(series(returns), series(0.0), series(volatility), series(resize), series(0.0))


def test_risk_weights_are_inverse_to_volatility_and_sum_to_one():
    weights = risk_weights({"a": system(0.01), "b": system(0.03)})
    assert weights.iloc[-1].tolist() == pytest.approx([0.75, 0.25])


def test_an_open_position_keeps_the_weight_it_was_bought_with():
    vol = pd.Series(0.01, index=DAYS)
    vol.iloc[100:] = 0.03
    resize = pd.Series(True, index=DAYS)
    resize.iloc[95:110] = False
    held = risk_weights({"a": system(vol, resize), "b": system(0.01)})["a"]
    assert held.iloc[95:110].tolist() == pytest.approx([0.5] * 15)
    assert held.iloc[110] == pytest.approx(0.25)


def test_position_risk_ignores_the_current_session():
    changes = pd.Series(np.random.default_rng(1).normal(0, 0.01, 300), index=DAYS)
    changed = changes.copy()
    changed.iloc[200] = 0.5
    before, after = position_risk(changes), position_risk(changed)
    assert after.iloc[200] == before.iloc[200]
    assert after.iloc[201] > before.iloc[201]


def test_combine_skips_warmup_and_adds_the_weighted_returns():
    systems = {"a": system(0.01, returns=0.01), "b": system(0.01, returns=-0.02)}
    total, _, parts = combine(systems, equal_weights(systems))
    assert len(total) == len(DAYS) - portfolio.WARMUP
    assert total.iloc[0] == pytest.approx(-0.005)
    assert parts.sum(axis=1).tolist() == pytest.approx(total.tolist())


def test_weights_do_not_change_when_the_future_changes():
    bars = random_walk(260, minutes=5, seed=3)
    days = bars.index.normalize()
    cut = days.unique()[230]
    other = bars.copy()
    other.loc[days >= cut, ["open", "high", "low", "close"]] *= 1.5
    frames = [risk_weights(build_systems({"QQQ": b}, CostModel(), 50_000)) for b in (bars, other)]
    pd.testing.assert_frame_equal(frames[0].iloc[:231], frames[1].iloc[:231])


def test_noise_keeps_bars_consistent_and_zero_noise_changes_nothing():
    bars = random_walk(5, minutes=5, seed=3)
    noisy = add_noise(bars, 0.2, np.random.default_rng(0))
    body = noisy[["open", "close"]]
    assert (noisy["high"] >= body.max(axis=1)).all() and (noisy["low"] <= body.min(axis=1)).all()
    same = add_noise(bars, 0.0, np.random.default_rng(0))
    pd.testing.assert_frame_equal(same, bars, check_exact=False)


def test_drawdown_quantiles_and_sharpe_difference():
    r = pd.Series(np.random.default_rng(2).normal(0.0005, 0.01, 500))
    found = drawdown_quantiles(r, samples=200)
    assert 0 < found["dd_mc_median"] < found["dd_mc_95"] < 1
    same = sharpe_difference(r, r * 2, samples=200)
    assert same["diff"] == pytest.approx(0) and same["high"] == pytest.approx(0)


def test_main_never_uses_the_reserved_sessions(tmp_path):
    for seed, symbol in enumerate(portfolio.MARKETS):
        random_walk(230, minutes=5, seed=seed).to_parquet(tmp_path / f"{symbol}.parquet")
    index = pd.read_parquet(tmp_path / "QQQ.parquet").index
    reserved = str(index.normalize().unique()[225].date())
    out = tmp_path / "out"
    portfolio.main(["--bars", str(tmp_path), "--out", str(out), "--holdout-start", reserved])
    saved = pd.read_csv(out / "returns_variants.csv", index_col=0)
    assert saved.index.max() < reserved
    assert len(saved) == 225 - portfolio.WARMUP
    assert json.loads((out / "manifest.json").read_text())["last_session"] < reserved
