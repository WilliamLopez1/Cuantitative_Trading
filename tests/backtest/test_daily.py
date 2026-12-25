import json

import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.backtest.costs import CostModel
from cuantitative_trading.backtest.daily import evaluate_symbol, main, run_daily, to_daily

from .synthetic_bars import random_walk

FREE = CostModel().scaled(0)


def bars_of(open_, close):
    index = pd.bdate_range("2024-01-01", periods=len(close), name="date")
    frame = pd.DataFrame({"open": open_, "close": close}, index=index, dtype=float)
    return frame.assign(high=frame.max(axis=1), low=frame.min(axis=1))


def test_executes_at_the_next_open_and_keeps_the_position_overnight():
    bars = bars_of([100, 110, 130, 125], [100, 120, 140, 1])
    target = pd.Series([1.0, 1.0, 0.0, 0.0], index=bars.index)
    result = run_daily(bars, target, FREE, 1000)
    # Compra 10 a 110 y vende 10 a 125.
    assert (1 + result.returns).prod() == pytest.approx(1.15)
    assert result.returns.iloc[1] == pytest.approx(0.10)
    assert result.trades["return"].tolist() == pytest.approx([125 / 110 - 1])
    assert result.orders == 2


def test_intraday_version_never_sleeps_with_a_position():
    bars = bars_of([100, 100, 200, 200], [100, 100, 210, 200])
    target = pd.Series([1.0, 1.0, 0.0, 0.0], index=bars.index)
    result = run_daily(bars, target, FREE, 1000, overnight=False)
    # El salto nocturno de 100 a 200 no se gana. Tamaño: 1000 / 100 = 10 acciones.
    assert result.returns.tolist() == pytest.approx([0, 0, 0.1, 0])
    assert len(result.trades) == 2


def test_costs_reduce_returns_by_what_was_paid():
    bars = bars_of([100] * 5, [100] * 5)
    target = pd.Series([1.0, 1.0, 0.0, 0.0, 0.0], index=bars.index)
    result = run_daily(bars, target, CostModel(), 100_000)
    assert result.costs > 0
    assert (1 + result.returns).prod() == pytest.approx(1 - result.costs / 100_000)


def test_open_position_is_sold_at_the_last_close():
    bars = bars_of([100, 100], [100, 120])
    result = run_daily(bars, pd.Series(1.0, index=bars.index), FREE, 1000)
    assert len(result.trades) == 1
    assert result.returns.iloc[-1] == pytest.approx(0.2)


def test_to_daily_uses_first_open_and_last_close():
    bars = random_walk(3, minutes=30, seed=2)
    daily = to_daily(bars)
    first = bars[bars.index.normalize() == bars.index[0].normalize()]
    assert daily["open"].iloc[0] == first["open"].iloc[0]
    assert daily["close"].iloc[0] == first["close"].iloc[-1]
    assert daily["high"].iloc[0] == first["high"].max()


def test_market_exposure_alone_gives_no_excess():
    rng = np.random.default_rng(5)
    close = 100 * np.exp(np.cumsum(rng.normal(0.003, 0.01, 900)))
    _, excess, hold, _ = evaluate_symbol(bars_of(np.r_[100, close[:-1]], close), FREE, 1e6)
    assert hold.mean() > 0.002
    # Sin capacidad de elegir el momento, el exceso medio es una parte pequeña de la subida.
    assert (excess.mean().abs() < hold.mean() / 5).all()


def test_main_writes_results_without_the_reserved_period(tmp_path):
    for symbol, seed in (("SPY", 1), ("QQQ", 2)):
        random_walk(320, minutes=60, seed=seed).to_parquet(tmp_path / f"{symbol}.parquet")
    days = pd.read_parquet(tmp_path / "SPY.parquet").index.normalize().unique()
    limit = str(days[300].date())
    main(["--bars", str(tmp_path), "--out", str(tmp_path / "out"), "--holdout-start", limit])
    returns = pd.read_csv(tmp_path / "out" / "returns_variants.csv", index_col=0)
    assert returns.shape == (100, 8)
    assert returns.index[-1] < limit
    assert not returns.isna().any().any()
    assert json.loads((tmp_path / "out" / "manifest.json").read_text())["variants_tested"] == 8
