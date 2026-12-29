"""¿Efectivo o corto en mercado agitado? Protocolo: docs/corto-en-agitacion.md

python -m cuantitative_trading.market_type.shorting --prices DIR --out DIR
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .run import HOLDOUT_START
from .sizing import BAND, compare, daily_targets, measures

PAIRS = {"SPY": "SH", "QQQ": "PSQ"}
SHORT, FEE = 0.5, 0.009


def plans(close: pd.Series) -> dict[str, np.ndarray]:
    """Pesos deseados (índice, inverso) al cierre de cada sesión."""
    agitated = daily_targets(close)["dos_niveles"].reindex(close.index) < 1
    falling = close < close.rolling(200).mean()
    calm = np.where(agitated, 0.0, 1.0)
    none = np.zeros(len(close))
    return {
        "siempre_100": np.c_[none + 1, none],
        "mitad": np.c_[np.where(agitated, 0.5, 1.0), none],
        "efectivo": np.c_[calm, none],
        "corto": np.c_[calm, np.where(agitated, SHORT, 0.0)],
        "corto_tendencia": np.c_[calm, np.where(agitated & falling, SHORT, 0.0)],
    }


def simulate_pair(
    target: np.ndarray, night: np.ndarray, day: np.ndarray, cash: np.ndarray, costs: np.ndarray
) -> np.ndarray:
    """Rendimiento diario con dos activos; `target[t]` se decidió la víspera de t."""
    out = np.empty(len(target))
    held, money = np.zeros(2), 1.0
    for t in range(len(target)):
        before = held.sum() + money
        held = held * (1 + night[t])
        money *= 1 + cash[t]
        total = held.sum() + money
        if t == 0 or (np.abs(target[t] - held / total) > BAND).any():
            wanted = target[t] * total
            money -= (wanted - held).sum() + (costs * np.abs(wanted - held)).sum()
            held = wanted
        held = held * (1 + day[t])
        out[t] = (held.sum() + money) / before - 1
    return out


def legs(prices: pd.DataFrame) -> pd.DataFrame:
    """Rendimiento de cierre a apertura y de apertura a cierre, con dividendos."""
    opening = prices["open"] * prices["adjclose"] / prices["close"]
    return pd.DataFrame(
        {
            "night": opening / prices["adjclose"].shift(1) - 1,
            "day": prices["adjclose"] / opening - 1,
        }
    )


def synthetic(index: pd.DataFrame, cash: pd.Series) -> pd.DataFrame:
    """Un ETF inverso ideal: contrario del rendimiento diario, interés doble y gastos."""
    total = (1 + index["night"]) * (1 + index["day"]) - 1
    night = -index["night"] + 2 * cash - FEE / 252
    return pd.DataFrame(
        {"night": night, "day": (1 - total + 2 * cash - FEE / 252) / (1 + night) - 1}
    )


def prepare(prices: pd.DataFrame, bills: pd.Series) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    prices = prices[prices.index < HOLDOUT_START].dropna(subset=["open", "adjclose"])
    cash = (bills.reindex(prices.index).ffill().shift(1) / 100 / 252).fillna(0.0)
    return legs(prices), prices["adjclose"], cash


def evaluate(
    index: pd.DataFrame,
    inverse: pd.DataFrame,
    close: pd.Series,
    cash: pd.Series,
    costs: tuple[float, float],
    samples: int = 5000,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    ready = daily_targets(close).index
    # Lo decidido al cierre se opera en la sesión siguiente.
    keep = close.index.isin(ready[1:]) & inverse.reindex(close.index).notna().all(axis=1)
    night = np.c_[index["night"], inverse["night"].reindex(close.index)][keep]
    day = np.c_[index["day"], inverse["day"].reindex(close.index)][keep]
    money = cash[keep].to_numpy()
    series = {}
    for name, weights in plans(close).items():
        target = np.roll(weights, 1, axis=0)[keep]
        series[name] = simulate_pair(target, night, day, money, np.array(costs))
    rows = {
        name: compare(r, series["efectivo"], money, samples)
        if name.startswith("corto")
        else measures(r, money)
        for name, r in series.items()
    }
    flag = np.roll(plans(close)["efectivo"][:, 0] == 0, 1)[keep]
    extra = {"agitado": flag, "interes": money, "inverso": (1 + night[:, 1]) * (1 + day[:, 1]) - 1}
    extra["indice"] = (1 + night[:, 0]) * (1 + day[:, 0]) - 1
    return pd.DataFrame(rows).T, pd.DataFrame({**series, **extra}, index=close.index[keep])


def wear(series: pd.DataFrame) -> dict[str, float]:
    """Resultado anual del ETF inverso y su distancia del contrario exacto."""
    years = len(series) / 252
    r, ideal = series["inverso"], -series["indice"]
    marked = series["agitado"]
    return {
        "inverse_annual": (1 + r).prod() ** (1 / years) - 1,
        "gap_annual": (r - ideal).mean() * 252,
        "interest_annual": series["interes"].mean() * 252,
        "index_simple_annual": series["indice"].mean() * 252,
        "wear_annual": r.mean() * 252 - np.log1p(r).mean() * 252,
        "correlation": r.corr(ideal),
        "agitated_share": marked.mean(),
        "agitated_index": series["indice"][marked].mean() * 252,
        "agitated_inverse": r[marked].mean() * 252,
        "agitated_inverse_compound": np.expm1(np.log1p(r[marked]).mean() * 252),
        "agitated_wear": (r[marked].mean() - np.log1p(r[marked]).mean()) * 252,
        "agitated_cash": series["interes"][marked].mean() * 252,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)

    def read(symbol):
        return pd.read_parquet(args.prices / f"{symbol}.parquet")

    bills = read("IRX")["close"]
    tables, worn = {}, {}
    for symbol, short in PAIRS.items():
        index, close, cash = prepare(read(symbol), bills)
        real, _, _ = prepare(read(short), bills)
        cases = {
            "real": (real, (2e-4, 3e-4)),
            "real_10pb": (real, (1e-3, 1e-3)),
            "simulado_largo": (synthetic(index, cash), (2e-4, 3e-4)),
        }
        for name, (inverse, costs) in cases.items():
            table, series = evaluate(index, inverse, close, cash, costs)
            series.to_parquet(args.out / f"{symbol}_{name}.parquet")
            tables[name, symbol] = table
            worn[name, symbol] = wear(series)
    result = pd.concat(tables, names=["test", "symbol", "rule"])
    result.to_csv(args.out / "resultados.csv")
    pd.DataFrame(worn).T.to_csv(args.out / "desgaste.csv")
    print(result.astype(float).round(3).to_string())
    print(pd.DataFrame(worn).round(4).to_string())


if __name__ == "__main__":
    main()
