"""Prueba indicadores clásicos dentro del día. Reglas y criterio en `docs/indicadores.md`.

python -m cuantitative_trading.backtest.indicators --bars DIR --others DIR --out DIR
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from .stats import summarize

HOLDOUT_START = "2025-10-29"
RULES = ["combinada", "medias", "macd", "rsi", "estocastico", "bollinger"]
SIGNALS = RULES[1:]
MINUTES = [5, 15]
STATES = {1: "alcista", -1: "bajista", 0: "lateral", 9: "indefinido"}
STOP_ATR = 2.0
HORIZONS = {"30 min": 6, "60 min": 12}


def load(path: Path) -> pd.DataFrame:
    bars = pd.read_parquet(path)
    return bars[bars.index < pd.Timestamp(HOLDOUT_START, tz=bars.index.tz)]


def resample(bars: pd.DataFrame, minutes: int) -> pd.DataFrame:
    if minutes == 5:
        return bars
    how = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    # Las 09:30 caen en múltiplos de 15 minutos: los tramos quedan alineados con la apertura.
    return bars.resample(f"{minutes}min").agg(how).dropna(subset=["open"])


def wilder(x: pd.Series, n: int) -> pd.Series:
    return x.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def crosses(a: pd.Series, b: pd.Series | float) -> np.ndarray:
    """+1 donde `a` pasa a estar sobre `b`, -1 donde pasa a estar debajo."""
    side = np.sign(a - b).replace(0, np.nan).ffill()
    return np.where(side * side.shift() < 0, side, 0.0)


def indicators(bars: pd.DataFrame) -> pd.DataFrame:
    """Señal (+1 largo, -1 corto) y salida de cada regla, estado y ATR. Todo con barras cerradas."""
    high, low, close = bars["high"], bars["low"], bars["close"]
    out = pd.DataFrame(index=bars.index)

    def ema(x, n):
        return x.ewm(span=n, adjust=False, min_periods=n).mean()

    before = close.shift()
    true_range = pd.concat([high - low, (high - before).abs(), (low - before).abs()], axis=1)
    atr = wilder(true_range.max(axis=1), 14)
    up, down = high.diff(), -low.diff()
    plus = 100 * wilder(up.where((up > down) & (up > 0), 0.0), 14) / atr
    minus = 100 * wilder(down.where((down > up) & (down > 0), 0.0), 14) / atr
    adx = wilder(100 * (plus - minus).abs() / (plus + minus), 14)
    out["ema20"], out["ema50"], out["adx"] = ema(close, 20), ema(close, 50), adx
    trend = np.sign(out["ema20"] - out["ema50"])
    out["atr"] = atr
    # Sin historia para la media de 50 el estado es indefinido.
    out["state"] = np.select([trend.isna(), adx >= 25, adx < 20], [9.0, trend, 0.0], 9.0)

    fast, slow = ema(close, 9), ema(close, 21)
    out["medias"] = crosses(fast, slow)
    # Tendencia y medias de acuerdo: señal al empezar a coincidir, o al abrir la sesión.
    agree = pd.Series(np.where(np.sign(fast - slow) == out["state"], out["state"], 0.0), bars.index)
    day = pd.Series(bars.index.normalize(), index=bars.index)
    out["seguir"] = agree.where((agree != agree.shift()) | (day != day.shift()), 0.0)
    macd = ema(close, 12) - ema(close, 26)
    out["macd"] = crosses(macd, macd.ewm(span=9, adjust=False, min_periods=9).mean())

    change = close.diff()
    gain, loss = wilder(change.clip(lower=0), 14), wilder(-change.clip(upper=0), 14)
    rsi = 100 * gain / (gain + loss)
    out["rsi"] = (crosses(rsi, 30) > 0) * 1.0 - (crosses(rsi, 70) < 0)

    floor, top = low.rolling(14).min(), high.rolling(14).max()
    k = (100 * (close - floor) / (top - floor).where(top > floor)).rolling(3).mean()
    d = k.rolling(3).mean()
    turn = crosses(k, d)
    out["estocastico"] = ((turn > 0) & (k < 20)) * 1.0 - ((turn < 0) & (k > 80))

    mean, sd = close.rolling(20).mean(), close.rolling(20).std(ddof=0)
    inside_low = crosses(close, mean - 2 * sd) > 0
    inside_top = crosses(close, mean + 2 * sd) < 0
    out["bollinger"] = inside_low * 1.0 - inside_top

    # `leave_x` es +1 si cierra los largos, -1 si cierra los cortos.
    out["leave_medias"], out["leave_macd"] = -out["medias"], -out["macd"]
    out["leave_rsi"] = np.sign(rsi - 50)
    out["leave_estocastico"] = np.sign(k - 50)
    out["leave_bollinger"] = np.sign(close - mean)
    return out


def orders(ind: pd.DataFrame, rule: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(señal, origen, salida por origen). El origen distingue las dos señales de `combinada`."""
    if rule != "combinada":
        leave = ind[f"leave_{rule}"].to_numpy()
        return ind[rule].to_numpy(), np.zeros(len(ind), int), np.stack([leave, leave])
    state = ind["state"].to_numpy()
    follow = ind["seguir"].to_numpy()
    fade = np.where(state == 0, ind["rsi"], 0.0)
    against = np.where(np.abs(state) == 1, -state, 0.0)
    leaves = [
        np.where(ind[f"leave_{r}"] != 0, ind[f"leave_{r}"], against) for r in ("medias", "rsi")
    ]
    return np.where(follow != 0, follow, fade), (follow == 0).astype(int), np.stack(leaves)


def side_costs(price: float, sells: bool) -> float:
    """Costo de una orden, como parte de su valor: spread, deslizamiento y tasas de venta."""
    cost = 0.005 / price + 0.5e-4
    return cost + (20.6e-6 + 0.000195 / price if sells else 0.0)


def simulate(bars: pd.DataFrame, ind: pd.DataFrame, rule: str, minutes: int) -> pd.DataFrame:
    """Una fila por operación, con las señales de una regla."""
    return execute(bars, ind, orders(ind, rule), minutes)


def execute(bars: pd.DataFrame, ind: pd.DataFrame, plan: tuple, minutes: int) -> pd.DataFrame:
    """Opera un plan (señal, origen, salidas). El stop se comprueba dentro de cada barra."""
    signal, origin, leaves = plan
    o, h, lo, c = (bars[x].to_numpy(float) for x in ("open", "high", "low", "close"))
    atr, state = ind["atr"].to_numpy(), ind["state"].to_numpy()
    day = bars.index.normalize()
    code = pd.factorize(day)[0]
    last = np.r_[np.flatnonzero(np.diff(code)), len(bars) - 1][code]
    quiet = 30 // minutes
    rows = []
    side, entry, stop, began, source, seen = 0.0, 0.0, 0.0, 0, 0, 9.0

    def close_at(i, price, why):
        gross = side * (price / entry - 1)
        cost = side_costs(entry, side < 0) + side_costs(price, side > 0) * price / entry
        rows.append((day[i], side, STATES[seen], gross, cost, why, (i - began + 1) * minutes))

    for i in range(1, len(bars)):
        same_day = code[i] == code[i - 1]
        if side and same_day and leaves[source, i - 1] == side:
            close_at(i, o[i], "señal")
            rows[-1] = (*rows[-1][:-1], (i - began) * minutes)
            side = 0.0
        new = signal[i - 1]
        if not side and new and same_day and last[i] - i >= quiet and np.isfinite(atr[i - 1]):
            side, entry, began, source, seen = new, o[i], i, origin[i - 1], state[i - 1]
            stop = entry - side * STOP_ATR * atr[i - 1]
        if side:
            worst = lo[i] if side > 0 else h[i]
            if (worst - stop) * side <= 0:
                gap = i > began and (o[i] - stop) * side < 0
                close_at(i, o[i] if gap else stop, "stop")
                side = 0.0
            elif i == last[i]:
                close_at(i, c[i], "cierre")
                side = 0.0
    names = ["date", "side", "state", "gross", "cost", "why", "minutes"]
    trades = pd.DataFrame(rows, columns=names)
    trades["net"] = trades["gross"] - trades["cost"]
    return trades


def daily(trades: pd.DataFrame, index: pd.DatetimeIndex, column: str = "net") -> pd.Series:
    """Rendimiento diario reinvirtiendo de una operación a la siguiente."""
    grown = (1 + trades.set_index("date")[column]).groupby(level=0).prod() - 1
    return grown.reindex(index, fill_value=0.0)


def describe(t: pd.DataFrame, years: float) -> dict[str, float]:
    if t.empty:
        return {"trades_per_year": 0.0}
    net, wins = t["net"], t["net"] > 0
    gain, loss = net[wins].mean(), -net[~wins].mean()
    return {
        "trades_per_year": len(t) / years,
        "win_rate": wins.mean(),
        "break_even_win_rate": loss / (gain + loss),
        "average_win": gain,
        "average_loss": loss,
        "mean_gross_bps": t["gross"].mean() * 1e4,
        "mean_cost_bps": t["cost"].mean() * 1e4,
        "mean_net_bps": net.mean() * 1e4,
        "median_minutes": t["minutes"].median(),
    }


def run_symbol(job: tuple[str, Path]) -> tuple[dict, list, list]:
    """Rendimientos diarios, operaciones y sucesos de un símbolo."""
    symbol, path = job
    source = load(path)
    columns, details, events = {}, [], []
    for minutes in MINUTES:
        bars = resample(source, minutes)
        ind = indicators(bars)
        index = bars.index.normalize().unique()
        for rule in RULES:
            t = simulate(bars, ind, rule, minutes)
            columns[f"{symbol}_{rule}_{minutes}m"] = daily(t, index).tz_localize(None)
            details.append(t.assign(symbol=symbol, rule=rule, bar=minutes))
        if minutes == 5:
            events = signal_events(bars, ind, symbol)
    return columns, details, events


def signal_events(bars: pd.DataFrame, ind: pd.DataFrame, symbol: str) -> list[pd.DataFrame]:
    """Rendimiento tras cada señal, en su dirección y menos el habitual a esa hora."""
    day = bars.index.normalize()
    clock = bars.index.hour * 60 + bars.index.minute
    entry = bars["open"].shift(-1)
    out = []
    for name, ahead in HORIZONS.items():
        same = pd.Series(day, index=bars.index).shift(-ahead) == day
        move = (bars["close"].shift(-ahead) / entry - 1).where(same)
        excess = move - move.groupby(clock).transform("mean")
        for rule in SIGNALS:
            hit = (ind[rule] != 0) & excess.notna() & ind["atr"].notna()
            x = pd.DataFrame({"date": day[hit], "side": ind.loc[hit, rule].to_numpy()})
            x["state"] = ind.loc[hit, "state"].map(STATES).to_numpy()
            x["bps"] = 1e4 * excess[hit].to_numpy() * x["side"]
            out.append(x.assign(symbol=symbol, rule=rule, horizon=name))
    return out


def clustered(x: pd.DataFrame) -> pd.Series:
    """Media y t con error agrupado por día, para no contar dos veces lo que pasa a la vez."""
    mean = x["bps"].mean()
    totals = (x["bps"] - mean).groupby(x["date"]).sum()
    error = np.sqrt((totals**2).sum()) / len(x)
    row = {"n": len(x), "hit": (x["bps"] > 0).mean(), "bps": mean, "t": mean / error}
    return pd.Series(row)


def holm(t: pd.Series) -> pd.Series:
    """p de dos colas corregido por el número de celdas."""
    from math import erfc, sqrt

    p = t.abs().map(lambda v: erfc(v / sqrt(2)))
    order = p.sort_values().index
    raised = p[order] * np.arange(len(p), 0, -1)
    return raised.cummax().clip(upper=1).reindex(t.index)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bars", type=Path, required=True, help="SPY y QQQ")
    parser.add_argument("--others", type=Path, required=True, help="Los demás ETF")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    main_symbols = ["SPY", "QQQ"]
    jobs = [(s, args.bars / f"{s}.parquet") for s in main_symbols]
    jobs += [
        (p.stem, p) for p in sorted(args.others.glob("*.parquet")) if p.stem not in main_symbols
    ]
    with ProcessPoolExecutor() as pool:
        results = dict(zip([s for s, _ in jobs], pool.map(run_symbol, jobs), strict=True))

    args.out.mkdir(parents=True, exist_ok=True)
    trades = pd.concat([t for r in results.values() for t in r[1]])
    trades.to_parquet(args.out / "trades.parquet", index=False)
    variants = pd.DataFrame({k: v for s in main_symbols for k, v in results[s][0].items()})
    variants = variants.fillna(0.0)
    variants.rename_axis("date").to_csv(args.out / "returns_variants.csv")
    rows = []
    for (symbol, rule, bar), t in trades.groupby(["symbol", "rule", "bar"], sort=False):
        series = results[symbol][0][f"{symbol}_{rule}_{bar}m"]
        years = len(series) / 252
        index = series.index.tz_localize(t["date"].dt.tz)
        gross = daily(t, index, "gross")
        row = {"symbol": symbol, "rule": rule, "bar": bar}
        row |= {"annual_gross": (1 + gross).prod() ** (1 / years) - 1}
        row |= summarize(series, samples=2000) | describe(t, years)
        for name, sign in (("long", 1), ("short", -1)):
            row[f"{name}_net_bps"] = t.loc[t["side"] == sign, "net"].mean() * 1e4
            row[f"{name}_gross_bps"] = t.loc[t["side"] == sign, "gross"].mean() * 1e4
        rows.append(row)
    pd.DataFrame(rows).to_csv(args.out / "summary.csv", index=False)

    events = pd.concat([e for r in results.values() for e in r[2]])
    tables = []
    for group, x in (
        ("SPY y QQQ", events[events["symbol"].isin(main_symbols)]),
        ("31 ETF", events),
    ):
        table = x.groupby(["rule", "state", "horizon"])[["date", "bps"]].apply(clustered)
        table["p_holm"] = holm(table["t"])
        tables.append(table.reset_index().assign(group=group))
    pd.concat(tables).to_csv(args.out / "signals.csv", index=False)


if __name__ == "__main__":
    main()
