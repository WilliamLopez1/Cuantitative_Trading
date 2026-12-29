"""Dirección en todo momento. Protocolo: docs/direccion.md

python -m cuantitative_trading.market_type.compass --prices DIR --futures DIR --bars DIR --out DIR

Ejecutar con OMP_NUM_THREADS=1: los procesos en paralelo compiten si cada uno abre sus hilos.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ..backtest.stats import bootstrap_indices
from .bearing import INTRADAY, daily_signals, intraday_table, scaled
from .intraday import HOLDOUT_START, full_sessions
from .levels import SECTORS
from .models import PENALTY

HORIZONS = (5, 21, 63)
MINIMUM, REFIT, EDGE = 1000, 252, 252
SWITCH, TRADE = 2e-4, 2e-4
LEARNED = ["logistica", "arboles"]
GROWTH, SHELTER = ["XLK", "XLI", "XLY"], ["XLP", "XLU"]


def month_turn(index: pd.DatetimeIndex, horizon: int) -> pd.Series:
    """Parte de las próximas sesiones que son la última del mes o las tres primeras."""
    month = pd.Series(index.to_period("M"), index)
    first = month.groupby(month.to_numpy()).cumcount() < 3
    last = month != month.shift(-1)
    mark = (first | last).astype(float)
    # El calendario de sesiones se conoce de antemano: mirar adelante aquí no es trampa.
    return mark[::-1].rolling(horizon).mean()[::-1].shift(-1)


def indicators(close: pd.Series, market: dict) -> pd.DataFrame:
    """Positivo apunta a subida. Solo usa datos hasta cada cierre."""
    sectors = market["sectors"]
    old = daily_signals(close, sectors, market["risky"], market["safe"], market["vix"])

    def aligned(series):
        return series.reindex(close.index.union(series.index)).ffill().reindex(close.index)

    bill = aligned(market["short_rate"])
    raw = pd.DataFrame(index=close.index)
    raw["tendencia"] = np.log(close).diff(252) - bill.rolling(252).mean() / 100
    raw["curva"] = aligned(market["long_rate"]) - bill
    move = np.log(sectors).diff(63)
    raw["ciclicos"] = aligned(move[GROWTH].mean(axis=1) - move[SHELTER].mean(axis=1))
    raw["cobre_oro"] = aligned(np.log(market["copper"])).diff(63) - aligned(
        np.log(market["gold"])
    ).diff(63)
    new = scaled(raw)
    return old.drop(columns="tendencia").join(new)[
        ["tendencia", "rebote", "amplitud", "credito", "miedo", "curva", "ciclicos", "cobre_oro"]
    ]


def adjusted_open(prices: pd.DataFrame) -> pd.Series:
    return prices["open"] * prices["adjclose"] / prices["close"]


def horizon_table(prices: pd.DataFrame, signals: pd.DataFrame, horizon: int) -> pd.DataFrame:
    opening = adjusted_open(prices)
    out = signals.copy()
    if horizon == 5:
        out["cambio_mes"] = scaled(
            (month_turn(prices.index, horizon) - 4 / 21).to_frame("cambio_mes")
        )["cambio_mes"]
    out["futuro"] = opening.shift(-1 - horizon) / opening.shift(-1) - 1
    return out.dropna()


def last_half_hour(bars: pd.DataFrame) -> pd.DataFrame:
    """Primera media hora y día hasta las 15:30, contra la última media hora."""
    usable = full_sessions(bars)
    minute = usable.index.hour * 60 + usable.index.minute
    day = usable.index.normalize()
    before = usable["close"].groupby(day).last().shift(1)
    ten = usable["close"][minute < 600].groupby(day[minute < 600]).last()
    late = usable["close"][minute < 930].groupby(day[minute < 930]).last()
    final = usable[minute >= 930].groupby(day[minute >= 930])
    out = pd.DataFrame({"primera_media": np.log(ten / before), "hasta_1530": np.log(late / before)})
    out = scaled(out)
    out["futuro"] = final["close"].last() / final["open"].first() - 1
    return out.dropna()


def learn(table: pd.DataFrame, names: list[str], gap: int) -> pd.DataFrame:
    """Probabilidad de subida, solo con respuestas ya conocidas, y la frecuencia pasada."""
    out = pd.DataFrame(np.nan, index=table.index, columns=[*LEARNED, "frecuencia"])
    x, up = table[names].to_numpy(), (table["futuro"] > 0).to_numpy(dtype=int)
    for start in range(MINIMUM + gap, len(table), REFIT):
        seen, test = slice(0, start - gap), slice(start, start + REFIT)
        linear = make_pipeline(StandardScaler(), LogisticRegression(**PENALTY, max_iter=1000))
        trees = HistGradientBoostingClassifier(
            max_iter=60,
            max_leaf_nodes=4,
            min_samples_leaf=200,
            learning_rate=0.05,
            monotonic_cst=[1] * len(names),
            random_state=7,
        )
        for name, model in zip(LEARNED, (linear, trees), strict=True):
            model.fit(x[seen], up[seen])
            out.iloc[test, out.columns.get_loc(name)] = model.predict_proba(x[test])[:, 1]
        out.iloc[test, out.columns.get_loc("frecuencia")] = up[seen].mean()
    return out


def shifted_aucs(signals: np.ndarray, up: np.ndarray) -> np.ndarray:
    """AUC de cada señal para todos los desfases circulares; la fila 0 es la real."""
    n, m = len(up), up.sum()
    ranks = pd.DataFrame(signals).rank().to_numpy()
    spectrum = np.fft.rfft(up.astype(float))[:, None] * np.conj(np.fft.rfft(ranks, axis=0))
    return (np.fft.irfft(spectrum, n=n, axis=0) - m * (m + 1) / 2) / (m * (n - m))


def luck(signals: np.ndarray, up: np.ndarray) -> pd.DataFrame:
    """Valor p de cada señal y corregido por haber mirado todas a la vez."""
    n = len(up)
    aucs = shifted_aucs(signals, up)
    edge = min(EDGE, n // 5)
    null = aucs[edge : n - edge]
    middle, spread = null.mean(axis=0), null.std(axis=0)
    real, best = (aucs[0] - middle) / spread, ((null - middle) / spread).max(axis=1)
    size = 1 + len(null)
    return pd.DataFrame(
        {
            "auc": aucs[0],
            "auc_necesario": np.percentile(null, 95, axis=0),
            "p": (1 + (null >= aucs[0]).sum(axis=0)) / size,
            "p_familia": (1 + (best[:, None] >= real).sum(axis=0)) / size,
        }
    )


def halves(signals: np.ndarray, up: np.ndarray) -> np.ndarray:
    cut = len(up) // 2
    return np.c_[shifted_aucs(signals[:cut], up[:cut])[0], shifted_aucs(signals[cut:], up[cut:])[0]]


def versus_up(says: np.ndarray, up: np.ndarray, block: int, samples: int = 2000) -> dict:
    """Aciertos de la señal menos aciertos de decir siempre sube."""
    right = (says == up).astype(float) - up
    draws = right[bootstrap_indices(len(up), samples, block, seed=7)].mean(axis=1)
    low, high = np.percentile(draws, [2.5, 97.5])
    return {
        "acierto": (says == up).mean(),
        "siempre_sube": up.mean(),
        "dice_sube": says.mean(),
        "mejora": right.mean(),
        "mejora_bajo": low,
        "mejora_alto": high,
    }


def rate(table: pd.DataFrame, names: list[str], tests: int, gap: int, block: int) -> pd.DataFrame:
    """Una fila por señal: indicadores (corregidos juntos), voto, logística y árboles."""
    table = table.assign(voto=table[names].mean(axis=1))
    model = learn(table, names, gap)
    groups = [(names, table), (["voto"], table)]
    kept = model.notna().all(axis=1)
    if kept.sum() > 500:
        for name in LEARNED:
            # Contra la frecuencia pasada: así decir siempre sube no puntúa.
            edge = (model[name] - model["frecuencia"])[kept].to_frame(name)
            groups.append(([name], edge.assign(futuro=table["futuro"][kept])))
    rows = []
    for columns, part in groups:
        x, up = part[columns].to_numpy(), (part["futuro"] > 0).to_numpy(dtype=int)
        result = luck(x, up)
        result.index = columns
        result["p_corregida"] = (result["p_familia"] * tests).clip(upper=1)
        result[["auc_mitad1", "auc_mitad2"]] = halves(x, up)
        for i, name in enumerate(columns):
            says = (x[:, i] > 0).astype(int)
            if name in LEARNED:
                says = (model[name][kept] > 0.5).to_numpy(dtype=int)
            for key, value in versus_up(says, up, block).items():
                result.loc[name, key] = value
        rows.append(result.assign(dias=len(part), desde=part.index[0].date()))
    return pd.concat(rows)


def staged(
    signal: pd.Series, prices: pd.DataFrame, bill: pd.Series, horizon: int, samples: int = 5000
) -> dict:
    """Comprado en tramos cuando la señal es positiva, contra estar siempre comprado."""
    opening = adjusted_open(prices)
    earned = (opening.shift(-2) / opening.shift(-1) - 1).reindex(signal.index)
    cash = (bill.reindex(signal.index).ffill() / 100 / 252).fillna(0)
    held = (signal > 0).astype(float).rolling(horizon).mean()
    cost = held.diff().abs() * SWITCH
    frame = pd.DataFrame(
        {"regla": held * (earned - cash) - cost, "siempre": earned - cash}
    ).dropna()
    values = frame.to_numpy()
    draws = values[bootstrap_indices(len(values), samples, 63, seed=7)]

    def sharpe(v):
        return v.mean(axis=-2) / v.std(axis=-2) * np.sqrt(252)

    gap = np.diff(sharpe(draws)[:, ::-1], axis=1)[:, 0]
    rule, always = sharpe(values)
    low, high = np.percentile(gap, [2.5, 97.5])
    return {
        "sharpe": rule,
        "sharpe_siempre": always,
        "dif": rule - always,
        "dif_bajo": low,
        "dif_alto": high,
        "exceso_anual": values[:, 0].mean() * 252,
        "exceso_anual_siempre": values[:, 1].mean() * 252,
        "invertido": held.mean(),
    }


def per_trade(signal: pd.Series, future: pd.Series, samples: int = 5000) -> dict:
    """Ganancia neta por operación dentro del día, en puntos básicos."""
    net = (np.where(signal > 0, 1.0, -1.0) * future - TRADE).to_numpy() * 1e4
    draws = net[bootstrap_indices(len(net), samples, 21, seed=7)].mean(axis=1)
    low, high = np.percentile(draws, [2.5, 97.5])
    return {"neto_pb": net.mean(), "neto_bajo": low, "neto_alto": high}


def read(path: Path) -> pd.DataFrame:
    frame = pd.read_parquet(path)
    if frame.index.tz is None:
        return frame[frame.index < HOLDOUT_START]
    return frame[frame.index < pd.Timestamp(HOLDOUT_START, tz=frame.index.tz)]


def markets(prices: Path, futures: Path) -> dict:
    def close(folder, name):
        return read(folder / f"{name}.parquet")["adjclose"].dropna()

    return {
        "sectors": pd.DataFrame({s: close(prices, s) for s in SECTORS}),
        "risky": close(prices, "VWEHX"),
        "safe": close(prices, "VFITX"),
        "vix": close(futures, "VIX"),
        "short_rate": close(prices, "IRX"),
        "long_rate": close(prices, "TNX"),
        "copper": close(futures, "HG_F"),
        "gold": close(futures, "GC_F"),
    }


def task(job):
    """Un símbolo y un horizonte."""
    symbol, horizon, args = job
    if isinstance(horizon, int):
        prices = read(args.prices / f"{symbol}.parquet").dropna(subset=["open", "adjclose"])
        table = horizon_table(
            prices, indicators(prices["adjclose"], markets(args.prices, args.futures)), horizon
        )
        names = [c for c in table if c != "futuro"]
        result = rate(table, names, len(HORIZONS), horizon + 1, max(63, 2 * horizon))
    else:
        bars = read(args.bars / f"{symbol}.parquet")
        if horizon == "12:00":
            hyg, ief = read(args.bars / "HYG.parquet"), read(args.bars / "IEF.parquet")
            table = intraday_table(bars, hyg, ief).drop(columns="agitado")
            names = INTRADAY
        else:
            table = last_half_hour(bars)
            names = ["primera_media", "hasta_1530"]
        result = rate(table, names, 2, 0, 21)
    table = table.assign(voto=table[names].mean(axis=1))
    if symbol in ("SPY", "QQQ"):
        for name in result.index:
            if name in LEARNED or not (name == "voto" or result.loc[name, "p_corregida"] < 0.05):
                continue
            if isinstance(horizon, int):
                bill = read(args.prices / "IRX.parquet")["adjclose"]
                money = staged(table[name], prices, bill, horizon)
            else:
                money = per_trade(table[name], table["futuro"])
            for key, value in money.items():
                result.loc[name, key] = value
    table.to_parquet(args.out / f"{symbol}_{str(horizon).replace(':', '')}.parquet")
    return (str(horizon), symbol), result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("prices", "futures", "bars", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    jobs = [(s, h, args) for h in HORIZONS for s in ("SPY", "QQQ", "IWM", "EFA")]
    jobs += [(s, h, args) for h in ("12:00", "15:30") for s in ("SPY", "QQQ", "IWM", "DIA")]
    with ProcessPoolExecutor() as pool:
        result = pd.concat(dict(pool.map(task, jobs)), names=["horizonte", "simbolo", "senal"])
    result.to_csv(args.out / "resultados.csv")
    shown = ["dias", "auc", "auc_necesario", "p", "p_corregida", "auc_mitad1", "auc_mitad2"]
    shown += ["acierto", "siempre_sube", "mejora", "mejora_bajo", "mejora_alto"]
    print(result[shown].astype(float).round(3).to_string())
    money = [c for c in result if c.startswith(("sharpe", "dif", "exceso", "invertido", "neto"))]
    print(result[money].dropna(how="all").astype(float).round(3).to_string())


if __name__ == "__main__":
    main()
