"""Cartera de sistemas: dos reglas fijas en varios mercados, con el riesgo repartido.

    python -m cuantitative_trading.backtest.portfolio --bars DIR --out DIR

Cada sistema es una regla aplicada a un mercado, simulada con su parte del capital para
que los costos mínimos por orden cuenten. El plan y los resultados están en `docs/cartera.md`.
Las sesiones desde `--holdout-start` se descartan nada más leerlas.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..strategies.base import assert_causal
from ..strategies.momentum import NoiseAreaMomentum
from ..strategies.pullback import TrendPullback
from .costs import CostModel
from .daily import HOLDOUT_START, WARMUP, run_daily, to_daily
from .engine import run_backtest
from .run import common_sessions
from .stats import annual_sharpe, bootstrap_indices, summarize

MARKETS = ("QQQ", "GLD", "USO", "TLT")
HALF_LIFE = 20
"""Sesiones de vida media de la volatilidad."""
PORTFOLIOS = {
    "nucleo": ("QQQ",),
    "cartera": MARKETS,
    "nuevos": MARKETS[1:],
}
BAR_MINUTES = 5


@dataclass
class System:
    """Resultado diario de una regla en un mercado, con todo su capital asignado."""

    returns: pd.Series
    excess: pd.Series
    """Rendimiento menos la misma exposición media al mercado."""
    volatility: pd.Series
    """Riesgo diario de una posición abierta, conocido antes de la sesión."""
    resize: pd.Series
    """True en las sesiones en que el tamaño puede cambiar sin órdenes adicionales."""
    trade_returns: pd.Series


def position_risk(changes: pd.Series, half_life: int = HALF_LIFE) -> pd.Series:
    """Volatilidad exponencial usando solo sesiones anteriores."""
    variance = changes.pow(2).ewm(halflife=half_life, min_periods=half_life).mean()
    return np.sqrt(variance).shift(1)


def momentum_system(
    bars: pd.DataFrame, costs: CostModel, capital: float, rule: NoiseAreaMomentum | None = None
) -> System:
    targets = (rule or NoiseAreaMomentum(BAR_MINUTES)).targets(bars)
    returns = run_backtest(bars, targets, costs, initial_capital=capital).returns
    daily = to_daily(bars)
    session = daily["close"] / daily["open"] - 1
    everyday = pd.Series(True, index=returns.index)
    excess = returns - targets.mean() * session
    return System(returns, excess, position_risk(session), everyday, returns[returns != 0])


def pullback_system(
    bars: pd.DataFrame, costs: CostModel, capital: float, rule: TrendPullback | None = None
) -> System:
    daily = to_daily(bars)
    targets = (rule or TrendPullback()).targets(daily)
    result = run_daily(daily, targets, costs, capital)
    change = daily["close"].pct_change()
    # Activo desde la compra hasta la venta, incluida la apertura en que se vende.
    held = targets.shift(1, fill_value=0.0) == 1
    active = held | held.shift(1, fill_value=False)
    entering = held & ~held.shift(1, fill_value=False)
    excess = result.returns - result.exposure.mean() * change.fillna(0.0)
    return System(
        result.returns,
        excess,
        position_risk(change),
        entering | ~active,
        result.trades["return"],
    )


def risk_weights(systems: dict[str, System]) -> pd.DataFrame:
    """Peso inversamente proporcional al riesgo; suman 1 salvo por posiciones ya abiertas.

    Una posición abierta conserva el peso de su compra hasta que se vende.
    """
    inverse = pd.DataFrame({k: 1 / s.volatility for k, s in systems.items()})
    weights = inverse.div(inverse.sum(axis=1, min_count=len(systems)), axis=0)
    return pd.DataFrame({k: weights[k].where(s.resize).ffill() for k, s in systems.items()})


def equal_weights(systems: dict[str, System]) -> pd.DataFrame:
    index = next(iter(systems.values())).returns.index
    return pd.DataFrame(1 / len(systems), index=index, columns=list(systems))


def build_systems(
    data: dict[str, pd.DataFrame], costs: CostModel, capital: float, rules: tuple = (None, None)
) -> dict[str, System]:
    """`capital` es el de cada sistema. `rules` sustituye (momentum, retroceso)."""
    out = {}
    for symbol, bars in data.items():
        out[f"{symbol}_momentum"] = momentum_system(bars, costs, capital, rules[0])
        out[f"{symbol}_retroceso"] = pullback_system(bars, costs, capital, rules[1])
    return out


def combine(
    systems: dict[str, System], weights: pd.DataFrame
) -> tuple[pd.Series, pd.Series, pd.DataFrame]:
    """(rendimiento, exceso, contribución por sistema), tras el calentamiento."""
    live = slice(WARMUP, None)
    parts = pd.DataFrame({k: s.returns for k, s in systems.items()}).mul(weights).iloc[live]
    excess = pd.DataFrame({k: s.excess for k, s in systems.items()}).mul(weights).iloc[live]
    if parts.isna().any().any():
        raise ValueError("faltan pesos o rendimientos tras el calentamiento")
    return parts.sum(axis=1), excess.sum(axis=1), parts


def profit_factor(returns: pd.Series) -> float:
    losses = -returns[returns < 0].sum()
    return returns[returns > 0].sum() / losses if losses > 0 else float("nan")


def drawdown_quantiles(
    returns: pd.Series, samples: int = 2000, mean_block: int = 10, seed: int = 7
) -> dict[str, float]:
    """Peor caída en historias remuestreadas por bloques: mediana y percentil 95."""
    r = returns.to_numpy(float)
    equity = np.cumprod(1 + r[bootstrap_indices(len(r), samples, mean_block, seed)], axis=1)
    peak = np.maximum(np.maximum.accumulate(equity, axis=1), 1.0)
    worst = (1 - equity / peak).max(axis=1)
    return {"dd_mc_median": np.median(worst), "dd_mc_95": np.percentile(worst, 95)}


def sharpe_difference(
    a: pd.Series, b: pd.Series, samples: int = 5000, mean_block: int = 5, seed: int = 7
) -> dict[str, float]:
    """Sharpe de `a` menos el de `b`, con intervalo del 95 % remuestreando ambos a la vez."""
    x, y = a.to_numpy(float), b.to_numpy(float)
    idx = bootstrap_indices(len(x), samples, mean_block, seed)
    draws = annual_sharpe(x[idx]) - annual_sharpe(y[idx])
    low, high = np.nanpercentile(draws, [2.5, 97.5])
    return {"diff": float(annual_sharpe(x) - annual_sharpe(y)), "low": low, "high": high}


def add_noise(bars: pd.DataFrame, share: float, rng: np.random.Generator) -> pd.DataFrame:
    """Mueve cada precio al azar con desviación `share` veces el rango de su barra."""
    names = ["open", "high", "low", "close"]
    size = share * (bars["high"] - bars["low"]).to_numpy()[:, None]
    prices = bars[names].to_numpy() + rng.standard_normal((len(bars), 4)) * size
    out = bars.copy()
    out[names] = prices
    out["high"], out["low"] = prices.max(axis=1), prices.min(axis=1)
    return out


NEIGHBOURS: dict[str, tuple] = {
    "momentum_L11": (NoiseAreaMomentum(BAR_MINUTES, lookback=11), None),
    "momentum_L17": (NoiseAreaMomentum(BAR_MINUTES, lookback=17), None),
    "momentum_k0.8": (NoiseAreaMomentum(BAR_MINUTES, band=0.8), None),
    "momentum_k1.2": (NoiseAreaMomentum(BAR_MINUTES, band=1.2), None),
    "retroceso_t160": (None, TrendPullback(trend=160)),
    "retroceso_t240": (None, TrendPullback(trend=240)),
    "retroceso_d2": (None, TrendPullback(down_days=2)),
    "retroceso_d4": (None, TrendPullback(down_days=4)),
    "retroceso_m4": (None, TrendPullback(exit_mean=4)),
    "retroceso_m6": (None, TrendPullback(exit_mean=6)),
}
"""Vecinos a ±20 % (o el entero más próximo). Solo diagnóstico: ninguno puede elegirse."""


def _stress_row(job: tuple) -> dict:
    label, data, capital, seed, share, rules = job
    if seed is not None:
        rng = np.random.default_rng(seed)
        data = {s: add_noise(b, share, rng) for s, b in data.items()}
    systems = build_systems(data, CostModel(), capital, rules)
    returns = combine(systems, risk_weights(systems))[0]
    return {"case": label, **summarize(returns, samples=1)}


def stress(data: dict[str, pd.DataFrame], capital: float, noisy: int, workers: int) -> pd.DataFrame:
    """Repite la cartera principal con parámetros vecinos y con ruido en los precios."""
    from concurrent.futures import ProcessPoolExecutor

    jobs = [(name, data, capital, None, 0.0, rules) for name, rules in NEIGHBOURS.items()]
    jobs += [
        (f"ruido_{share:.0%}", data, capital, seed, share, (None, None))
        for share in (0.1, 0.2)
        for seed in range(noisy)
    ]
    with ProcessPoolExecutor(workers) as pool:
        return pd.DataFrame(pool.map(_stress_row, jobs))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--capital", type=float, default=100_000.0)
    parser.add_argument("--holdout-start", default=HOLDOUT_START, help="AAAA-MM-DD")
    parser.add_argument("--noisy", type=int, default=0, help="repeticiones por nivel de ruido")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args(argv)

    paths = {s: args.bars / f"{s}.parquet" for s in MARKETS}
    limit = pd.Timestamp(args.holdout_start, tz="America/New_York")
    loaded = {s: pd.read_parquet(p) for s, p in paths.items()}
    data, dropped = common_sessions({s: b[b.index < limit] for s, b in loaded.items()})
    del loaded
    args.out.mkdir(parents=True, exist_ok=True)

    if args.noisy:
        table = stress(data, args.capital / (2 * len(MARKETS)), args.noisy, args.workers)
        table.to_csv(args.out / "stress.csv", index=False)
        print(table.groupby("case", sort=False)[["annual_return", "sharpe", "max_drawdown"]]
              .agg(["min", "median", "max"]).round(3).to_string())  # fmt: skip
        return

    for bars in data.values():
        daily = to_daily(bars)
        assert_causal(NoiseAreaMomentum(BAR_MINUTES), bars, [len(bars) // 3, len(bars) // 2])
        assert_causal(TrendPullback(), daily, [len(daily) // 3, len(daily) // 2])

    net, excess, weights_out, rows = {}, {}, {}, []
    for name, markets in PORTFOLIOS.items():
        chosen = {s: data[s] for s in markets}
        capital = args.capital / (2 * len(markets))
        systems = build_systems(chosen, CostModel(), capital)
        schemes = {"riesgo": risk_weights(systems)}
        if name != "nuevos":
            schemes["iguales"] = equal_weights(systems)
        for scheme, weights in schemes.items():
            label = f"{name}_{scheme}"
            net[label], excess[label], parts = combine(systems, weights)
            weights_out[label] = weights.iloc[WARMUP:]
            row = {"name": label, **summarize(net[label]), **drawdown_quantiles(net[label])}
            row |= {f"excess_{k}": v for k, v in summarize(excess[label]).items()}
            row["profit_factor"] = profit_factor(net[label])
            row["max_weight_sum"] = weights.iloc[WARMUP:].sum(axis=1).max()
            rows.append(row)
            if name == "cartera":
                parts.to_csv(args.out / f"contributions_{scheme}.csv")
        if name == "cartera":
            for key, system in systems.items():
                live = system.returns.iloc[WARMUP:]
                trades = system.trade_returns
                row = {"name": key, **summarize(live), "profit_factor": profit_factor(trades)}
                row |= {f"excess_{k}": v for k, v in summarize(system.excess.iloc[WARMUP:]).items()}
                rows.append(row | {"trades": len(trades), "win_rate": (trades > 0).mean()})
                net[key], excess[key] = live, system.excess.iloc[WARMUP:]

    # La comparación justa es momentum con todo el capital, que paga menos por mínimos de orden.
    alone = momentum_system(data["QQQ"], CostModel(), args.capital).returns.iloc[WARMUP:]
    hold = {"QQQ_momentum_solo": alone}
    rows.append({"name": "QQQ_momentum_solo", **summarize(alone), **drawdown_quantiles(alone)})
    for symbol, bars in data.items():
        daily = to_daily(bars)
        always = pd.Series(1.0, index=daily.index)
        result = run_daily(daily.iloc[WARMUP - 1 :], always.iloc[WARMUP - 1 :])
        hold[f"{symbol}_comprar_y_mantener"] = result.returns.iloc[1:]
        rows.append({"name": f"{symbol}_comprar_y_mantener", **summarize(result.returns.iloc[1:])})

    returns, summary = pd.DataFrame(net), pd.DataFrame(rows)
    returns.to_csv(args.out / "returns_variants.csv")
    pd.DataFrame(excess).to_csv(args.out / "returns_excess.csv")
    pd.DataFrame(hold).to_csv(args.out / "returns_reference.csv")
    summary.to_csv(args.out / "summary.csv", index=False)
    systems_only = [c for c in returns if c.split("_")[0] in MARKETS]
    returns[systems_only].corr().to_csv(args.out / "correlation.csv")
    pd.concat(weights_out, axis=1).to_csv(args.out / "weights.csv")
    against = {
        name: sharpe_difference(returns[name], hold["QQQ_momentum_solo"])
        for name in returns
        if name.split("_")[0] in PORTFOLIOS
    }
    manifest = {
        "bars": {
            s: {"file": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            for s, p in paths.items()
        },
        "first_session": str(returns.index[0].date()),
        "last_session": str(returns.index[-1].date()),
        "holdout_start": args.holdout_start,
        "sessions_dropped_not_shared": dropped,
        "capital": args.capital,
        "costs": asdict(CostModel()),
        "sharpe_minus_qqq_momentum": against,
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )
    shown = ["name", "annual_return", "annual_volatility", "sharpe", "sharpe_low", "sharpe_high"]
    shown += ["max_drawdown", "profit_factor", "excess_sharpe", "excess_sharpe_low"]
    print(summary[shown].round(3).to_string(index=False))
    print(json.dumps(against, indent=1))
    print(returns[systems_only].corr().round(2).to_string())


if __name__ == "__main__":
    main()
