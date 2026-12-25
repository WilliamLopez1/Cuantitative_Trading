"""Ejecuta todas las variantes y guarda resultados netos reproducibles.

    python -m cuantitative_trading.backtest.run --bars DIR --interval 5m --out DIR

DIR contiene un archivo <SIMBOLO>.parquet por símbolo. Por defecto se excluye el
último 20 % de las sesiones, reservado para una única prueba final.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

import pandas as pd

from ..strategies import IntradayLong, Strategy, assert_causal, default_variants
from .combine import core_and_active
from .costs import CostModel
from .engine import RiskLimits, run_backtest, validate_bars
from .stats import summarize

STRESS = (0.0, 1.0, 2.0, 3.0)
CORE_WEIGHT = 0.5  # mitad y mitad, fijado antes de ver resultados


def split_holdout(bars: pd.DataFrame, fraction: float) -> pd.DataFrame:
    """Quita la última `fraction` de las sesiones."""
    if not 0 <= fraction < 1:
        raise ValueError("holdout debe estar en [0, 1)")
    days = bars.index.normalize()
    unique = days.unique()
    keep = len(unique) - int(round(len(unique) * fraction))
    if keep < 1:
        raise ValueError("no quedan sesiones tras reservar el tramo final")
    return bars[days <= unique[keep - 1]]


def until(bars: pd.DataFrame, last: str) -> pd.DataFrame:
    """Sesiones hasta la fecha `last` incluida."""
    return bars[bars.index.normalize() <= pd.Timestamp(last, tz=bars.index.tz)]


def common_sessions(
    bars_by_symbol: dict[str, pd.DataFrame],
) -> tuple[dict[str, pd.DataFrame], list[str]]:
    """Deja solo las sesiones presentes en todos los símbolos; devuelve las quitadas."""
    days = {s: set(b.index.normalize()) for s, b in bars_by_symbol.items()}
    shared = set.intersection(*days.values())
    dropped = sorted(set.union(*days.values()) - shared)
    kept = {s: b[b.index.normalize().isin(list(shared))] for s, b in bars_by_symbol.items()}
    return kept, [str(d.date()) for d in dropped]


def buy_and_hold(bars: pd.DataFrame, costs: CostModel, capital: float) -> pd.Series:
    """Comprar en la primera apertura y mantener. No incluye dividendos."""
    day = bars.index.normalize().tz_localize(None)
    close = bars["close"].groupby(day).last()
    entry = float(bars["open"].iloc[0])
    shares = int(capital // entry)
    cash = capital - shares * entry - costs.order(shares, entry).total
    equity = cash + shares * close
    equity.iloc[-1] -= costs.order(-shares, float(close.iloc[-1])).total
    returns = equity.pct_change()
    returns.iloc[0] = equity.iloc[0] / capital - 1
    returns.index.name = "date"
    return returns


def run(
    bars_by_symbol: dict[str, pd.DataFrame],
    bar_minutes: int,
    costs: CostModel,
    limits: RiskLimits,
    capital: float,
    holdout: float,
    reliable_volume: bool = True,
    strategies: list[Strategy] | None = None,
    core_weight: float | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Devuelve (rendimientos de variantes, rendimientos de referencias, resumen).

    Con `core_weight` añade una variante más: esa fracción comprada y mantenida y el
    resto en la primera estrategia. Su referencia deja el resto en efectivo.
    """
    if strategies is None:
        strategies = default_variants(bar_minutes, reliable_volume)
    variants, references, rows = {}, {}, []
    for symbol, all_bars in bars_by_symbol.items():
        validate_bars(all_bars)
        bars = split_holdout(all_bars, holdout)
        ref = IntradayLong(bar_minutes)
        # Sin paradas por pérdidas: una referencia detenida en 2018 sería casi efectivo y
        # haría parecer mejores a las estrategias.
        ref_limits = replace(limits, max_daily_loss=None, max_drawdown=None)
        base = run_backtest(bars, ref.targets(bars), costs, ref_limits, capital)
        hold = buy_and_hold(bars, costs, capital)
        references[f"{symbol}_{ref.name}"] = base.returns
        references[f"{symbol}_buy_and_hold"] = hold
        rows.append({"symbol": symbol, "strategy": "buy_and_hold", **summarize(hold)})

        n = len(bars)
        cuts = sorted({max(1, n * k // 7 + k) for k in range(1, 7)})
        for strategy in [ref, *strategies]:
            assert_causal(strategy, bars, cuts)
            targets = strategy.targets(bars)
            row = {"symbol": symbol, "strategy": strategy.name}
            used = ref_limits if strategy is ref else limits
            for factor in STRESS:
                result = run_backtest(bars, targets, costs.scaled(factor), used, capital)
                if factor != 1.0:
                    row[f"total_return_cost_x{factor:g}"] = (
                        result.daily["equity"].iloc[-1] / capital - 1
                    )
                    continue
                if strategy is not ref:
                    variants[f"{symbol}_{strategy.name}"] = result.returns
                row |= summarize(result.returns, None if strategy is ref else base.returns)
                d = result.daily
                row |= {
                    "orders": int(d["orders"].sum()),
                    "days_traded": int((d["orders"] > 0).sum()),
                    "gross_pnl": d["gross_pnl"].sum(),
                    **{
                        f"cost_{c}": d[c].sum()
                        for c in ("commission", "regulatory", "spread", "slippage")
                    },
                    "daily_stops": int(d["daily_stop"].sum()),
                    "halted_on": result.halted_on,
                }
            rows.append(row)

        if core_weight is not None:
            close = bars["close"].groupby(bars.index.normalize().tz_localize(None)).last()
            label = f"core{core_weight * 100:g}"
            cash = pd.Series(0.0, index=hold.index)
            idle = core_and_active(hold, cash, close, core_weight, costs, capital)
            references[f"{symbol}_{label}_cash"] = idle
            rows.append({"symbol": symbol, "strategy": f"{label}_cash", **summarize(idle)})
            targets = strategies[0].targets(bars)
            row = {"symbol": symbol, "strategy": f"{label}_{strategies[0].name}"}
            for factor in STRESS:
                scaled = costs.scaled(factor)
                active = run_backtest(bars, targets, scaled, limits, capital * (1 - core_weight))
                core = buy_and_hold(bars, scaled, capital * core_weight)
                mixed = core_and_active(core, active.returns, close, core_weight, scaled, capital)
                if factor == 1.0:
                    variants[f"{symbol}_{row['strategy']}"] = mixed
                    row |= summarize(mixed, idle)
                else:
                    row[f"total_return_cost_x{factor:g}"] = (1 + mixed).prod() - 1
            rows.append(row)
    return pd.DataFrame(variants), pd.DataFrame(references), pd.DataFrame(rows)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--interval", choices=["1m", "5m", "15m", "30m"], required=True)
    parser.add_argument("--symbols", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--capital", type=float, default=100_000.0)
    parser.add_argument("--holdout", type=float, default=0.20)
    parser.add_argument(
        "--unreliable-volume",
        action="store_true",
        help="omite las variantes con VWAP (necesario con datos de Yahoo)",
    )
    parser.add_argument(
        "--dev-end",
        metavar="AAAA-MM-DD",
        help="última sesión de desarrollo; sustituye a --holdout",
    )
    parser.add_argument(
        "--reserved-end",
        metavar="AAAA-MM-DD",
        help="exporta además los rendimientos hasta esta fecha, sin resumirlos ni mostrarlos",
    )
    args = parser.parse_args(argv)
    if args.reserved_end and not (args.dev_end and args.dev_end < args.reserved_end):
        parser.error("--reserved-end exige un --dev-end anterior")

    paths = {s: args.bars / f"{s}.parquet" for s in args.symbols}
    loaded = {s: pd.read_parquet(p) for s, p in paths.items()}
    data, dropped = common_sessions(loaded)
    costs, limits = CostModel(), RiskLimits()
    minutes, reliable = int(args.interval[:-1]), not args.unreliable_volume
    holdout = args.holdout
    datasets = [data]
    if args.dev_end:
        holdout = 0.0
        datasets = [{s: until(b, args.dev_end) for s, b in data.items()}]
        if args.reserved_end:
            datasets.append({s: until(b, args.reserved_end) for s, b in data.items()})
    with ProcessPoolExecutor(len(datasets)) as pool:
        jobs = [
            pool.submit(
                run, d, minutes, costs, limits, args.capital, holdout, reliable, None, CORE_WEIGHT
            )
            for d in datasets
        ]
        results = [job.result() for job in jobs]
    variants, references, summary = results[0]
    reserved = results[1][0] if len(results) > 1 else None

    args.out.mkdir(parents=True, exist_ok=True)
    variants.to_csv(args.out / "returns_variants.csv")
    if reserved is not None:
        reserved.to_csv(args.out / "returns_variants_with_reserved.csv")
    references.to_csv(args.out / "returns_reference.csv")
    summary.to_csv(args.out / "summary.csv", index=False)
    manifest = {
        "bars": {
            s: {"file": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            for s, p in paths.items()
        },
        "interval": args.interval,
        "first_session": str(variants.index[0].date()),
        "last_session": str(variants.index[-1].date()),
        "holdout_fraction": holdout,
        "dev_end": args.dev_end,
        "reserved_end": args.reserved_end,
        "sessions_dropped_not_shared": dropped,
        "reliable_volume": not args.unreliable_volume,
        "variants_tested": variants.shape[1],
        "core_weight": CORE_WEIGHT,
        "capital": args.capital,
        "costs": asdict(costs),
        "limits": asdict(limits),
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )
    shown = [
        "symbol",
        "strategy",
        "total_return",
        "sharpe",
        "max_drawdown",
        "orders",
        "total_return_cost_x0",
    ]
    print(summary.reindex(columns=shown).to_string(index=False))


if __name__ == "__main__":
    main()
