import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.strategies import assert_causal
from cuantitative_trading.strategies.mean_reversion import (
    GapFade,
    SessionMeanReversion,
    reversion_variants,
)

from ..backtest.synthetic_bars import day_bars, random_walk


def test_every_variant_is_causal_and_live_matches_backtest():
    bars = random_walk(36, minutes=15, seed=1)
    rng = np.random.default_rng(0)
    bars = bars.drop(bars.index[rng.choice(len(bars), 25, replace=False)])  # huecos
    cuts = sorted(rng.choice(np.arange(1, len(bars)), 60, replace=False))
    for strategy in reversion_variants(15):
        assert_causal(strategy, bars, cuts)
        full = strategy.targets(bars)
        assert full.abs().sum() > 0
        assert full.isin([-1.0, 0.0, 1.0]).all()
        for cut in cuts[-8:]:
            assert strategy.target(bars.iloc[:cut]) == full.iloc[cut - 1]


def with_distance(strategy, values, start="09:30"):
    """Fuerza la distancia a la media para probar solo las reglas de entrada y salida."""
    bars = day_bars("2024-01-02", np.full(len(values), 100.0), minutes=30, start=start)
    strategy.distance = lambda _: pd.Series(values, index=bars.index, dtype=float)
    return strategy.targets(bars).tolist()


def test_enters_against_the_move_and_exits_at_the_mean():
    strategy = SessionMeanReversion(30, entry=1.5, stop=3.0)
    assert with_distance(strategy, [1, 1.6, 0.5, -0.1, -1.6, 0]) == [0, -1, -1, 0, 1, 0]


def test_stop_ends_the_day():
    strategy = SessionMeanReversion(30, entry=1.5, stop=3.0)
    assert with_distance(strategy, [2, 3.1, 2, 2]) == [-1, 0, 0, 0]
    free = SessionMeanReversion(30, entry=1.5, stop=None)
    assert with_distance(free, [2, 3.1, 2, 2]) == [-1, -1, -1, -1]


def test_no_new_entries_from_15():
    strategy = SessionMeanReversion(30)
    assert with_distance(strategy, [2, 2], start="14:30") == [0, 0]


@pytest.mark.parametrize("gap, side", [(1.02, -1.0), (0.98, 1.0), (1.001, 0.0)])
def test_gap_fade(gap, side):
    """Huecos habituales del 1 %; solo se opera uno mayor, y hasta cerrarlo."""
    price, days = 100.0, []
    for i, date in enumerate(pd.bdate_range("2024-01-02", periods=5)):
        price *= 1.01 if i % 2 else 1 / 1.01
        days.append(day_bars(str(date.date()), np.full(13, price), minutes=30))
    path = np.full(13, price * gap)
    path[6:] = price  # el hueco se cierra a las 13:00
    days.append(day_bars("2024-01-09", path, minutes=30))
    got = GapFade(30, lookback=4).targets(pd.concat(days)).iloc[-13:]
    assert got.tolist() == [side] * 6 + [0.0] * 7
