"""Reproduce el script de TradingView "Velez · apertura y tendencia (5 min)" de William.

    python -m cuantitative_trading.backtest.velez_script --bars DIR --out DIR

DIR contiene barras de 1 minuto. Las reglas y sus números son los del script, sin optimizar.
Cambia solo la forma de ejecutar:

- `tradingview`: como el probador de TradingView. Recorre cada vela de 5 minutos suponiendo
  apertura, extremo más cercano, otro extremo y cierre. Costos del script.
- `real`: las mismas órdenes contra las barras de 1 minuto, con medio spread, 0,5 puntos
  básicos de deslizamiento y tasas de venta, además de la comisión del script.

Las señales se calculan al cierre de cada vela de 5 minutos y sus órdenes rigen en la siguiente.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from ..strategies.velez import group_candles
from .costs import CostModel
from .darvas import HOLDOUT_START
from .run import buy_and_hold, common_sessions
from .stats import summarize

TICK = 0.01
WINDOWS = {"5.000 velas": 5_000, "10.000 velas": 10_000, "20.000 velas": 20_000}
"""Historial de 5 minutos que muestra TradingView según el plan."""


@dataclass(frozen=True)
class Setup:
    """Entradas del script (los `input`) y supuestos de ejecución."""

    name: str
    opening: bool = True
    pullback: bool = True
    short: bool = True
    risk: float = 0.01
    leverage: float = 4.0
    max_trades: int = 3
    capital: float = 25_000.0
    fractional: bool = False
    commission: float = 0.0045
    slip_usd: float = 0.005
    slip_bps: float = 0.5
    sell_fees: bool = True
    minute_path: bool = True

    def fill(self, price: float, side: int) -> float:
        return price + side * (self.slip_usd + price * self.slip_bps / 1e4)

    def fees(self, quantity: float, price: float, side: int) -> float:
        total = quantity * self.commission
        if side < 0 and self.sell_fees:
            model = CostModel()
            total += quantity * price * model.sec_fee_per_million / 1e6
            total += min(quantity * model.taf_per_share, model.taf_max)
        return total


def variants() -> list[Setup]:
    """La primera es el script tal cual, ejecutado de verdad.

    Todas se fijaron ANTES de ver resultados salvo la última, añadida porque la apertura fue
    la única parte que ganó en QQQ.
    """
    script = Setup("script")
    small = {"capital": 1_000.0, "leverage": 1.0, "short": False, "fractional": True}
    return [
        script,
        replace(script, name="script_sin_apalancar", leverage=1.0),
        replace(script, name="solo_apertura", pullback=False),
        replace(script, name="solo_retroceso", opening=False),
        replace(script, name="posible_con_1000", commission=0.0, **small),
        replace(script, name="apertura_con_1000", commission=0.0, pullback=False, **small),
    ]


def as_tradingview(setup: Setup) -> Setup:
    """El mismo caso con los costos y el recorrido de precios del probador de TradingView."""
    return replace(
        setup,
        name=f"{setup.name}_tradingview",
        slip_usd=TICK,
        slip_bps=0.0,
        sell_fees=False,
        minute_path=False,
    )


def signals(candles: pd.DataFrame) -> pd.DataFrame:
    """Indicadores y condiciones del script al cierre de cada vela de 5 minutos."""
    o, h, lo, c = (candles[k] for k in ("open", "high", "low", "close"))
    fast, slow = c.rolling(20).mean(), c.rolling(200).mean()
    span = h - lo
    usual = span.rolling(20).mean().shift(1)
    previous = c.shift(1)
    true_range = np.maximum(span, np.maximum((h - previous).abs(), (lo - previous).abs()))
    true_range.iloc[0] = span.iloc[0]
    # ta.atr: media de Wilder que arranca con la media simple de los 14 primeros valores.
    seeded = true_range.copy()
    seeded.iloc[:13] = np.nan
    seeded.iloc[13] = true_range.iloc[:14].mean()
    atr = seeded.ewm(alpha=1 / 14, adjust=False).mean()

    big = span >= 2 * usual
    bull = big & (c > o) & (c - o >= 0.7 * span) & (c >= h - 0.25 * span)
    bear = big & (c < o) & (o - c >= 0.7 * span) & (c <= lo + 0.25 * span)
    lower_highs, higher_lows = _run(h < h.shift(1)), _run(lo > lo.shift(1))
    start = candles["start"]
    opening = start < 600
    pullback = (start >= 600) & (candles["minute"] <= 930)
    up = (fast > slow) & (fast > fast.shift(3))
    down = (fast < slow) & (fast < fast.shift(3))
    return pd.DataFrame(
        {
            "fast": fast,
            "open_long": opening & bull & (c > slow),
            "open_short": opening & bear & (c < slow),
            "pull_long": pullback & up & (lower_highs >= 3) & (lo <= fast + 0.2 * atr) & (c > slow),
            "pull_short": pullback
            & down
            & (higher_lows >= 3)
            & (h >= fast - 0.2 * atr)
            & (c < slow),
            "pull_low": _extreme(lo.to_numpy(), lower_highs, np.min),
            "pull_high": _extreme(h.to_numpy(), higher_lows, np.max),
        }
    )


def _run(condition: pd.Series) -> np.ndarray:
    """Cuántas velas seguidas, contando la actual, cumplen la condición."""
    index = np.arange(len(condition))
    last_false = np.maximum.accumulate(np.where(condition, -1, index))
    return index - last_false


def _extreme(values: np.ndarray, run: np.ndarray, pick) -> np.ndarray:
    """Extremo de las últimas `run + 1` velas, con un máximo de 15."""
    out = values.copy()
    for i in np.flatnonzero(run):
        out[i] = pick(values[max(0, i - min(run[i] + 1, 15) + 1) : i + 1])
    return out


def simulate(bars: pd.DataFrame, setup: Setup) -> tuple[pd.Series, pd.DataFrame]:
    """Rendimiento diario neto y lista de operaciones."""
    candles = group_candles(bars, 5)
    candles["start"] = (candles["minute"] - 1 - 570) // 5 * 5 + 570
    s = signals(candles)
    day = candles.index.normalize()
    first = np.r_[True, day[1:] != day[:-1]]
    last = np.r_[first[1:], True]
    grid = candles[["open", "high", "low", "close"]].to_numpy()
    minutes = bars[["open", "high", "low", "close"]].to_numpy()
    ends = candles["last"].to_numpy() + 1
    begins = np.r_[0, ends[:-1]]
    ol, os_, pl, ps = (
        s[k].to_numpy() for k in ("open_long", "open_short", "pull_long", "pull_short")
    )
    fast, pull_low, pull_high = (s[k].to_numpy() for k in ("fast", "pull_low", "pull_high"))

    equity = setup.capital
    side = 0
    order = None  # (tipo, lado, disparo, stop, cantidad)
    exit_at_open = False
    count, used, secured = 0, False, False
    quantity = entry = stop = risk = paid = 0.0
    kind, opened = "", None
    trades: list[tuple] = []
    daily: list[float] = []
    day_start = equity

    def close_trade(price: float, when, why: str) -> None:
        nonlocal equity, side, exit_at_open
        sold = setup.fill(price, -side)
        cost = paid + setup.fees(quantity, sold, -side)
        gross = side * quantity * (sold - entry)
        net = gross - cost
        equity += net
        trades.append(
            (opened, when, kind, side, quantity, entry, sold, risk, net, net / (quantity * risk))
            + (net / (equity - net), why)
        )
        side, exit_at_open = 0, False

    for i in range(len(grid)):
        when = candles.index[i]
        if first[i]:
            count, used, day_start = 0, False, equity
        before = side
        traded = len(trades)
        if side or order:
            path = minutes[begins[i] : ends[i]] if setup.minute_path else grid[i : i + 1]
            for o, h, lo, c in path:
                points = (o, h, lo, c) if h - o < o - lo else (o, lo, h, c)
                at = o
                for k, target in enumerate(points):
                    if k == 0 and side and exit_at_open:
                        close_trade(o, when, "media 20")
                    if order and not side:
                        _, way, trigger, level, size = order
                        if (target - trigger) * way >= 0:
                            price = at if (at - trigger) * way >= 0 else trigger
                            kind, side, stop, quantity = order[0], way, level, size
                            risk, opened, secured = abs(trigger - level), when, False
                            entry = setup.fill(price, way)
                            paid = setup.fees(quantity, entry, way)
                            order = None
                            at = price
                    if side and (target - stop) * side <= 0:
                        price = at if (at - stop) * side <= 0 else stop
                        close_trade(price, when, "entrada" if secured else "stop")
                    at = target
        o, h, lo, c = grid[i]
        if side and not before or not before and len(trades) > traded:
            count += 1
            used |= kind == "apertura"
        order = None
        if side:
            if not secured and (h >= entry + risk if side > 0 else lo <= entry - risk):
                stop, secured = entry, True
            if secured and (c - fast[i]) * side < 0:
                exit_at_open = True
            if last[i]:
                close_trade(c, when, "cierre")
        elif count < setup.max_trades and not last[i]:
            if setup.opening and ol[i] and not used:
                order = ("apertura", 1, h + TICK, lo - TICK)
            elif setup.opening and setup.short and os_[i] and not used:
                order = ("apertura", -1, lo - TICK, h + TICK)
            elif setup.pullback and pl[i]:
                order = ("retroceso", 1, h + TICK, pull_low[i] - TICK)
            elif setup.pullback and setup.short and ps[i]:
                order = ("retroceso", -1, lo - TICK, pull_high[i] + TICK)
            if order:
                distance = abs(order[2] - order[3])
                size = min(
                    equity * setup.risk / distance, equity * setup.leverage * 0.95 / order[2]
                )
                size = size if setup.fractional else math.floor(size)
                order = (*order, size) if distance >= 0.05 and size > 0 else None
        if last[i]:
            daily.append(equity / day_start - 1)
    index = pd.DatetimeIndex(day[last]).tz_localize(None)
    index.name = "date"
    columns = ["opened", "closed", "setup", "side", "shares", "entry", "exit", "risk", "net"]
    return (
        pd.Series(daily, index=index, name=setup.name),
        pd.DataFrame(trades, columns=[*columns, "r", "return", "why"]),
    )


def describe(trades: pd.DataFrame) -> dict[str, float]:
    """Aciertos, promedios y factor de beneficio, con un intervalo del 95 % para el R medio."""
    if trades.empty:
        return {"trades": 0}
    net, r = trades["net"], trades["r"]
    wins = net > 0
    error = 1.96 * r.std(ddof=1) / np.sqrt(len(r)) if len(r) > 1 else np.nan
    return {
        "trades": len(trades),
        "win_rate": wins.mean(),
        "average_win_r": r[wins].mean(),
        "average_loss_r": r[~wins].mean(),
        "mean_r": r.mean(),
        "mean_r_low": r.mean() - error,
        "mean_r_high": r.mean() + error,
        "average_win_pct": trades.loc[wins, "return"].mean(),
        "average_loss_pct": trades.loc[~wins, "return"].mean(),
        "profit_factor": net[wins].sum() / -net[~wins].sum() if (~wins).any() else np.nan,
    }


def window_luck(returns: pd.Series, candles_per_day: int = 78) -> list[dict[str, float]]:
    """Qué se habría visto en TradingView al abrir el gráfico cualquier día del periodo."""
    growth = np.log1p(returns.to_numpy())
    total = np.r_[0.0, np.cumsum(growth)]
    rows = []
    for label, candles in WINDOWS.items():
        sessions = candles // candles_per_day
        seen = np.expm1(total[sessions:] - total[:-sessions])
        rows.append(
            {
                "history": label,
                "sessions": sessions,
                "share_positive": (seen > 0).mean(),
                "share_above_5pct": (seen > 0.05).mean(),
                "best": seen.max(),
                "median": np.median(seen),
                "worst": seen.min(),
            }
        )
    return rows


def evaluate(symbol: str, bars: pd.DataFrame, setup: Setup):
    """Un caso: rendimientos, operaciones, resumen y desglose por formación y lado."""
    returns, trades = simulate(bars, setup)
    free = replace(setup, commission=0.0, slip_usd=0.0, slip_bps=0.0, sell_fees=False)
    gross, _ = simulate(bars, free)
    summary = {"symbol": symbol, "case": setup.name, **summarize(returns), **describe(trades)}
    summary["annual_return_no_costs"] = (1 + gross).prod() ** (252 / len(gross)) - 1
    parts = [
        {"symbol": symbol, "case": setup.name, "setup": k, "side": s, **describe(group)}
        for (k, s), group in trades.groupby(["setup", "side"])
    ]
    windows = [{"symbol": symbol, "case": setup.name, **row} for row in window_luck(returns)]
    trades.insert(0, "case", setup.name)
    trades.insert(0, "symbol", symbol)
    return returns.rename(f"{symbol}_{setup.name}"), trades, summary, parts, windows


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--symbols", nargs="+", default=["QQQ", "SPY"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--holdout-start", default=HOLDOUT_START, help="AAAA-MM-DD")
    args = parser.parse_args(argv)
    paths = {s: args.bars / f"{s}.parquet" for s in args.symbols}
    loaded = {}
    for symbol, path in paths.items():
        bars = pd.read_parquet(path)
        loaded[symbol] = bars[bars.index < pd.Timestamp(args.holdout_start, tz=bars.index.tz)]
    data, dropped = common_sessions(loaded)
    counted = variants()
    cases = [*counted, as_tradingview(counted[0])]
    with ProcessPoolExecutor() as pool:
        jobs = [pool.submit(evaluate, s, b, case) for s, b in data.items() for case in cases]
        results = [job.result() for job in jobs]
    returns = pd.concat([r[0] for r in results], axis=1)
    emulated = [c for c in returns if c.endswith("_tradingview")]
    hold = {f"{s}_buy_and_hold": buy_and_hold(b, CostModel(), 100_000.0) for s, b in data.items()}
    summary = pd.DataFrame([r[2] for r in results])

    args.out.mkdir(parents=True, exist_ok=True)
    returns.drop(columns=emulated).to_csv(args.out / "returns_variants.csv")
    pd.concat([returns[emulated], pd.DataFrame(hold)], axis=1).to_csv(
        args.out / "returns_reference.csv"
    )
    pd.concat([r[1] for r in results]).to_csv(args.out / "trades.csv", index=False)
    summary.to_csv(args.out / "summary.csv", index=False)
    pd.DataFrame([p for r in results for p in r[3]]).to_csv(args.out / "setups.csv", index=False)
    pd.DataFrame([w for r in results for w in r[4]]).to_csv(args.out / "windows.csv", index=False)
    manifest = {
        "bars": {
            s: {"file": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            for s, p in paths.items()
        },
        "holdout_start": args.holdout_start,
        "first_session": str(returns.index[0].date()),
        "last_session": str(returns.index[-1].date()),
        "sessions_dropped_not_shared": dropped,
        "variants_tested": returns.shape[1] - len(emulated),
        "cases": [asdict(case) for case in cases],
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )
    shown = ["symbol", "case", "annual_return", "annual_return_no_costs", "max_drawdown"]
    shown += ["sharpe", "trades", "win_rate", "average_win_r", "average_loss_r", "mean_r"]
    print(summary[[*shown, "profit_factor"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
