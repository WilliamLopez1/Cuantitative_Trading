import numpy as np
import pandas as pd
import pytest
from synthetic_bars import day_bars, random_walk

from cuantitative_trading.strategies import (
    FirstHalfHourMomentum,
    NoiseAreaMomentum,
    Strategy,
    assert_causal,
    default_variants,
)


def test_every_variant_is_causal_and_live_matches_backtest():
    bars = random_walk(36, minutes=15, seed=1)
    rng = np.random.default_rng(0)
    bars = bars.drop(bars.index[rng.choice(len(bars), 25, replace=False)])  # huecos
    cuts = sorted(rng.choice(np.arange(1, len(bars)), 60, replace=False))
    for strategy in default_variants(15):
        assert_causal(strategy, bars, cuts)
        full = strategy.targets(bars)
        for cut in cuts[-8:]:
            assert strategy.target(bars.iloc[:cut]) == full.iloc[cut - 1]
        assert full.isin([-1.0, 0.0, 1.0]).all()


def test_audit_detects_look_ahead():
    class Cheater(Strategy):
        name = "tramposa"

        def targets(self, bars):
            return np.sign(bars["close"].shift(-1) - bars["close"]).fillna(0.0)

    bars = random_walk(3)
    with pytest.raises(AssertionError, match="futura"):
        assert_causal(Cheater(5), bars, [50, 100])


@pytest.mark.parametrize("vwap_stop", [True, False])
def test_noise_area_matches_plain_loop(vwap_stop):
    """Compara con una versión directa, escrita paso a paso desde las reglas."""
    bars = random_walk(30, minutes=15, seed=4, vol=0.0015)
    strategy = NoiseAreaMomentum(15, lookback=5, band=1.0, vwap_stop=vwap_stop)
    got = strategy.targets(bars)
    days = [frame for _, frame in bars.groupby(bars.index.date)]
    expected = []
    for d, today in enumerate(days):
        position = 0.0
        for i in range(len(today)):
            if d >= 5 and (i + 1) % 2 == 0:
                sigma = np.mean(
                    [abs(p["close"].iloc[i] / p["open"].iloc[0] - 1) for p in days[d - 5 : d]]
                )
                opening, previous = today["open"].iloc[0], days[d - 1]["close"].iloc[-1]
                upper = max(opening, previous) * (1 + sigma)
                lower = min(opening, previous) * (1 - sigma)
                price, seen = today["close"].iloc[i], today.iloc[: i + 1]
                typical = (seen["high"] + seen["low"] + seen["close"]) / 3
                vwap = (typical * seen["volume"]).sum() / seen["volume"].sum()
                if vwap_stop:
                    position = float(price > max(upper, vwap)) - float(price < min(lower, vwap))
                elif price > upper:
                    position = 1.0
                elif price < lower:
                    position = -1.0
            expected.append(position)
    assert got.tolist() == expected
    assert {1.0, -1.0} <= set(expected)


def test_no_trade_without_opening_bar():
    bars = random_walk(30, minutes=15, seed=4, vol=0.0015)
    last = bars.index.normalize()[-1]
    bars = bars.drop(last + pd.Timedelta(hours=9, minutes=30))
    targets = NoiseAreaMomentum(15, lookback=5).targets(bars)
    assert (targets[bars.index.normalize() == last] == 0).all()


def test_hourly_bars():
    bars = random_walk(20, minutes=60, seed=4, vol=0.003)
    targets = NoiseAreaMomentum(60, lookback=5, check_minutes=60).targets(bars)
    assert (targets != 0).any()
    with pytest.raises(ValueError):
        NoiseAreaMomentum(60)  # revisar cada 30 minutos exige barras más cortas
    with pytest.raises(ValueError):
        FirstHalfHourMomentum(60)


def test_first_half_hour_rule():
    up = np.r_[np.full(6, 102.0), np.full(72, 95.0)]  # sube hasta las 10:00 y luego cae
    bars = pd.concat([day_bars("2024-01-02", [100] * 78), day_bars("2024-01-03", up)])
    targets = FirstHalfHourMomentum(5).targets(bars)
    active = targets[targets != 0]
    assert (active == 1).all()
    assert str(active.index[0]) == "2024-01-03 15:25:00-05:00"  # cierra a las 15:30
    short_day = pd.concat([day_bars("2024-01-02", [100] * 78), day_bars("2024-01-03", up[:42])])
    assert (FirstHalfHourMomentum(5).targets(short_day) == 0).all()
