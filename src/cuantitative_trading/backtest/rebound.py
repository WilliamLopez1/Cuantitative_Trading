"""Rebote de pocos días en ETF de acciones, solo con compras y con precios diarios.

    python -m cuantitative_trading.backtest.rebound download --prices DIR
    python -m cuantitative_trading.backtest.rebound run --prices DIR --out DIR [--core CSV]

Plan y resultados en `docs/rebote.md`. Se decide al cierre y se opera en la apertura siguiente;
el rendimiento de cada sesión va de su apertura a la siguiente.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .costs import CostModel
from .daily import HOLDOUT_START
from .portfolio import drawdown_quantiles, sharpe_difference
from .small_account import COSTS
from .stats import annual_sharpe, summarize
from .trend import file_name, shift_test, timing_excess, yahoo_daily

SECTORS = ("XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY")
COUNTRIES = (
    *("EWA", "EWC", "EWD", "EWG", "EWH", "EWI", "EWJ", "EWK", "EWL"),
    *("EWM", "EWN", "EWO", "EWP", "EWQ", "EWS", "EWU", "EWW"),
)
START = "2001-05-01"
HALF = "2013-08-01"


@dataclass(frozen=True)
class ReboundRule:
    """Compra tras `down_days` cierres a la baja en tendencia alcista y vende al recuperarse."""

    down_days: int = 3
    trend: int = 200
    rising: bool = False
    """True: la tendencia es una media que sube, en vez de un precio sobre la media."""
    exit_mean: int = 5
    exit_rsi: tuple[int, float] | None = None
    """(sesiones, nivel): vende cuando el RSI supera el nivel, en vez de usar `exit_mean`."""

    def wanted(self, close: pd.DataFrame) -> pd.DataFrame:
        """1 si al cierre se quiere tener la posición en la sesión siguiente."""
        mean = close.rolling(self.trend).mean()
        up = mean > mean.shift(1) if self.rising else close > mean
        falls = (close.diff() < 0).rolling(self.down_days).sum() == self.down_days
        if self.exit_rsi:
            done = rsi(close, self.exit_rsi[0]) > self.exit_rsi[1]
        else:
            done = close > close.rolling(self.exit_mean).mean()
        enter = (up & falls).to_numpy()
        leave = done.to_numpy()
        held = np.zeros(close.shape[1], dtype=bool)
        out = np.zeros(close.shape)
        for t in range(len(close)):
            held = np.where(held, ~leave[t], enter[t])
            out[t] = held
        return pd.DataFrame(out, close.index, close.columns)


VARIANTS = {
    "rebote": ReboundRule(),
    "rebote_media_creciente": ReboundRule(rising=True),
    "rebote_salida_rsi": ReboundRule(exit_rsi=(4, 55.0)),
}
"""Fijadas ANTES de ver resultados. La primera es la principal."""

NEIGHBOURS = {
    "d2": ReboundRule(down_days=2),
    "d4": ReboundRule(down_days=4),
    "t160": ReboundRule(trend=160),
    "t240": ReboundRule(trend=240),
    "m4": ReboundRule(exit_mean=4),
    "m6": ReboundRule(exit_mean=6),
}
"""Solo diagnóstico: ninguno puede elegirse."""


def rsi(close: pd.DataFrame, days: int) -> pd.DataFrame:
    change = close.diff()
    gain = change.clip(lower=0).ewm(alpha=1 / days, min_periods=days).mean()
    loss = (-change).clip(lower=0).ewm(alpha=1 / days, min_periods=days).mean()
    return 100 * gain / (gain + loss)


def limit_slots(wanted: pd.DataFrame, close: pd.DataFrame, slots: int) -> pd.DataFrame:
    """Como mucho `slots` posiciones. Entran antes las que más han caído para su volatilidad."""
    change = close.pct_change()
    depth = (close.pct_change(3) / change.rolling(60).std()).to_numpy()
    want = wanted.to_numpy() == 1
    held = np.zeros(want.shape[1], dtype=bool)
    blocked = held.copy()
    out = np.zeros(want.shape)
    for t in range(len(want)):
        held &= want[t]
        blocked &= want[t]  # una señal que no cupo no entra tarde
        fresh = np.flatnonzero(want[t] & ~held & ~blocked)
        order = fresh[np.argsort(depth[t][fresh], kind="stable")]
        chosen = order[: max(slots - held.sum(), 0)]
        blocked[order] = True
        blocked[chosen] = False
        held[chosen] = True
        out[t] = held
    return pd.DataFrame(out, wanted.index, wanted.columns)


def load(prices: Path, symbols: tuple[str, ...]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(aperturas, cierres) ajustados por dividendos, en las sesiones comunes."""
    opens, closes = {}, {}
    for symbol in symbols:
        frame = pd.read_parquet(prices / f"{file_name(symbol)}.parquet")
        frame = frame[frame.index < HOLDOUT_START]
        opens[symbol] = frame["open"] * frame["adjclose"] / frame["close"]
        closes[symbol] = frame["adjclose"]
    open_ = pd.concat(opens, axis=1, sort=True).dropna()
    close = pd.concat(closes, axis=1, sort=True).dropna()
    shared = open_.index.intersection(close.index)
    return open_.loc[shared], close.loc[shared]


def simulate(
    open_: pd.DataFrame, wanted: pd.DataFrame, weight: float, costs: CostModel = COSTS
) -> tuple[pd.Series, pd.DataFrame, pd.DataFrame]:
    """(rendimiento neto, posición, rendimiento de cada mercado), de apertura a apertura.

    Cada posición recibe `weight` del capital al comprarse. La última sesión no tiene
    apertura siguiente y se omite.
    """
    market = (open_.shift(-1) / open_ - 1).iloc[:-1]
    position = wanted.shift(1, fill_value=0.0).iloc[:-1] * weight
    change = position.diff().fillna(position)
    price = open_.iloc[:-1]
    side = costs.slippage_bps / 1e4 + costs.spread_usd / 2 / price
    sale = costs.sec_fee_per_million / 1e6 + costs.taf_per_share / price
    fees = change.abs() * side + change.clip(upper=0).abs() * sale
    net = (position * market).sum(axis=1) - costs.multiplier * fees.sum(axis=1)
    return net, position, market


def trade_returns(position: pd.DataFrame, market: pd.DataFrame) -> pd.Series:
    """Rendimiento bruto de cada operación completa."""
    out = []
    for name in position:
        on = position[name] > 0
        group = (on != on.shift()).cumsum()[on]
        out.append((1 + market[name][on]).groupby(group).prod() - 1)
    return pd.concat(out, ignore_index=True)


def evaluate(
    open_: pd.DataFrame, wanted: pd.DataFrame, weight: float, start: str
) -> tuple[dict, pd.Series, pd.Series]:
    net, position, market = simulate(open_, wanted, weight)
    live = net.index >= start
    net, position, market = net[live], position[live], market[live]
    excess = timing_excess(net, position, market)
    trades = trade_returns(position, market)
    row = {**summarize(net), **drawdown_quantiles(net)}
    row |= {f"excess_{k}": v for k, v in summarize(excess).items()}
    row |= {f"shift_{k}": v for k, v in shift_test(position, market).items()}
    row |= {"exposure": position.sum(axis=1).mean(), "trades": len(trades)}
    row |= {"win_rate": (trades > 0).mean(), "mean_trade": trades.mean()}
    row["excess_first_half"] = float(annual_sharpe(excess[excess.index < HALF].to_numpy()))
    row["excess_second_half"] = float(annual_sharpe(excess[excess.index >= HALF].to_numpy()))
    stressed = simulate(open_, wanted, weight, COSTS.scaled(3))[0][live]
    row["sharpe_cost_x3"] = float(annual_sharpe(stressed.to_numpy()))
    return row, net, excess


def run(prices: Path, out: Path, core_path: Path | None) -> None:
    rows, net, extra, reference = [], {}, {}, {}
    open_, close = load(prices, SECTORS)
    for name, rule in VARIANTS.items():
        row, net[name], extra[name] = evaluate(open_, rule.wanted(close), 1 / len(SECTORS), START)
        rows.append({"name": name, **row})
    slots = limit_slots(VARIANTS["rebote"].wanted(close), close, 4)
    row, net["rebote_4_huecos"], extra["rebote_4_huecos"] = evaluate(open_, slots, 1 / 4, START)
    rows.append({"name": "rebote_4_huecos", **row})
    for name, rule in NEIGHBOURS.items():
        row, _, _ = evaluate(open_, rule.wanted(close), 1 / len(SECTORS), START)
        rows.append({"name": f"vecino_{name}", **row})
    for symbol in SECTORS:
        one = VARIANTS["rebote"].wanted(close[[symbol]])
        rows.append({"name": f"solo_{symbol}", **evaluate(open_[[symbol]], one, 1.0, START)[0]})
    foreign_open, foreign = load(prices, COUNTRIES)
    wanted = VARIANTS["rebote"].wanted(foreign)
    row, reference["paises"], _ = evaluate(foreign_open, wanted, 1 / len(COUNTRIES), START)
    rows.append({"name": "replica_17_paises", **row})
    market = (open_.shift(-1) / open_ - 1).iloc[:-1].mean(axis=1)
    reference["sectores_comprados"] = market[market.index >= START]
    rows.append({"name": "sectores_comprados", **summarize(reference["sectores_comprados"])})

    report: dict = {}
    if core_path:
        core = pd.read_csv(core_path, index_col=0, parse_dates=True)["nucleo_1000"]
        for name in ("rebote", "rebote_4_huecos"):
            both = pd.concat([core, net[name]], axis=1, sort=True).dropna()
            half = both.mean(axis=1)
            rows.append({"name": f"mitad_nucleo_{name}", **summarize(half)})
            report[name] = {"correlation": float(both.corr().iloc[0, 1])}
            report[name] |= sharpe_difference(half, both["nucleo_1000"])
        rows.append({"name": "nucleo_1000", **summarize(both["nucleo_1000"])})

    summary = pd.DataFrame(rows)
    summary.to_csv(out / "summary.csv", index=False)
    pd.DataFrame(net).to_csv(out / "returns_variants.csv")
    pd.DataFrame(extra).to_csv(out / "returns_excess.csv")
    pd.DataFrame(reference).to_csv(out / "returns_reference.csv")
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    shown = ["name", "annual_return", "sharpe", "max_drawdown", "excess_sharpe"]
    shown += ["excess_sharpe_low", "excess_sharpe_high", "shift_p", "excess_first_half"]
    shown += ["excess_second_half", "exposure", "trades", "win_rate", "mean_trade"]
    print(summary[[*shown, "sharpe_cost_x3"]].round(4).to_string(index=False))
    print(json.dumps(report, indent=1))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("action", choices=["download", "run"])
    parser.add_argument("--prices", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--core", type=Path, help="returns_variants.csv de small_account")
    args = parser.parse_args(argv)
    if args.action == "download":
        return yahoo_daily(args.prices, (*SECTORS, *COUNTRIES))
    if args.out is None:
        parser.error("falta --out")
    args.out.mkdir(parents=True, exist_ok=True)
    run(args.prices, args.out, args.core)


if __name__ == "__main__":
    main()
