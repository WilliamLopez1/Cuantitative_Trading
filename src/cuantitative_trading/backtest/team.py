"""Cartera completa al estilo Scherman: muchos vectores, y un proceso que los elige y los apaga.

    python -m cuantitative_trading.backtest.team download --prices DIR
    python -m cuantitative_trading.backtest.team run --prices DIR --out DIR
    python -m cuantitative_trading.backtest.team permute --prices DIR --out DIR --runs 300

Cada enero el proceso mira solo el pasado, elige vectores y pesos y los deja fijos un año. Lo que se
juzga es la suma de esos años, nunca un vector suelto. El plan está en `docs/equipo.md`.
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

from .futures import CONTRACTS, SPREADS, VOLATILITY, load_changes, side_costs
from .stats import annual_sharpe, summarize
from .trend import yahoo_daily
from .vectors import LIBRARY, Trades, hold, long_signals, settle, volatility

FIRST_YEAR = 2006
MIN_TRADES = 20
MIN_FACTOR = 1.30
"""Factor de beneficio que él exige a la idea desnuda."""
KEEP = 0.5
"""Parte de la ganancia que debe quedar con ruido y con parámetros vecinos."""
NOISE, NOISE_COPIES = 0.15, 3
NEIGHBOURS = (0.8, 1.2)
RECENT, ALARM = 30, 0.01
TARGET = 0.10
"""Volatilidad anual buscada."""
BRAKE = 0.20
"""Caída con la que el freno dejaría la exposición a cero; nunca baja de un cuarto."""
PROCESSES = {
    "equipo": {},
    "equipo_pesos_iguales": {"kelly": False},
    "todos_sin_elegir": {"gates": False, "kelly": False, "alarm": False},
}
"""Principal y dos controles: qué aporta el reparto y qué aporta elegir."""


@dataclass
class Universe:
    index: pd.DatetimeIndex
    markets: list[str]
    night: np.ndarray
    session: np.ndarray
    roll: np.ndarray
    cost: np.ndarray

    @property
    def names(self) -> list[tuple[str, str, str]]:
        return [(m, k, s) for k in LIBRARY for s in ("largo", "corto") for m in self.markets]


def universe(changes: dict[str, pd.DataFrame]) -> Universe:
    night, session, roll = (changes[k] for k in ("night", "session", "roll"))
    cost = pd.DataFrame(
        np.tile(side_costs(night.columns), (len(night), 1)), night.index, night.columns
    )
    vol = pd.DataFrame(volatility((night + session).to_numpy()), night.index, night.columns).shift()
    pairs = {}
    for name, (a, b) in SPREADS.items():
        if {a, b} <= set(night.columns):
            pairs[name] = (
                night[a] / vol[a] - night[b] / vol[b],
                session[a] / vol[a] - session[b] / vol[b],
                roll[[a, b]].max(axis=1),
                cost[a] / vol[a] + cost[b] / vol[b],
            )
    tables = [
        pd.concat([t, pd.DataFrame({k: v[i] for k, v in pairs.items()})], axis=1)
        for i, t in enumerate((night, session, roll, cost))
    ]
    return Universe(night.index, list(tables[0].columns), *(t.to_numpy(float) for t in tables))


def simulate(
    u: Universe,
    factor: float = 1.0,
    stops: bool = True,
    noise: float = 0.0,
    seed: int = 0,
    late: bool = False,
    cost_factor: float = 1.0,
) -> Trades:
    """Todos los vectores. El ruido altera lo que ve la señal, no lo que se gana."""
    changes = u.night + u.session
    vol = volatility(changes)
    seen = changes
    if noise:
        shake = np.random.default_rng(seed).standard_normal(changes.shape) * noise * vol
        seen = changes + np.diff(np.nan_to_num(shake), axis=0, prepend=0.0)
    enters, leaves, stop, limit = [], [], [], []
    for logic in LIBRARY.values():
        rule = logic if factor == 1 else logic.scaled(factor)
        for side in (1, -1):
            enter, leave = long_signals(side * seen, vol, rule)
            enters.append(enter)
            leaves.append(leave)
            stop.append(np.full(len(u.markets), rule.stop if stops else np.inf))
            limit.append(np.full(len(u.markets), rule.limit))
    sides = np.tile(np.repeat([1.0, -1.0], len(u.markets)), len(LIBRARY))
    copies = 2 * len(LIBRARY)

    def spread_out(table: np.ndarray) -> np.ndarray:
        return np.tile(table, (1, copies))

    path = np.cumsum(np.nan_to_num(changes), axis=0)
    risks = spread_out(vol)
    position, size = hold(
        spread_out(path) * sides,
        risks,
        np.hstack(enters),
        np.hstack(leaves),
        np.concatenate(stop),
        np.concatenate(limit),
    )
    return settle(
        position,
        size,
        spread_out(u.night) * sides,
        spread_out(u.session) * sides,
        spread_out(np.nan_to_num(u.roll)),
        spread_out(np.nan_to_num(u.cost)) * cost_factor,
        late,
    )


def factors(trades: Trades, before: int) -> tuple[np.ndarray, np.ndarray]:
    """(factor de beneficio, número de operaciones) con lo cerrado antes de la sesión dada."""
    past = trades.closed < before
    owner, result = trades.owner[past], trades.result[past]
    count = trades.daily.shape[1]
    wins = np.bincount(owner, np.maximum(result, 0), count)
    losses = np.bincount(owner, np.maximum(-result, 0), count)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(losses > 0, wins / losses, 0.0), np.bincount(owner, minlength=count)


@dataclass
class Evidence:
    """Las simulaciones que necesita el proceso para juzgar un vector."""

    base: Trades
    bare: Trades
    neighbours: list[Trades]
    noisy: list[Trades]


def evidence(u: Universe) -> Evidence:
    return Evidence(
        simulate(u),
        simulate(u, stops=False),
        [simulate(u, factor=f, stops=False) for f in NEIGHBOURS],
        [simulate(u, stops=False, noise=NOISE, seed=s) for s in range(NOISE_COPIES)],
    )


def gate(found: Evidence, before: int) -> np.ndarray:
    """Los filtros de su proceso, solo con operaciones cerradas antes de la sesión dada."""
    bare, count = factors(found.bare, before)
    kept = 1 + KEEP * (bare - 1)
    near = [factors(t, before)[0] for t in found.neighbours]
    noisy = [factors(t, before)[0] for t in found.noisy]
    real, _ = factors(found.base, before)
    return (
        (count >= MIN_TRADES)
        & (bare >= MIN_FACTOR)
        & (real > 1)
        & (np.min(near, axis=0) > 1)
        & (np.mean(near, axis=0) >= kept)
        & (np.mean(noisy, axis=0) >= kept)
    )


def allocate(past: np.ndarray, kelly: bool) -> np.ndarray:
    """Pesos con riesgo total uno. Con `kelly`, premia ventaja y poca semejanza.

    La ventaja de cada vector se acerca a la mitad a la media del grupo, porque la estimación de
    cada uno es muy imprecisa. Ninguno supera el triple del peso medio.
    """
    risk = past.std(axis=0, ddof=1)
    share = np.ones(past.shape[1])
    if kelly and past.shape[1] > 1:
        edge = past.mean(axis=0) / risk
        edge = np.maximum((edge + edge.mean()) / 2, 0)
        alike = np.maximum(np.corrcoef(past.T), 0).sum(axis=0)
        share = edge / alike
        for _ in range(20):
            share = np.minimum(share, 3 * share.mean())
    weights = share / risk
    return weights / (past @ weights).std(ddof=1)


def switched_off(
    trades: Trades, vector: int, start: int, end: int, rng: np.random.Generator
) -> int:
    """Sesión desde la que se apaga un vector este año; `end` si no se apaga.

    Compara la media de las últimas 30 operaciones con la de 30 sorteadas entre las pasadas.
    """
    mine = trades.owner == vector
    closed, result = trades.closed[mine], trades.result[mine]
    past = result[closed < start]
    draws = rng.choice(past, (1000, RECENT)).mean(axis=1)
    floor = np.quantile(draws, ALARM)
    for k in np.nonzero((closed >= start) & (closed < end))[0]:
        if k + 1 >= RECENT and result[k + 1 - RECENT : k + 1].mean() < floor:
            return int(closed[k]) + 1
    return end


@dataclass
class Portfolio:
    returns: pd.Series
    weights: pd.DataFrame
    """Peso de cada vector elegido, por año; NaN si no se eligió."""
    off: dict[int, int]
    parts: np.ndarray
    """Contribución diaria de cada vector, ya escalada."""


def run_process(
    u: Universe, found: Evidence, kelly: bool = True, gates: bool = True, alarm: bool = True
) -> Portfolio:
    daily = found.base.daily
    years = u.index.year
    weight = np.zeros_like(daily)
    table, off = {}, {}
    rng = np.random.default_rng(7)
    few = np.ones(len(daily))
    for year in range(FIRST_YEAR, years[-1] + 1):
        rows = np.nonzero(years == year)[0]
        start, end = int(rows[0]), int(rows[-1]) + 1
        if gates:
            chosen = np.nonzero(gate(found, start))[0]
        else:
            chosen = np.nonzero(factors(found.base, start)[1] >= MIN_TRADES)[0]
        table[year] = pd.Series(dtype=float)
        off[year] = 0
        if not len(chosen):
            continue
        # Con menos de diez vectores no se busca todo el riesgo.
        few[start:end] = min(1.0, len(chosen) / 10)
        weights = allocate(daily[:start, chosen], kelly)
        weight[start:end, chosen] = weights
        table[year] = pd.Series(weights, index=chosen)
        if alarm:
            for vector in chosen:
                stop = switched_off(found.base, vector, start, end, rng)
                weight[stop:end, vector] = 0
                off[year] += stop < end
    parts = daily * weight
    raw = parts.sum(axis=1)
    live = years >= FIRST_YEAR
    aim = TARGET / np.sqrt(252)
    recent = pd.Series(np.where(live, raw, np.nan)).pow(2).ewm(halflife=60, min_periods=20)
    spread = np.sqrt(recent.mean()).shift().fillna(1.0).to_numpy()
    scale = np.zeros(len(raw))
    equity = peak = 1.0
    out = np.zeros(len(raw))
    for t in np.nonzero(live)[0]:
        brake = max(0.25, 1 - (1 - equity / peak) / BRAKE)
        scale[t] = aim * few[t] * min(1.5, 1 / max(spread[t], 1e-9)) * brake
        out[t] = raw[t] * scale[t]
        equity *= 1 + out[t]
        peak = max(peak, equity)
    returns = pd.Series(out[live], index=u.index[live])
    return Portfolio(returns, pd.DataFrame(table), off, parts[live] * scale[live, None])


def shuffled(changes: dict[str, pd.DataFrame], seed: int) -> dict[str, pd.DataFrame]:
    """Mercados sin patrones: baraja los días, los mismos para todos a la vez.

    Se conservan la tendencia de fondo, el parecido entre mercados y los periodos de calma y de
    tensión; solo desaparece la relación entre un día y los siguientes. Se baraja por separado cada
    tramo en que empieza a cotizar un mercado.
    """
    night, session = changes["night"], changes["session"]
    vol = pd.DataFrame(volatility((night + session).to_numpy()), night.index, night.columns)
    vol = vol.shift()
    ready = vol.notna()
    a, b = (night / vol).to_numpy(), (session / vol).to_numpy()
    rng = np.random.default_rng(seed)
    new_a, new_b = a.copy(), b.copy()
    pattern = ready.astype(int).diff().abs().sum(axis=1).cumsum()
    for _, rows in pd.Series(np.arange(len(night))).groupby(pattern.to_numpy()):
        where = rows.to_numpy()
        order = rng.permutation(where)
        new_a[where], new_b[where] = a[order], b[order]
    new_night = pd.DataFrame(new_a, night.index, night.columns) * vol
    new_session = pd.DataFrame(new_b, night.index, night.columns) * vol
    return changes | {
        "night": new_night.where(ready, night),
        "session": new_session.where(ready, session),
    }


def permuted_sharpes(prices: Path, seed: int) -> dict[str, float]:
    u = universe(shuffled(load_changes(prices), seed))
    found = evidence(u)
    return {
        k: float(annual_sharpe(run_process(u, found, **o).returns.to_numpy()))
        for k, o in PROCESSES.items()
    }


def run(args: argparse.Namespace) -> None:
    args.out.mkdir(parents=True, exist_ok=True)
    u = universe(load_changes(args.prices))
    found = evidence(u)
    books = {k: run_process(u, found, **o) for k, o in PROCESSES.items()}
    double = replace(found, base=simulate(u, cost_factor=2))
    late = replace(found, base=simulate(u, late=True))
    books["diag_costos_x2"] = run_process(u, double)
    books["diag_un_dia_tarde"] = run_process(u, late)
    market = pd.DataFrame(u.night + u.session, u.index, u.markets)["ES=F"]
    rows = []
    for name, book in books.items():
        r = book.returns
        half = r.index < "2016-01-01"
        spx = market.reindex(r.index) / market.reindex(r.index).std()
        rows.append(
            {"name": name}
            | summarize(r)
            | {
                "first_half": float(annual_sharpe(r[half].to_numpy())),
                "second_half": float(annual_sharpe(r[~half].to_numpy())),
                "corr_sp500": float(np.corrcoef(r, spx)[0, 1]),
                "vectors": float(book.weights.notna().sum().mean()),
                "switched_off": float(np.mean(list(book.off.values()))),
            }
        )
    summary = pd.DataFrame(rows)
    summary.to_csv(args.out / "summary.csv", index=False)
    pd.DataFrame({k: books[k].returns for k in PROCESSES}).rename_axis("date").to_csv(
        args.out / "returns_variants.csv"
    )
    main = books["equipo"]
    names = pd.MultiIndex.from_tuples(u.names, names=["market", "logic", "side"])
    picks = main.weights.copy()
    picks.index = names[picks.index]
    picks.to_csv(args.out / "picks.csv")
    pd.Series(main.parts.sum(axis=0), index=names, name="contribution").to_csv(
        args.out / "contribution.csv"
    )
    full, count = factors(found.bare, len(u.index))
    pd.DataFrame({"factor": full, "trades": count}, index=names).to_csv(args.out / "vectors.csv")
    yearly = main.returns.groupby(main.returns.index.year).apply(lambda r: (1 + r).prod() - 1)
    yearly.to_csv(args.out / "yearly.csv")
    print(summary.round(3).T.to_string())
    print(yearly.round(3).to_string())


def permute(args: argparse.Namespace) -> None:
    args.out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(args.workers) as pool:
        draws = list(pool.map(partial(permuted_sharpes, args.prices), range(args.runs)))
    pd.DataFrame(draws).to_csv(args.out / "permutations.csv", index=False)
    summary = pd.read_csv(args.out / "summary.csv").set_index("name")["sharpe"]
    table = pd.DataFrame(draws)
    result = {
        k: {
            "sharpe": float(summary[k]),
            "null_mean": float(table[k].mean()),
            "null_95": float(table[k].quantile(0.95)),
            "p": float((1 + (table[k] >= summary[k]).sum()) / (1 + len(table))),
        }
        for k in PROCESSES
    }
    (args.out / "permutations.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("download", "run", "permute"))
    parser.add_argument("--prices", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--runs", type=int, default=300)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.action == "download":
        yahoo_daily(args.prices, [*CONTRACTS, VOLATILITY])
    else:
        {"run": run, "permute": permute}[args.action](args)


if __name__ == "__main__":
    main()
