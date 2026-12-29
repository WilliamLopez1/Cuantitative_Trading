import numpy as np
import pandas as pd
import pytest
from synthetic_bars import day_bars, random_walk

from cuantitative_trading.backtest.velez import claims, five_minutes
from cuantitative_trading.strategies import assert_causal
from cuantitative_trading.strategies.velez import (
    Velez,
    _follow,
    candle_signals,
    group_candles,
    velez_variants,
)


def candles_from(rows):
    """Velas a partir de (apertura, máximo, mínimo, cierre)."""
    index = pd.date_range("2024-01-02 09:30", periods=len(rows), freq="2min", tz="America/New_York")
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index, dtype=float)


def quiet(n=230):
    """Velas pequeñas alternas alrededor de 100: medias planas y juntas."""
    up, down = (99.95, 100.10, 99.90, 100.05), (100.05, 100.10, 99.90, 99.95)
    return [up if i % 2 else down for i in range(n)]


def last_signals(*rows):
    return candle_signals(candles_from([*quiet(), *rows])).iloc[-1]


def test_elephant_from_a_narrow_state_clears_the_previous_candles():
    up = last_signals((100.0, 100.52, 99.99, 100.5))
    assert (up["elephant"], up["clearing"]) == (1, 1)
    down = last_signals((100.0, 100.01, 99.48, 99.5))
    assert (down["elephant"], down["clearing"]) == (-1, -1)


def test_elephant_must_be_big_and_solid():
    assert last_signals((100.0, 100.12, 99.99, 100.11))["elephant"] == 0  # no llega a 1,3 veces
    assert last_signals((100.0, 101.0, 99.99, 100.5))["elephant"] == 0  # demasiada mecha


def test_no_clearing_when_a_gap_did_the_work_or_the_averages_are_apart():
    gap = last_signals((100.4, 100.92, 100.39, 100.9))
    assert (gap["elephant"], gap["clearing"]) == (1, 0)
    ramp = [(100 + i, 100.6 + i, 99.9 + i, 100.5 + i) for i in np.arange(1, 31) * 0.4]
    wide = last_signals(*ramp, (112.4, 114.5, 112.3, 114.4))
    assert (wide["elephant"], wide["narrow"], wide["clearing"]) == (1, False, 0)


def test_tail_needs_two_thirds_and_the_trend():
    ramp = [(100 + d, 100.12 + d, 99.98 + d, 100.1 + d) for d in np.arange(1, 41) * 0.02]
    ma = np.mean([row[3] for row in ramp[-20:]])
    top = ramp[-1][3]
    good = (top, top + 0.03, ma, top + 0.02)
    assert last_signals(*ramp, good)["tail"] == 1
    assert last_signals(*ramp, (top - 0.1, top + 0.03, ma, top + 0.02))["tail"] == 0
    assert last_signals(good)["tail"] == 0  # sin tendencia


def follow(prices, side=1.0, stop=99.0, minutes=2):
    """Entra al cierre de la primera vela, con barras planas en `prices`."""
    bars = day_bars("2024-01-02", prices, minutes=1)
    candles = group_candles(bars, minutes)
    entry, stops = np.zeros(len(bars)), np.full(len(bars), np.nan)
    entry[1], stops[1] = side, stop
    return _follow(bars, candles, entry, stops).tolist()


def test_initial_stop_is_touched_by_the_low():
    assert follow([100, 100, 99.5, 99.01, 99.0, 100]) == [0, 1, 1, 1, 0, 0]
    assert follow([100, 100, 100.5, 101, 101], side=-1.0, stop=101.0) == [0, -1, -1, 0, 0]


def test_trailing_stop_starts_after_two_winning_candles():
    # Velas: [100, 100] [101, 101.5] [102, 103] y luego baja hasta tocar 101,99.
    path = [100, 100, 101, 101.5, 102, 103, 102.5, 101.99, 105]
    assert follow(path) == [0, 1, 1, 1, 1, 1, 1, 0, 0]
    # Con una sola vela ganadora sigue valiendo el stop inicial.
    assert follow([100, 100, 101, 101.5, 100.5, 99.5]) == [0, 1, 1, 1, 1, 1]


def test_position_does_not_carry_to_the_next_session():
    bars = pd.concat([day_bars(d, [100.0] * 4, minutes=1) for d in ("2024-01-02", "2024-01-03")])
    entry, stops = np.zeros(8), np.full(8, 90.0)
    entry[1] = 1
    out = _follow(bars, group_candles(bars, 2), entry, stops)
    assert out.tolist() == [0, 1, 1, 1, 0, 0, 0, 0]


def test_opening_breaks_the_first_candle_only_from_a_narrow_state():
    flat = [
        day_bars(d, [100.0, 100.1] * 195, [100.1, 100.0] * 195, minutes=1)
        for d in ("2024-01-02", "2024-01-03")
    ]
    path = [100.0, 100.1, 100.05, 100.3, 100.4, 100.4]
    bars = pd.concat([*flat, day_bars("2024-01-04", path, minutes=1)])
    strategy = Velez(1, "open", 2)
    assert strategy.targets(bars).iloc[-6:].tolist() == [0, 0, 0, 1, 1, 1]
    late = pd.concat([*flat, day_bars("2024-01-04", [100.0] * 25 + [101.0] * 5, minutes=1)])
    assert strategy.targets(late).iloc[-30:].abs().sum() == 0


def test_group_candles_marks_a_missing_last_minute():
    bars = day_bars("2024-01-02", [1, 2, 3, 4, 5, 6], minutes=1).drop(
        pd.Timestamp("2024-01-02 09:33", tz="America/New_York")
    )
    candles = group_candles(bars, 2)
    assert candles["complete"].tolist() == [True, False, True]
    assert candles["close"].tolist() == [2, 3, 6]
    assert candles["last"].tolist() == [1, 2, 4]


def test_variants_are_causal_and_never_open_late():
    bars = random_walk(12, minutes=1, seed=2, vol=0.0004)
    rng = np.random.default_rng(0)
    bars = bars.drop(bars.index[rng.choice(len(bars), 40, replace=False)])  # huecos
    cuts = sorted(rng.choice(np.arange(1, len(bars)), 40, replace=False))
    for strategy in velez_variants():
        assert_causal(strategy, bars, cuts)
        full = strategy.targets(bars)
        assert full.abs().sum() > 0
        assert strategy.target(bars.iloc[: cuts[-1]]) == full.iloc[cuts[-1] - 1]
        previous = full.groupby(bars.index.normalize()).shift(1).fillna(0)
        opened = (full != 0) & (full != previous)
        assert not opened[strategy.closing_minute(bars.index) >= 15 * 60 + 30].any()


def test_claims_show_no_edge_on_a_random_walk():
    table = claims("X", random_walk(150, minutes=1, seed=4, vol=0.0004), 2).set_index("group")
    assert table.loc["elephant", "target_first"] == pytest.approx(0.5, abs=0.04)
    assert table.loc["solid_candle", "next_same_color"] == pytest.approx(0.5, abs=0.03)


def test_five_minutes_matches_the_minute_bars():
    bars = day_bars("2024-01-02", np.arange(1.0, 11), minutes=1)
    out = five_minutes(bars)
    assert out.index.minute.tolist() == [30, 35]
    assert out[["open", "high", "low", "close", "volume"]].to_numpy().tolist() == [
        [1, 5, 1, 5, 5000],
        [6, 10, 6, 10, 5000],
    ]


def test_rejects_bad_parameters():
    for args in ((5, "clearing", 5), (1, "otra", 2), (1, "tail", 7)):
        with pytest.raises(ValueError):
            Velez(*args)
