"""Prueba reversión a la media y el selector, y mide si el detector acierta.

    python -m cuantitative_trading.regime.run --bars DIR --interval 60m --out DIR

DIR contiene un archivo <SIMBOLO>.parquet por símbolo. Las sesiones desde
`--holdout-start` se descartan nada más leerlas: son para una única prueba final.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from ..backtest.costs import CostModel
from ..backtest.engine import RiskLimits
from ..backtest.run import run
from ..backtest.stats import bootstrap_indices
from ..strategies.mean_reversion import reversion_variants
from .detector import MarketState, RegimeDetector
from .selector import RegimeSelector, default_momentum, selector_variants

HOLDOUT_START = "2025-10-29"
"""Inicio del periodo reservado, común a todas las estrategias del proyecto."""


def before(bars: pd.DataFrame, limit: pd.Timestamp) -> pd.DataFrame:
    kept = bars[bars.index < limit]
    if kept.empty:
        raise SystemExit(f"No hay sesiones anteriores a {limit.date()}")
    return kept


def common_sessions(data: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Deja solo las sesiones presentes en todos los símbolos."""
    days = [set(bars.index.normalize()) for bars in data.values()]
    shared = pd.DatetimeIndex(sorted(set.intersection(*days)))
    return {s: bars[bars.index.normalize().isin(shared)] for s, bars in data.items()}


def _ratio_interval(
    value: np.ndarray, weight: np.ndarray, samples: int = 5000
) -> tuple[float, float, float]:
    """Media ponderada por sesión e intervalo del 95 % remuestreando sesiones enteras."""
    if not weight.sum():
        return np.nan, np.nan, np.nan
    idx = bootstrap_indices(len(value), samples, mean_block=5, seed=7)
    with np.errstate(invalid="ignore", divide="ignore"):
        draws = value[idx].sum(axis=1) / weight[idx].sum(axis=1)
    low, high = np.nanpercentile(draws, [2.5, 97.5])
    return value.sum() / weight.sum(), low, high


def state_evidence(bars: pd.DataFrame, selector: RegimeSelector) -> pd.DataFrame:
    """Qué ocurre en la barra SIGUIENTE según el estado, sin costos.

    - `continuation`: producto de los rendimientos normalizados de esta barra y la
      siguiente. Positivo: el movimiento continúa. Negativo: se deshace.
    - `<estrategia>_bps`: ganancia bruta media por barra, en puntos básicos.
    """
    detector = selector.detector
    states = detector.classify(bars)["state"].to_numpy()
    day = bars.index.normalize()
    codes, sessions = pd.factorize(day)
    ready = codes >= detector.sessions_needed
    last = np.r_[day[1:] != day[:-1], True]
    valid = ready & ~last

    u = detector.normalized_returns(bars).clip(-3, 3).to_numpy()
    following = np.r_[u[1:], np.nan]
    # La posición decidida en t se abre en la apertura de t+1.
    move = (bars["close"] / bars["open"] - 1).to_numpy() * 1e4
    next_move = np.r_[move[1:], np.nan]
    series = {"continuation": u * following}
    for label, state in (("momentum", MarketState.TREND), ("reversion", MarketState.RANGE)):
        held = selector.by_state[state].targets(bars).to_numpy()
        series[f"{label}_bps"] = held * next_move

    rows = []
    for state in [*MarketState, "todos"]:
        chosen = valid if state == "todos" else valid & (states == str(state))
        row = {"state": str(state), "bars": int(chosen.sum()), "share": chosen.sum() / valid.sum()}
        for name, values in series.items():
            ok = chosen & np.isfinite(values)
            total = np.bincount(codes[ok], values[ok], len(sessions))
            count = np.bincount(codes[ok], minlength=len(sessions))
            row[name], row[f"{name}_low"], row[f"{name}_high"] = _ratio_interval(
                total[detector.sessions_needed :], count[detector.sessions_needed :]
            )
        rows.append(row)
    return pd.DataFrame(rows)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--interval", choices=["1m", "5m", "15m", "30m", "60m"], required=True)
    parser.add_argument("--symbols", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--capital", type=float, default=100_000.0)
    parser.add_argument("--holdout-start", default=HOLDOUT_START, help="AAAA-MM-DD")
    parser.add_argument(
        "--vwap",
        action="store_true",
        help="momentum con salida por VWAP; exige volumen fiable (Alpaca sí, Yahoo no)",
    )
    args = parser.parse_args(argv)

    minutes = int(args.interval[:-1])
    paths = {s: args.bars / f"{s}.parquet" for s in args.symbols}
    limit = pd.Timestamp(args.holdout_start, tz="America/New_York")
    data = common_sessions({s: before(pd.read_parquet(p), limit) for s, p in paths.items()})
    costs, limits = CostModel(), RiskLimits()
    strategies = [
        *selector_variants(minutes, args.vwap),
        *reversion_variants(minutes),
        default_momentum(minutes, args.vwap),
    ]
    variants, references, summary = run(
        data, minutes, costs, limits, args.capital, holdout=0.0, strategies=strategies
    )
    if variants.isna().any().any():
        raise SystemExit("Los símbolos no cubren las mismas sesiones; ejecútalos por separado.")
    evidence = pd.concat(
        [
            state_evidence(bars, selector).assign(symbol=symbol, selector=selector.name)
            for symbol, bars in data.items()
            for selector in selector_variants(minutes, args.vwap)
        ]
    ).set_index(["symbol", "selector", "state"])

    args.out.mkdir(parents=True, exist_ok=True)
    variants.to_csv(args.out / "returns_variants.csv")
    references.to_csv(args.out / "returns_reference.csv")
    summary.to_csv(args.out / "summary.csv", index=False)
    evidence.to_csv(args.out / "states.csv")
    detector = RegimeDetector(minutes)
    manifest = {
        "bars": {
            s: {"file": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            for s, p in paths.items()
        },
        "interval": args.interval,
        "first_session": str(variants.index[0].date()),
        "last_session": str(variants.index[-1].date()),
        "holdout_start": args.holdout_start,
        "vwap": args.vwap,
        "variants_tested": variants.shape[1],
        "capital": args.capital,
        "costs": asdict(costs),
        "limits": asdict(limits),
        "detector": vars(detector),
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )
    shown = ["symbol", "strategy", "total_return", "sharpe", "sharpe_low", "sharpe_high"]
    shown += ["max_drawdown", "orders", "total_return_cost_x0"]
    print(summary.reindex(columns=shown).round(3).to_string(index=False))
    print(evidence.round(3).to_string())


if __name__ == "__main__":
    main()
