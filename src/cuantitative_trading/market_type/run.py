"""Compara los modelos del tipo de mercado con datos diarios.

python -m cuantitative_trading.market_type.run --prices DIR --vix ARCHIVO --out DIR
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from .evaluate import score, shuffled
from .models import MODELS, walk_forward

HOLDOUT_START = "2025-10-29"
TARGETS = ("now_direction", "next_direction", "now_volatility", "next_volatility")


def load(path: Path) -> pd.Series:
    close = pd.read_parquet(path)["adjclose"].dropna()
    return close[close.index < HOLDOUT_START]


def job(task):
    symbol, close, vix, models, targets, seed = task
    if seed is not None:
        close, vix = shuffled(close, seed), None
    probabilities, answers = walk_forward(close, vix, models, targets)
    scores = pd.concat({t: score(probabilities, answers, t) for t in targets}, names=["target"])
    return symbol, seed, probabilities, answers, scores


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices", type=Path, required=True)
    parser.add_argument("--vix", type=Path, required=True)
    parser.add_argument("--symbols", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--models", nargs="+", default=MODELS)
    parser.add_argument("--shuffles", type=int, default=0, help="controles sin fases por símbolo")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    vix = load(args.vix)
    models = args.models if "regla" in args.models else ["regla", *args.models]
    tasks = []
    for symbol in args.symbols:
        close = load(args.prices / f"{symbol}.parquet")
        tasks.append((symbol, close, vix, models, TARGETS, None))
        for seed in range(args.shuffles):
            tasks.append((symbol, close, vix, models, TARGETS[:2], seed))
    args.out.mkdir(parents=True, exist_ok=True)
    real, control = {}, {}
    with ProcessPoolExecutor(args.workers) as pool:
        for symbol, seed, probabilities, answers, scores in pool.map(job, tasks):
            if seed is not None:
                control[symbol, seed] = scores
                continue
            real[symbol] = scores
            probabilities.columns = ["|".join(map(str, c)) for c in probabilities.columns]
            probabilities.join(answers).to_parquet(args.out / f"{symbol}.parquet")
    table = pd.concat(real, names=["symbol"])
    table.to_csv(args.out / "scores.csv")
    shown = ["days", "accuracy", "balanced", "gain", "gain_low", "gain_high"]
    print(table[[*shown, "skill", "skill_low", "skill_high"]].round(3).to_string())
    if control:
        noise = pd.concat(control, names=["symbol", "seed"])
        noise.to_csv(args.out / "control.csv")
        print(noise.groupby(["symbol", "target", "model"])[["balanced", "skill"]].mean().round(3))


if __name__ == "__main__":
    main()
