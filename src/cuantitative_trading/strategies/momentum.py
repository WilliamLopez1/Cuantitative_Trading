"""Momentum intradía: dos reglas publicadas, sin parámetros ajustados aquí."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .base import Strategy

OPEN_MINUTE = 9 * 60 + 30


def _previous_close(bars: pd.DataFrame, day: pd.DatetimeIndex) -> pd.Series:
    """Cierre de la sesión anterior, repetido en cada barra de la sesión."""
    last = bars["close"].groupby(day).last().shift(1)
    return pd.Series(last.reindex(day).to_numpy(), index=bars.index)


class NoiseAreaMomentum(Strategy):
    """Ruptura de la "zona de ruido" (Zarattini, Aziz y Barbon, 2024).

    La zona mide cuánto suele alejarse el precio de la apertura a cada hora, según
    las `lookback` sesiones anteriores. Cada `check_minutes` compra si el precio está
    por encima de la zona y vende en corto si está por debajo. Con `vwap_stop` sale
    cuando el precio vuelve a la zona o cruza el VWAP; sin él, mantiene hasta la
    ruptura contraria o el cierre.
    """

    def __init__(
        self,
        bar_minutes: int,
        lookback: int = 14,
        band: float = 1.0,
        vwap_stop: bool = True,
        check_minutes: int = 30,
    ) -> None:
        super().__init__(bar_minutes)
        if lookback < 2 or not band > 0 or check_minutes % bar_minutes:
            raise ValueError("parámetros no válidos")
        self.lookback, self.band = lookback, band
        self.vwap_stop, self.check_minutes = vwap_stop, check_minutes
        self.name = f"noise_L{lookback}_k{band:g}_{'vwap' if vwap_stop else 'hold'}"

    def targets(self, bars: pd.DataFrame) -> pd.Series:
        index = bars.index
        day = index.normalize()
        minute = self.closing_minute(index)
        close = bars["close"]

        # Sin la barra de las 09:30 no se conoce la apertura: ese día no se opera.
        opening = bars["open"].where(minute == OPEN_MINUTE + self.bar_minutes)
        day_open = opening.groupby(day).transform("first")
        move = (close / day_open - 1).abs()
        table = pd.DataFrame({"day": day, "minute": minute, "move": move.to_numpy()}).pivot(
            index="day", columns="minute", values="move"
        )
        # shift(1): la zona de hoy solo usa sesiones anteriores.
        needed = int(np.ceil(0.8 * self.lookback))
        sigma_table = table.rolling(self.lookback, min_periods=needed).mean().shift(1)
        rows = sigma_table.index.get_indexer(day)
        cols = sigma_table.columns.get_indexer(minute)
        sigma = pd.Series(sigma_table.to_numpy()[rows, cols], index=index)
        # Exige historia completa de sesiones, aunque falte alguna barra suelta.
        sigma = sigma.where(rows >= self.lookback)

        prev_close = _previous_close(bars, day)
        upper = np.maximum(day_open, prev_close) * (1 + self.band * sigma)
        lower = np.minimum(day_open, prev_close) * (1 - self.band * sigma)
        known = (upper.notna() & lower.notna()).to_numpy()

        if self.vwap_stop:
            typical = (bars["high"] + bars["low"] + close) / 3
            value = (typical * bars["volume"]).groupby(day).cumsum()
            vwap = value / bars["volume"].groupby(day).cumsum().replace(0, np.nan)
            long = close > np.maximum(upper, vwap.fillna(upper))
            short = close < np.minimum(lower, vwap.fillna(lower))
            decision = pd.Series(np.where(long, 1.0, np.where(short, -1.0, 0.0)), index=index)
        else:
            decision = pd.Series(
                np.where(close > upper, 1.0, np.where(close < lower, -1.0, np.nan)), index=index
            )
        checks = (minute - OPEN_MINUTE) % self.check_minutes == 0
        decision = decision.where(checks & known)
        return decision.groupby(day).ffill().fillna(0.0).rename("target")


class FirstHalfHourMomentum(Strategy):
    """La primera media hora predice la última (Gao, Han, Li y Zhou, 2018).

    Toma el signo del rendimiento desde el cierre anterior hasta las 10:00 y lo
    mantiene de 15:30 a 16:00. En sesiones con cierre anticipado no opera.
    """

    name = "first_half_hour"

    def __init__(self, bar_minutes: int) -> None:
        super().__init__(bar_minutes)
        if 30 % bar_minutes:
            raise ValueError("necesita barras de 30 minutos o menos")

    def targets(self, bars: pd.DataFrame) -> pd.Series:
        index = bars.index
        day = index.normalize()
        minute = self.closing_minute(index)
        first = np.sign(bars["close"] / _previous_close(bars, day) - 1)
        first = first.where(minute == 10 * 60).groupby(day).ffill()
        return first.where(minute >= 15 * 60 + 30).fillna(0.0).rename("target")


class IntradayLong(Strategy):
    """Referencia: comprado durante toda la sesión, todos los días, sin señal."""

    name = "intraday_long"

    def targets(self, bars: pd.DataFrame) -> pd.Series:
        return pd.Series(1.0, index=bars.index, name="target")


def default_variants(bar_minutes: int, reliable_volume: bool = True) -> list[Strategy]:
    """Variantes fijadas ANTES de ver resultados. La primera es la principal.

    Sin volumen fiable se omiten las que salen por VWAP, incluida la principal.
    Si añades una, cuéntala: la corrección por pruebas múltiples depende de ello.
    """
    noise = [
        NoiseAreaMomentum(bar_minutes, lookback, band, vwap_stop)
        for lookback in (14, 28)
        for band in (1.0, 1.5)
        for vwap_stop in ((True, False) if reliable_volume else (False,))
    ]
    return [*noise, FirstHalfHourMomentum(bar_minutes)]
