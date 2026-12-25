import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.backtest import CostModel
from cuantitative_trading.backtest.darvas import main
from cuantitative_trading.backtest.overnight import round_trips, run_overnight

from .synthetic_bars import random_walk

FREE = CostModel().scaled(0)


def days(opens, closes):
    index = pd.bdate_range("2024-01-02", periods=len(opens), name="date")
    return pd.DataFrame({"open": opens, "close": closes}, index=index, dtype=float)


def test_decides_at_close_and_trades_at_next_open():
    table = days([100, 100, 110, 120], [100, 100, 115, 130])
    result = run_overnight(table, pd.Series([1.0, 1, 0, 0], table.index), FREE, 1000)
    assert result.orders["shares"].tolist() == [10, -10]
    assert result.orders["price"].tolist() == [100, 120]
    assert result.daily["equity"].tolist() == [1000, 1000, 1150, 1200]
    assert result.returns.add(1).prod() == pytest.approx(1.2)


def test_costs_reduce_equity_and_open_position_is_sold_at_the_end():
    table = days([100, 100, 100], [100, 100, 100])
    result = run_overnight(table, pd.Series(1.0, table.index), CostModel(), 100_000)
    assert result.orders["reason"].tolist() == ["signal", "end"]
    assert result.daily["equity"].iloc[-1] == pytest.approx(100_000 - result.daily["cost"].sum())
    assert result.daily["cost"].sum() > 0


def test_round_trips_split_a_reversal():
    orders = pd.DataFrame({"shares": [10, -20, 10], "price": [100.0, 110, 99]})
    orders[["commission", "regulatory", "spread", "slippage"]] = 0.0
    assert np.allclose(round_trips(orders), [0.1, 0.1])
    orders["commission"] = [1.0, 2, 1]
    assert np.allclose(round_trips(orders), [98 / 1000, 108 / 1100])


def test_runner_never_reads_the_reserved_period(tmp_path):
    bars = random_walk(300, minutes=5, seed=2, vol=0.001, start="2024-01-02")
    limit = bars.index.normalize().unique()[290]
    changed = bars.copy()
    changed.loc[changed.index >= limit, ["open", "high", "low", "close"]] *= 3
    outputs = []
    for name, table in (("a", bars), ("b", changed)):
        (tmp_path / name).mkdir()
        table.to_parquet(tmp_path / name / "SPY.parquet")
        out = tmp_path / f"out_{name}"
        args = ["--bars", str(tmp_path / name), "--symbols", "SPY", "--out", str(out)]
        main([*args, "--holdout-start", str(limit.date())])
        outputs.append({p.name: p.read_text() for p in out.glob("*.csv")})
    assert outputs[0] == outputs[1]
    assert len(outputs[0]) == 7
    swing = pd.read_csv(tmp_path / "out_a" / "swing_returns_variants.csv", index_col=0)
    assert swing.shape == (290 - 252, 4) and not swing.isna().any().any()
