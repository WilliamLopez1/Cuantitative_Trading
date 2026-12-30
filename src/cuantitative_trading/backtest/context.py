"""Estado del mercado primero, entrada después, y divergencias. Plan en `docs/estado-y-entrada.md`.

python -m cuantitative_trading.backtest.context --bars DIR --others DIR --out DIR
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from .indicators import (
    SIGNALS,
    clustered,
    daily,
    describe,
    execute,
    holm,
    indicators,
    load,
    resample,
)
from .stats import summarize

PIVOT = 5
GAP = (5, 60)
CANDIDATES = [*SIGNALS, "div_rsi", "div_macd"]
CONTEXTS = ["a favor", "en contra", "lateral", "indefinido"]
FIRST_YEAR = 2019
MIN_T, MIN_TRADES = 1.0, 50
AHEAD = 8
"""Dos horas en barras de 15 minutos."""
SHUFFLES = 20


def divergences(bars: pd.DataFrame, osc: pd.Series, right: int = PIVOT) -> tuple:
    """(señal al confirmarse, señal en el pivote). La segunda mira el futuro: solo informa."""
    x = osc.to_numpy()
    window = PIVOT + right + 1
    known, magic = np.zeros(len(x)), np.zeros(len(x))
    for side, price in ((1.0, bars["low"].to_numpy()), (-1.0, bars["high"].to_numpy())):
        y, p = x * side, price * side
        lowest = pd.Series(y).rolling(window).min().to_numpy()
        at = np.flatnonzero(y[: len(y) - right] == lowest[right:])
        near, far = at[1:], at[:-1]
        gap = near - far
        good = (gap >= GAP[0]) & (gap <= GAP[1]) & (p[near] < p[far]) & (y[near] > y[far])
        magic[near[good]] = side
        known[near[good] + right] = side
    return known, magic


def oscillators(close: pd.Series) -> dict[str, pd.Series]:
    change = close.diff()
    gain = change.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    loss = (-change.clip(upper=0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    fast, slow = (close.ewm(span=n, adjust=False, min_periods=n).mean() for n in (12, 26))
    return {"div_rsi": 100 * gain / (gain + loss), "div_macd": fast - slow}


def slow_state(bars: pd.DataFrame, minutes: int) -> np.ndarray:
    """Estado con ADX de 60 minutos, visto desde cada barra corta al cerrar."""
    return slow_view(bars, minutes)["state"].fillna(9.0).to_numpy()


def slow_view(bars: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """Estado, ADX, medias y ATR de 60 minutos conocidos al cerrar cada barra corta.

    Las horas empiezan a las 09:30 de cada día; la última barra dura media hora.
    """
    day = bars.index.normalize()
    slot = (bars.index.hour * 60 + bars.index.minute - 570) // 60
    keys = [day, slot]
    how = {"open": "first", "high": "max", "low": "min", "close": "last"}
    hours = bars.groupby(keys).agg(how)
    slow = indicators(hours.set_axis(hours.index.get_level_values(0)))
    names = ["state", "adx", "ema20", "ema50", "atr"]
    slow = slow[names].to_numpy()
    number = bars.groupby(keys).ngroup().to_numpy()
    # La hora está cerrada cuando la barra corta es la última de su hora según el reloj.
    end = bars.index.hour * 60 + bars.index.minute + minutes - 570
    finished = (end % 60 == 0) | (end == 390)
    seen = np.where(finished, number, number - 1)
    known = np.where(seen[:, None] >= 0, slow[np.maximum(seen, 0)], np.nan)
    return pd.DataFrame(known, index=bars.index, columns=names)


def context(side: np.ndarray, state: np.ndarray) -> np.ndarray:
    names = np.select([state == 0, state == 9, side == state], [2, 3, 0], 1)
    return np.array(CONTEXTS)[names]


def prepare(bars: pd.DataFrame, minutes: int) -> pd.DataFrame:
    ind = indicators(bars)
    for name, osc in oscillators(bars["close"]).items():
        ind[name], ind[f"magic_{name}"] = divergences(bars, osc)
        ind[f"leave_{name}"] = -ind[name]
    ind["state"] = slow_state(bars, minutes)
    return ind


def plan(ind: pd.DataFrame, rule: str, wanted: list[str] | None = None) -> tuple:
    signal = ind[rule].to_numpy()
    if wanted is not None:
        signal = np.where(np.isin(context(signal, ind["state"].to_numpy()), wanted), signal, 0.0)
    return signal, np.zeros(len(ind), int), ind[[f"leave_{rule}"]].to_numpy().T


def score_contexts(trades: pd.DataFrame) -> pd.DataFrame:
    """t neta de cada indicador en cada contexto, con error agrupado por día."""
    x = trades.assign(bps=trades["net"] * 1e4)
    return x.groupby(["context", "rule"])[["date", "bps"]].apply(clustered).reset_index()


def choose(trades: pd.DataFrame) -> dict[str, tuple[str, float]]:
    """Mejor indicador por contexto, o ninguno. Solo recibe operaciones ya cerradas."""
    table = score_contexts(trades)
    table = table[(table["n"] >= MIN_TRADES) & (table["t"] >= MIN_T)]
    best = table.sort_values("t").groupby("context").tail(1)
    return {r.context: (r.rule, r.t) for r in best.itertuples()}


def learned_plan(ind: pd.DataFrame, picks: dict[int, dict]) -> tuple:
    """Une las señales elegidas cada año. Si coinciden dos, vale la de mayor t."""
    size = len(ind)
    signal, origin, strength = np.zeros(size), np.zeros(size, int), np.full(size, -np.inf)
    year, state = ind.index.year.to_numpy(), ind["state"].to_numpy()
    for y, chosen in picks.items():
        for where, (rule, t) in chosen.items():
            s = ind[rule].to_numpy()
            hit = (year == y) & (s != 0) & (context(s, state) == where) & (t > strength)
            signal[hit], origin[hit], strength[hit] = s[hit], CANDIDATES.index(rule), t
    return signal, origin, ind[[f"leave_{r}" for r in CANDIDATES]].to_numpy().T


def label(t: pd.DataFrame, symbol: str, rule: str, bar: int) -> pd.DataFrame:
    codes = t["state"].map({"alcista": 1.0, "bajista": -1.0, "lateral": 0.0, "indefinido": 9.0})
    where = context(t["side"].to_numpy(), codes.to_numpy())
    return t.assign(symbol=symbol, rule=rule, bar=bar, context=where)


# --- Persistencia del estado


def detectors(bars: pd.DataFrame, minutes: int = 15) -> dict[str, np.ndarray]:
    high, low, close = bars["high"], bars["low"], bars["close"]
    ind = indicators(bars)
    direction = np.sign(close - close.shift(20))
    before = close.shift()
    reach = np.maximum(high, before) - np.minimum(low, before)
    span = high.rolling(14).max() - low.rolling(14).min()
    chop = 100 * np.log10(reach.rolling(14).sum() / span) / np.log10(14)
    ker = (close - close.shift(20)).abs() / close.diff().abs().rolling(20).sum()
    return {
        "ADX 60 min": slow_state(bars, minutes),
        "ADX 15 min": ind["state"].to_numpy(),
        "Choppiness": np.select([chop < 38.2, chop > 61.8], [direction, 0.0], 9.0),
        "Eficiencia": np.select([ker > 0.4, ker < 0.2], [direction, 0.0], 9.0),
    }


def shuffle(bars: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Cambia cada barra por la de la misma hora de otro día, como movimiento relativo."""
    before = bars["close"].shift().fillna(bars["open"].iloc[0])
    moves = np.log(bars[["open", "high", "low", "close"]].div(before, axis=0)).to_numpy()
    clock = np.asarray(bars.index.hour * 60 + bars.index.minute)
    order = np.arange(len(bars))
    for c in np.unique(clock):
        at = np.flatnonzero(clock == c)
        order[at] = rng.permutation(at)
    moves = moves[order]
    start = np.r_[0.0, np.cumsum(moves[:, 3])[:-1]]
    prices = np.exp(moves + start[:, None]) * bars["open"].iloc[0]
    out = pd.DataFrame(prices, index=bars.index, columns=["open", "high", "low", "close"])
    return out.assign(volume=1.0)


def persistence(bars: pd.DataFrame) -> pd.DataFrame:
    day = pd.Series(bars.index.normalize(), index=bars.index)
    close = bars["close"]
    same = day.shift(-AHEAD) == day
    path = close.diff().abs().rolling(AHEAD).sum().shift(-AHEAD)
    future = ((close.shift(-AHEAD) - close).abs() / path).where(same)
    move = 1e4 * (close.shift(-AHEAD) / bars["open"].shift(-1) - 1).where(same)
    clock = bars.index.hour * 60 + bars.index.minute
    future -= future.groupby(clock).transform("mean")
    rows = []
    for name, state in detectors(bars).items():
        s = pd.Series(state, index=bars.index)
        trend, flat = s.abs() == 1, s == 0
        row = {"detector": name, "share_trend": trend.mean(), "share_flat": flat.mean()}
        for hours, n in ((1, 4), (2, 8)):
            row[f"trend_stays_{hours}h"] = (s.shift(-n) == s)[trend].mean()
            row[f"flat_stays_{hours}h"] = (s.shift(-n) == s)[flat].mean()
        row["future_trend"] = future[trend].mean() - future[flat].mean()
        row["follow_bps"] = (move * s)[trend].mean()
        rows.append(row)
    return pd.DataFrame(rows)


# --- Ejecución


def study(job: tuple[str, Path]) -> dict:
    symbol, path = job
    source = load(path)
    out = {"symbol": symbol, "trades": [], "events": [], "columns": {}, "ready": None}
    for minutes in (15, 5):
        bars = resample(source, minutes)
        ind = prepare(bars, minutes)
        index = bars.index.normalize().unique()
        rules = {r: plan(ind, r) for r in (CANDIDATES if minutes == 15 else CANDIDATES[-2:])}
        if minutes == 15:
            rules["medias_en_tendencia"] = plan(ind, "medias", ["a favor"])
            rules["rsi_en_lateral"] = plan(ind, "rsi", ["lateral"])
            out["ready"] = bars, ind
            out["persistence"] = persistence(bars).assign(symbol=symbol)
        for rule, orders in rules.items():
            t = label(execute(bars, ind, orders, minutes), symbol, rule, minutes)
            out["trades"].append(t)
            out["columns"][f"{symbol}_{rule}_{minutes}m"] = daily(t, index).tz_localize(None)
        out["events"] += divergence_events(bars, ind, symbol, minutes)
    return out


def divergence_events(bars, ind, symbol, minutes) -> list[pd.DataFrame]:
    """Rendimiento a dos horas tras cada divergencia, entrando al confirmarse o en el pivote."""
    day = pd.Series(bars.index.normalize(), index=bars.index)
    clock = bars.index.hour * 60 + bars.index.minute
    ahead = 120 // minutes
    move = bars["close"].shift(-ahead) / bars["open"].shift(-1) - 1
    move = move.where(day.shift(-ahead) == day)
    move -= move.groupby(clock).transform("mean")
    out = []
    for rule in ("div_rsi", "div_macd"):
        for when, column in (
            ("al confirmarse", rule),
            ("en el pivote (imposible)", f"magic_{rule}"),
        ):
            s = ind[column]
            hit = (s != 0) & move.notna()
            x = pd.DataFrame({"date": day[hit], "side": s[hit], "bps": 1e4 * (move * s)[hit]})
            x["context"] = context(s[hit].to_numpy(), ind.loc[hit, "state"].to_numpy())
            out.append(x.assign(symbol=symbol, rule=rule, bar=minutes, when=when))
    return out


def placebo(job: tuple[str, Path, int]) -> pd.DataFrame:
    symbol, path, seed = job
    bars = resample(load(path), 15)
    fake = shuffle(bars, np.random.default_rng(seed))
    return persistence(fake).assign(symbol=symbol, seed=seed)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bars", type=Path, required=True, help="SPY y QQQ")
    parser.add_argument("--others", type=Path, required=True, help="Los demás ETF")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    mains = ["SPY", "QQQ"]
    jobs = [(s, args.bars / f"{s}.parquet") for s in mains]
    others = [(p.stem, p) for p in sorted(args.others.glob("*.parquet")) if p.stem not in mains]
    fakes = [(s, p, seed) for s, p in jobs for seed in range(SHUFFLES)]
    with ProcessPoolExecutor() as pool:
        shuffled = pool.map(placebo, fakes)
        results = {r["symbol"]: r for r in pool.map(study, jobs + others)}
        shuffled = pd.concat(shuffled)
    args.out.mkdir(parents=True, exist_ok=True)

    trades = pd.concat([t for r in results.values() for t in r["trades"]])
    base = trades[trades["symbol"].isin(mains) & (trades["bar"] == 15)]
    base = base[base["rule"].isin(CANDIDATES)]
    last = base["date"].dt.year.max()
    picks = {y: choose(base[base["date"].dt.year < y]) for y in range(FIRST_YEAR, last + 1)}
    learned, columns = [], {}
    for symbol in mains:
        bars, ind = results[symbol]["ready"]
        t = label(execute(bars, ind, learned_plan(ind, picks), 15), symbol, "aprendida", 15)
        learned.append(t)
        index = bars.index.normalize().unique()
        columns[f"{symbol}_aprendida_15m"] = daily(t, index).tz_localize(None)
        columns |= results[symbol]["columns"]
    trades = pd.concat([trades, *learned])
    trades.to_parquet(args.out / "trades.parquet", index=False)

    counted = ["aprendida", "medias_en_tendencia", "rsi_en_lateral", "div_rsi", "div_macd"]
    keep = [c for c in columns if c.split("_", 1)[1].rsplit("_", 1)[0] in counted]
    frame = pd.DataFrame(columns).fillna(0.0).rename_axis("date")
    frame[keep].to_csv(args.out / "returns_variants.csv")
    frame[[f"{s}_medias_15m" for s in mains]].to_csv(args.out / "returns_reference.csv")

    everything = columns | {k: v for r in results.values() for k, v in r["columns"].items()}
    rows = []
    for (symbol, rule, bar), t in trades.groupby(["symbol", "rule", "bar"], sort=False):
        series = everything[f"{symbol}_{rule}_{bar}m"]
        if rule == "aprendida":
            series = series[series.index.year >= FIRST_YEAR]
        gross = daily(t, series.index.tz_localize(t["date"].dt.tz), "gross")
        years = len(series) / 252
        row = {"symbol": symbol, "rule": rule, "bar": bar}
        row["annual_gross"] = (1 + gross).prod() ** (1 / years) - 1
        rows.append(row | summarize(series, samples=1000) | describe(t, years))
    pd.DataFrame(rows).to_csv(args.out / "summary.csv", index=False)

    versus = []
    for s in mains:
        a = frame.loc[frame.index.year >= FIRST_YEAR, f"{s}_aprendida_15m"]
        b = frame.loc[a.index, f"{s}_medias_15m"]
        versus.append(
            {"symbol": s, "medias_annual": summarize(b)["annual_return"]} | summarize(a, b)
        )
    pd.DataFrame(versus).to_csv(args.out / "learned_vs_medias.csv", index=False)

    table = score_contexts(base)
    table["p_holm"] = holm(table["t"])
    table.to_csv(args.out / "contexts.csv", index=False)
    chosen = [(y, w, r, t) for y, c in picks.items() for w, (r, t) in c.items()]
    pd.DataFrame(chosen, columns=["year", "context", "rule", "t"]).to_csv(
        args.out / "picks.csv", index=False
    )
    real = pd.concat([r["persistence"] for r in results.values()])
    real.to_csv(args.out / "persistence.csv", index=False)
    shuffled.to_csv(args.out / "persistence_shuffled.csv", index=False)
    events = pd.concat([e for r in results.values() for e in r["events"]])
    tables = []
    for group, x in (("SPY y QQQ", events[events["symbol"].isin(mains)]), ("31 ETF", events)):
        for where, y in (("todos", x), *x.groupby("context")):
            e = y.groupby(["rule", "bar", "when"])[["date", "bps"]].apply(clustered).reset_index()
            tables.append(e.assign(group=group, context=where))
    pd.concat(tables).to_csv(args.out / "divergences.csv", index=False)


if __name__ == "__main__":
    main()
