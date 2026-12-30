"""Rebotes en medias móviles a favor de la tendencia. Plan en `docs/rebote-en-medias.md`.

python -m cuantitative_trading.backtest.bounce --bars DIR --others DIR --out DIR
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from .context import slow_view
from .indicators import clustered, daily, describe, execute, indicators, load, resample
from .stats import summarize

RULES = {"rebote_20": "ema20", "rebote_50": "ema50"}
OFFSETS = np.arange(-6, 7) / 4
AHEAD = 8
"""Dos horas en barras de 15 minutos."""


def touches(bars: pd.DataFrame, level: pd.Series, state: pd.Series) -> tuple[pd.Series, pd.Series]:
    """(toque, rebote) con el signo de la tendencia, dados el nivel y el estado previos."""
    side = state.where(state.abs() == 1, 0.0)
    before = (bars["close"].shift() - level) * side > 0
    reached = np.where(side > 0, bars["low"] <= level, bars["high"] >= level)
    touch = side.where(before & reached, 0.0)
    back = (bars["close"] - level) * side > 0
    turned = (bars["close"] - bars["open"]) * side > 0
    return touch, touch.where(back & turned, 0.0)


def plan(bars: pd.DataFrame, view: pd.DataFrame, average: str) -> tuple:
    known = view.shift()
    _, signal = touches(bars, known[average], known["state"])
    lost = np.sign(view[average] - bars["close"]).fillna(0.0).to_numpy()
    return signal.to_numpy(), np.zeros(len(bars), int), lost[None, :]


def level_events(bars: pd.DataFrame, view: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Toques en la media y en niveles paralelos. `offset` positivo: del lado del precio."""
    known = view.shift()
    day = pd.Series(bars.index.normalize(), index=bars.index)
    clock = bars.index.hour * 60 + bars.index.minute
    move = bars["close"].shift(-AHEAD) / bars["open"].shift(-1) - 1
    move = move.where(day.shift(-AHEAD) == day)
    move -= move.groupby(clock).transform("mean")
    side = known["state"].where(known["state"].abs() == 1, 0.0)
    out = []
    for rule, average in RULES.items():
        for offset in OFFSETS:
            level = known[average] + side * offset * known["atr"]
            touch, bounce = touches(bars, level, known["state"])
            hit = touch != 0
            x = pd.DataFrame({"date": day[hit], "held": (bounce[hit] != 0).astype(float)})
            x["bps"] = (1e4 * move * bounce)[hit].where(bounce[hit] != 0)
            out.append(x.assign(symbol=symbol, rule=rule, offset=offset))
    return pd.concat(out)


def study(job: tuple[str, Path]) -> dict:
    symbol, path = job
    bars = resample(load(path), 15)
    ind, view = indicators(bars), slow_view(bars, 15)
    ind["state"] = view["state"].fillna(9.0)
    index = bars.index.normalize().unique()
    trades, columns = [], {}
    for rule, average in RULES.items():
        t = execute(bars, ind, plan(bars, view, average), 15).assign(symbol=symbol, rule=rule)
        trades.append(t)
        columns[f"{symbol}_{rule}_15m"] = daily(t, index).tz_localize(None)
    return {"trades": trades, "columns": columns, "events": level_events(bars, view, symbol)}


def compare(x: pd.DataFrame, column: str) -> dict[str, float]:
    """Media en la media móvil menos la de los demás niveles, con error agrupado por día."""
    x = x.dropna(subset=[column])
    here = x["offset"] == 0
    a, b = x.loc[here, column], x.loc[~here, column]
    part = pd.concat([(a - a.mean()) / len(a), -(b - b.mean()) / len(b)])
    error = np.sqrt(
        (part.groupby(pd.concat([x.loc[here, "date"], x.loc[~here, "date"]])).sum() ** 2).sum()
    )
    return {"media": a.mean(), "vecinos": b.mean(), "t": (a.mean() - b.mean()) / error}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bars", type=Path, required=True, help="SPY y QQQ")
    parser.add_argument("--others", type=Path, required=True, help="Los demás ETF")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    mains = ["SPY", "QQQ"]
    jobs = [(s, args.bars / f"{s}.parquet") for s in mains]
    jobs += [(p.stem, p) for p in sorted(args.others.glob("*.parquet")) if p.stem not in mains]
    with ProcessPoolExecutor() as pool:
        results = dict(zip([s for s, _ in jobs], pool.map(study, jobs), strict=True))
    args.out.mkdir(parents=True, exist_ok=True)
    trades = pd.concat([t for r in results.values() for t in r["trades"]])
    trades.to_parquet(args.out / "trades.parquet", index=False)
    frame = pd.DataFrame({k: v for s in mains for k, v in results[s]["columns"].items()})
    frame.fillna(0.0).rename_axis("date").to_csv(args.out / "returns_variants.csv")
    rows = []
    for (symbol, rule), t in trades.groupby(["symbol", "rule"], sort=False):
        series = results[symbol]["columns"][f"{symbol}_{rule}_15m"]
        years = len(series) / 252
        gross = daily(t, series.index.tz_localize(t["date"].dt.tz), "gross")
        row = {
            "symbol": symbol,
            "rule": rule,
            "annual_gross": (1 + gross).prod() ** (1 / years) - 1,
        }
        row |= summarize(series, samples=2000) | describe(t, years)
        for name, sign in (("long", 1), ("short", -1)):
            row[f"{name}_net_bps"] = t.loc[t["side"] == sign, "net"].mean() * 1e4
        rows.append(row)
    pd.DataFrame(rows).to_csv(args.out / "summary.csv", index=False)

    events = pd.concat([r["events"] for r in results.values()])
    levels, special = [], []
    for group, x in (("SPY y QQQ", events[events["symbol"].isin(mains)]), ("31 ETF", events)):
        for rule, y in x.groupby("rule"):
            for offset, z in y.groupby("offset"):
                row = {"group": group, "rule": rule, "offset": offset, "touches": len(z)}
                row |= {"held": z["held"].mean()} | clustered(z.dropna(subset=["bps"])).to_dict()
                levels.append(row)
            for column in ("held", "bps"):
                special.append({"group": group, "rule": rule, "what": column} | compare(y, column))
    pd.DataFrame(levels).to_csv(args.out / "levels.csv", index=False)
    pd.DataFrame(special).to_csv(args.out / "special.csv", index=False)


if __name__ == "__main__":
    main()
