"""Reversión a la media intradía, con parámetros fijados antes de ver resultados."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .base import Strategy

OPEN_MINUTE = 9 * 60 + 30
LAST_ENTRY_MINUTE = 15 * 60


class SessionMeanReversion(Strategy):
    """Apuesta a que el precio vuelve a la media de la sesión.

    La media es el promedio del precio típico desde la apertura, sin ponderar por
    volumen porque el de Yahoo no es fiable. La distancia a esa media se mide en
    desviaciones habituales a la misma hora, según las `lookback` sesiones anteriores.

    Vende en corto si el precio está `entry` desviaciones por encima y compra si está
    por debajo. Sale al tocar la media. Con `stop`, también sale si la distancia llega a
    ese valor, y no vuelve a operar ese día. No abre posiciones desde las 15:00.
    """

    def __init__(
        self,
        bar_minutes: int,
        lookback: int = 14,
        entry: float = 1.5,
        stop: float | None = 3.0,
    ) -> None:
        super().__init__(bar_minutes)
        if lookback < 2 or not entry > 0 or (stop is not None and not stop > entry):
            raise ValueError("parámetros no válidos")
        self.lookback, self.entry, self.stop = lookback, entry, stop
        self.name = f"reversion_L{lookback}_z{entry:g}_{f'stop{stop:g}' if stop else 'nostop'}"

    def distance(self, bars: pd.DataFrame) -> pd.Series:
        """Distancia a la media de la sesión, en desviaciones. NaN sin historia."""
        day = bars.index.normalize()
        minute = self.closing_minute(bars.index)
        typical = (bars["high"] + bars["low"] + bars["close"]) / 3
        gap = bars["close"] / typical.groupby(day).expanding().mean().to_numpy() - 1
        table = pd.DataFrame({"day": day, "minute": minute, "sq": gap.to_numpy() ** 2}).pivot(
            index="day", columns="minute", values="sq"
        )
        # shift(1): la escala de hoy solo usa sesiones anteriores.
        needed = int(np.ceil(0.8 * self.lookback))
        scale = np.sqrt(table.rolling(self.lookback, min_periods=needed).mean().shift(1))
        rows, cols = scale.index.get_indexer(day), scale.columns.get_indexer(minute)
        usual = pd.Series(scale.to_numpy()[rows, cols], index=bars.index)
        return gap / usual.where((rows >= self.lookback) & (usual > 0))

    def targets(self, bars: pd.DataFrame) -> pd.Series:
        z = self.distance(bars).to_numpy()
        day = bars.index.normalize()
        new_day = np.r_[True, day[1:] != day[:-1]]
        minute = self.closing_minute(bars.index)
        out = np.zeros(len(bars))
        position, blocked = 0.0, False
        for i, value in enumerate(z):
            if new_day[i]:
                position, blocked = 0.0, False
            if np.isnan(value):
                out[i] = position
                continue
            if position and value * position >= 0:
                position = 0.0  # volvió a la media
            if self.stop is not None and abs(value) >= self.stop:
                position, blocked = 0.0, True
            elif not position and not blocked and minute[i] < LAST_ENTRY_MINUTE:
                if abs(value) >= self.entry:
                    position = -float(np.sign(value))
            out[i] = position
        return pd.Series(out, index=bars.index, name="target")


class GapFade(Strategy):
    """Apuesta a que se cierra el hueco de apertura.

    Tras la primera barra que cierra a las 10:00 o después, opera contra el hueco si
    supera `threshold` veces el hueco absoluto medio de las `lookback` sesiones
    anteriores y aún no se ha cerrado. Sale al tocar el cierre previo o a las 15:30.
    """

    def __init__(self, bar_minutes: int, lookback: int = 14, threshold: float = 1.0) -> None:
        super().__init__(bar_minutes)
        if lookback < 2 or not threshold > 0:
            raise ValueError("parámetros no válidos")
        self.lookback, self.threshold = lookback, threshold
        self.name = f"gapfade_L{lookback}_k{threshold:g}"

    def targets(self, bars: pd.DataFrame) -> pd.Series:
        day = bars.index.normalize()
        minute = self.closing_minute(bars.index)
        opens = bars["open"].where(minute == OPEN_MINUTE + self.bar_minutes).groupby(day).first()
        previous = bars["close"].groupby(day).last().shift(1)
        gap = opens / previous - 1
        usual = gap.abs().rolling(self.lookback, min_periods=self.lookback).mean().shift(1)
        side = -np.sign(gap).where(gap.abs() > self.threshold * usual, 0.0)
        side = pd.Series(side.reindex(day).to_numpy(), index=bars.index)
        level = pd.Series(previous.reindex(day).to_numpy(), index=bars.index)
        # Comprado se cierra al subir hasta el nivel; en corto, al bajar hasta él.
        filled = ((bars["close"] - level) * side >= 0).groupby(day).cummax()
        active = (minute >= 10 * 60) & (minute < 15 * 60 + 30) & ~filled
        return side.where(active, 0.0).fillna(0.0).rename("target") + 0.0


def reversion_variants(bar_minutes: int) -> list[Strategy]:
    """Variantes fijadas ANTES de ver resultados. La primera es la principal."""
    session = [
        SessionMeanReversion(bar_minutes, 14, entry, stop)
        for entry in (1.5, 2.0)
        for stop in (3.0, None)
    ]
    return [*session, GapFade(bar_minutes)]
