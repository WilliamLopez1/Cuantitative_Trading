"""Walk-forward: elegir con el pasado y medir en el tramo siguiente."""

from collections.abc import Iterator
from typing import NamedTuple

import numpy as np
import pandas as pd

from .stats import sharpe


def walk_forward_splits(
    n: int, train: int, test: int, embargo: int = 1, expanding: bool = True
) -> Iterator[tuple[slice, slice]]:
    """Tramos (entrenamiento, prueba). Las pruebas son contiguas y no se solapan.

    `embargo` deja sesiones sin usar entre ambos. Un modelo que se reentrena puede usar
    estos mismos tramos para ajustarse solo con datos pasados.
    """
    if min(train, test) < 1 or embargo < 0:
        raise ValueError("train y test deben ser positivos y embargo no negativo.")
    start = train + embargo
    while start < n:
        train_end = start - embargo
        yield (
            slice(0 if expanding else train_end - train, train_end),
            slice(start, min(start + test, n)),
        )
        start += test


class WalkForward(NamedTuple):
    returns: pd.Series
    """Rendimientos fuera de muestra encadenados."""
    chosen: pd.Series
    """Variante elegida en cada tramo, indexada por su primera sesión de prueba."""


def walk_forward(
    returns: pd.DataFrame, train: int, test: int, embargo: int = 1, expanding: bool = True
) -> WalkForward:
    """En cada tramo aplica la variante con mejor Sharpe hasta ese momento."""
    values = returns.to_numpy()
    pieces, chosen = [], {}
    for fit, out in walk_forward_splits(len(values), train, test, embargo, expanding):
        best = int(np.argmax(sharpe(values[fit])))
        pieces.append(returns.iloc[out, best].rename("walk_forward"))
        chosen[returns.index[out.start]] = returns.columns[best]
    if not pieces:
        raise ValueError("No hay sesiones suficientes para el walk-forward.")
    return WalkForward(pd.concat(pieces), pd.Series(chosen))
