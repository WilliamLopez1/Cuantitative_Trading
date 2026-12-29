from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from synthetic_bars import random_walk

from cuantitative_trading.backtest.velez_script import (
    Setup,
    as_tradingview,
    signals,
    simulate,
    variants,
    window_luck,
)
from cuantitative_trading.strategies.velez import group_candles

FREE = Setup("libre", commission=0.0, slip_usd=0.0, slip_bps=0.0, sell_fees=False)


def minutes_from(date, candles):
    """Cinco barras de 1 minuto por vela: apertura, extremos y cierre."""
    rows = []
    for o, h, lo, c in candles:
        near, far = (h, lo) if h - o < o - lo else (lo, h)
        path = [o, near, far, c, c, c]
        rows += [(a, max(a, b), min(a, b), b) for a, b in zip(path[:-1], path[1:], strict=True)]
    index = pd.date_range(f"{date} 09:30", periods=len(rows), freq="min", tz="America/New_York")
    out = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index, dtype=float)
    return out.assign(volume=1000.0)


def calm(n=78, price=100.0):
    return [(price, price + 0.1, price - 0.1, price + (0.05 if i % 2 else -0.05)) for i in range(n)]


def history():
    dates = pd.bdate_range("2024-01-02", periods=4)
    return [minutes_from(str(d.date()), calm()) for d in dates]


ELEPHANT = (100.0, 101.0, 99.98, 100.98)


def run(today, setup=FREE):
    bars = pd.concat([*history(), minutes_from("2024-01-08", today)])
    return simulate(bars, setup)


def test_opening_elephant_enters_above_the_high_and_risks_one_percent():
    # Entra en 101,01 con stop en 99,97; el riesgo de 1,04 USD da 240 acciones con 25.000 USD.
    returns, trades = run([ELEPHANT, (100.9, 101.2, 100.8, 101.1), (101.1, 101.2, 99.0, 99.5)])
    trade = trades.iloc[0]
    assert (trade["entry"], trade["exit"], trade["shares"]) == (101.01, 99.97, 240)
    assert trade["r"] == pytest.approx(-1)
    assert returns.iloc[-1] == pytest.approx(-240 * 1.04 / 25_000)


def test_order_only_lasts_one_candle():
    _, trades = run([ELEPHANT, (100.9, 101.0, 100.8, 100.9), (100.9, 103.0, 100.8, 102.9)])
    assert trades.empty


def test_gap_beyond_the_trigger_fills_at_the_open():
    _, trades = run([ELEPHANT, (101.5, 101.6, 101.4, 101.5), (101.5, 101.6, 101.4, 101.5)])
    assert trades.iloc[0]["entry"] == 101.5
    assert trades.iloc[0]["why"] == "cierre"


def test_stop_moves_to_entry_after_one_r():
    up = (101.0, 102.3, 100.9, 102.2)
    _, trades = run([ELEPHANT, up, (102.2, 102.3, 100.5, 100.6)])
    assert trades.iloc[0]["why"] == "entrada"
    assert trades.iloc[0]["net"] == pytest.approx(0)


def test_exit_at_the_next_open_when_a_secured_trade_loses_the_average():
    # Llega a 1R y en la misma vela cierra bajo la media de 20 (cerca de 100).
    spike = (101.0, 102.3, 99.99, 99.99)
    _, trades = run([ELEPHANT, spike, (100.2, 100.3, 100.1, 100.2)])
    assert trades.iloc[0]["exit"] == 100.2


def test_short_side_and_the_long_only_switch():
    down = [(100.0, 100.02, 99.0, 99.02), (99.1, 99.2, 98.8, 98.9), (98.9, 99.0, 98.8, 98.9)]
    _, trades = run(down)
    assert (trades.iloc[0]["side"], trades.iloc[0]["entry"]) == (-1, 98.99)
    assert run(down, replace(FREE, short=False))[1].empty


def test_costs_match_a_hand_calculation():
    today = [ELEPHANT, (100.9, 101.2, 100.8, 101.1), (101.1, 101.2, 99.0, 99.5)]
    _, trades = run(today, as_tradingview(Setup("x")))
    trade = trades.iloc[0]
    assert (trade["entry"], trade["exit"]) == pytest.approx((101.02, 99.96))
    assert trade["net"] == pytest.approx(-240 * 1.06 - 2 * 240 * 0.0045)


def test_pullback_signal_needs_three_lower_highs_touching_the_average():
    rising = [(100 + d, 100.1 + d, 99.95 + d, 100.05 + d) for d in np.arange(240) * 0.02]
    top = rising[-1][3]
    fall = [(top - 0.06 * k, top - 0.06 * k + 0.03, top - 0.06 * k - 0.08, 0) for k in range(1, 5)]
    fall = [(o, h, lo, lo + 0.02) for o, h, lo, _ in fall]
    rows = pd.DataFrame([*rising, *fall], columns=["open", "high", "low", "close"], dtype=float)
    rows["start"], rows["minute"] = 700, 705
    out = signals(rows)
    assert out["pull_long"].iloc[-1]
    assert not out["pull_long"].iloc[-3]  # solo dos máximos más bajos
    assert out["pull_low"].iloc[-1] == rows["low"].iloc[-1]
    rows["start"] = 580
    assert not signals(rows)["pull_long"].any()


def test_results_do_not_depend_on_the_future():
    bars = random_walk(40, minutes=1, seed=5, vol=0.0005)
    days = bars.index.normalize()
    cut = bars[days < days.unique()[25]]
    for setup in [*variants(), as_tradingview(variants()[0])]:
        full, trades = simulate(bars, setup)
        part, _ = simulate(cut, setup)
        assert len(trades) > 0 or not setup.pullback  # en un paseo casi no hay elefantes
        pd.testing.assert_series_equal(full.iloc[:25], part)


def test_random_walk_has_no_edge_without_costs():
    _, trades = simulate(random_walk(700, minutes=1, seed=8, vol=0.0005), FREE)
    r = trades["r"]
    assert abs(r.mean()) < 3 * r.std() / np.sqrt(len(r)) + 0.02


def test_never_more_than_three_trades_a_day():
    _, trades = simulate(random_walk(120, minutes=1, seed=3, vol=0.0005), FREE)
    assert trades.groupby(trades["opened"].dt.normalize()).size().max() <= 3


def test_group_candles_start_matches_the_five_minute_grid():
    candles = group_candles(history()[0], 5)
    assert candles["minute"].iloc[0] == 575


def test_window_luck():
    rows = window_luck(pd.Series([0.01] * 300))
    assert rows[0]["sessions"] == 64
    assert rows[0]["share_positive"] == 1
