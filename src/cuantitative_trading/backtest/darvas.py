"""Prueba la caja de Darvas dentro del día y en su versión original de varios días.

    python -m cuantitative_trading.backtest.darvas --bars DIR --out DIR

DIR contiene barras de 5 minutos, un archivo <SIMBOLO>.parquet por símbolo. Las sesiones
desde `--holdout-start` se descartan nada más leerlas: son para una única prueba final.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd

from ..strategies import NoiseAreaMomentum, assert_causal
from ..strategies.darvas import daily_bars, intraday_variants, swing_variants
from .costs import CostModel
from .engine import BacktestResult, RiskLimits, run_backtest
from .overnight import round_trips, run_overnight
from .run import STRESS, buy_and_hold, common_sessions, run
from .stats import summarize

BAR_MINUTES = 5
HOLDOUT_START = "2025-10-29"
WARMUP_SESSIONS = 252
"""Sesiones que solo sirven para conocer el máximo anual; no se evalúan en la versión larga."""


def trade_stats(result: BacktestResult) -> dict[str, float]:
    trades = round_trips(result.orders)
    if not len(trades):
        return {"trades": 0}
    return {
        "trades": len(trades),
        "win_rate": float((trades > 0).mean()),
        "average_win": float(trades[trades > 0].mean()) if (trades > 0).any() else np.nan,
        "average_loss": float(trades[trades <= 0].mean()) if (trades <= 0).any() else np.nan,
    }


def intraday(
    symbol: str, bars: pd.DataFrame, costs: CostModel, capital: float
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Variantes intradía con el motor común, y momentum como comparación."""
    limits = RiskLimits()
    strategies = [*intraday_variants(BAR_MINUTES), NoiseAreaMomentum(BAR_MINUTES)]
    variants, references, summary = run(
        {symbol: bars}, BAR_MINUTES, costs, limits, capital, 0.0, strategies=strategies
    )
    momentum = f"{symbol}_{strategies[-1].name}"
    references[momentum] = variants.pop(momentum)
    # Sin la parada definitiva, solo como comprobación: una regla detenida pronto apenas
    # se ha probado.
    unhalted = replace(limits, max_drawdown=None)
    extra = {}
    for strategy in strategies:
        targets = strategy.targets(bars)
        free = run_backtest(bars, targets, costs, unhalted, capital)
        gross = run_backtest(bars, targets, costs.scaled(0), unhalted, capital)
        extra[strategy.name] = {
            **trade_stats(run_backtest(bars, targets, costs, limits, capital)),
            "total_return_no_halt": free.daily["equity"].iloc[-1] / capital - 1,
            "total_return_no_halt_cost_x0": gross.daily["equity"].iloc[-1] / capital - 1,
        }
    return variants, references, summary.join(pd.DataFrame(extra).T, on="strategy")


def swing(
    symbol: str, bars: pd.DataFrame, costs: CostModel, capital: float
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Versión original. Devuelve también el exceso sobre la misma exposición constante.

    Estar comprado en un mercado que sube gana dinero sin ningún acierto. Por eso se
    resta la fracción media invertida multiplicada por comprar y mantener.
    """
    days = daily_bars(bars)
    if len(days) <= WARMUP_SESSIONS:
        raise ValueError(f"hacen falta más de {WARMUP_SESSIONS} sesiones")
    start = days.index[WARMUP_SESSIONS]
    tested = days.loc[start:]
    hold = buy_and_hold(bars.loc[start.tz_localize(bars.index.tz) :], costs, capital)
    variants, references, excess = {}, {f"{symbol}_buy_and_hold": hold}, {}
    rows = [{"symbol": symbol, "strategy": "buy_and_hold", **summarize(hold)}]
    cuts = sorted({max(1, len(days) * k // 40 + k % 5) for k in range(1, 40)})
    for strategy in swing_variants():
        assert_causal(strategy, days, cuts)
        targets = strategy.targets(days).loc[start:]
        row = {"symbol": symbol, "strategy": strategy.name}
        for factor in STRESS:
            result = run_overnight(tested, targets, costs.scaled(factor), capital)
            if factor != 1.0:
                row[f"total_return_cost_x{factor:g}"] = (
                    result.daily["equity"].iloc[-1] / capital - 1
                )
                continue
            name = f"{symbol}_{strategy.name}"
            invested = float(result.daily["invested"].mean())
            passive = invested * hold
            variants[name] = result.returns
            references[f"{name}_same_exposure"] = passive
            excess[name] = result.returns - passive
            row |= summarize(result.returns, passive) | trade_stats(result)
            row |= {
                "invested": invested,
                "orders": len(result.orders),
                "cost_total": result.daily["cost"].sum(),
                "same_exposure_annual_return": summarize(passive)["annual_return"],
                "same_exposure_max_drawdown": summarize(passive)["max_drawdown"],
            }
        rows.append(row)
    return (
        pd.DataFrame(variants),
        pd.DataFrame(references),
        pd.DataFrame(rows),
        pd.DataFrame(excess),
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--symbols", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--capital", type=float, default=100_000.0)
    parser.add_argument("--holdout-start", default=HOLDOUT_START, help="AAAA-MM-DD")
    args = parser.parse_args(argv)

    paths = {s: args.bars / f"{s}.parquet" for s in args.symbols}
    loaded = {}
    for symbol, path in paths.items():
        bars = pd.read_parquet(path)
        loaded[symbol] = bars[bars.index < pd.Timestamp(args.holdout_start, tz=bars.index.tz)]
    data, dropped = common_sessions(loaded)
    costs = CostModel()
    with ProcessPoolExecutor() as pool:
        jobs = {
            kind.__name__: [pool.submit(kind, s, b, costs, args.capital) for s, b in data.items()]
            for kind in (intraday, swing)
        }
        parts = {name: [job.result() for job in group] for name, group in jobs.items()}

    args.out.mkdir(parents=True, exist_ok=True)
    counted = {}
    files = ("returns_variants", "returns_reference", "summary", "excess_same_exposure")
    for name, results in parts.items():
        for file, frames in zip(files, zip(*results, strict=True), strict=False):
            by_row = file == "summary"
            table = pd.concat(frames, axis=0 if by_row else 1, ignore_index=by_row)
            table.to_csv(args.out / f"{name}_{file}.csv", index=not by_row)
            if file == "returns_variants":
                counted[name] = {
                    "variants_tested": table.shape[1],
                    "first_session": str(table.index[0].date()),
                    "last_session": str(table.index[-1].date()),
                }
            if by_row:
                shown = ["symbol", "strategy", "annual_return", "max_drawdown", "sharpe"]
                shown += ["trades", "win_rate", "total_return", "total_return_cost_x0"]
                print(f"{name}\n{table.reindex(columns=shown).round(3).to_string(index=False)}\n")
    manifest = {
        "bars": {
            s: {"file": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            for s, p in paths.items()
        },
        "holdout_start": args.holdout_start,
        "sessions_dropped_not_shared": dropped,
        **counted,
        "capital": args.capital,
        "costs": asdict(costs),
        "limits_intraday": asdict(RiskLimits()),
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )


if __name__ == "__main__":
    main()
