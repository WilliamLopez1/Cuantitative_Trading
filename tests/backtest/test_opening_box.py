import numpy as np
import pandas as pd
import pytest
from synthetic_bars import random_walk

from cuantitative_trading.backtest.opening_box import (
    NO_COMMISSION,
    RULES,
    BoxRule,
    describe,
    find_entry,
    find_exit,
    sessions,
    trades,
)

BREAK = BoxRule(5, "break", 0.5)


def session(rows, box=5):
    """Caja de 99 a 101 y después las barras dadas (apertura, máximo, mínimo, cierre)."""
    rows = [(100, 101, 99, 100)] * box + rows
    index = pd.date_range("2024-01-02 09:30", periods=len(rows), freq="1min", tz="America/New_York")
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index, dtype=float)
    return sessions(frame)[0][1]


def test_break_enters_on_the_next_open_with_the_stop_across_the_box():
    s = session([(101, 101.3, 100.9, 101.2), (101.4, 101.5, 101.3, 101.4)])
    order = find_entry(s, BREAK)
    assert (order["at"], order["side"], order["entry"], order["stop"]) == (6, 1, 101.4, 99)
    assert order["goal"] == pytest.approx(102.6)


def test_a_wick_outside_is_not_a_break_and_shorts_are_symmetric():
    assert find_entry(session([(100, 102, 98, 100)] * 3), BREAK) is None
    order = find_entry(session([(99, 99, 98.7, 98.8), (98.6, 98.7, 98.5, 98.6)]), BREAK)
    assert (order["side"], order["stop"]) == (-1, 101)
    assert order["goal"] == pytest.approx(97.4)


def test_same_minute_counts_as_a_loss_and_a_limit_needs_one_more_cent():
    head = [(101, 101.3, 100.9, 101.2), (101.4, 101.5, 101.3, 101.4)]
    s = session([*head, (101.4, 103, 98.5, 102)])
    assert find_exit(s, find_entry(s, BREAK), 60)[1:] == (99, "stop")
    s = session([*head, (102, 102.6, 102, 102.5), (102.5, 102.61, 102.4, 102.6)])
    at, price, why = find_exit(s, find_entry(s, BREAK), 60)
    assert (at, why) == (8, "target") and price == pytest.approx(102.6)


def test_a_gap_through_the_stop_fills_at_the_open_and_time_runs_out():
    head = [(101, 101.3, 100.9, 101.2), (101.4, 101.5, 101.3, 101.4)]
    s = session([*head, (98, 98.2, 97.5, 98)])
    assert find_exit(s, find_entry(s, BREAK), 60)[1:] == (98, "stop")
    s = session([*head, *[(101.4, 101.5, 101.3, 101.4)] * 5])
    assert find_exit(s, find_entry(s, BREAK), 3) == (9, 101.4, "time")
    assert find_exit(s, find_entry(s, BREAK), None)[2] == "close"


def test_retest_waits_for_the_edge_and_fade_aims_at_the_middle():
    out = (101, 101.6, 100.9, 101.5)
    s = session([out, (101.5, 101.7, 101, 101.6), (101.6, 101.6, 100.9, 101.2)])
    order = find_entry(s, BoxRule(5, "retest", 1.0))
    assert (order["at"], order["entry"], order["stop"], order["goal"]) == (7, 101, 99, 103)
    s = session([out, (101.5, 101.7, 100.7, 100.8), (100.8, 100.9, 100.5, 100.6)])
    order = find_entry(s, BoxRule(5, "fade", None))
    assert (order["at"], order["side"], order["entry"], order["goal"]) == (7, -1, 100.8, 100)
    assert order["stop"] == pytest.approx(101.71)


@pytest.mark.parametrize("rule", RULES, ids=lambda r: r.name)
def test_entries_ignore_the_future(rule):
    found = 0
    for _, s in sessions(random_walk(sessions=30, minutes=1, seed=3)):
        order = find_entry(s, rule)
        if order is None:
            continue
        found += 1
        # Cambiar todo lo posterior a la apertura de la barra de entrada no altera la orden,
        # salvo la límite, que necesita ver que esa barra toca el borde.
        cut = order["at"] + order["limit"]
        changed = [getattr(s, k).copy() for k in ("open", "high", "low", "close")]
        for column in changed:
            column[cut + 1 :] *= 1.5
        if not order["limit"]:
            for column in changed[1:]:
                column[cut] *= 1.5
        assert find_entry(type(s)(s.minute, *changed), rule) == order
    assert found > 5


def test_without_an_edge_the_win_rate_matches_a_coin_flip_and_costs_lose():
    walk = random_walk(sessions=1500, minutes=1, seed=1, vol=0.0003)
    t = trades(sessions(walk), RULES[0], NO_COMMISSION)
    stats = describe(t, 6)
    assert stats["win_rate"] == pytest.approx(stats["coin_flip_win_rate"], abs=0.03)
    assert abs(t["gross"].mean()) < 3 * t["gross"].std() / np.sqrt(len(t))
    assert stats["mean_cost"] > 0 and stats["break_even_win_rate"] > stats["win_rate"] - 0.03
