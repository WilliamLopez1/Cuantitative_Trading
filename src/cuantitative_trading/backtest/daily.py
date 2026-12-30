"""Backtest con barras diarias, que permite mantener la posición varios días.

    python -m cuantitative_trading.backtest.daily --bars DIR --out DIR

DIR contiene un archivo <SIMBOLO>.parquet por símbolo, con barras intradía o diarias.
Las sesiones desde `--holdout-start` se descartan nada más leerlas.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..strategies.base import assert_causal
from ..strategies.pullback import pullback_variants
from .costs import CostModel
from .stats import summarize

HOLDOUT_START = "2025-10-29"
WARMUP = 200
"""Sesiones previas que necesita la media más larga; no se evalúan."""
STRESS = (0.0, 2.0, 3.0)


def to_daily(bars: pd.DataFrame) -> pd.DataFrame:
    """Una fila por sesión. El cierre es el de la última barra, no el de la subasta."""
    day = bars.index.normalize().tz_localize(None)
    how = {"open": "first", "high": "max", "low": "min", "close": "last"}
    daily = bars.groupby(day).agg(how)
    daily.index.name = "date"
    return daily


@dataclass
class DailyResult:
    returns: pd.Series
    exposure: pd.Series
    """Parte del capital invertida en cada sesión."""
    trades: pd.DataFrame
    """Una fila por operación completa: entry, exit, return (neto)."""
    costs: float
    orders: int


def run_daily(
    bars: pd.DataFrame,
    targets: pd.Series,
    costs: CostModel | None = None,
    capital: float = 100_000.0,
    overnight: bool = True,
) -> DailyResult:
    """Compra o vende en la apertura lo decidido al cierre anterior, sin apalancamiento.

    El tamaño se calcula con el cierre anterior y reinvierte las ganancias. Lo que quede
    abierto se vende al último cierre. Con `overnight=False` se vende cada día al cierre.
    """
    costs = costs or CostModel()
    if not targets.index.equals(bars.index):
        raise ValueError("targets debe tener el mismo índice que bars")
    if not targets.isin([0.0, 1.0]).all():
        raise ValueError("los objetivos deben ser 0 o 1")
    if not np.isfinite(bars[["open", "close"]].to_numpy()).all():
        raise ValueError("hay precios vacíos")
    open_, close, wanted = (s.to_numpy(float) for s in (bars["open"], bars["close"], targets))
    cash = previous = float(capital)
    shares = orders = 0
    paid = basis = 0.0
    entry_day = None
    returns, exposure, trades = [], [], []

    def fill(quantity: int, price: float, day: pd.Timestamp) -> None:
        nonlocal cash, shares, orders, paid, basis, entry_day
        cost = costs.order(quantity, price).total
        cash -= quantity * price + cost
        paid += cost
        orders += 1
        if quantity > 0:
            basis, entry_day = quantity * price + cost, day
        else:
            trades.append((entry_day, day, (-quantity * price - cost) / basis - 1))
        shares += quantity

    for i, day in enumerate(bars.index):
        go_long = i > 0 and wanted[i - 1] == 1
        if go_long and not shares:
            quantity = math.floor(previous / close[i - 1])
            if quantity:
                fill(quantity, open_[i], day)
        elif shares and not go_long:
            fill(-shares, open_[i], day)
        invested = shares * close[i]
        exposure.append(invested / (cash + invested))
        if shares and (not overnight or i == len(bars) - 1):
            fill(-shares, close[i], day)
        equity = cash + shares * close[i]
        returns.append(equity / previous - 1)
        previous = equity
    return DailyResult(
        pd.Series(returns, index=bars.index),
        pd.Series(exposure, index=bars.index),
        pd.DataFrame(trades, columns=["entry", "exit", "return"]),
        paid,
        orders,
    )


def evaluate_symbol(
    bars: pd.DataFrame, costs: CostModel, capital: float
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, list[dict]]:
    """Devuelve (netos, exceso sobre la misma exposición, comprar y mantener, resumen).

    El exceso resta la exposición media de cada variante aplicada al mercado, para no
    tomar por ventaja la subida del índice.
    """
    live = bars.iloc[WARMUP:]
    always = pd.Series(1.0, index=bars.index)
    window = slice(WARMUP - 1, None)  # la señal del último día previo se ejecuta en el primero

    def simulate(target: pd.Series, model: CostModel, overnight: bool = True) -> DailyResult:
        result = run_daily(bars.iloc[window], target.iloc[window], model, capital, overnight)
        result.returns, result.exposure = result.returns.iloc[1:], result.exposure.iloc[1:]
        return result

    hold = simulate(always, costs).returns
    market = {
        True: simulate(always, costs.scaled(0)).returns,
        False: live["close"] / live["open"] - 1,
    }
    net, excess = {}, {}
    rows = [{"strategy": "comprar_y_mantener", "exposure": 1.0, **summarize(hold)}]
    cuts = sorted({len(bars) * k // 7 + k for k in range(1, 7)})
    for strategy in pullback_variants():
        assert_causal(strategy, bars, cuts)
        targets = strategy.targets(bars)
        result = simulate(targets, costs, strategy.overnight)
        weight = result.exposure.mean()
        net[strategy.name] = result.returns
        excess[strategy.name] = result.returns - weight * market[strategy.overnight]
        wins = result.trades["return"] > 0
        row = {"strategy": strategy.name, "exposure": weight, **summarize(result.returns)}
        row |= {f"excess_{k}": v for k, v in summarize(excess[strategy.name]).items()}
        row |= {
            "trades": len(wins),
            "win_rate": wins.mean(),
            "mean_win": result.trades["return"][wins].mean(),
            "mean_loss": result.trades["return"][~wins].mean(),
            "orders": result.orders,
            "costs_usd": result.costs,
        }
        for factor in STRESS:
            stressed = simulate(targets, costs.scaled(factor), strategy.overnight).returns
            row[f"annual_return_cost_x{factor:g}"] = summarize(stressed, samples=1)["annual_return"]
        rows.append(row)
    return pd.DataFrame(net), pd.DataFrame(excess), hold, rows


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
    limit = pd.Timestamp(args.holdout_start, tz="America/New_York")
    data = {}
    for symbol, path in paths.items():
        bars = pd.read_parquet(path)
        data[symbol] = to_daily(bars[bars.index < limit])
    shared = sorted(set.intersection(*(set(d.index) for d in data.values())))
    if len(shared) <= WARMUP:
        raise SystemExit(f"Hacen falta más de {WARMUP} sesiones comunes")

    costs = CostModel()
    net, excess, reference, rows = [], [], {}, []
    for symbol, bars in data.items():
        a, b, hold, table = evaluate_symbol(bars.loc[shared], costs, args.capital)
        net.append(a.add_prefix(f"{symbol}_"))
        excess.append(b.add_prefix(f"{symbol}_"))
        reference[f"{symbol}_buy_and_hold"] = hold
        rows += [{"symbol": symbol, **row} for row in table]
    variants, summary = pd.concat(net, axis=1), pd.DataFrame(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    variants.to_csv(args.out / "returns_variants.csv")
    pd.concat(excess, axis=1).to_csv(args.out / "returns_excess.csv")
    pd.DataFrame(reference).to_csv(args.out / "returns_reference.csv")
    summary.to_csv(args.out / "summary.csv", index=False)
    manifest = {
        "bars": {
            s: {"file": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            for s, p in paths.items()
        },
        "first_session": str(variants.index[0].date()),
        "last_session": str(variants.index[-1].date()),
        "holdout_start": args.holdout_start,
        "variants_tested": variants.shape[1],
        "capital": args.capital,
        "costs": asdict(costs),
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )
    shown = ["symbol", "strategy", "annual_return", "sharpe", "max_drawdown", "exposure"]
    shown += ["trades", "win_rate", "mean_win", "mean_loss", "excess_annual_return"]
    shown += ["excess_sharpe", "excess_sharpe_low", "excess_sharpe_high"]
    print(summary[shown].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
