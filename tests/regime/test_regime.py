import json

import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.regime import (
    MarketState,
    RegimeDetector,
    RegimeSelector,
    selector_variants,
)
from cuantitative_trading.regime.run import common_sessions, main, state_evidence
from cuantitative_trading.strategies import assert_causal

from ..backtest.synthetic_bars import day_bars, random_walk


def market(phi, sessions=60, seed=0, minutes=30, vol=0.002):
    """Mercado SINTÉTICO: phi > 0 continúa, phi < 0 revierte, 0 es paseo aleatorio."""
    rng = np.random.default_rng(seed)
    price, frames = 100.0, []
    for date in pd.bdate_range("2024-01-02", periods=sessions):
        steps, previous = [], 0.0
        for noise in rng.normal(0, vol, 390 // minutes):
            previous = phi * previous + noise
            steps.append(previous)
        path = price * np.exp(np.r_[0, np.cumsum(steps)])
        frames.append(day_bars(str(date.date()), path[:-1], path[1:], minutes=minutes))
        price = path[-1]
    return pd.concat(frames)


def test_random_walk_gives_standard_normal_z():
    z = [
        RegimeDetector(30).measure(market(0.0, sessions=32, seed=s))["trend_z"].iloc[-1]
        for s in range(300)
    ]
    assert abs(np.mean(z)) < 0.25
    assert 0.85 < np.std(z) < 1.15


@pytest.mark.parametrize(
    "phi, right, wrong", [(0.4, "tendencia", "lateral"), (-0.4, "lateral", "tendencia")]
)
def test_recognises_trending_and_reverting_markets(phi, right, wrong):
    states = RegimeDetector(30).classify(market(phi))["state"].iloc[20 * 13 :]
    assert (states == right).mean() > 0.7
    assert (states == wrong).mean() < 0.02


def test_turbulence_wins():
    bars = pd.concat([market(0.4, 30)])
    last = bars.index.normalize() == bars.index[-1].normalize()
    move = bars["close"] / bars["open"]
    bars.loc[last, "close"] = (bars["open"] * move**6)[last]
    bars["high"] = bars[["open", "close"]].max(axis=1)
    bars["low"] = bars[["open", "close"]].min(axis=1)
    info = RegimeSelector(30).explain(bars)
    assert info["state"] == "turbulento"
    assert info["strategy"] is None and info["target"] == 0.0


def test_hysteresis_avoids_flicker():
    step = RegimeDetector(30)._next
    trend, undefined = MarketState.TREND, MarketState.UNDEFINED
    assert step(undefined, 0.7, 1.0) is undefined
    assert step(trend, 0.7, 1.0) is trend
    assert step(trend, 0.4, 1.0) is undefined
    assert step(trend, -1.2, 1.0) is MarketState.RANGE


def test_selector_is_causal_with_gaps_and_uses_the_right_strategy():
    bars = random_walk(45, minutes=15, seed=3)
    rng = np.random.default_rng(0)
    bars = bars.drop(bars.index[rng.choice(len(bars), 25, replace=False)])
    cuts = sorted(rng.choice(np.arange(1, len(bars)), 60, replace=False))
    for selector in selector_variants(15):
        assert_causal(selector, bars, cuts)
        states = selector.detector.classify(bars)["state"]
        full = selector.targets(bars)
        for state in MarketState:
            strategy = selector.by_state.get(state)
            expected = strategy.targets(bars) if strategy else full * 0
            pd.testing.assert_series_equal(
                full[states == state], expected[states == state], check_names=False
            )


def test_only_the_last_20_sessions_matter():
    """La simulación en vivo puede pasar un historial recortado."""
    bars = random_walk(50, minutes=30, seed=5)
    recent = bars[bars.index.normalize() >= bars.index.normalize().unique()[-21]]
    long, short = RegimeSelector(30).explain(bars), RegimeSelector(30).explain(recent)
    assert long == short


def test_explain_is_json_and_admits_little_history():
    bars = random_walk(5)
    info = RegimeSelector(5).explain(bars)
    assert json.loads(json.dumps(info, allow_nan=False)) == info
    assert info["state"] == "indefinido" and info["trend_z"] is None and info["target"] == 0
    assert info["as_of"].endswith("16:00:00-05:00")


def test_evidence_detects_real_persistence():
    real = state_evidence(market(0.4, 80), RegimeSelector(30)).set_index("state")
    assert real.loc["tendencia", "continuation_low"] > 0
    assert real.loc["todos", "share"] == 1.0


def test_command_writes_everything_and_hides_the_holdout(tmp_path):
    for symbol, seed in (("AAA", 1), ("BBB", 2)):
        random_walk(50, minutes=30, seed=seed).to_parquet(tmp_path / f"{symbol}.parquet")
    out = tmp_path / "out"
    paths = ["--bars", str(tmp_path), "--out", str(out)]
    # 50 sesiones desde el 2 de enero; las 10 últimas empiezan el 27 de febrero.
    main([*paths, "--interval", "30m", "--symbols", "AAA", "BBB", "--holdout-start", "2024-02-27"])
    returns = pd.read_csv(out / "returns_variants.csv", index_col="date")
    assert returns.shape == (40, 16) and returns.notna().all().all()
    assert json.loads((out / "manifest.json").read_text())["variants_tested"] == 16
    assert (out / "states.csv").exists()


def test_common_sessions_drops_days_missing_in_any_symbol():
    full = random_walk(5, minutes=30)
    days = full.index.normalize()
    shared = common_sessions({"AAA": full, "BBB": full[days != days.unique()[2]]})
    assert shared["AAA"].index.equals(shared["BBB"].index)
    assert shared["AAA"].index.normalize().nunique() == 4


def test_vwap_option_reaches_the_selector():
    names = [s.by_state[MarketState.TREND].name for s in selector_variants(5, vwap=True)]
    assert names == ["noise_L14_k1_vwap"] * 2
