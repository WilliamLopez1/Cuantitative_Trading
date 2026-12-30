import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.backtest import small_account as small
from cuantitative_trading.strategies.momentum import NoiseAreaMomentum

from .synthetic_bars import random_walk


def series(mean, sd, n=1500, seed=0):
    index = pd.bdate_range("2017-01-02", periods=n, name="date")
    return pd.Series(np.random.default_rng(seed).normal(mean, sd, n), index)


def test_never_sells_short_and_enters_at_most_once_a_day():
    bars = random_walk(60, minutes=5, seed=4)
    original = NoiseAreaMomentum(5).targets(bars)
    targets = small.LongOnceADay().targets(bars)
    assert set(targets.unique()) <= {0.0, 1.0} and targets.sum() > 0
    assert (original[targets == 1] == 1).all()
    day = bars.index.normalize()
    entries = ((targets == 1) & (targets.groupby(day).shift(fill_value=0) == 0)).groupby(day).sum()
    assert entries.max() == 1


def test_worst_falls_counts_the_initial_capital_as_a_peak():
    assert small.worst_falls(np.array([[-0.1, 0.5, -0.2]]), 3) == pytest.approx([0.2])
    assert small.worst_falls(np.array([[-0.1, 0.5, -0.2]]), 1) == pytest.approx([0.1])


def test_scenarios_cut_the_average_gain_and_keep_the_risk():
    a, _ = small.scenarios(series(0.001, 0.01), series(0.001, 0.01), 0.5, samples=300)
    source = series(0.001, 0.01)
    assert a.mean() == pytest.approx(source.mean() / 2, abs=1e-4)
    assert a.std() == pytest.approx(source.std(), rel=0.03)


def test_higher_limits_never_take_less_risk_and_all_fit():
    table = small.level_table(series(0.0003, 0.003), series(0.0008, 0.014, seed=1))
    assert (table["dd95"] * small.MARGIN <= table["limit"]).all()
    assert table["dd95"].is_monotonic_increasing
    assert (table["core"] + table["hold"] <= 1 + 1e-9).all()


def test_main_ignores_the_reserved_period(tmp_path, monkeypatch):
    bars = random_walk(260, minutes=5, seed=1)
    bars.to_parquet(tmp_path / "QQQ.parquet")
    reserved = str(bars.index.normalize().unique()[240].date())
    monkeypatch.setattr(small, "HOLDOUT_START", reserved)
    small.main(["--bars", str(tmp_path), "--out", str(tmp_path / "out")])
    saved = pd.read_csv(tmp_path / "out" / "returns_variants.csv", index_col=0)
    assert len(saved) == 40 and saved.index.max() < reserved
