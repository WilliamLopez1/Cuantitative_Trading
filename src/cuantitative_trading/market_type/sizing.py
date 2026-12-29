"""¿Invertir menos en mercado agitado evita caídas? Protocolo: docs/riesgo-por-agitacion.md

python -m cuantitative_trading.market_type.sizing --prices DIR --bars DIR --out DIR
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from ..backtest.costs import CostModel
from ..backtest.engine import RiskLimits, run_backtest
from ..backtest.stats import annual_sharpe, bootstrap_indices
from ..strategies.momentum import NoiseAreaMomentum
from .intraday import CHECKS, bar_table, full_sessions, session_features
from .run import HOLDOUT_START

USUAL, REDUCED, WINDOW, BAND = 0.67, 0.5, 20, 0.10
LEVELS = (0.10, 0.15, 0.20, 0.30)


def daily_targets(close: pd.Series) -> pd.DataFrame:
    """Inversión deseada al cierre de cada sesión, con datos hasta ese cierre."""
    volatility = np.log(close).diff().rolling(WINDOW).std()
    past = volatility.expanding(min_periods=500)
    agitated = past.rank(pct=True) > USUAL
    out = pd.DataFrame(index=close.index)
    out["dos_niveles"] = np.where(agitated, REDUCED, 1.0)
    out["gradual"] = (past.median() / volatility).clip(upper=1.0)
    return out[past.median().notna()]


def simulate(
    target: np.ndarray, night: np.ndarray, day: np.ndarray, cash: np.ndarray, cost: float
) -> tuple[np.ndarray, np.ndarray]:
    """Rendimiento diario y fracción invertida durante cada sesión.

    `target[t]` es lo decidido la víspera de la sesión t y se ejecuta en su apertura.
    `night` y `day` son los rendimientos de cierre a apertura y de apertura a cierre.
    """
    out, held = np.empty(len(target)), np.empty(len(target))
    stock, money = 0.0, 1.0
    for t in range(len(target)):
        before = stock + money
        stock *= 1 + night[t]
        money *= 1 + cash[t]
        total = stock + money
        if t == 0 or abs(target[t] - stock / total) > BAND:
            wanted = target[t] * total
            money -= wanted - stock + cost * abs(wanted - stock)
            stock = wanted
        held[t] = stock / (stock + money)
        stock *= 1 + day[t]
        out[t] = (stock + money) / before - 1
    return out, held


def max_drawdown(returns: np.ndarray) -> float:
    equity = np.r_[1.0, np.cumprod(1 + returns)]
    return float((1 - equity / np.maximum.accumulate(equity)).max())


def worst(blocks: np.ndarray) -> np.ndarray:
    """Media del 5 % peor (última dimensión)."""
    k = max(1, int(0.05 * blocks.shape[-1]))
    return np.partition(blocks, k, axis=-1)[..., :k].mean(axis=-1)


def measures(returns: np.ndarray, cash: np.ndarray) -> dict[str, float]:
    growth = np.prod(1 + returns)
    return {
        "annual": growth ** (252 / len(returns)) - 1,
        "sharpe": float(annual_sharpe(returns - cash)),
        "drawdown": max_drawdown(returns),
        "worst20": float(worst(windows(returns))),
    }


def windows(returns: np.ndarray) -> np.ndarray:
    """Rendimiento compuesto de cada ventana de 20 sesiones."""
    path = np.r_[0.0, np.cumsum(np.log1p(returns))]
    return np.expm1(path[WINDOW:] - path[:-WINDOW])


def compare(rule: np.ndarray, fixed: np.ndarray, cash: np.ndarray, samples=5000) -> dict:
    """Regla frente a cantidad fija, con intervalos del 95 % pareados."""
    a, b = measures(rule, cash), measures(fixed, cash)
    out = {**a, **{f"fixed_{k}": v for k, v in b.items()}}
    idx = bootstrap_indices(len(rule), samples, 63, seed=7)
    sharpe = annual_sharpe((rule - cash)[idx]) - annual_sharpe((fixed - cash)[idx])
    wa, wb = windows(rule), windows(fixed)
    idx = bootstrap_indices(len(wa), samples, 63, seed=7)
    draws = {"sharpe": sharpe, "worst20": worst(wa[idx]) - worst(wb[idx])}
    for name, values in draws.items():
        out[f"d_{name}"] = a[name] - b[name]
        out[f"d_{name}_low"], out[f"d_{name}_high"] = np.nanpercentile(values, [2.5, 97.5])
    return out


def shifted_p(run, reference: float, length: int, samples: int, seed: int = 7) -> float:
    """Proporción de fechas al azar con caída máxima igual o menor que la de la regla."""
    shifts = np.random.default_rng(seed).integers(63, length - 63, size=samples)
    better = sum(max_drawdown(run(int(s))) <= reference for s in shifts)
    return (better + 1) / (samples + 1)


def daily(
    prices: pd.DataFrame, bills: pd.Series, cost: float, samples: int, compare_samples: int = 5000
) -> tuple[pd.DataFrame, pd.DataFrame]:
    prices = prices[prices.index < HOLDOUT_START].dropna(subset=["adjclose", "open"])
    scale = prices["adjclose"] / prices["close"]
    opening, close = prices["open"] * scale, prices["adjclose"]
    targets = daily_targets(close).shift(1).dropna()
    days = targets.index
    night = (opening / close.shift(1) - 1)[days].to_numpy()
    day = (close / opening - 1)[days].to_numpy()
    # El interés de la víspera ya se conocía.
    cash = (bills.reindex(close.index).ffill().shift(1)[days] / 100 / 252).fillna(0.0).to_numpy()
    rows, series = {}, {}
    full = np.ones(len(days))
    series["siempre_100"], _ = simulate(full, night, day, cash, cost)
    for name in targets:
        target = targets[name].to_numpy()
        rule, held = simulate(target, night, day, cash, cost)
        fixed, _ = simulate(full * held.mean(), night, day, cash, cost)
        row = compare(rule, fixed, cash, compare_samples)
        row["exposure"] = held.mean()

        def moved(shift, target=target):
            return simulate(np.roll(target, shift), night, day, cash, cost)[0]

        if samples:
            row["p_drawdown"] = shifted_p(moved, row["drawdown"], len(days), samples)
        rows[name] = row
        series[name], series[f"{name}_fijo"], series[f"{name}_invertido"] = rule, fixed, held
    rows["siempre_100"] = measures(series["siempre_100"], cash)
    return pd.DataFrame(rows).T, pd.DataFrame(series, index=days).assign(efectivo=cash)


def intraday(
    bars: pd.DataFrame, prices: pd.DataFrame, samples: int
) -> tuple[pd.DataFrame, pd.DataFrame]:
    bars = bars[bars.index < pd.Timestamp(HOLDOUT_START, tz=bars.index.tz)]
    base = NoiseAreaMomentum(5).targets(bars).clip(lower=0.0)
    day = bars.index.normalize()
    sessions = day.unique()
    costs = CostModel(commission_per_share=0.0, commission_min=0.0)
    limits = RiskLimits(max_daily_loss=None, max_drawdown=None, max_orders_per_day=None)

    def run(targets):
        return run_backtest(bars, targets, costs, limits, 1e6).returns

    usable = full_sessions(bars)
    noon = session_features(usable, bar_table(usable), CHECKS["12:00"])["vol_rank"]
    adjusted = prices.loc[prices.index < HOLDOUT_START, "adjclose"]
    eve = daily_targets(adjusted)["dos_niveles"].shift(1)
    # Sesiones sin medida: tamaño normal.
    flags = {
        "mediodia": (noon > USUAL).reindex(sessions, fill_value=False).to_numpy(),
        "vispera": (eve.reindex(sessions.tz_localize(None)) < 1).to_numpy(),
    }
    codes = pd.factorize(day)[0]
    closing = bars.index.hour * 60 + bars.index.minute + 5
    parts = {"mediodia": closing >= 12 * 60, "vispera": np.ones(len(bars), dtype=bool)}
    valid = int(np.argmax(sessions >= noon.index[0]))
    whole = run(base)
    zero = np.zeros(len(whole) - valid)
    rows, series = {}, {"base": whole.iloc[valid:]}
    for name, flag in flags.items():
        size = np.where(flag[codes] & parts[name], REDUCED, 1.0)
        rule = run(base * size).iloc[valid:]
        used = codes >= valid
        average = (base * size)[used].sum() / base[used].sum()
        fixed = run(base * average).iloc[valid:]
        row = compare(rule.to_numpy(), fixed.to_numpy(), zero)
        row["exposure"] = average
        # Para las fechas al azar basta sumar los dos tamaños de cada sesión.
        halved = run(base * np.where(parts[name], REDUCED, 1.0)).iloc[valid:].to_numpy()
        normal, mark = whole.iloc[valid:].to_numpy(), flag[valid:]

        def moved(shift, halved=halved, normal=normal, mark=mark):
            return np.where(np.roll(mark, shift), halved, normal)

        row["p_drawdown"] = shifted_p(moved, row["drawdown"], len(normal), samples)
        row["agitated"] = mark.mean()
        rows[name] = row
        series[name], series[f"{name}_fijo"] = rule, fixed
        series[f"{name}_agitado"] = pd.Series(mark, index=rule.index)
    rows["base"] = measures(series["base"].to_numpy(), zero)
    return pd.DataFrame(rows).T, pd.DataFrame(series)


def by_level(series: pd.DataFrame) -> pd.DataFrame:
    """Mayor parte del capital que habría respetado cada caída, el resto en letras.

    Calculado con el pasado ya conocido: describe, no promete.
    """
    cash = series["efectivo"].to_numpy()
    rows = []
    for name in ("siempre_100", "dos_niveles", "gradual"):
        full = series[name].to_numpy()
        for level in LEVELS:
            low, high = 0.0, 1.0
            if max_drawdown(full) > level:
                for _ in range(30):
                    middle = (low + high) / 2
                    ok = max_drawdown(cash + middle * (full - cash)) <= level
                    low, high = (middle, high) if ok else (low, middle)
            else:
                low = 1.0
            got = measures(cash + low * (full - cash), cash)
            rows.append({"rule": name, "level": level, "share": low, **got})
    return pd.DataFrame(rows)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices", type=Path, required=True)
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--symbols", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--others", nargs="*", default=["EFA", "EEM", "IWM", "GLD", "TLT"])
    parser.add_argument("--shifts", type=int, default=5000)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)

    def read(symbol):
        return pd.read_parquet(args.prices / f"{symbol}.parquet")

    bills = read("IRX")["close"]
    tables, levels = {}, {}
    for symbol in [*args.symbols, *args.others]:
        table, series = daily(read(symbol), bills, 2e-4, args.shifts)
        series.to_parquet(args.out / f"{symbol}_diario.parquet")
        tables["diario", symbol] = table
        levels[symbol] = by_level(series)
    for symbol in args.symbols:
        tables["diario_10pb", symbol] = daily(read(symbol), bills, 1e-3, 0)[0]
        tables["diario_efectivo_0", symbol] = daily(read(symbol), bills * 0, 2e-4, 0)[0]
        bars = pd.read_parquet(args.bars / f"{symbol}.parquet")
        table, series = intraday(bars, read(symbol), args.shifts)
        series.to_parquet(args.out / f"{symbol}_intradia.parquet")
        tables["intradia", symbol] = table
    result = pd.concat(tables, names=["test", "symbol", "rule"])
    result.to_csv(args.out / "resultados.csv")
    pd.concat(levels, names=["symbol"]).to_csv(args.out / "niveles.csv")
    print(result.astype(float).round(3).T.to_string())


if __name__ == "__main__":
    main()
