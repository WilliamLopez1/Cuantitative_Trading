"""Formato de entrada: una fila por sesión y una columna por variante probada.

Los valores son rendimientos simples diarios NETOS de costos (0.001 = 0,1 %).
Los días sin operaciones valen 0.0. Deben estar todas las variantes probadas,
también las malas: la corrección por pruebas múltiples depende de ellas.
"""

from pathlib import Path

import numpy as np
import pandas as pd


def check_returns(returns: pd.DataFrame | pd.Series) -> pd.DataFrame:
    """Devuelve una copia en float con índice de fechas, o falla con un motivo claro."""
    frame = returns.to_frame() if isinstance(returns, pd.Series) else returns.copy()
    if not isinstance(frame.index, pd.DatetimeIndex):
        raise ValueError("El índice debe ser de fechas de sesión (DatetimeIndex).")
    if frame.empty:
        raise ValueError("No hay rendimientos.")
    if frame.index.tz is not None:
        frame.index = frame.index.tz_localize(None)
    if frame.index.hasnans or (frame.index != frame.index.normalize()).any():
        raise ValueError(
            "El índice debe tener una fecha por sesión, sin hora. "
            "Agrega antes los rendimientos intradía a rendimientos diarios."
        )
    if not (frame.index.is_unique and frame.index.is_monotonic_increasing):
        raise ValueError("Las fechas deben ser únicas y estar en orden creciente.")
    if not frame.columns.is_unique:
        raise ValueError("Hay variantes con el nombre repetido.")
    frame.columns = [str(c) for c in frame.columns]
    frame = frame.astype(float)
    values = frame.to_numpy()
    if not np.isfinite(values).all():
        raise ValueError("Hay valores vacíos o infinitos. Un día sin operaciones es 0.0.")
    if (values <= -1).any():
        raise ValueError("Hay pérdidas de 100 % o más. ¿Están los valores en porcentaje?")
    constant = np.ptp(values, axis=0) == 0
    if (constant & (values[0] != 0)).any():
        raise ValueError("Hay variantes con un rendimiento constante distinto de cero.")
    return frame


def load_returns(path: str | Path) -> pd.DataFrame:
    """Lee un CSV cuya primera columna es la fecha de sesión."""
    return check_returns(pd.read_csv(path, index_col=0, parse_dates=[0]))
