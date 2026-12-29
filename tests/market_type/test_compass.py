import numpy as np
import pandas as pd

from cuantitative_trading.market_type.compass import (
    horizon_table,
    indicators,
    last_half_hour,
    learn,
    luck,
    month_turn,
    rate,
    shifted_aucs,
    staged,
)
from cuantitative_trading.market_type.levels import SECTORS
from cuantitative_trading.market_type.warning import auc


def world(n=3000, seed=0, pull=0.0):
    """Mercado con deriva y volatilidad cambiante; pull > 0 hace que el crédito anticipe."""
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2003-01-02", periods=n)
    sigma = np.where((np.arange(n) // 120) % 3 == 2, 0.02, 0.007)

    def path(scale, drift=0.0):
        return pd.Series(100 * np.exp(np.cumsum(drift + scale * rng.standard_normal(n))), index)

    risky, safe = path(0.003), path(0.003)
    credit = (np.log(risky).diff(20) - np.log(safe).diff(20)).shift(1).fillna(0).to_numpy()
    close = 100 * np.exp(np.cumsum(0.0003 + sigma * rng.standard_normal(n) + pull * credit))
    close = pd.Series(close, index)
    prices = pd.DataFrame({"open": close.shift(1).fillna(100), "close": close, "adjclose": close})
    market = {
        "sectors": pd.DataFrame({k: path(sigma) for k in SECTORS}),
        "risky": risky,
        "safe": safe,
        "vix": pd.Series(sigma * 1600 * np.exp(0.1 * rng.standard_normal(n)), index),
        "short_rate": 2 + path(0.001) / 100,
        "long_rate": 3 + pd.Series(np.cumsum(0.03 * rng.standard_normal(n)), index),
        "copper": path(0.015),
        "gold": path(0.01),
    }
    return prices, market


def test_indicators_do_not_use_the_future():
    prices, market = world()
    whole = indicators(prices["adjclose"], market)
    part = indicators(prices["adjclose"].iloc[:2000], {k: v.iloc[:2000] for k, v in market.items()})
    pd.testing.assert_frame_equal(part, whole.iloc[:2000], check_freq=False)


def test_month_turn_counts_the_next_sessions():
    index = pd.bdate_range("2024-01-01", "2024-03-29")
    share = month_turn(index, 5)
    # Tras el viernes 26 de enero: 29 y 30 no cuentan; 31, 1 y 2 sí.
    assert np.isclose(share["2024-01-26"], 3 / 5)
    assert share["2024-01-10"] == 0


def test_all_shifts_match_the_direct_calculation():
    rng = np.random.default_rng(3)
    x, up = rng.integers(0, 9, (400, 2)).astype(float), rng.integers(0, 2, 400)
    fast = shifted_aucs(x, up)
    for s in (0, 1, 57, 399):
        for k in range(2):
            assert np.isclose(fast[s, k], auc(np.roll(x[:, k], s), up))


def test_family_correction_controls_false_alarms():
    rng = np.random.default_rng(1)
    any_plain = any_fixed = 0
    for _ in range(100):
        x = pd.DataFrame(rng.standard_normal((1500, 8))).rolling(20, min_periods=1).mean()
        result = luck(x.to_numpy(), rng.integers(0, 2, 1500))
        any_plain += (result["p"] < 0.05).any()
        any_fixed += (result["p_familia"] < 0.05).any()
    assert any_fixed <= 12 < any_plain


def test_learning_only_sees_known_answers():
    prices, market = world(2500)
    table = horizon_table(prices, indicators(prices["adjclose"], market), 21)
    names = [c for c in table if c != "futuro"]
    whole, cut = learn(table, names, 22), len(table) - 200
    changed = table.copy()
    changed.iloc[cut:, changed.columns.get_loc("futuro")] = 1.0
    pd.testing.assert_frame_equal(learn(changed, names, 22).iloc[:cut], whole.iloc[:cut])


def test_a_real_signal_is_found_and_pays():
    prices, market = world(4000, pull=0.05)
    signals = indicators(prices["adjclose"], market)
    table = horizon_table(prices, signals, 5)
    result = rate(table, [c for c in table if c != "futuro"], 3, 6, 63)
    assert result.loc["credito", "p_corregida"] < 0.05
    money = staged(table["credito"], prices, market["short_rate"], 5, samples=500)
    assert money["dif"] > 0


def test_last_half_hour_enters_after_the_signal():
    rng = np.random.default_rng(0)
    days = pd.bdate_range("2019-01-02", periods=200, tz="America/New_York")
    index = pd.DatetimeIndex(
        [d + pd.Timedelta(minutes=570 + 5 * k) for d in days for k in range(78)]
    )
    close = pd.Series(100 * np.exp(np.cumsum(0.001 * rng.standard_normal(len(index)))), index)
    bars = pd.DataFrame({"open": close.shift(1).fillna(100), "high": close, "low": close})
    bars = bars.assign(close=close, volume=1.0)
    bars["high"], bars["low"] = (
        bars[["open", "close"]].max(axis=1),
        bars[["open", "close"]].min(axis=1),
    )
    table = last_half_hour(bars)
    changed = bars.copy()
    changed.iloc[-6:, :4] *= 1.03
    other = last_half_hour(changed)
    columns = ["primera_media", "hasta_1530"]
    pd.testing.assert_frame_equal(other[columns], table[columns])
    final = bars.iloc[-6:]
    assert np.isclose(table["futuro"].iloc[-1], final["close"].iloc[-1] / final["open"].iloc[0] - 1)
