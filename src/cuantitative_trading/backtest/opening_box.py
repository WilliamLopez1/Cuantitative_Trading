"""Prueba la caja de apertura: el rango de los primeros minutos y operaciones cortas desde él.

    python -m cuantitative_trading.backtest.opening_box --bars DIR --out DIR

DIR contiene barras de 1 minuto, un archivo <SIMBOLO>.parquet por símbolo. Las sesiones
desde `--holdout-start` se descartan nada más leerlas: son para una única prueba final.

Simula órdenes de stop y de objetivo dentro de cada minuto, con supuestos prudentes:

1. La señal usa barras cerradas y la entrada a mercado ocurre en la apertura siguiente.
2. Si un mismo minuto toca el stop y el objetivo, cuenta como pérdida.
3. Una orden límite solo se ejecuta si el precio la supera en 1 centavo.
4. El stop paga medio spread y deslizamiento; si el precio abre más allá, sale a esa apertura.
5. Una operación al día como máximo, con todo el capital, sin apalancar y sin dormir con ella.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .costs import CostModel
from .run import buy_and_hold, common_sessions
from .stats import summarize

HOLDOUT_START = "2025-10-29"
TICK = 0.01
LAST_SIGNAL = 120
"""Minutos desde la apertura (11:30) a partir de los cuales no se aceptan señales."""
WAIT = 30
"""Minutos que se espera el regreso a la caja, en `retest` y `fade`."""
NO_COMMISSION = CostModel(commission_per_share=0.0, commission_min=0.0)


@dataclass(frozen=True)
class BoxRule:
    """Una forma de operar la caja.

    - `break`: compra cuando un minuto cierra sobre la caja (vende si cierra debajo).
      Stop al otro lado de la caja.
    - `retest`: tras ese cierre, espera con una orden límite a que el precio vuelva al borde.
      Mismo stop.
    - `fade`: si tras ese cierre otro minuto vuelve a cerrar dentro, opera hacia el centro de
      la caja. Stop en el extremo alcanzado fuera.
    - `candle`: sigue la dirección de la primera vela, sin esperar ruptura (Zarattini y Aziz).
      Stop al otro lado de la vela.
    """

    box: int
    entry: str
    target: float | None
    """Objetivo en veces el riesgo (distancia de la entrada al stop). None: hasta el cierre."""
    max_minutes: int | None = 60

    @property
    def name(self) -> str:
        if self.entry == "fade":
            goal = "mid"
        else:
            goal = "close" if self.target is None else f"t{self.target:g}"
        return f"box{self.box}_{self.entry}_{goal}"


RULES = [
    BoxRule(15, "break", 0.5),
    BoxRule(5, "break", 0.5),
    BoxRule(30, "break", 0.5),
    BoxRule(15, "break", 1.0),
    BoxRule(15, "break", 2.0),
    BoxRule(15, "retest", 1.0),
    BoxRule(15, "fade", None),
    BoxRule(5, "candle", None, None),
]
"""Fijadas ANTES de ver resultados. La primera es la principal."""

ILLUSTRATION = [BoxRule(15, "break", 0.25), BoxRule(15, "break", 0.1)]
"""Añadidas DESPUÉS de ver resultados: enseñan que un objetivo muy cercano sube el acierto."""


@dataclass(frozen=True)
class Session:
    minute: np.ndarray
    """Minutos desde las 09:30 en que empieza cada barra."""
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray


def sessions(bars: pd.DataFrame) -> list[tuple[pd.Timestamp, Session]]:
    day = bars.index.normalize()
    cuts = np.r_[0, np.flatnonzero(day[1:] != day[:-1]) + 1, len(bars)]
    minute = np.asarray(bars.index.hour * 60 + bars.index.minute) - 570
    columns = [bars[k].to_numpy(float) for k in ("open", "high", "low", "close")]
    return [
        (day[a], Session(minute[a:b], *(c[a:b] for c in columns)))
        for a, b in zip(cuts[:-1], cuts[1:], strict=True)
    ]


def find_entry(s: Session, rule: BoxRule) -> dict | None:
    """Entrada del día: posición, lado, precio, stop, objetivo y si fue con orden límite."""
    n = int(np.searchsorted(s.minute, rule.box))
    # Hacen falta la primera y la última barra de la caja, y alguna después.
    if n == 0 or s.minute[0] != 0 or s.minute[n - 1] != rule.box - 1 or n >= len(s.minute):
        return None
    top, floor = s.high[:n].max(), s.low[:n].min()

    if rule.entry == "candle":
        side = float(np.sign(s.close[n - 1] - s.open[0]))
        return _order(s, n, side, floor if side > 0 else top, rule) if side else None

    after = np.arange(n, len(s.minute))
    outside = after[(s.close[n:] > top) | (s.close[n:] < floor)]
    if not len(outside) or s.minute[outside[0]] >= LAST_SIGNAL:
        return None
    at = int(outside[0])
    side = 1.0 if s.close[at] > top else -1.0
    edge, stop = (top, floor) if side > 0 else (floor, top)
    if rule.entry == "break":
        return _order(s, at + 1, side, stop, rule)

    wait = np.arange(at + 1, np.searchsorted(s.minute, s.minute[at] + 1 + WAIT))
    if rule.entry == "retest":
        touched = s.low[wait] <= edge - TICK if side > 0 else s.high[wait] >= edge + TICK
        if not touched.any():
            return None
        i = int(wait[touched][0])
        # Si abre ya al otro lado del borde, la orden límite se ejecuta a esa apertura mejor.
        price = min(edge, s.open[i]) if side > 0 else max(edge, s.open[i])
        return _order(s, i, side, stop, rule, price)

    back = (s.close[wait] <= top) & (s.close[wait] >= floor)
    if not back.any():
        return None
    i = int(wait[back][0])
    span = slice(at, i + 1)
    extreme = s.high[span].max() + TICK if side > 0 else s.low[span].min() - TICK
    return _order(s, i + 1, -side, extreme, rule, goal=(top + floor) / 2)


def _order(s, i, side, stop, rule, limit=None, goal=None) -> dict | None:
    if i >= len(s.minute):
        return None
    price = s.open[i] if limit is None else limit
    risk = (price - stop) * side
    if goal is None and rule.target is not None:
        goal = price + side * rule.target * risk
    if risk <= 0 or (goal is not None and (goal - price) * side <= 0):
        return None
    return {
        "at": i,
        "side": side,
        "entry": price,
        "stop": stop,
        "goal": goal,
        "limit": limit is not None,
    }


def find_exit(s: Session, order: dict, max_minutes: int | None) -> tuple[int, float, str]:
    """Posición, precio y motivo de la salida: stop, target, time o close."""
    side, stop, goal, start = order["side"], order["stop"], order["goal"], order["at"]
    last = len(s.minute)
    if max_minutes is not None:
        last = int(np.searchsorted(s.minute, s.minute[start] + max_minutes))
    worst, best = (s.low, s.high) if side > 0 else (s.high, s.low)
    span = slice(start, last)
    stopped = np.flatnonzero((worst[span] - stop) * side <= 0)
    first_stop = start + stopped[0] if len(stopped) else last
    first_goal = last
    if goal is not None:
        hit = (best[span] - goal) * side >= TICK - 1e-9
        if order["limit"]:
            hit[:1] = False  # no se sabe si el máximo llegó antes o después de la entrada
        reached = np.flatnonzero(hit)
        first_goal = start + reached[0] if len(reached) else last
    if first_stop < last and first_stop <= first_goal:
        gap = first_stop > start and (s.open[first_stop] - stop) * side < 0
        return int(first_stop), float(s.open[first_stop] if gap else stop), "stop"
    if first_goal < last:
        return int(first_goal), float(goal), "target"
    if last < len(s.minute):
        return last, float(s.open[last]), "time"
    return last - 1, float(s.close[-1]), "close"


def cost_fraction(entry: float, exit_: float, side: float, limits: tuple[bool, bool], c: CostModel):
    """Costo de ida y vuelta como parte del capital. Una orden límite no paga spread."""
    total = 0.0
    for price, limit, sells in ((entry, limits[0], side < 0), (exit_, limits[1], side > 0)):
        order = c.order(-1 if sells else 1, price)
        total += order.commission + order.regulatory
        total += 0.0 if limit else order.spread + order.slippage
    return total / entry


def trades(days: list[tuple[pd.Timestamp, Session]], rule: BoxRule, costs: CostModel):
    """Una fila por operación. `mirror_*` es la misma entrada en la dirección contraria."""
    rows = []
    for day, s in days:
        order = find_entry(s, rule)
        if order is None:
            continue
        row = {"date": day, "side": order["side"], "entry": order["entry"]}
        row["risk"] = abs(order["entry"] - order["stop"]) / order["entry"]
        flipped = order | {"side": -order["side"], "stop": 2 * order["entry"] - order["stop"]}
        if order["goal"] is not None:
            flipped["goal"] = 2 * order["entry"] - order["goal"]
        for prefix, o in (("", order), ("mirror_", flipped)):
            end, price, why = find_exit(s, o, rule.max_minutes)
            gross = o["side"] * (price / o["entry"] - 1)
            cost = cost_fraction(o["entry"], price, o["side"], (o["limit"], why == "target"), costs)
            row |= {f"{prefix}gross": gross, f"{prefix}cost": cost, f"{prefix}net": gross - cost}
            if not prefix:
                row |= {"reason": why, "minutes": int(s.minute[end] - s.minute[o["at"]])}
        rows.append(row)
    return pd.DataFrame(rows)


def describe(t: pd.DataFrame, years: float) -> dict[str, float]:
    """Acierto y tamaño de ganancias y pérdidas. Los importes son parte del capital."""
    if t.empty:
        return {"trades": 0}
    net, wins = t["net"], t["net"] > 0
    gain, loss = net[wins].mean(), -net[~wins].mean()
    return {
        "trades": len(t),
        "trades_per_year": len(t) / years,
        "win_rate": wins.mean(),
        "break_even_win_rate": loss / (gain + loss),
        "coin_flip_win_rate": (wins.mean() + (t["mirror_net"] > 0).mean()) / 2,
        "average_win": gain,
        "average_loss": loss,
        "mean_net": net.mean(),
        "mean_net_se": net.std(ddof=1) / np.sqrt(len(t)),
        "mean_gross": t["gross"].mean(),
        "mean_cost": t["cost"].mean(),
        "mean_net_r": (net / t["risk"]).mean(),
        "median_minutes": t["minutes"].median(),
        **{f"exit_{k}": (t["reason"] == k).mean() for k in ("stop", "target", "time", "close")},
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--symbols", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--holdout-start", default=HOLDOUT_START, help="AAAA-MM-DD")
    args = parser.parse_args(argv)

    paths = {s: args.bars / f"{s}.parquet" for s in args.symbols}
    loaded = {}
    for symbol, path in paths.items():
        bars = pd.read_parquet(path)
        loaded[symbol] = bars[bars.index < pd.Timestamp(args.holdout_start, tz=bars.index.tz)]
    data, dropped = common_sessions(loaded)
    columns, references, summary, details = {}, {}, [], []
    for symbol, bars in data.items():
        days = sessions(bars)
        index = pd.DatetimeIndex([d for d, _ in days])
        years = len(index) / 252
        held = buy_and_hold(bars, NO_COMMISSION, 100_000.0)
        references[f"{symbol}_buy_and_hold"] = held.set_axis(index)
        for rule in RULES + ILLUSTRATION:
            every = trades(days, rule, NO_COMMISSION)
            details.append(every.assign(symbol=symbol, rule=rule.name))
            # Con 1000 USD no se puede vender en corto: `long` conserva solo las compras.
            for suffix, t in (("both", every), ("long", every[every["side"] > 0])):
                name = f"{symbol}_{rule.name}_{suffix}"
                daily = t.set_index("date")["net"].reindex(index, fill_value=0.0)
                columns[name] = daily
                gross = t.set_index("date")["gross"].reindex(index, fill_value=0.0)
                growth = (1 + gross).prod() ** (1 / years) - 1
                row = {"symbol": symbol, "rule": rule.name, "sides": suffix, "variant": name}
                row |= summarize(daily) | {"annual_return_gross": growth}
                summary.append(row | describe(t, years))

    table = pd.DataFrame(summary)
    args.out.mkdir(parents=True, exist_ok=True)
    for frame, file in ((columns, "returns_variants"), (references, "returns_reference")):
        out = pd.DataFrame(frame)
        out.index = out.index.strftime("%Y-%m-%d")
        out.rename_axis("date").to_csv(args.out / f"{file}.csv")
    table.to_csv(args.out / "summary.csv", index=False)
    pd.concat(details).to_csv(args.out / "trades.csv", index=False)
    manifest = {
        "bars": {
            s: {"file": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            for s, p in paths.items()
        },
        "holdout_start": args.holdout_start,
        "sessions_dropped_not_shared": dropped,
        "variants_tested": len(columns),
        "costs": asdict(NO_COMMISSION),
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    shown = ["variant", "trades", "win_rate", "coin_flip_win_rate", "break_even_win_rate"]
    shown += ["average_win", "average_loss", "mean_gross", "mean_cost", "annual_return_gross"]
    shown += ["annual_return", "sharpe", "max_drawdown"]
    print(table[shown].round(5).to_string(index=False))


if __name__ == "__main__":
    main()
