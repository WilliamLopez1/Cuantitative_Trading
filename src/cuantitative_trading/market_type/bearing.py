"""Dirección en mercado agitado. Protocolo: docs/direccion-en-agitacion.md

python -m cuantitative_trading.market_type.bearing --prices DIR --bars DIR --vix ARCHIVO --out DIR
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ..backtest.stats import bootstrap_indices
from .anticipate import calendar
from .intraday import CHECKS, HOLDOUT_START, bar_table, full_sessions, session_features
from .levels import CALM, SECTORS, levels
from .models import PENALTY
from .run import load
from .warning import auc

HOLD, MINIMUM, REFIT = 5, 300, 252
COST_DAILY, COST_INTRADAY = 4e-4, 2e-4
DAILY = ["tendencia", "rebote", "amplitud", "credito", "miedo"]
INTRADAY = ["manana", "vwap", "hueco", "volumen", "credito"]


def scaled(raw: pd.DataFrame) -> pd.DataFrame:
    """Ya centrados en su punto neutro; los divide por su tamaño típico pasado."""
    size = np.sqrt((raw**2).expanding(min_periods=100).mean())
    return (raw / size).clip(-2, 2)


def daily_signals(
    close: pd.Series, sectors: pd.DataFrame, risky: pd.Series, safe: pd.Series, vix: pd.Series
) -> pd.DataFrame:
    """Positivo apunta a subida. Cada fila solo usa datos hasta ese cierre."""
    returns = np.log(close).diff()
    volatility = returns.rolling(20).std() * np.sqrt(252) * 100
    out = pd.DataFrame(index=close.index)
    out["tendencia"] = np.log(close).diff(252)
    out["rebote"] = -returns.rolling(5).sum() / volatility
    above = (sectors > sectors.rolling(50).mean()).where(sectors.rolling(50).mean().notna())
    out["amplitud"] = above.dropna().mean(axis=1).reindex(close.index) - 0.5
    credit = np.log(risky).diff(20) - np.log(safe).diff(20)
    out["credito"] = credit.reindex(close.index).ffill()
    premium = np.log(vix.reindex(close.index).ffill() / volatility)
    out["miedo"] = premium - premium.expanding(min_periods=250).median()
    return scaled(out)


def daily_table(prices: pd.DataFrame, signals: pd.DataFrame) -> pd.DataFrame:
    """Señales de días agitados y rendimiento de apertura a apertura, 5 sesiones después."""
    opening = prices["open"] * prices["adjclose"] / prices["close"]
    out = signals.copy()
    out["futuro"] = opening.shift(-1 - HOLD) / opening.shift(-1) - 1
    level = levels(prices["adjclose"])["nivel"]
    out["agitado"] = (level > CALM).where(level.notna())
    return out.dropna()


def intraday_table(bars: pd.DataFrame, risky: pd.DataFrame, safe: pd.DataFrame) -> pd.DataFrame:
    """Señales a las 12:00 y rendimiento desde la barra siguiente hasta el cierre."""
    usable = full_sessions(bars)
    closed = CHECKS["12:00"]
    limit = 570 + 5 * closed
    features = session_features(usable, bar_table(usable), closed)

    def split(frame):
        minute = frame.index.hour * 60 + frame.index.minute
        early, late = frame[minute < limit], frame[minute >= limit]
        return early, late, early.index.normalize(), late.index.normalize()

    early, late, day, after = split(usable)
    first, last = early["open"].groupby(day).first(), early["close"].groupby(day).last()
    typical = (early["high"] + early["low"] + early["close"]) / 3
    vwap = (typical * early["volume"]).groupby(day).sum() / early["volume"].groupby(day).sum()
    side = np.sign(early["close"] - early["open"]) * early["volume"]
    whole = usable["close"].groupby(usable.index.normalize()).last()
    out = pd.DataFrame(index=first.index)
    out["manana"] = np.log(last / first)
    out["vwap"] = np.log(last / vwap)
    out["hueco"] = np.log(first / whole.shift(1))
    out["volumen"] = side.groupby(day).sum() / early["volume"].groupby(day).sum()

    def morning(frame):
        part, _, days, _ = split(frame)
        return np.log(part["close"].groupby(days).last() / part["open"].groupby(days).first())

    out["credito"] = morning(risky) - morning(safe)
    out = scaled(out)
    out["futuro"] = late["close"].groupby(after).last() / late["open"].groupby(after).first() - 1
    rank = features["vol_rank"]
    out["agitado"] = (rank > 0.67).where(rank.notna())
    return out.dropna()


def after_fed(bars: pd.DataFrame) -> pd.DataFrame:
    """Movimiento de 14:00 a 14:30 y de 14:30 al cierre en días de anuncio programado."""
    minute = bars.index.hour * 60 + bars.index.minute
    day = bars.index.normalize().tz_localize(None)
    first, rest = (minute >= 840) & (minute < 870), minute >= 870
    move = pd.DataFrame(
        {
            "senal": np.log(
                bars["close"][first].groupby(day[first]).last()
                / bars["open"][first].groupby(day[first]).first()
            ),
            "futuro": bars["close"][rest].groupby(day[rest]).last()
            / bars["open"][rest].groupby(day[rest]).first()
            - 1,
        }
    ).dropna()
    return move[calendar(move.index)["fed"] == 1]


def learned(table: pd.DataFrame, names: list[str], gap: int) -> pd.Series:
    """Logística sobre días agitados ya resueltos, centrada en la frecuencia de subidas."""
    out = pd.Series(np.nan, index=table.index)
    wild = table["agitado"].to_numpy(dtype=bool)
    known = np.cumsum(wild)
    if known[-1] <= MINIMUM:
        return out
    for start in range(int(np.argmax(known > MINIMUM)) + gap, len(table), REFIT):
        seen = table.iloc[: start - gap][wild[: start - gap]]
        up = (seen["futuro"] > 0).astype(int)
        model = make_pipeline(StandardScaler(), LogisticRegression(**PENALTY, max_iter=1000))
        model.fit(seen[names].to_numpy(), up)
        test = table.iloc[start : start + REFIT]
        out[test.index] = model.predict_proba(test[names].to_numpy())[:, 1] - 0.5
    return out


def judge(
    signal: np.ndarray, future: np.ndarray, cost: float, block: int, shifts=5000, samples=5000
) -> dict[str, float]:
    """Acierto, suerte y dinero de una señal con sentido ya fijado."""
    up = (future > 0).astype(float)
    n = len(signal)
    rng = np.random.default_rng(7)
    value = auc(signal, up)
    # Desplazar conserva la persistencia de la señal y la de los rendimientos.
    edge = min(63, n // 5)
    ranks, good = pd.Series(signal).rank().to_numpy(), up == 1
    m = good.sum()
    base, scale = m * (m + 1) / 2, m * (n - m)
    lucky = np.array(
        [
            (np.roll(ranks, s)[good].sum() - base) / scale
            for s in rng.integers(edge, n - edge, shifts)
        ]
    )
    side = np.where(signal > 0, 1.0, -1.0)
    earned = side * future - cost
    idx = bootstrap_indices(n, samples, block, seed=7)
    low, high = np.percentile(earned[idx].mean(axis=1), [2.5, 97.5])
    aucs = [auc(signal[i], up[i]) for i in idx[:1000]]
    return {
        "dias": n,
        "auc": value,
        "auc_bajo": np.percentile(aucs, 2.5),
        "auc_alto": np.percentile(aucs, 97.5),
        "auc_necesario": np.percentile(lucky, 95),
        "p": (1 + (lucky >= value).sum()) / (1 + shifts),
        "acierto": (np.sign(future) == side).mean(),
        "subidas": up.mean(),
        "compra": (side > 0).mean(),
        "neto_pb": earned.mean() * 1e4,
        "neto_bajo": low * 1e4,
        "neto_alto": high * 1e4,
        "comprar_siempre_pb": (future.mean() - cost) * 1e4,
    }


def holm(p: pd.Series) -> pd.Series:
    order = p.sort_values()
    adjusted = np.maximum.accumulate(order * np.arange(len(order), 0, -1)).clip(upper=1)
    return adjusted.reindex(p.index)


def assess(table: pd.DataFrame, names: list[str], cost: float, block: int, gap: int):
    """Una fila por señal, en días agitados y, como referencia, en días de calma."""
    table = table.assign(voto=table[names].mean(axis=1), logistica=learned(table, names, gap))
    rows = {}
    for state, chosen in (("agitado", table["agitado"] == 1), ("calma", table["agitado"] == 0)):
        for name in ["voto", "logistica", *names]:
            part = table[chosen & table[name].notna()]
            if len(part) < 100 or (name == "logistica" and state == "calma"):
                continue
            rows[state, name] = judge(part[name].to_numpy(), part["futuro"].to_numpy(), cost, block)
        fixed = pd.Series({n: rows[state, n]["p"] for n in names})
        for n, value in holm(fixed).items():
            rows[state, n]["p_holm"] = value
    return pd.DataFrame(rows).T, table


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices", type=Path, required=True)
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--vix", type=Path, required=True)
    parser.add_argument("--symbols", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)

    def daily(symbol):
        return load(args.prices / f"{symbol}.parquet")

    def minutes(symbol):
        bars = pd.read_parquet(args.bars / f"{symbol}.parquet")
        return bars[bars.index < pd.Timestamp(HOLDOUT_START, tz=bars.index.tz)]

    sectors = pd.DataFrame({s: daily(s) for s in SECTORS})
    risky, safe, vix = daily("VWEHX"), daily("VFITX"), load(args.vix)
    hyg, ief = minutes("HYG"), minutes("IEF")
    tables = {}
    for symbol in args.symbols:
        prices = pd.read_parquet(args.prices / f"{symbol}.parquet")
        prices = prices[prices.index < HOLDOUT_START].dropna(subset=["open", "adjclose"])
        signals = daily_signals(prices["adjclose"], sectors, risky, safe, vix)
        result, kept = assess(daily_table(prices, signals), DAILY, COST_DAILY, 63, HOLD + 1)
        tables["varios_dias", symbol] = result
        kept.to_parquet(args.out / f"{symbol}_varios_dias.parquet")
        print(symbol, "varios días desde", kept.index[0].date())
        bars = minutes(symbol)
        result, kept = assess(intraday_table(bars, hyg, ief), INTRADAY, COST_INTRADAY, 63, 0)
        tables["dentro_del_dia", symbol] = result
        kept.to_parquet(args.out / f"{symbol}_dentro_del_dia.parquet")
        fed = after_fed(bars)
        row = judge(fed["senal"].to_numpy(), fed["futuro"].to_numpy(), COST_INTRADAY, 1)
        tables["tras_la_fed", symbol] = pd.DataFrame({("fed", "14:00-14:30"): row}).T
        fed.to_csv(args.out / f"{symbol}_fed.csv")
    result = pd.concat(tables, names=["horizonte", "simbolo", "estado", "senal"])
    result.to_csv(args.out / "resultados.csv")
    print(result.astype(float).round(3).to_string())


if __name__ == "__main__":
    main()
