"""Reglas fijas a partir del método de Oliver Vélez: velas elefante, velas con cola y apertura.

Vélez decide mirando el gráfico. Aquí cada idea visual se cambia por un umbral, así que esto
prueba una interpretación mecánica, no su criterio. Las fuentes están en `docs/velez.md`.

La señal nace en velas de `signal_minutes`, construidas con barras de 1 minuto. El stop se
vigila cada minuto: si el mínimo lo toca, se sale en la apertura del minuto siguiente.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .base import Strategy
from .momentum import OPEN_MINUTE

LAST_ENTRY_MINUTE = 15 * 60 + 30
OPENING_WINDOW = 20
TICK = 0.01

BODY_SHARE = 0.70
"""Cuerpo mínimo de una vela elefante, como parte de su rango: "sólida, casi sin mecha"."""
ELEPHANT_FACTOR = 1.3
"""Cuántas veces supera el cuerpo al mayor de las cinco velas anteriores de su color."""
TAIL_SHARE = 2 / 3
"""Cola mínima de una vela con cola, como parte de su rango."""
COMPARED = 5
NARROW = 2.0
"""Separación máxima entre las medias de 20 y 200 en estado estrecho, en rangos medios."""
FLAT = 1.0
"""Cambio máximo de cada media en diez velas para considerarla plana, en rangos medios."""
NEAR = 1.0
"""Distancia máxima a la media de 20 para considerar que la vela nace en ella."""

SETUPS = ("clearing", "elephant", "tail", "open")


def group_candles(bars: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """Agrupa barras de 1 minuto. `last` es la posición de la última barra de cada vela.

    `complete` es falso si falta el minuto final: entonces no se sabe a tiempo que ha cerrado.
    """
    day = bars.index.normalize()
    slot = (np.asarray(bars.index.hour * 60 + bars.index.minute) - OPEN_MINUTE) // minutes
    new = np.r_[True, (day[1:] != day[:-1]) | (slot[1:] != slot[:-1])]
    first = np.flatnonzero(new)
    last = np.r_[first[1:], len(bars)] - 1
    minute = np.asarray(bars.index.hour * 60 + bars.index.minute)[last] + 1
    return pd.DataFrame(
        {
            "open": bars["open"].to_numpy()[first],
            "high": np.maximum.reduceat(bars["high"].to_numpy(), first),
            "low": np.minimum.reduceat(bars["low"].to_numpy(), first),
            "close": bars["close"].to_numpy()[last],
            "last": last,
            "minute": minute,
            "complete": (minute - OPEN_MINUTE) % minutes == 0,
        },
        index=bars.index[first],
    )


def candle_signals(candles: pd.DataFrame) -> pd.DataFrame:
    """Formaciones al cierre de cada vela: 1 alcista, -1 bajista, 0 ninguna.

    Las medias y el tamaño habitual cruzan de una sesión a otra, como en un gráfico normal.
    """
    o, h, lo, c = (candles[k] for k in ("open", "high", "low", "close"))
    size, body = h - lo, (c - o).abs()
    color = np.sign(c - o)
    usual = size.rolling(20).mean().shift(1)
    fast, slow = c.rolling(20).mean(), c.rolling(200).mean()

    largest = pd.Series(np.nan, index=candles.index)
    for side in (1, -1):
        same = body[color == side]
        largest[same.index] = same.rolling(COMPARED).max().shift(1)
    solid = (body >= BODY_SHARE * size) & (body >= ELEPHANT_FACTOR * largest)
    elephant = color.where(solid, 0.0)
    # "Plus": quitándole un 20 % seguiría siendo elefante.
    plus = elephant.where(0.8 * body >= ELEPHANT_FACTOR * largest, 0.0)

    top = h.rolling(COMPARED).max().shift(1)
    floor = lo.rolling(COMPARED).min().shift(1)
    clears = ((color > 0) & (c > top) & (o <= top)) | ((color < 0) & (c < floor) & (o >= floor))

    # El estado se mide en la vela anterior: la propia elefante separa las medias.
    gap = (fast - slow).abs()
    flat = np.maximum(fast.diff(10).abs(), slow.diff(10).abs()) <= FLAT * usual
    narrow = ((gap <= NARROW * usual) & flat).shift(1, fill_value=False)
    above = (c > fast) & (c > slow)
    below = (c < fast) & (c < slow)
    beyond = above.astype(float) - below.astype(float)

    trend = np.sign(fast - slow).where(np.sign(fast.diff()) == np.sign(fast - slow), 0.0)
    trend = trend.where(trend == np.sign(c - fast), 0.0)
    ma = fast.shift(1)
    starts_near = (o - ma).abs() <= NEAR * usual

    lower, upper = np.minimum(o, c) - lo, h - np.maximum(o, c)
    shape = pd.Series(0.0, index=candles.index)
    big = size >= usual
    shape[(lower >= TAIL_SHARE * size) & big] = 1.0
    shape[(upper >= TAIL_SHARE * size) & big] = -1.0
    tip = lo.where(shape > 0, h)
    tail = shape.where((tip - ma).abs() <= NEAR * usual, 0.0)

    return pd.DataFrame(
        {
            "elephant": elephant,
            "elephant_plus": plus,
            "elephant_near": elephant.where((elephant == trend) & starts_near, 0.0),
            "clearing": elephant.where(clears & narrow & (elephant == beyond), 0.0),
            "any_tail": shape,
            "tail": tail.where(tail == trend, 0.0),
            "narrow": narrow,
            "zone_low": np.minimum(fast, slow),
            "zone_high": np.maximum(fast, slow),
        }
    )


class Velez(Strategy):
    """Compra o vende en corto según una formación, con stop y salida "vela a vela".

    - `clearing`: elefante que nace en estado estrecho y supera cinco velas o más.
      Stop al otro lado de las dos medias.
    - `elephant`: elefante a favor de la tendencia que nace junto a la media de 20.
      Stop al otro lado de la propia vela.
    - `tail`: vela con cola que rebota en la media de 20 a favor de la tendencia. Mismo stop.
    - `open`: tras un cierre anterior en estado estrecho, ruptura de la primera vela del día
      durante los primeros 20 minutos. Stop al otro lado de esa vela. Una operación al día.

    Salida: desde que dos velas cierran con ganancia, el stop sigue al mínimo de cada vela
    cerrada (al máximo en cortos). No abre desde las 15:30 y nunca duerme con posición.
    """

    def __init__(self, bar_minutes: int, setup: str, signal_minutes: int) -> None:
        super().__init__(bar_minutes)
        if bar_minutes != 1 or signal_minutes < 2 or 60 % signal_minutes or setup not in SETUPS:
            raise ValueError("parámetros no válidos: hacen falta barras de 1 minuto")
        self.setup, self.signal_minutes = setup, signal_minutes
        self.name = f"velez_{signal_minutes}m_{setup}"

    def targets(self, bars: pd.DataFrame) -> pd.Series:
        candles = group_candles(bars, self.signal_minutes)
        signals = candle_signals(candles)
        if self.setup == "open":
            entry, stop = self._opening(bars, candles, signals)
        else:
            entry, stop = self._pattern(bars, candles, signals)
        out = _follow(bars, candles, entry, stop)
        return pd.Series(out, index=bars.index, name="target")

    def _pattern(self, bars, candles, signals) -> tuple[np.ndarray, np.ndarray]:
        column = {"clearing": "clearing", "elephant": "elephant_near", "tail": "tail"}[self.setup]
        ok = candles["complete"] & (candles["minute"] < LAST_ENTRY_MINUTE)
        side = signals[column].where(ok, 0.0).to_numpy()
        source = signals if self.setup == "clearing" else candles
        low, high = ("zone_low", "zone_high") if self.setup == "clearing" else ("low", "high")
        level = np.where(side > 0, source[low] - TICK, source[high] + TICK)
        entry, stop = np.zeros(len(bars)), np.full(len(bars), np.nan)
        entry[candles["last"]] = side
        stop[candles["last"]] = level
        return entry, stop

    def _opening(self, bars, candles, signals) -> tuple[np.ndarray, np.ndarray]:
        first = candles["minute"] == OPEN_MINUTE + self.signal_minutes
        chosen = candles[first & candles["complete"] & signals["narrow"]]
        day = bars.index.normalize()
        rows = pd.DatetimeIndex(chosen.index.normalize()).get_indexer(day)
        known = rows >= 0
        high, low = np.full(len(bars), np.nan), np.full(len(bars), np.nan)
        high[known] = chosen["high"].to_numpy()[rows[known]]
        low[known] = chosen["low"].to_numpy()[rows[known]]
        minute, close = self.closing_minute(bars.index), bars["close"].to_numpy()
        window = (minute > OPEN_MINUTE + self.signal_minutes) & (
            minute <= OPEN_MINUTE + OPENING_WINDOW
        )
        side = np.where(window & (close > high), 1.0, np.where(window & (close < low), -1.0, 0.0))
        seen = pd.Series(np.abs(side)).groupby(np.asarray(day)).cumsum().to_numpy()
        side[seen > 1] = 0.0
        return side, np.where(side > 0, low - TICK, high + TICK)


def _follow(
    bars: pd.DataFrame, candles: pd.DataFrame, entry: np.ndarray, stop: np.ndarray
) -> np.ndarray:
    """Posición al cierre de cada minuto, dadas las entradas y su stop inicial."""
    day = bars.index.normalize()
    restart = np.r_[True, day[1:] != day[:-1]].tolist()
    high, low, close = (bars[k].tolist() for k in ("high", "low", "close"))
    ends = np.zeros(len(bars), bool)
    done = candles[candles["complete"]]
    ends[done["last"]] = True
    trail_low, trail_high = np.zeros(len(bars)), np.zeros(len(bars))
    trail_low[done["last"]], trail_high[done["last"]] = done["low"] - TICK, done["high"] + TICK
    ends, trail_low, trail_high = ends.tolist(), trail_low.tolist(), trail_high.tolist()
    entries, stops = entry.tolist(), stop.tolist()

    out = np.zeros(len(bars))
    side, level, paid, gains = 0.0, 0.0, 0.0, 0
    for i in range(len(bars)):
        if restart[i]:
            side = 0.0
        closed = 0.0
        if side and (low[i] <= level if side > 0 else high[i] >= level):
            closed, side = side, 0.0
        elif side and ends[i]:
            gains += (close[i] - paid) * side > 0
            if gains >= 2:
                level = max(level, trail_low[i]) if side > 0 else min(level, trail_high[i])
        if not side and entries[i] and entries[i] != closed:
            side, level, paid, gains = entries[i], stops[i], close[i], 0
        out[i] = side
    return out


def velez_variants(bar_minutes: int = 1) -> list[Strategy]:
    """Variantes fijadas ANTES de ver resultados. La primera es la principal."""
    return [
        Velez(bar_minutes, "clearing", 2),
        Velez(bar_minutes, "clearing", 5),
        Velez(bar_minutes, "elephant", 2),
        Velez(bar_minutes, "elephant", 5),
        Velez(bar_minutes, "tail", 2),
        Velez(bar_minutes, "tail", 5),
        Velez(bar_minutes, "open", 2),
    ]
