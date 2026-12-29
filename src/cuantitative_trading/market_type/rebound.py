"""Confirmación del rebote en agitación. Protocolo: docs/direccion-en-agitacion.md

python -m cuantitative_trading.market_type.rebound --prices DIR --out DIR
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from ..backtest.stats import bootstrap_indices
from .bearing import COST_DAILY, HOLD
from .intraday import HOLDOUT_START
from .levels import CALM, COUNTRIES, SECTORS, levels

CRISES = ("2008", "2020")


def rebound_table(prices: pd.DataFrame) -> pd.DataFrame:
    """Por día: si está agitado, si cayó en 5 sesiones y qué rinde después."""
    close = prices["adjclose"]
    opening = prices["open"] * close / prices["close"]
    level = levels(close)["nivel"]
    out = pd.DataFrame(index=prices.index)
    out["agitado"] = (level > CALM).where(level.notna())
    out["cayo"] = (close.pct_change(5) < 0).where(close.pct_change(5).notna())
    out["futuro"] = opening.shift(-1 - HOLD) / opening.shift(-1) - 1
    return out.dropna().astype({"agitado": bool, "cayo": bool})


def by_date(tables: dict[str, pd.DataFrame], wild: bool = True) -> pd.DataFrame:
    """Sumas diarias sobre los mercados del grupo que ese día están en el estado pedido."""
    rows = pd.concat(tables.values())
    rows = rows[rows["agitado"] == wild]
    side = np.where(rows["cayo"], 1.0, -1.0)
    parts = pd.DataFrame(
        {
            "regla": side * rows["futuro"] - COST_DAILY,
            "ventaja": side * rows["futuro"] - rows["futuro"],
            "solo_compra": np.where(rows["cayo"], rows["futuro"] - COST_DAILY, 0.0),
            "comprar": rows["futuro"] - COST_DAILY,
            "tras_caida": rows["futuro"].where(rows["cayo"]),
            "tras_subida": rows["futuro"].where(~rows["cayo"]),
        }
    )
    return parts.groupby(level=0).mean().sort_index()


def summary(days: pd.DataFrame, samples: int = 5000, block: int = 63) -> pd.DataFrame:
    """Media e intervalo en puntos básicos; remuestrea fechas, no mercados."""
    idx = bootstrap_indices(len(days), samples, block, seed=7)
    rows = {}

    def row(name, middle, draws):
        low, high = np.nanpercentile(draws, [2.5, 97.5])
        rows[name] = {"media": middle * 1e4, "bajo": low * 1e4, "alto": high * 1e4}

    means = {}
    for name in days:
        values = days[name].to_numpy()
        means[name] = np.nanmean(values[idx], axis=1)
        row(name, np.nanmean(values), means[name])
    row(
        "caida_menos_subida",
        days["tras_caida"].mean() - days["tras_subida"].mean(),
        means["tras_caida"] - means["tras_subida"],
    )
    return pd.DataFrame(rows).T.assign(fechas=len(days))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    groups = {"SPY": ["SPY"], "QQQ": ["QQQ"], "sectores": SECTORS, "paises": COUNTRIES}
    results, single = {}, {}
    for group, symbols in groups.items():
        tables = {}
        for symbol in symbols:
            prices = pd.read_parquet(args.prices / f"{symbol}.parquet")
            prices = prices[prices.index < HOLDOUT_START].dropna(subset=["open", "adjclose"])
            tables[symbol] = rebound_table(prices)
            single[group, symbol] = by_date({symbol: tables[symbol]}).mean() * 1e4
        days = by_date(tables)
        days.to_parquet(args.out / f"rebote_{group}.parquet")
        results[group, "agitado"] = summary(days)
        quiet = ~days.index.year.astype(str).isin(CRISES)
        results[group, "agitado sin 2008 ni 2020"] = summary(days[quiet])
        results[group, "calma"] = summary(by_date(tables, wild=False))
    result = pd.concat(results, names=["grupo", "estado", "medida"])
    result.to_csv(args.out / "rebote.csv")
    pd.DataFrame(single).T.to_csv(args.out / "rebote_por_mercado.csv")
    print(result.round(1).to_string())
    print(pd.DataFrame(single).T.round(1).to_string())


if __name__ == "__main__":
    main()
