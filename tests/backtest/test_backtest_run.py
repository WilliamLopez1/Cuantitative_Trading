import numpy as np
import pandas as pd
from synthetic_bars import random_walk

from cuantitative_trading.backtest.run import main, split_holdout
from cuantitative_trading.backtest.stats import summarize


def test_holdout_removes_last_sessions():
    bars = random_walk(50)
    kept = split_holdout(bars, 0.2)
    assert kept.index.normalize().nunique() == 40
    assert kept.equals(bars.iloc[: len(kept)])


def test_run_is_reproducible_and_matches_validation_format(tmp_path):
    source = tmp_path / "sintetico"
    source.mkdir()
    for seed, symbol in enumerate(["SPY", "QQQ"]):
        random_walk(50, minutes=15, seed=seed).to_parquet(source / f"{symbol}.parquet")
    for out in ("a", "b"):
        main(["--bars", str(source), "--interval", "15m", "--out", str(tmp_path / out)])
    names = {p.name for p in (tmp_path / "a").iterdir()}
    assert names == {
        "returns_variants.csv",
        "returns_reference.csv",
        "summary.csv",
        "manifest.json",
    }
    for name in names:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()

    variants = pd.read_csv(tmp_path / "a/returns_variants.csv", index_col="date", parse_dates=True)
    assert variants.shape == (40, 18)  # 9 variantes por símbolo, sin el 20 % final
    assert variants.index.is_unique and variants.index.is_monotonic_increasing
    assert np.isfinite(variants.to_numpy()).all()


def test_interval_contains_zero_without_edge_and_excludes_it_with_edge():
    rng = np.random.default_rng(0)
    dates = pd.bdate_range("2020-01-01", periods=500)
    noise = rng.normal(0, 0.01, 500)
    flat = summarize(pd.Series(noise - noise.mean(), index=dates), samples=1000)
    assert flat["sharpe_low"] < 0 < flat["sharpe_high"]
    good = summarize(pd.Series(noise + 0.003, index=dates), samples=1000)
    assert good["sharpe_low"] > 0
