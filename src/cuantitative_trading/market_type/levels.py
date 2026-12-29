"""Aviso de agitación en dos niveles. Protocolo: docs/aviso-dos-niveles.md

python -m cuantitative_trading.market_type.levels --prices DIR --out DIR
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from ..backtest.stats import bootstrap_indices
from .labels import truth
from .run import load
from .warning import SOON, WINDOW, delays, onsets, warnings

SECTORS = ["XLB", "XLE", "XLF", "XLI", "XLK", "XLP", "XLU", "XLV", "XLY"]
COUNTRIES = [f"EW{c}" for c in "ACDGHIJKLMNOPQSUW"]
SEEN = ["SPY", "QQQ", "IWM", "EFA", "EEM", "GLD", "TLT"]
CALM, EARLY, CONFIRMED = 0, 1, 2
NAMES = ["calma", "alerta", "confirmado"]


def levels(close: pd.Series) -> pd.DataFrame:
    """Nivel al cierre de cada sesión, sin futuro."""
    returns = np.log(close).diff()
    measured = pd.DataFrame(
        {
            "actual": returns.rolling(WINDOW).std(),
            "rapida": np.sqrt((returns**2).ewm(halflife=5).mean()).where(returns.notna()),
        }
    )
    out = warnings(measured)
    out["nivel"] = np.where(
        out["actual"] == 1, CONFIRMED, np.where(out["rapida"] == 1, EARLY, CALM)
    )
    return out.where(out.notna().all(axis=1))


def study(close: pd.Series) -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    """Resumen de un mercado, sus días y sus inicios."""
    returns = np.log(close).diff()
    days = levels(close).assign(respuesta=truth(returns)["next_volatility"])
    known = days["respuesta"].notna()
    first = int(np.argmax(known.to_numpy()))
    days = days.iloc[first:]
    starts = [t - first for t in onsets(returns) if t - first >= 1]
    late = {n: delays(days[n].to_numpy() == 1, starts) for n in ("actual", "rapida")}
    level, answer = days["nivel"].to_numpy(), days["respuesta"].to_numpy()
    lit = np.flatnonzero((level[1:] == EARLY) & (level[:-1] == CALM)) + 1
    lit = lit[np.isfinite(answer[lit])]
    becomes = [(level[t : t + WINDOW] == CONFIRMED).any() for t in lit]
    years = len(days) / 252
    row = {"desde": days.index[0].date(), "inicios": len(starts)}
    for name, d in late.items():
        row[f"primera_semana_{name}"] = (d < SOON).mean()
        row[f"retraso_{name}"] = np.median(np.where(np.isnan(d), 60, d))
    for value, name in enumerate(NAMES):
        chosen = (level == value) & np.isfinite(answer)
        row[f"agitado_tras_{name}"] = answer[chosen].mean()
        row[f"tiempo_{name}"] = (level == value).mean()
    row["alertas_ano"] = len(lit) / years
    row["falsas_ano"] = (answer[lit] == 0).sum() / years
    row["alerta_acierta"] = answer[lit].mean()
    row["alerta_confirmada"] = np.mean(becomes)
    events = pd.DataFrame(late, index=pd.Index(days.index[starts], name="inicio"))
    return row, days, events


def pooled(days: dict, events: dict, samples: int = 5000) -> pd.DataFrame:
    """Cifras conjuntas. Remuestrea fechas, las mismas en todos los mercados."""
    dates = pd.DatetimeIndex(sorted(set().union(*(d.index for d in days.values()))))
    total = {}
    for frame in days.values():
        frame = frame[frame["respuesta"].notna()]
        for value, name in enumerate(NAMES):
            chosen = frame["nivel"] == value
            for key, series in ((f"n_{name}", chosen), (name, chosen * frame["respuesta"])):
                add = series.astype(float).reindex(dates, fill_value=0.0).to_numpy()
                total[key] = total.get(key, 0) + add
    late = pd.concat(events.values())
    for name in ("actual", "rapida"):
        hit = (late[name] < SOON).astype(float).groupby(level=0).sum()
        total[f"pronto_{name}"] = hit.reindex(dates, fill_value=0.0).to_numpy()
    total["n_inicios"] = late.groupby(level=0).size().reindex(dates, fill_value=0).to_numpy(float)

    def figures(idx):
        s = {k: v[idx].sum(axis=-1) for k, v in total.items()}
        rate = {n: s[n] / s[f"n_{n}"] for n in NAMES}
        soon = {n: s[f"pronto_{n}"] / s["n_inicios"] for n in ("actual", "rapida")}
        return {
            **{f"agitado_tras_{n}": v for n, v in rate.items()},
            "alerta_menos_calma": rate["alerta"] - rate["calma"],
            "confirmado_menos_alerta": rate["confirmado"] - rate["alerta"],
            **{f"primera_semana_{n}": v for n, v in soon.items()},
            "rapida_menos_actual": soon["rapida"] - soon["actual"],
        }

    point = figures(np.arange(len(dates)))
    draws = figures(bootstrap_indices(len(dates), samples, 63, seed=7))
    rows = {
        k: {"valor": point[k], "bajo": low, "alto": high}
        for k, v in draws.items()
        for low, high in [np.nanpercentile(v, [2.5, 97.5])]
    }
    return pd.DataFrame(rows).T


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    rows, days, events = {}, {}, {}
    for symbol in [*SECTORS, *COUNTRIES, *SEEN]:
        rows[symbol], days[symbol], events[symbol] = study(load(args.prices / f"{symbol}.parquet"))
    table = pd.DataFrame(rows).T
    groups = {
        "nuevos": SECTORS + COUNTRIES,
        "sectores": SECTORS,
        "paises": COUNTRIES,
        "vistos": SEEN,
    }
    joint = pd.concat(
        {g: pooled({s: days[s] for s in m}, {s: events[s] for s in m}) for g, m in groups.items()},
        names=["grupo", "medida"],
    )
    table.to_csv(args.out / "mercados.csv")
    joint.to_csv(args.out / "conjunto.csv")
    pd.concat(events, names=["mercado"]).to_csv(args.out / "inicios.csv")
    pd.concat(days, names=["mercado"]).to_parquet(args.out / "dias.parquet")
    print(table.to_string(float_format="{:.2f}".format))
    print(joint.unstack(0).round(3).to_string())
    print(table.loc[SECTORS + COUNTRIES].drop(columns="desde").astype(float).median().round(3))


if __name__ == "__main__":
    main()
