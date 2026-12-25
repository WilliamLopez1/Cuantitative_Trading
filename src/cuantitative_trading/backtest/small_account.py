"""El núcleo de QQQ con 1000 USD, y cuánto riesgo cabe en cada límite de caída.

    python -m cuantitative_trading.backtest.small_account --bars DIR --out DIR

Solo compras, una entrada al día, fracciones de acción, sin comisión y sin dinero prestado.
Plan y resultados en `docs/capital-1000.md`.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ..strategies.base import assert_causal
from ..strategies.momentum import NoiseAreaMomentum
from .costs import CostModel
from .daily import HOLDOUT_START, WARMUP, run_daily, to_daily
from .engine import run_backtest
from .portfolio import (
    BAR_MINUTES,
    System,
    combine,
    drawdown_quantiles,
    position_risk,
    pullback_system,
    risk_weights,
)
from .stats import bootstrap_indices, summarize

CAPITAL = 1000.0
FRACTIONAL = 1e8
"""Con tanto capital, redondear a acciones enteras equivale a operar fracciones."""
COSTS = CostModel(commission_per_share=0, commission_min=0, sec_fee_per_million=100, taf_max=1e12)
"""Sin comisión. Las tasas se suben a 1 USD por cada 10 000 vendidos: con órdenes pequeñas se
redondean al centavo y pesan más que la tarifa oficial."""
LIMITS = (0.10, 0.15, 0.20, 0.30)
MARGIN = 1.3
"""Colchón de Scherman sobre la caída del percentil 95."""
HAIRCUT = 0.5
"""Parte de la ganancia media histórica que se supone que continuará."""
BLOCK = 60


class LongOnceADay(NoiseAreaMomentum):
    """La misma regla de momentum, sin ventas en corto y con una sola entrada por sesión."""

    def __init__(self, bar_minutes: int = BAR_MINUTES) -> None:
        super().__init__(bar_minutes)
        self.name = f"{self.name}_solo_compras"

    def targets(self, bars: pd.DataFrame) -> pd.Series:
        wanted = super().targets(bars) > 0
        day = bars.index.normalize()
        before = wanted.groupby(day).shift(fill_value=False)
        entries = (wanted & ~before).groupby(day).cumsum()
        return (wanted & (entries == 1)).astype(float).rename("target")


def long_momentum_system(bars: pd.DataFrame, costs: CostModel, capital: float) -> System:
    targets = LongOnceADay().targets(bars)
    returns = run_backtest(bars, targets, costs, initial_capital=capital).returns
    daily = to_daily(bars)
    session = daily["close"] / daily["open"] - 1
    everyday = pd.Series(True, index=returns.index)
    excess = returns - targets.mean() * session
    return System(returns, excess, position_risk(session), everyday, returns[returns != 0])


def core(bars: pd.DataFrame, costs: CostModel, capital: float) -> tuple[dict[str, System], tuple]:
    systems = {
        "momentum": long_momentum_system(bars, costs, capital),
        "retroceso": pullback_system(bars, costs, capital),
    }
    return systems, combine(systems, risk_weights(systems))


def ladder() -> list[tuple[str, float, float]]:
    """Mezclas de menos a más riesgo: (nombre, parte en el núcleo, parte en QQQ fijo)."""
    steps = [k / 20 for k in range(1, 21)]
    quiet = [(f"{w:.0%} núcleo, resto en efectivo", w, 0.0) for w in steps]
    return quiet + [(f"{1 - w:.0%} núcleo, {w:.0%} QQQ fijo", 1 - w, w) for w in steps]


def scenarios(
    core_returns: pd.Series, hold: pd.Series, haircut: float, samples: int = 2000, seed: int = 7
) -> tuple[np.ndarray, np.ndarray]:
    """Historias remuestreadas por bloques, a la vez en ambas, con la ganancia media recortada."""
    idx = bootstrap_indices(len(hold), samples, BLOCK, seed)
    a, b = core_returns.to_numpy(float), hold.to_numpy(float)
    return tuple((x - (1 - haircut) * x.mean())[idx] for x in (a, b))


def worst_falls(paths: np.ndarray, sessions: int) -> np.ndarray:
    equity = np.cumprod(1 + paths[:, :sessions], axis=1)
    peak = np.maximum(np.maximum.accumulate(equity, axis=1), 1.0)
    return (1 - equity / peak).max(axis=1)


def level_table(core_returns: pd.Series, hold: pd.Series) -> pd.DataFrame:
    """Para cada límite, la mezcla más ambiciosa cuya caída mala con margen cabe en él."""
    a, b = scenarios(core_returns, hold, HAIRCUT)
    mixes = ladder()
    bad = [np.percentile(worst_falls(x * a + y * b, len(hold)), 95) for _, x, y in mixes]
    rows = []
    for limit in LIMITS:
        fits = [k for k, fall in enumerate(bad) if fall * MARGIN <= limit]
        if not fits:
            continue
        name, x, y = mixes[max(fits)]
        paths, history = x * a + y * b, x * core_returns + y * hold
        past = summarize(history, samples=1)
        year = np.prod(1 + paths[:, :252], axis=1) - 1
        five = np.prod(1 + paths[:, : 5 * 252], axis=1) * CAPITAL
        rows.append(
            {
                "limit": limit,
                "mix": name,
                "core": x,
                "hold": y,
                "past_annual": past["annual_return"],
                "past_drawdown": past["max_drawdown"],
                "past_final_usd": CAPITAL * (1 + past["total_return"]),
                "prudent_annual_median": np.median(
                    np.prod(1 + paths, axis=1) ** (252 / len(hold)) - 1
                ),
                "loss_year": (year < 0).mean(),
                "five_low_usd": np.percentile(five, 10),
                "five_mid_usd": np.median(five),
                "five_high_usd": np.percentile(five, 90),
                "dd95": bad[max(fits)],
            }
            | {f"touch_{n}y": (worst_falls(paths, n * 252) >= limit).mean() for n in (1, 5)}
        )
    return pd.DataFrame(rows)


def touch_matrix(core_returns: pd.Series, hold: pd.Series, years: int = 5) -> pd.DataFrame:
    """Probabilidad de tocar cada límite en `years` años, para mezclas fijas."""
    a, b = scenarios(core_returns, hold, HAIRCUT)
    rows = {}
    for y in (0.0, 0.25, 0.5, 0.75, 1.0):
        falls = worst_falls((1 - y) * a + y * b, years * 252)
        rows[f"{1 - y:.0%} núcleo, {y:.0%} QQQ fijo"] = {
            f"{limit:.0%}": (falls >= limit).mean() for limit in LIMITS
        }
    return pd.DataFrame(rows).T


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)

    bars = pd.read_parquet(args.bars / "QQQ.parquet")
    bars = bars[bars.index < pd.Timestamp(HOLDOUT_START, tz="America/New_York")]
    assert_causal(LongOnceADay(), bars, [len(bars) // 3, len(bars) // 2])
    daily = to_daily(bars)

    def always(costs: CostModel, capital: float) -> pd.Series:
        target = pd.Series(1.0, index=daily.index)
        window = slice(WARMUP - 1, None)
        return run_daily(daily.iloc[window], target.iloc[window], costs, capital).returns.iloc[1:]

    systems, (net, excess, _) = core(bars, COSTS, FRACTIONAL)
    hold = always(COSTS, FRACTIONAL)
    series = {
        "nucleo_1000": net,
        "momentum_solo_compras": systems["momentum"].returns.iloc[WARMUP:],
        "retroceso_fracciones": systems["retroceso"].returns.iloc[WARMUP:],
    }
    extra = {
        "comprar_y_mantener": hold,
        "nucleo_costos_x2": core(bars, COSTS.scaled(2), FRACTIONAL)[1][0],
        "nucleo_costos_x3": core(bars, COSTS.scaled(3), FRACTIONAL)[1][0],
        "nucleo_comision_1usd": core(bars, CostModel(), CAPITAL / 2)[1][0],
    }
    timing = {
        "nucleo_1000": excess,
        "momentum_solo_compras": systems["momentum"].excess.iloc[WARMUP:],
        "retroceso_fracciones": systems["retroceso"].excess.iloc[WARMUP:],
    }
    rows = []
    for name, values in (series | extra).items():
        row = {"name": name, **summarize(values), **drawdown_quantiles(values)}
        if name in timing:
            row |= {f"excess_{k}": v for k, v in summarize(timing[name]).items()}
        row["final_usd"] = CAPITAL * (1 + row["total_return"])
        rows.append(row)
    summary, levels = pd.DataFrame(rows), level_table(net, hold)
    matrix = touch_matrix(net, hold)
    pd.DataFrame(series).to_csv(args.out / "returns_variants.csv")
    pd.DataFrame(timing).to_csv(args.out / "returns_excess.csv")
    pd.DataFrame(extra).to_csv(args.out / "returns_reference.csv")
    summary.to_csv(args.out / "summary.csv", index=False)
    levels.to_csv(args.out / "levels.csv", index=False)
    matrix.to_csv(args.out / "touch_matrix.csv")
    info = {"first": str(net.index[0].date()), "last": str(net.index[-1].date())}
    (args.out / "manifest.json").write_text(json.dumps(info, indent=2) + "\n")
    shown = ["name", "annual_return", "sharpe", "sharpe_low", "sharpe_high", "max_drawdown"]
    shown += ["dd_mc_95", "excess_sharpe", "excess_sharpe_low", "excess_sharpe_high", "final_usd"]
    print(summary[shown].round(3).to_string(index=False))
    print(levels.round(3).T.to_string())
    print(matrix.round(3).to_string())


if __name__ == "__main__":
    main()
