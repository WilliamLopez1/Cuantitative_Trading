"""Caja de Darvas: compra cuando el precio sale por arriba de una pausa tras un máximo.

Construcción de la caja, con `confirm` = 3 en la regla original:

1. Techo: un máximo nuevo seguido de `confirm` barras que no lo alcanzan.
2. Suelo: el mínimo desde ese techo, seguido de `confirm` barras que no lo tocan.
3. Entrada: con la caja completa, una barra cierra por encima del techo.
4. Salida: una barra cierra por debajo del suelo. Cada caja nueva que se completa más
   arriba sube ese nivel, que nunca baja.

La ruptura se mide con el cierre: un máximo que supera el techo sin cerrar por encima no
cuenta. Si el precio cierra por debajo de una caja sin haber entrado, la caja se descarta.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.calendar import sessions
from .base import Strategy

LAST_ENTRY_MINUTE = 15 * 60 + 30


def box_positions(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    reference: np.ndarray,
    confirm: int,
    can_enter: np.ndarray,
    restart: np.ndarray,
) -> np.ndarray:
    """Posición (0 o 1) al cierre de cada barra.

    `reference` es el máximo anterior que hay que superar para empezar una caja (NaN: no
    se empieza). Donde `restart` es cierto se olvidan la caja y la posición.
    """
    out = np.zeros(len(close))
    top = bottom = stop = None  # stop: suelo vigente; None si no hay posición
    after_top = after_bottom = 0
    for i in range(len(close)):
        if restart[i]:
            top = stop = None
        if stop is not None and close[i] < stop:
            top = stop = None
            continue
        complete = top is not None and min(after_top, after_bottom) >= confirm
        if complete and close[i] <= top:
            if close[i] < bottom:
                top = None
        elif complete or (high[i] > reference[i] if top is None else high[i] >= top):
            if complete and stop is None and can_enter[i]:
                stop = bottom
            top, bottom, after_top, after_bottom = high[i], low[i], 0, 0
        elif top is not None:
            after_top += 1
            after_bottom += 1
            if low[i] <= bottom:
                bottom, after_bottom = low[i], 0
            if stop is not None and min(after_top, after_bottom) >= confirm:
                stop = max(stop, bottom)
        out[i] = stop is not None
    return out


class DarvasIntraday(Strategy):
    """Cajas dentro de la sesión; cada día se empieza de cero.

    La caja nace en un máximo que supera los de la sesión anterior y los de hoy. No abre
    posiciones desde las 15:30. Con `short` opera además la regla simétrica a la baja. Con
    `volume` exige que la barra de ruptura supere el volumen medio a esa misma hora de las
    14 sesiones anteriores.
    """

    volume_sessions = 14

    def __init__(
        self, bar_minutes: int, confirm: int = 3, short: bool = False, volume: bool = False
    ) -> None:
        super().__init__(bar_minutes)
        if confirm < 1:
            raise ValueError("confirm debe ser >= 1")
        self.confirm, self.short, self.volume = confirm, short, volume
        self.name = f"darvas_c{confirm}_{'longshort' if short else 'long'}{'_vol' * volume}"

    def targets(self, bars: pd.DataFrame) -> pd.Series:
        day = bars.index.normalize()
        minute = self.closing_minute(bars.index)
        can_enter = minute < LAST_ENTRY_MINUTE
        if self.volume:
            can_enter = can_enter & (bars["volume"].to_numpy() > self._usual_volume(bars, day))
        restart = np.r_[True, day[1:] != day[:-1]]
        high, low, close = (bars[c] for c in ("high", "low", "close"))
        out = self._side(high, low, close, day, can_enter, restart)
        if self.short:  # con los precios cambiados de signo, un mínimo es un máximo
            out = out - self._side(-low, -high, -close, day, can_enter, restart)
        return pd.Series(out + 0.0, index=bars.index, name="target")

    def _side(self, high, low, close, day, can_enter, restart) -> np.ndarray:
        yesterday = high.groupby(day).max().shift(1).reindex(day).to_numpy()
        today = high.groupby(day).cummax().groupby(day).shift(1).to_numpy()
        # fmax ignora el NaN de la primera barra del día; sin sesión anterior no se opera.
        reference = np.where(np.isnan(yesterday), np.nan, np.fmax(yesterday, today))
        return box_positions(
            high.to_numpy(),
            low.to_numpy(),
            close.to_numpy(),
            reference,
            self.confirm,
            can_enter,
            restart,
        )

    def _usual_volume(self, bars: pd.DataFrame, day: pd.DatetimeIndex) -> np.ndarray:
        minute = self.closing_minute(bars.index)
        table = pd.DataFrame(
            {"day": day, "minute": minute, "volume": bars["volume"].to_numpy()}
        ).pivot(index="day", columns="minute", values="volume")
        needed = int(np.ceil(0.8 * self.volume_sessions))
        usual = table.rolling(self.volume_sessions, min_periods=needed).mean().shift(1)
        return usual.to_numpy()[usual.index.get_indexer(day), usual.columns.get_indexer(minute)]


def daily_bars(bars: pd.DataFrame) -> pd.DataFrame:
    """Barras diarias a partir de las intradía; índice con la fecha de sesión, sin zona."""
    grouped = bars.groupby(bars.index.normalize().tz_localize(None))
    out = grouped.agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )
    out.index.name = "date"
    return out


class DarvasSwing:
    """Regla original, que mantiene la posición durante días o semanas. Solo compra.

    Trabaja sobre barras diarias (`daily_bars`). `lookback` es cuántas barras debe superar
    el máximo que inicia la caja: 252 días o 52 semanas son un año. Con `volume` exige que
    la barra de ruptura supere el volumen medio de las 50 anteriores. Con `weekly` las
    cajas se forman con semanas y solo se decide en la última sesión de cada una.
    """

    volume_bars = 50

    def __init__(
        self, lookback: int = 252, confirm: int = 3, volume: bool = False, weekly: bool = False
    ) -> None:
        if lookback < 2 or confirm < 1:
            raise ValueError("parámetros no válidos")
        self.lookback, self.confirm = lookback, confirm
        self.volume, self.weekly = volume, weekly
        unit = "w" if weekly else "d"
        self.name = f"darvas_{lookback}{unit}_c{confirm}{'_vol' * volume}"

    def targets(self, days: pd.DataFrame) -> pd.Series:
        """Exposición (0 o 1) decidida al cierre de cada sesión."""
        if not self.weekly:
            return self._positions(days)
        week = days.index.to_period("W-SUN")
        weeks = days.groupby(week).agg(
            {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
        )
        decided = pd.Series(self._positions(weeks).reindex(week).to_numpy(), index=days.index)
        return decided.where(_ends_week(days.index)).ffill().fillna(0.0).rename("target")

    def _positions(self, bars: pd.DataFrame) -> pd.Series:
        can_enter = np.ones(len(bars), dtype=bool)
        if self.volume:
            usual = bars["volume"].rolling(self.volume_bars).mean().shift(1)
            can_enter = (bars["volume"] > usual).to_numpy()
        out = box_positions(
            bars["high"].to_numpy(),
            bars["low"].to_numpy(),
            bars["close"].to_numpy(),
            bars["high"].rolling(self.lookback).max().shift(1).to_numpy(),
            self.confirm,
            can_enter,
            np.zeros(len(bars), dtype=bool),
        )
        return pd.Series(out, index=bars.index, name="target")


def _ends_week(days: pd.DatetimeIndex) -> np.ndarray:
    """Si es la última sesión de su semana, según el calendario, que se conoce de antemano."""
    known = sessions(days[0], days[-1] + pd.Timedelta(days=14)).index
    following = known[known.searchsorted(days, side="right")]
    return np.asarray(following.to_period("W-SUN") != days.to_period("W-SUN"))


def intraday_variants(bar_minutes: int) -> list[Strategy]:
    """Variantes fijadas ANTES de ver resultados. La primera es la principal."""
    return [
        DarvasIntraday(bar_minutes),
        DarvasIntraday(bar_minutes, volume=True),
        DarvasIntraday(bar_minutes, short=True),
        DarvasIntraday(bar_minutes, confirm=6),
    ]


def swing_variants() -> list[DarvasSwing]:
    """Variantes fijadas ANTES de ver resultados. La primera es la principal."""
    return [
        DarvasSwing(),
        DarvasSwing(volume=True),
        DarvasSwing(lookback=63),
        DarvasSwing(lookback=52, weekly=True),
    ]
