import numpy as np
import pandas as pd
from synthetic_bars import random_walk

from cuantitative_trading.backtest import CostModel, RiskLimits
from cuantitative_trading.backtest.run import common_sessions, main, run, split_holdout
from cuantitative_trading.backtest.stats import summarize
from cuantitative_trading.strategies import NoiseAreaMomentum


def test_holdout_removes_last_sessions():
    bars = random_walk(50)
    kept = split_holdout(bars, 0.2)
    assert kept.index.normalize().nunique() == 40
    assert kept.equals(bars.iloc[: len(kept)])


def test_only_shared_sessions_are_kept():
    full = random_walk(5)
    days = full.index.normalize()
    partial = full[days != days.unique()[2]]
    kept, dropped = common_sessions({"SPY": partial, "QQQ": full})
    assert dropped == ["2024-01-04"]
    assert kept["QQQ"].index.equals(kept["SPY"].index)


def test_unreliable_volume_skips_vwap_variants(tmp_path):
    random_walk(50, minutes=30).to_parquet(tmp_path / "SPY.parquet")
    args = ["--bars", str(tmp_path), "--interval", "30m", "--symbols", "SPY"]
    main([*args, "--unreliable-volume", "--out", str(tmp_path / "o")])
    columns = pd.read_csv(tmp_path / "o/returns_variants.csv", index_col="date").columns
    assert len(columns) == 6 and not any("vwap" in c for c in columns)


def test_run_accepts_other_strategies():
    bars = random_walk(30, minutes=60)
    chosen = [NoiseAreaMomentum(60, lookback=5, check_minutes=60)]
    variants, _, summary = run(
        {"SPY": bars}, 60, CostModel(), RiskLimits(), 1e5, 0.2, strategies=chosen
    )
    assert list(variants) == ["SPY_noise_L5_k1_vwap"]
    assert len(summary) == 3


def test_reserved_period_is_exported_but_not_summarized(tmp_path):
    random_walk(50, minutes=30).to_parquet(tmp_path / "SPY.parquet")
    args = ["--bars", str(tmp_path), "--interval", "30m", "--symbols", "SPY"]
    dates = ["--dev-end", "2024-02-15", "--reserved-end", "2024-02-29"]
    main([*args, *dates, "--out", str(tmp_path / "o")])
    dev = pd.read_csv(tmp_path / "o/returns_variants.csv", index_col="date")
    wide = pd.read_csv(tmp_path / "o/returns_variants_with_reserved.csv", index_col="date")
    assert dev.index[-1] == "2024-02-15" and wide.index[-1] == "2024-02-29"
    # Comprar y mantener vende el último día: solo ahí difiere la cartera mixta.
    pd.testing.assert_frame_equal(wide.loc[:"2024-02-14"], dev.iloc[:-1])
    single = [c for c in dev if "core" not in c]
    pd.testing.assert_frame_equal(wide.loc[:"2024-02-15", single], dev[single])
    summary = pd.read_csv(tmp_path / "o/summary.csv")
    assert (summary["sessions"] == len(dev)).all()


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
    assert variants.shape == (40, 20)  # 10 variantes por símbolo, sin el 20 % final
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
