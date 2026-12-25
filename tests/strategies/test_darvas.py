import numpy as np
import pandas as pd
import pytest
from synthetic_bars import day_bars, random_walk

from cuantitative_trading.strategies import assert_causal
from cuantitative_trading.strategies.darvas import (
    DarvasIntraday,
    DarvasSwing,
    box_positions,
    daily_bars,
    intraday_variants,
    swing_variants,
)


def boxes(rows, reference=100.0, confirm=3, can_enter=None):
    high, low, close = np.array(rows, float).T
    n = len(rows)
    allowed = np.ones(n, bool) if can_enter is None else np.array(can_enter, bool)
    none = np.zeros(n, bool)
    return box_positions(high, low, close, np.full(n, reference), confirm, allowed, none).tolist()


# Techo 110 y suelo 104, confirmados en la quinta barra.
BOX = [(110, 105, 108), (109, 104, 106), (109, 105, 106), (108, 105, 107), (108, 105, 107)]


def test_buys_on_close_above_a_complete_box():
    assert boxes([*BOX, (112, 107, 111)]) == [0] * 5 + [1]
    assert boxes([*BOX, (112, 107, 109)]) == [0] * 6  # lo supera, pero no cierra por encima


def test_no_box_without_three_bars_or_without_a_new_high():
    assert boxes([*BOX[:4], (112, 107, 111)]) == [0] * 5  # el suelo solo lleva dos barras
    assert boxes([*BOX, (112, 107, 111)], reference=120) == [0] * 6


def test_close_below_the_box_discards_it():
    assert boxes([*BOX, (105, 100, 103), (112, 103, 111)], reference=109)[-1] == 0


def test_exit_uses_close_below_the_floor():
    entry = [*BOX, (112, 107, 111)]
    assert boxes([*entry, (111, 103, 104), (105, 102, 103)])[-2:] == [1, 0]


def test_a_higher_box_raises_the_exit():
    second = [(120, 112, 118), (118, 111, 115), (118, 112, 115), (118, 112, 115), (118, 112, 115)]
    path = [*BOX, (112, 107, 111), *second]
    assert boxes([*path, (112, 109, 110)])[-1] == 0  # 110 está bajo el nuevo suelo, 111
    assert boxes([*path[:-1], (112, 109, 110)])[-1] == 1  # la caja aún no está completa


def test_blocked_breakout_starts_a_new_box():
    later = [(112, 107, 111), (111, 108, 110), (111, 108, 110), (111, 108, 110), (114, 110, 113)]
    allowed = [True] * 5 + [False] + [True] * 4
    assert boxes([*BOX, *later], can_enter=allowed) == [0] * 9 + [1]


def test_intraday_variants_are_causal_and_live_matches_backtest():
    bars = random_walk(30, seed=1, vol=0.001)
    rng = np.random.default_rng(0)
    bars = bars.drop(bars.index[rng.choice(len(bars), 60, replace=False)])  # huecos
    cuts = sorted(rng.choice(np.arange(1, len(bars)), 40, replace=False))
    for strategy in intraday_variants(5):
        assert_causal(strategy, bars, cuts)
        full = strategy.targets(bars)
        assert full.abs().sum() > 0
        assert strategy.target(bars.iloc[: cuts[-1]]) == full.iloc[cuts[-1] - 1]
        late = strategy.closing_minute(bars.index) >= 15 * 60 + 30
        opened = (full != 0) & (full.groupby(bars.index.normalize()).shift(1).fillna(0) == 0)
        assert not opened[late].any()


def test_short_side_mirrors_the_long_side():
    flat = day_bars("2024-01-02", [100.0] * 78)
    path = [101, 100.5, 100.6, 100.6, 100.6, 101.5, 102, 102]
    up = pd.concat([flat, day_bars("2024-01-03", path)])
    down = pd.concat([flat, day_bars("2024-01-03", 200 - np.array(path))])
    strategy = DarvasIntraday(5, short=True)
    assert strategy.targets(up).iloc[-8:].tolist() == [0] * 5 + [1] * 3
    assert strategy.targets(down).tolist() == (-strategy.targets(up)).tolist()
    assert (DarvasIntraday(5).targets(down) == 0).all()


def test_volume_filter_needs_more_than_usual():
    path = [101, 100.5, 100.6, 100.6, 100.6, 101.5, 102, 102]
    for last_volume, expected in ((1000.0, 0), (1001.0, 1)):
        past = [
            day_bars(str(d.date()), [100.0] * 8) for d in pd.bdate_range("2024-01-02", periods=14)
        ]
        bars = pd.concat([*past, day_bars("2024-01-22", path, volume=last_volume)])
        assert DarvasIntraday(5, volume=True).targets(bars).iloc[-1] == expected


def rising_days():
    days = daily_bars(random_walk(600, minutes=30, seed=3, vol=0.002))
    prices = ["open", "high", "low", "close"]
    days[prices] = days[prices].mul(np.exp(0.002 * np.arange(len(days))), axis=0)
    return days


def test_swing_variants_are_causal():
    days = rising_days()
    for strategy in swing_variants():
        assert_causal(strategy, days, list(range(250, 600, 7)))
        assert strategy.targets(days).sum() > 0


def test_weekly_only_decides_on_the_last_session_of_the_week():
    days = rising_days()
    targets = DarvasSwing(lookback=5, confirm=1, weekly=True).targets(days)
    changed = targets.index[targets.diff().fillna(0) != 0]
    assert len(changed) > 3
    # Viernes, o jueves si el viernes es festivo.
    assert set(changed.dayofweek) <= {3, 4}


def test_daily_bars():
    bars = pd.concat([day_bars("2024-01-02", [10, 12, 9], [11, 8, 10])])
    row = daily_bars(bars).loc["2024-01-02"]
    assert row.tolist() == [10, 12, 8, 10, 3000]


def test_rejects_bad_parameters():
    with pytest.raises(ValueError):
        DarvasIntraday(5, confirm=0)
    with pytest.raises(ValueError):
        DarvasSwing(lookback=1)
