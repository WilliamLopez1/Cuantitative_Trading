"""Equipo de sistemas para una cuenta de efectivo de 1000 USD, juzgado como conjunto.

    python -m cuantitative_trading.backtest.cash_team --prices DIR --bars DIR --crosses CSV \\
        --out DIR

Dos bolsillos con el riesgo igualado. El primero rota cada mes entre sectores, países, oro y bonos.
El segundo compra caídas de sectores y, con lo que sobra, opera QQQ dentro del día. El plan y los
resultados están en `docs/equipo-1000.md`.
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

from .daily import HOLDOUT_START, to_daily
from .engine import run_backtest
from .portfolio import drawdown_quantiles
from .rebound import COUNTRIES, SECTORS, ReboundRule
from .small_account import COSTS, FRACTIONAL, LongOnceADay, level_table
from .stats import annual_sharpe, summarize
from .trend import file_name

MARKETS = (*SECTORS, *COUNTRIES, "GLD", "TLT")
OLDER = {"GLD": "GC=F", "TLT": "VUSTX"}
"""Serie que cubre los años anteriores a cada ETF."""
START, TEAM_START, HALF = "2001-05-01", "2017-01-01", "2021-06-01"
LOOKBACKS = (63, 126, 252)
SLOTS = 4
MONTH_STOP = 2.0
"""Stop de la rotación, en veces el movimiento habitual de un mes."""
DAY_STOP = 4.0
"""Stop del rebote, en veces el movimiento habitual de un día."""
RECENT, ALARM, ENOUGH = 30, 0.01, 60


def load_prices(folder: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    """(aperturas, cierres, interés diario del efectivo), ajustados por dividendos."""

    def read(symbol: str) -> pd.DataFrame:
        frame = pd.read_parquet(folder / f"{file_name(symbol)}.parquet")
        frame = frame[frame.index < HOLDOUT_START].dropna(subset=["close"])
        ratio = frame["adjclose"] / frame["close"]
        opened = frame["open"].where(frame["open"] > 0, frame["close"])
        return pd.DataFrame({"open": opened * ratio, "close": frame["adjclose"]})

    calendar = read("XLK").index
    opens, closes = {}, {}
    for symbol in MARKETS:
        frame = read(symbol)
        if symbol in OLDER:
            old = read(OLDER[symbol])
            first = frame.index[0]
            scale = frame["close"].iloc[0] / old["close"].asof(first)
            frame = pd.concat([old[old.index < first] * scale, frame])
        frame = frame.reindex(calendar)
        closes[symbol] = frame["close"].ffill()
        opens[symbol] = frame["open"].fillna(closes[symbol].shift())
    cash = read("^IRX")["close"].clip(lower=0) / 100 / 252
    cash = cash.reindex(calendar, method="ffill").shift().fillna(0.0)
    return pd.DataFrame(opens), pd.DataFrame(closes), cash


def side_cost(columns: pd.Index) -> np.ndarray:
    """Medio spread, deslizamiento y la mitad de las tasas de venta, por lado."""
    return np.array([5.5 if c in COUNTRIES else 2.5 for c in columns]) / 1e4


def scores(close: pd.DataFrame, cash: pd.Series) -> pd.DataFrame:
    """Media de la ganancia sobre el efectivo a 3, 6 y 12 meses."""
    idle = cash.cumsum()
    return sum(
        close / close.shift(n) - 1 - (idle - idle.shift(n)).to_numpy()[:, None] for n in LOOKBACKS
    ) / len(LOOKBACKS)


def rotation(
    close: pd.DataFrame, cash: pd.Series, rng: np.random.Generator | None = None
) -> pd.DataFrame:
    """Peso decidido en cada cierre. Con `rng`, elige igual número de mercados al azar."""
    score = scores(close, cash)
    month = close.index.to_period("M")
    decide = np.r_[month[1:] != month[:-1], False]
    vol = close.pct_change().rolling(60).std().to_numpy() * np.sqrt(21)
    price = close.to_numpy()
    held, entry = np.zeros(close.shape[1]), np.zeros(close.shape[1])
    width = np.ones(close.shape[1])
    out = np.zeros(close.shape)
    for t in range(len(close)):
        held = np.where(price[t] < entry * (1 - MONTH_STOP * width), 0.0, held)
        if decide[t] and np.isfinite(score.iloc[t]).any():
            row = score.iloc[t].fillna(-np.inf).to_numpy()
            best = np.argsort(-row, kind="stable")[:SLOTS]
            best = best[row[best] > 0]
            if rng is not None:
                best = rng.choice(np.flatnonzero(np.isfinite(row)), len(best), replace=False)
            wanted = np.zeros(len(row))
            wanted[best] = 1 / SLOTS
            fresh = (wanted > 0) & (held == 0)
            entry = np.where(fresh, price[t], np.where(wanted > 0, entry, 0.0))
            width = np.where(fresh, vol[t], width)
            held = wanted
        out[t] = held
    return pd.DataFrame(out, close.index, close.columns)


def rebound(close: pd.DataFrame) -> pd.DataFrame:
    """La regla ya probada en sectores, con un stop. Cada uno recibe un noveno."""
    wanted = ReboundRule().wanted(close).to_numpy() == 1
    vol = close.pct_change().rolling(60).std().to_numpy()
    price = close.to_numpy()
    out = np.zeros(close.shape)
    entry, width = np.zeros(close.shape[1]), np.zeros(close.shape[1])
    held = stopped = np.zeros(close.shape[1], dtype=bool)
    for t in range(len(close)):
        stopped = stopped & wanted[t]  # tras el stop espera a una señal nueva
        fresh = wanted[t] & ~held & ~stopped
        entry, width = np.where(fresh, price[t], entry), np.where(fresh, vol[t], width)
        now = wanted[t] & ~stopped
        hit = now & ~fresh & (price[t] < entry * (1 - DAY_STOP * width))
        stopped = stopped | hit
        held = now & ~hit
        out[t] = held / close.shape[1]
    return pd.DataFrame(out, close.index, close.columns)


@dataclass
class System:
    """Resultado por sesión con todo el dinero de su bolsillo, sobre el efectivo."""

    returns: pd.Series
    excess: pd.Series
    """Menos la misma exposición media a su mercado."""
    trades: pd.DataFrame
    """`day` en que se conoce el resultado y `result`."""
    invested: pd.Series
    sold: pd.Series
    """Parte vendida en la apertura: ese dinero no está liquidado hasta el día siguiente."""


def swing(
    wanted: pd.DataFrame, open_: pd.DataFrame, cash: pd.Series, cost_factor: float = 1, delay=0
) -> System:
    """Posiciones de varios días, de apertura a apertura."""
    market = (open_.shift(-1) / open_ - 1).iloc[:-1].fillna(0.0)
    held = wanted.shift(1 + delay, fill_value=0.0).iloc[:-1]
    change = held.diff().fillna(held)
    over = market.sub(cash.iloc[:-1], axis=0)
    cost = change.abs() * side_cost(wanted.columns) * cost_factor
    parts = held * over - cost
    returns = parts.sum(axis=1)
    reference = over.mean(axis=1) * held.sum(axis=1).mean()
    trades = []
    for name in held:
        inside = held[name].to_numpy() > 0
        starts = np.flatnonzero(inside & ~np.r_[False, inside[:-1]])
        ends = np.flatnonzero(~inside & np.r_[False, inside[:-1]])
        for a, b in zip(starts, ends, strict=False):
            trades.append((held.index[b], over[name].iloc[a:b].sum() - 2 * cost_factor * 3e-4))
    table = pd.DataFrame(trades, columns=["day", "result"]).sort_values("day", ignore_index=True)
    return System(
        returns, returns - reference, table, held.sum(axis=1), (-change).clip(lower=0).sum(axis=1)
    )


def single_day(returns: pd.Series, exposure: float, market: pd.Series) -> System:
    acted = returns[returns != 0]
    nothing = returns * 0
    return System(
        returns,
        returns - exposure * market.reindex(returns.index).fillna(0.0),
        pd.DataFrame({"day": acted.index, "result": acted.to_numpy()}),
        nothing,
        nothing,
    )


def intraday(bars: pd.DataFrame, crosses: pd.DataFrame, factor: float = 1) -> dict[str, System]:
    """Momentum solo con compras y cruce de medias 9/21 (QQQ o su inverso), una vez al día."""
    bars = bars[bars.index < pd.Timestamp(HOLDOUT_START, tz=bars.index.tz)]
    daily = to_daily(bars)
    session = daily["close"] / daily["open"] - 1
    targets = LongOnceADay().targets(bars)
    ran = run_backtest(bars, targets, COSTS.scaled(factor), initial_capital=FRACTIONAL).returns
    crosses = crosses[crosses.index < HOLDOUT_START]
    cost = crosses["gross"] - crosses["net"]
    net = (crosses["gross"] - factor * cost).reindex(session.index).fillna(0.0)
    tilt = (crosses["side"] * crosses["minutes"]).sum() / 390 / len(session)
    ran.index = pd.DatetimeIndex(ran.index).tz_localize(None).normalize()
    return {
        "momentum": single_day(ran, targets.mean(), session),
        "cruce": single_day(net, tilt, session),
    }


def active_days(system: System, index: pd.DatetimeIndex) -> pd.Series:
    """0 desde que el sistema se apaga hasta enero siguiente; 1 en otro caso.

    Se apaga si sus últimas 30 operaciones van peor que el 1 % de los sorteos de 30 operaciones
    cerradas antes de ese año. En enero se vuelve a juzgar: si sigue igual de mal, sigue apagado.
    """
    out = pd.Series(1.0, index=index)
    day, result = system.trades["day"], system.trades["result"].to_numpy()
    recent = pd.Series(result).rolling(RECENT).mean().to_numpy()
    rng = np.random.default_rng(7)
    for year in np.unique(index.year):
        past = result[(day < f"{year}-01-01").to_numpy()]
        if len(past) < ENOUGH:
            continue
        floor = np.quantile(rng.choice(past, (5000, RECENT)).mean(axis=1), ALARM)
        bad = (day.dt.year == year).to_numpy() & (recent < floor)
        if bad.any():
            first = day[bad].iloc[0]
            out[(index > first) & (index.year == year)] = 0.0
    return out


def tactical(parts: dict[str, System], index: pd.DatetimeIndex) -> pd.DataFrame:
    """Parte del segundo bolsillo que usa cada sistema.

    El rebote tiene preferencia. Lo que no ocupa, y no acaba de vender ese día, se reparte a
    medias entre los dos sistemas de dentro del día.
    """
    on = {k: active_days(s, index) for k, s in parts.items()}
    share = pd.DataFrame(index=index)
    share["rebote"] = on["rebote"]
    busy = parts["rebote"].invested + parts["rebote"].sold
    free = (1 - busy.reindex(index) * on["rebote"]).clip(lower=0)
    for name in ("momentum", "cruce"):
        share[name] = free / 2 * on[name]
    return share


@dataclass
class Team:
    returns: pd.Series
    excess: pd.Series
    weights: pd.DataFrame
    parts: pd.DataFrame


def build(systems: dict[str, System], drop: tuple[str, ...] = ()) -> Team:
    """Une los sistemas. El reparto entre bolsillos se revisa cada enero, solo con el pasado."""
    kept = {k: v for k, v in systems.items() if k not in drop}
    index = systems["momentum"].returns.index.intersection(systems["rotacion"].returns.index)
    empty = systems["rebote"].returns.reindex(index) * 0
    use = tactical({k: systems[k] for k in ("rebote", "momentum", "cruce")}, index)
    use["rotacion"] = active_days(systems["rotacion"], index)
    use[[k for k in systems if k not in kept]] = 0.0
    net = pd.DataFrame({k: s.returns.reindex(index) for k, s in systems.items()}).fillna(0.0) * use
    over = pd.DataFrame({k: s.excess.reindex(index) for k, s in systems.items()}).fillna(0.0) * use
    first = net["rotacion"]
    second = net.drop(columns="rotacion").sum(axis=1)
    weight = empty.copy()
    for year in range(int(TEAM_START[:4]), index[-1].year + 1):
        past = index < f"{year}-01-01"
        a, b = first[past].std(), second[past].std()
        # Cada bolsillo pesa lo contrario de su riesgo; si uno no opera, todo va al otro.
        weight[index.year == year] = 0.0 if a == 0 else 1.0 if b == 0 else b / (a + b)
    pocket = pd.DataFrame({k: weight if k == "rotacion" else 1 - weight for k in systems})
    live = index >= TEAM_START
    parts = (net * pocket)[live]
    return Team(parts.sum(axis=1), (over * pocket)[live].sum(axis=1), pocket[live], parts)


def random_rotation(open_: pd.DataFrame, close: pd.DataFrame, cash: pd.Series, seed: int) -> float:
    wanted = rotation(close, cash, np.random.default_rng(seed))
    return float(annual_sharpe(swing(wanted, open_, cash).excess[START:].to_numpy()))


def run(args: argparse.Namespace) -> None:
    args.out.mkdir(parents=True, exist_ok=True)
    open_, close, cash = load_prices(args.prices)
    bars = pd.read_parquet(args.bars / "QQQ.parquet")
    crosses = pd.read_csv(args.crosses)
    crosses.index = pd.to_datetime(crosses["date"].str[:10])
    wanted = rotation(close, cash)
    dips = rebound(close[list(SECTORS)])

    def systems(factor: float = 1, delay: int = 0) -> dict[str, System]:
        made = {
            "rotacion": swing(wanted, open_, cash, factor, delay),
            "rebote": swing(dips, open_[list(SECTORS)], cash, factor, delay),
        }
        made = {
            k: replace(s, returns=s.returns[START:], excess=s.excess[START:])
            for k, s in made.items()
        }
        return made | intraday(bars, crosses, factor)

    base = systems()
    team = build(base)
    names = list(base)
    lead = team.parts.sum().idxmax()
    books = {
        "equipo_1000": (team.returns, team.excess),
        "rotacion_desde_2017": tuple(
            x[TEAM_START:] for x in (base["rotacion"].returns, base["rotacion"].excess)
        ),
        "rotacion_desde_2001": (base["rotacion"].returns, base["rotacion"].excess),
        "diag_costos_x2": (lambda t: (t.returns, t.excess))(build(systems(2))),
        "diag_un_dia_tarde": (lambda t: (t.returns, t.excess))(build(systems(1, 1))),
    }
    for name in names:
        t = build(base, (name,))
        books[f"diag_sin_{name}"] = (t.returns, t.excess)
    spy = pd.read_parquet(args.prices / "QQQ.parquet")
    hold = (spy["adjclose"].pct_change().reindex(team.returns.index) - cash).fillna(0.0)
    books["comprar_y_mantener_QQQ"] = (hold[TEAM_START:].reindex(team.returns.index), hold * 0)
    rows = []
    for name, (r, x) in books.items():
        half = x.index < (HALF if x.index[0] >= pd.Timestamp("2016") else "2013-08-01")
        s = summarize(x) if x.abs().sum() else {}
        rows.append(
            {"name": name}
            | summarize(r)
            | {f"excess_{k}": s.get(k) for k in ("sharpe", "sharpe_low", "sharpe_high")}
            | {
                "excess_first": float(annual_sharpe(x[half].to_numpy())),
                "excess_second": float(annual_sharpe(x[~half].to_numpy())),
            }
            | drawdown_quantiles(r)
        )
    table = pd.DataFrame(rows)
    table.to_csv(args.out / "summary.csv", index=False)

    # ¿Elige bien la rotación, o cualquier grupo de cuatro habría hecho lo mismo?
    score = float(annual_sharpe(base["rotacion"].excess.to_numpy()))
    with ProcessPoolExecutor(args.workers) as pool:
        luck = list(pool.map(partial(random_rotation, open_, close, cash), range(args.runs)))
    luck = np.array(luck)
    report = {
        "rotacion_exceso": score,
        "azar_media": luck.mean(),
        "azar_95": np.quantile(luck, 0.95),
        "p": (1 + (luck >= score).sum()) / (1 + len(luck)),
        "mayor_aporte": lead,
        "aportes": (team.parts.sum() / team.parts.sum().sum()).round(3).to_dict(),
        "peso_rotacion": team.weights["rotacion"]
        .groupby(team.weights.index.year)
        .first()
        .round(3)
        .to_dict(),
        "correlaciones": team.parts.corr().round(2).to_dict(),
        "apagados": {
            k: int((active_days(s, team.returns.index) == 0).sum()) for k, s in base.items()
        },
    }
    (args.out / "report.json").write_text(json.dumps(report, indent=1, default=float))
    pd.DataFrame(
        {k: books[k][1] for k in ("equipo_1000", "rotacion_desde_2017")}
    ).dropna().rename_axis("date").to_csv(args.out / "returns_excess.csv")
    pd.concat([team.returns.rename("equipo_1000"), team.parts], axis=1).rename_axis("date").to_csv(
        args.out / "returns.csv"
    )
    level_table(team.returns, hold.reindex(team.returns.index)).to_csv(
        args.out / "levels.csv", index=False
    )
    print(table.round(3).T.to_string())
    print(json.dumps(report, indent=1, default=float))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prices", type=Path, required=True)
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--crosses", type=Path, required=True, help="QQQ_1000usd.csv")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--runs", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=4)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
