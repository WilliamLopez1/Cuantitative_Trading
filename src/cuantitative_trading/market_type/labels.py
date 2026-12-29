"""La respuesta correcta, decidida a posteriori. USA EL FUTURO: solo para poner nota."""

from __future__ import annotations

import numpy as np
import pandas as pd

HALF = 20
BEAR, SIDE, BULL = 0, 1, 2
NAMES = ["bajista", "lateral", "alcista"]


def trend_t(returns: pd.Series, window: int) -> pd.Series:
    """Movimiento de las últimas `window` sesiones en errores típicos."""
    rolling = returns.rolling(window)
    return rolling.sum() / (rolling.std() * np.sqrt(window))


def direction(t: pd.Series) -> pd.Series:
    """2 alcista, 1 lateral, 0 bajista; NaN si no se conoce."""
    out = pd.Series(float(SIDE), index=t.index)
    out[t >= 1] = float(BULL)
    out[t <= -1] = float(BEAR)
    return out.where(t.notna())


def _agitated(volatility: pd.Series, known_after: int) -> pd.Series:
    """Compara con el percentil 67 de las ventanas ya terminadas cada día.

    `volatility` está fechada al final de su ventana, `known_after` sesiones después
    del día que se califica.
    """
    threshold = volatility.expanding(min_periods=500).quantile(0.67)
    window = volatility.shift(-known_after)
    return (window > threshold).astype(float).where(window.notna() & threshold.notna())


def truth(returns: pd.Series) -> pd.DataFrame:
    """Respuestas para describir (`now_*`) y anticipar (`next_*`)."""
    full = 2 * HALF + 1
    return pd.DataFrame(
        {
            "now_direction": direction(trend_t(returns, full).shift(-HALF)),
            "next_direction": direction(trend_t(returns, HALF).shift(-HALF)),
            "now_volatility": _agitated(returns.rolling(full).std(), HALF),
            "next_volatility": _agitated(returns.rolling(HALF).std(), HALF),
        }
    )
