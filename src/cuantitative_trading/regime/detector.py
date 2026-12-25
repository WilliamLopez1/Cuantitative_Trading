"""Detector del estado del mercado, sin información futura.

Combina dos medidas sobre rendimientos intradía (nunca el salto nocturno):

- Volatilidad: la de la última sesión móvil frente a la habitual a la misma hora.
- Tendencia: razón de varianzas de Lo y MacKinlay (1988) con error robusto. Si los
  movimientos tienden a continuar, z > 0; si tienden a deshacerse, z < 0; en un paseo
  aleatorio, z es aproximadamente normal(0, 1).
"""

from __future__ import annotations

from enum import StrEnum

import numpy as np
import pandas as pd

OPEN_MINUTE = 9 * 60 + 30
SESSION_MINUTES = 390


class MarketState(StrEnum):
    TREND = "tendencia"
    RANGE = "lateral"
    TURBULENT = "turbulento"
    UNDEFINED = "indefinido"


class RegimeDetector:
    """Clasifica cada barra. Se reevalúa cada `check_minutes`; entre medias no cambia.

    `window`: sesiones previas, además de la actual, para medir la tendencia.
    `baseline`: sesiones previas que definen la volatilidad habitual de cada hora.
    `trend_z`: |z| mínimo para declarar tendencia o lateral. Una vez declarado, se
    mantiene durante la sesión mientras |z| no baje de la mitad, para que no parpadee.
    `turbulent`: veces la volatilidad habitual a partir de las que se declara turbulento.
    """

    def __init__(
        self,
        bar_minutes: int,
        window: int = 10,
        baseline: int = 10,
        trend_z: float = 1.0,
        turbulent: float = 1.75,
        horizon_minutes: int = 120,
        check_minutes: int = 30,
    ) -> None:
        if window < 2 or baseline < 2 or not trend_z > 0 or not turbulent > 1:
            raise ValueError("parámetros no válidos")
        if horizon_minutes % bar_minutes or horizon_minutes < 2 * bar_minutes:
            raise ValueError("horizon_minutes debe ser múltiplo de bar_minutes, al menos el doble")
        self.bar_minutes = bar_minutes
        self.window, self.baseline = window, baseline
        self.trend_z, self.turbulent = trend_z, turbulent
        self.horizon = horizon_minutes // bar_minutes
        self.check_minutes = max(check_minutes, bar_minutes)

    @property
    def sessions_needed(self) -> int:
        """Sesiones previas completas sin las que el estado es indefinido."""
        return self.window + self.baseline

    def normalized_returns(self, bars: pd.DataFrame) -> pd.Series:
        """Rendimiento de cada barra / volatilidad habitual a esa hora."""
        day = bars.index.normalize()
        minute = np.asarray(bars.index.hour * 60 + bars.index.minute)
        returns = np.log(bars["close"] / bars["open"])
        table = pd.DataFrame({"day": day, "minute": minute, "sq": returns.to_numpy() ** 2}).pivot(
            index="day", columns="minute", values="sq"
        )
        needed = int(np.ceil(0.8 * self.baseline))
        usual = np.sqrt(table.rolling(self.baseline, min_periods=needed).mean().shift(1))
        rows, cols = usual.index.get_indexer(day), usual.columns.get_indexer(minute)
        scale = pd.Series(usual.to_numpy()[rows, cols], index=bars.index)
        return returns / scale.where((rows >= self.baseline) & (scale > 0))

    def measure(self, bars: pd.DataFrame) -> pd.DataFrame:
        """`trend_z` y `volatility_ratio` al cierre de cada barra."""
        u = self.normalized_returns(bars)
        day = bars.index.normalize()
        number = np.r_[0, np.cumsum(day[1:] != day[:-1])]
        ready = number >= self.sessions_needed

        per_session = SESSION_MINUTES // self.bar_minutes
        volatility = np.sqrt((u**2).rolling(per_session, min_periods=1).mean())

        # z robusto de la razón de varianzas: suma ponderada de autocovarianzas dentro
        # de cada sesión. Los productos valen 0 donde falta un dato.
        filled = u.fillna(0.0)
        first_row = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
        window_start = first_row[np.maximum(number - self.window, 0)]

        def window_sum(values: np.ndarray) -> np.ndarray:
            total = np.r_[0.0, np.cumsum(values)]
            return total[1:] - total[window_start]

        numerator = np.zeros(len(bars))
        variance = np.zeros(len(bars))
        for lag in range(1, self.horizon):
            weight = 2 * (1 - lag / self.horizon)
            product = (filled * filled.groupby(day).shift(lag)).fillna(0.0).to_numpy()
            numerator += weight * window_sum(product)
            variance += weight**2 * window_sum(product**2)
        # Un residuo de redondeo no es varianza.
        z = np.where(variance > 1e-9, numerator / np.sqrt(np.maximum(variance, 1e-9)), np.nan)
        measures = {"trend_z": z, "volatility_ratio": volatility.to_numpy()}
        return pd.DataFrame(
            {name: np.where(ready, values, np.nan) for name, values in measures.items()},
            index=bars.index,
        )

    def classify(self, bars: pd.DataFrame) -> pd.DataFrame:
        """Añade `state` a las medidas. El valor en t solo depende de barras <= t."""
        out = self.measure(bars)
        day = bars.index.normalize()
        new_day = np.r_[True, day[1:] != day[:-1]]
        closing = np.asarray(bars.index.hour * 60 + bars.index.minute + self.bar_minutes)
        checks = (closing - OPEN_MINUTE) % self.check_minutes == 0
        z, volatility = out["trend_z"].to_numpy(), out["volatility_ratio"].to_numpy()
        states = []
        state = MarketState.UNDEFINED
        for i in range(len(bars)):
            if new_day[i]:
                state = MarketState.UNDEFINED
            if checks[i]:
                state = self._next(state, z[i], volatility[i])
            states.append(state.value)
        out["state"] = states
        return out

    def _next(self, state: MarketState, z: float, volatility: float) -> MarketState:
        if np.isnan(z) or np.isnan(volatility):
            return MarketState.UNDEFINED
        if volatility >= self.turbulent:
            return MarketState.TURBULENT
        if z >= self.trend_z or (state is MarketState.TREND and z >= self.trend_z / 2):
            return MarketState.TREND
        if z <= -self.trend_z or (state is MarketState.RANGE and z <= -self.trend_z / 2):
            return MarketState.RANGE
        return MarketState.UNDEFINED
