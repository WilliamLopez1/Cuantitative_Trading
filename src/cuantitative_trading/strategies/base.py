"""Interfaz común de las estrategias intradía."""

from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np
import pandas as pd


class Strategy(ABC):
    """Una estrategia convierte barras cerradas en una exposición entre -1 y 1.

    `targets` calcula toda la serie de una vez para el backtest. `target` usa ese
    mismo código para operar barra a barra, así que simulación y backtest coinciden.
    """

    name: str

    def __init__(self, bar_minutes: int) -> None:
        if bar_minutes < 1 or 60 % bar_minutes:
            raise ValueError("bar_minutes debe dividir 60 (por ejemplo 1, 5, 15, 30 o 60)")
        self.bar_minutes = bar_minutes

    @abstractmethod
    def targets(self, bars: pd.DataFrame) -> pd.Series:
        """Objetivo al cierre de cada barra. El valor en t solo depende de barras <= t."""

    def target(self, history: pd.DataFrame) -> float:
        """Objetivo tras la última barra cerrada de `history`."""
        if history.empty:
            return 0.0
        return float(self.targets(history).iloc[-1])

    def closing_minute(self, index: pd.DatetimeIndex) -> np.ndarray:
        """Minuto del día en que cierra cada barra (el índice marca su inicio)."""
        return np.asarray(index.hour * 60 + index.minute + self.bar_minutes)


def assert_causal(strategy: Strategy, bars: pd.DataFrame, cuts: list[int]) -> None:
    """Falla si algún objetivo cambia al ocultar las barras posteriores."""
    full = strategy.targets(bars)
    for cut in cuts:
        partial = strategy.targets(bars.iloc[:cut])
        if not np.array_equal(partial.to_numpy(), full.iloc[:cut].to_numpy()):
            raise AssertionError(f"{strategy.name} usa información futura (corte {cut})")
