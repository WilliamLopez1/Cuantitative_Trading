"""Vectores de horas en ETF: la misma biblioteca y el mismo proceso, en barras de 65 minutos.

    python -m cuantitative_trading.backtest.hours download --bars DIR
    python -m cuantitative_trading.backtest.hours run --bars DIR --out DIR [--daily CSV]
    python -m cuantitative_trading.backtest.hours permute --bars DIR --out DIR --runs 500

Cada sesión tiene seis barras de 65 minutos. Las reglas deciden al cerrar una barra y operan al
abrir la siguiente. La elección, el reparto y el freno trabajan por días, como en `team.py`. El plan
está en `docs/horas.md`.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd

from ..data.sources import AlpacaSource
from .daily import HOLDOUT_START
from .stats import annual_sharpe, summarize
from .team import Evidence, Portfolio, Universe, evidence, factors, run_process, simulate
from .vectors import Trades, volatility

BAR_MINUTES = 65
PER_DAY = 390 // BAR_MINUTES
FIRST_YEAR = 2019
"""Primer año operado: los tres anteriores solo sirven para elegir."""
MIN_TRADES = 30
HALF = "2022-06-01"


@dataclass(frozen=True)
class Etf:
    name: str
    group: str
    side_bps: float
    """Medio spread y deslizamiento por lado, en puntos básicos."""


ETFS = {
    "SPY": Etf("S&P 500", "índices", 1),
    "QQQ": Etf("Nasdaq 100", "índices", 1),
    "IWM": Etf("Pequeñas empresas", "índices", 1),
    "DIA": Etf("Dow Jones", "índices", 1.5),
    "EFA": Etf("Países desarrollados", "índices", 2),
    "EEM": Etf("Países emergentes", "índices", 2),
    "EWJ": Etf("Japón", "índices", 2),
    "FXI": Etf("China", "índices", 3),
    "EWZ": Etf("Brasil", "índices", 3),
    "XLF": Etf("Bancos", "sectores", 3),
    "XLE": Etf("Energía", "sectores", 2),
    "XLK": Etf("Tecnología", "sectores", 2),
    "SMH": Etf("Semiconductores", "sectores", 2),
    "XBI": Etf("Biotecnología", "sectores", 3),
    "GLD": Etf("Oro", "metales", 1),
    "SLV": Etf("Plata", "metales", 4),
    "GDX": Etf("Mineras de oro", "metales", 3),
    "USO": Etf("Petróleo", "energía", 3),
    "UNG": Etf("Gas natural", "energía", 6),
    "XOP": Etf("Petroleras", "energía", 3),
    "TLT": Etf("Bonos a más de 20 años", "bonos", 1),
    "IEF": Etf("Bonos de 7 a 10 años", "bonos", 1),
    "HYG": Etf("Bonos de alto riesgo", "bonos", 1),
    "LQD": Etf("Bonos de empresas", "bonos", 1),
    "UUP": Etf("Dólar", "divisas", 3),
    "FXE": Etf("Euro", "divisas", 3),
    "DBA": Etf("Cesta agrícola", "agrícolas", 6),
    "CORN": Etf("Maíz", "agrícolas", 10),
    "WEAT": Etf("Trigo", "agrícolas", 12),
    "SOYB": Etf("Soja", "agrícolas", 12),
    "VIXY": Etf("Volatilidad", "volatilidad", 6),
}
PAIRS = {"GLD-SLV": ("GLD", "SLV"), "TLT-IEF": ("TLT", "IEF")}
SPLIT_OFF = {"XLF": "2016-09-19"}
"""Ese día XLF repartió su parte inmobiliaria (XLRE) y Alpaca no ajusta el salto."""
SELL_FEE_BPS = 1.0
"""Tasas de venta de una cuenta pequeña, redondeadas al centavo. Se reparten entre dos lados."""


def download(folder: Path) -> None:
    """Barras de 5 minutos ajustadas por dividendos, solo hasta el periodo reservado."""
    folder.mkdir(parents=True, exist_ok=True)
    source = AlpacaSource(adjustment="all")
    start = pd.Timestamp("2016-01-01", tz="America/New_York")
    end = pd.Timestamp(HOLDOUT_START, tz="America/New_York")
    for symbol in ETFS:
        target = folder / f"{symbol}.parquet"
        if not target.exists():
            bars = source.fetch(symbol, "5m", start, end)
            bars.between_time("09:30", "15:59").to_parquet(target)
            print(symbol, len(bars), flush=True)


def load_bars(folder: Path, symbols: tuple[str, ...] = tuple(ETFS)) -> dict[str, pd.DataFrame]:
    """`night` y `session` de cada ETF en rendimiento sobre el efectivo, por barra de 65 minutos.

    `night` va del cierre de una barra a la apertura de la siguiente, así que casi todo está en la
    primera barra del día. Una barra sin operaciones vale cero. Las filas son las del S&P 500.
    """
    nights, sessions = {}, {}
    rows = None
    for symbol in ("SPY", *(s for s in symbols if s != "SPY")):
        bars = pd.read_parquet(folder / f"{symbol}.parquet")
        bars = bars[bars.index < pd.Timestamp(HOLDOUT_START, tz=bars.index.tz)]
        clock = bars.index.hour * 60 + bars.index.minute - 570
        slot = bars.index.normalize().tz_localize(None) + pd.to_timedelta(clock // 65, unit="h")
        grouped = bars.groupby(slot)
        opened, closed = grouped["open"].first(), grouped["close"].last()
        rows = opened.index if rows is None else rows
        closed = closed.reindex(rows)
        opened = opened.reindex(rows)
        previous = closed.ffill().shift()
        nights[symbol] = opened / previous - 1
        if symbol in SPLIT_OFF:
            nights[symbol] = nights[symbol].mask(rows.normalize() == SPLIT_OFF[symbol], 0.0)
        sessions[symbol] = closed / previous - opened / previous
    night, session = pd.DataFrame(nights), pd.DataFrame(sessions)
    started = session.notna().cummax()
    night, session = (t.fillna(0.0).where(started) for t in (night, session))
    return {"night": night[list(symbols)], "session": session[list(symbols)]}


def subtract_cash(changes: dict[str, pd.DataFrame], cash: pd.Series) -> dict[str, pd.DataFrame]:
    """Resta a cada noche el interés de las letras. `cash` es un tipo anual en porcentaje."""
    days = changes["night"].index.normalize()
    daily = cash.clip(lower=0).shift().reindex(days.unique(), method="ffill").fillna(0) / 100 / 252
    first = ~days.duplicated()
    paid = pd.Series(np.where(first, daily.reindex(days).to_numpy(), 0.0), changes["night"].index)
    return changes | {"night": changes["night"].sub(paid, axis=0)}


def universe(changes: dict[str, pd.DataFrame]) -> Universe:
    night, session = changes["night"], changes["session"]
    side = np.array([ETFS[c].side_bps + SELL_FEE_BPS / 2 for c in night]) / 1e4
    dear = np.array([ETFS[c].group in ("energía", "agrícolas", "volatilidad") for c in night])
    first = ~night.index.normalize().duplicated()
    cost = pd.DataFrame(np.tile(side, (len(night), 1)), night.index, night.columns)
    yearly = np.where(dear, 0.05, 0.01)
    borrow = pd.DataFrame(first[:, None] * yearly / 252, night.index, night.columns)
    vol = pd.DataFrame(
        volatility((night + session).to_numpy(), PER_DAY), night.index, night.columns
    )
    vol = vol.shift()
    tables = [night, session, cost, borrow]
    pairs = {}
    for name, (a, b) in PAIRS.items():
        if {a, b} <= set(night.columns):
            pairs[name] = [t[a] / vol[a] - t[b] / vol[b] for t in (night, session)] + [
                t[a] / vol[a] + t[b] / vol[b] for t in (cost, borrow)
            ]
    # El par paga el préstamo de su lado corto en ambas direcciones; aquí se cobra solo al vender.
    joined = [
        pd.concat([t, pd.DataFrame({k: v[i] for k, v in pairs.items()})], axis=1).to_numpy(float)
        for i, t in enumerate(tables)
    ]
    markets = [*night.columns, *pairs]
    roll = np.zeros_like(joined[0])
    return Universe(night.index, markets, joined[0], joined[1], roll, joined[2], PER_DAY, joined[3])


def to_days(trades: Trades, day: np.ndarray) -> Trades:
    """Agrupa por sesiones: resultado diario, día de cierre y máximo invertido en el día."""
    starts = np.nonzero(np.r_[True, day[1:] != day[:-1]])[0]
    return Trades(
        np.add.reduceat(trades.daily, starts, axis=0),
        trades.owner,
        day[trades.closed],
        trades.result,
        np.maximum.reduceat(trades.units, starts, axis=0),
    )


def daily_evidence(u: Universe) -> tuple[Universe, Evidence]:
    """Simula por barras y entrega el resultado por días, que es como decide el proceso."""
    days = u.index.normalize()
    day = np.cumsum(~days.duplicated()) - 1
    found = evidence(u)
    return replace(u, index=days.unique()), Evidence(
        to_days(found.base, day),
        to_days(found.bare, day),
        [to_days(t, day) for t in found.neighbours],
        [to_days(t, day) for t in found.noisy],
    )


def process(u: Universe, found: Evidence) -> Portfolio:
    return run_process(u, found, first_year=FIRST_YEAR, min_trades=MIN_TRADES)


def only_buys(u: Universe, found: Evidence) -> pd.Series:
    """Lo que admite una cuenta de 1000 USD: solo compras, sin pares ni deuda."""
    allowed = np.array([side == "largo" and m in ETFS for m, _, side in u.names])
    bare = found.bare
    masked = replace(bare, result=np.where(allowed[bare.owner], bare.result, -1.0))
    book = process(u, replace(found, bare=masked))
    live = u.index.isin(book.returns.index)
    invested = (book.scaled_weights * found.base.units[live]).sum(axis=1)
    return book.returns / np.maximum(1, invested)


def shuffled(changes: dict[str, pd.DataFrame], seed: int) -> dict[str, pd.DataFrame]:
    """Baraja cada barra del día con la misma barra de otros días, igual para todos los mercados.

    Conserva el perfil de cada hora, el salto de la noche, la tendencia de fondo, el parecido entre
    mercados y las épocas de calma y tensión. Desaparece la relación entre una barra y las demás.
    """
    night, session = changes["night"], changes["session"]
    days = night.index.normalize()
    daily = (night + session).groupby(days).sum()
    vol = pd.DataFrame(volatility(daily.to_numpy()), daily.index, daily.columns).shift()
    vol = vol.reindex(days).to_numpy()
    ready = np.isfinite(vol).all(axis=1)
    slots = (night.index - days).to_numpy()
    rng = np.random.default_rng(seed)
    source = np.arange(len(night))
    for slot in np.unique(slots):
        where = np.nonzero(ready & (slots == slot))[0]
        source[where] = rng.permutation(where)
    out = {}
    for key, table in (("night", night), ("session", session)):
        values = table.to_numpy()
        with np.errstate(invalid="ignore"):
            mixed = (values / vol)[source] * vol
        mixed = np.where(ready[:, None], mixed, values)
        out[key] = pd.DataFrame(mixed, table.index, table.columns)
    return out


def load(args: argparse.Namespace) -> dict[str, pd.DataFrame]:
    kept = tuple(k for k, v in ETFS.items() if v.group not in args.exclude)
    cash = pd.read_parquet(args.cash)["close"]
    return subtract_cash(load_bars(args.bars, kept), cash)


def permuted(changes: dict[str, pd.DataFrame], seed: int) -> dict[str, float]:
    u, found = daily_evidence(universe(shuffled(changes, seed)))
    return {
        "horas": float(annual_sharpe(process(u, found).returns.to_numpy())),
        "horas_1000": float(annual_sharpe(only_buys(u, found).to_numpy())),
    }


def run(args: argparse.Namespace) -> None:
    args.out.mkdir(parents=True, exist_ok=True)
    bars = universe(load(args))
    u, found = daily_evidence(bars)
    day = np.cumsum(~bars.index.normalize().duplicated()) - 1
    double = replace(found, base=to_days(simulate(bars, cost_factor=2), day))
    late = replace(found, base=to_days(simulate(bars, late=True), day))
    book = process(u, found)
    series = {
        "horas": book.returns,
        "horas_1000": only_buys(u, found),
        "diag_costos_x2": process(u, double).returns,
        "diag_una_barra_tarde": process(u, late).returns,
        "diag_1000_costos_x2": only_buys(u, double),
        "diag_1000_una_barra_tarde": only_buys(u, late),
    }
    if args.daily:
        other = pd.read_csv(args.daily, index_col=0, parse_dates=True)["equipo"]
        both = pd.concat([book.returns, other], axis=1, keys=["h", "d"]).dropna()
        series["diag_equipo_mismas_fechas"] = both["d"]
        series["diag_mitad_equipo_mitad_horas"] = both.mean(axis=1)
        print("correlación con el equipo diario", round(both["h"].corr(both["d"]), 2))
    summary = []
    for name, r in series.items():
        half = r.index < HALF
        summary.append(
            {"name": name}
            | summarize(r)
            | {
                "first_half": float(annual_sharpe(r[half].to_numpy())),
                "second_half": float(annual_sharpe(r[~half].to_numpy())),
            }
        )
    table = pd.DataFrame(summary)
    table.to_csv(args.out / "summary.csv", index=False)
    pd.DataFrame({k: series[k] for k in ("horas", "horas_1000")}).rename_axis("date").to_csv(
        args.out / "returns_variants.csv"
    )
    names = pd.MultiIndex.from_tuples(u.names, names=["market", "logic", "side"])
    parts = pd.Series(book.parts.sum(axis=0), index=names, name="contribution")
    parts.to_csv(args.out / "contribution.csv")
    picks = book.weights.copy()
    picks.index = names[picks.index]
    picks.to_csv(args.out / "picks.csv")
    factor, count = factors(found.bare, len(u.index))
    pd.DataFrame({"factor": factor, "trades": count}, index=names).to_csv(args.out / "vectors.csv")
    print(table.round(3).T.to_string())
    print("elegidos por año", book.weights.notna().sum().to_dict())
    group = parts.index.get_level_values("market").map(
        lambda m: ETFS[m].group if m in ETFS else "pares"
    )
    print((parts.groupby(group).sum() / parts.sum()).round(2).to_string())
    for level in ("logic", "side"):
        print((parts.groupby(level=level).sum() / parts.sum()).round(2).to_string())


def permute(args: argparse.Namespace) -> None:
    saved = args.out / "permutations.csv"
    table = pd.read_csv(saved) if saved.exists() else pd.DataFrame()
    work = partial(permuted, load(args))
    with ProcessPoolExecutor(args.workers) as pool:
        draws = list(pool.map(work, range(len(table), args.runs)))
    table = pd.concat([table, pd.DataFrame(draws)], ignore_index=True)
    table.to_csv(saved, index=False)
    real = pd.read_csv(args.out / "summary.csv").set_index("name")["sharpe"]
    result = {
        k: {
            "sharpe": float(real[k]),
            "null_mean": float(table[k].mean()),
            "null_95": float(table[k].quantile(0.95)),
            "p": float((1 + (table[k] >= real[k]).sum()) / (1 + len(table))),
        }
        for k in table
    }
    (args.out / "permutations.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("download", "run", "permute"))
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--cash", type=Path, help="tipo de las letras: IRX.parquet de Yahoo")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--daily", type=Path, help="returns_variants.csv del equipo diario")
    parser.add_argument("--exclude", nargs="*", default=[], help="grupos que no se usan")
    parser.add_argument("--runs", type=int, default=500)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.action == "download":
        download(args.bars)
    else:
        {"run": run, "permute": permute}[args.action](args)


if __name__ == "__main__":
    main()
