"""Retroceso dentro de una tendencia alcista, con barras diarias.

Es la regla que se atribuye públicamente a Iván Scherman; ver `docs/scherman.md`.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class TrendPullback:
    """Compra tras `down_days` cierres seguidos a la baja y vende al recuperarse.

    Solo compra si el cierre está por encima de su media de `trend` sesiones (None quita
    ese filtro). Vende cuando el cierre supera su media de `exit_mean` sesiones. Con
    `stop_atr`, también vende si el cierre cae esa cantidad de ATR por debajo del precio
    de compra. Todo se decide al cierre y se ejecuta en la apertura siguiente.
    """

    down_days: int = 3
    trend: int | None = 200
    exit_mean: int = 5
    stop_atr: float | None = None
    atr_days: int = 14
    overnight: bool = True
    """False: con la misma señal, compra en la apertura y vende al cierre cada día."""

    def __post_init__(self) -> None:
        if self.down_days < 1 or self.exit_mean < 2 or self.atr_days < 1:
            raise ValueError("parámetros no válidos")
        if self.trend is not None and self.trend < 2:
            raise ValueError("trend debe ser >= 2 o None")
        if self.stop_atr is not None and not self.stop_atr > 0:
            raise ValueError("stop_atr debe ser > 0 o None")

    @property
    def name(self) -> str:
        parts = [f"retroceso_d{self.down_days}", f"t{self.trend}" if self.trend else "sin_filtro"]
        if self.stop_atr:
            parts.append(f"stop{self.stop_atr:g}")
        if not self.overnight:
            parts.append("intradia")
        return "_".join(parts)

    def targets(self, bars: pd.DataFrame) -> pd.Series:
        """Exposición (0 o 1) decidida al cierre de cada sesión, para la siguiente."""
        close = bars["close"]
        falls = (close.diff() < 0).rolling(self.down_days).sum() == self.down_days
        if self.trend is not None:
            falls &= close > close.rolling(self.trend).mean()
        recovered = (close > close.rolling(self.exit_mean).mean()).to_numpy()
        previous = close.shift(1)
        true_range = np.maximum(bars["high"], previous) - np.minimum(bars["low"], previous)
        atr = true_range.rolling(self.atr_days).mean().to_numpy()

        entry, price, open_ = falls.to_numpy(), close.to_numpy(), bars["open"].to_numpy()
        out = np.zeros(len(bars))
        held, bought, floor = False, -1, -np.inf
        for i in range(len(bars)):
            if held:
                if self.stop_atr is not None and i == bought:
                    floor = open_[i] - self.stop_atr * atr[i - 1]
                held = not (recovered[i] or price[i] <= floor)
            elif entry[i]:
                held, bought = True, i + 1  # se compra en la apertura siguiente
            out[i] = held
        return pd.Series(out, index=bars.index, name="target")


def pullback_variants() -> list[TrendPullback]:
    """Variantes fijadas ANTES de ver resultados. La primera es la principal."""
    return [
        TrendPullback(),
        TrendPullback(stop_atr=2.5),
        TrendPullback(trend=None),
        TrendPullback(overnight=False),
    ]
