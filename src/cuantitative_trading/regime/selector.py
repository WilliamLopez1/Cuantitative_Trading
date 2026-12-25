"""Elige una estrategia según el estado del mercado."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..strategies.base import Strategy
from ..strategies.mean_reversion import SessionMeanReversion
from ..strategies.momentum import NoiseAreaMomentum
from .detector import MarketState, RegimeDetector


def default_momentum(bar_minutes: int, vwap: bool = False) -> NoiseAreaMomentum:
    return NoiseAreaMomentum(bar_minutes, vwap_stop=vwap, check_minutes=max(30, bar_minutes))


class RegimeSelector(Strategy):
    """Tendencia: momentum. Lateral: reversión a la media. En otro caso, fuera.

    Es una `Strategy` normal: sirve para el backtest y para operar en vivo. Al cambiar
    el estado adopta la posición que tenga en ese momento la estrategia elegida.

    Por defecto momentum no usa la salida por VWAP, porque el volumen de Yahoo no es
    fiable. Con otra fuente, pasa `NoiseAreaMomentum(bar_minutes)` en `momentum`.
    """

    def __init__(
        self,
        bar_minutes: int,
        detector: RegimeDetector | None = None,
        momentum: Strategy | None = None,
        reversion: Strategy | None = None,
    ) -> None:
        super().__init__(bar_minutes)
        self.detector = detector or RegimeDetector(bar_minutes)
        self.by_state = {
            MarketState.TREND: momentum or default_momentum(bar_minutes),
            MarketState.RANGE: reversion or SessionMeanReversion(bar_minutes),
        }
        self.name = f"selector_W{self.detector.window}"

    def targets(self, bars: pd.DataFrame) -> pd.Series:
        return self._combine(bars, self.detector.classify(bars)["state"])

    def _combine(self, bars: pd.DataFrame, states: pd.Series) -> pd.Series:
        out = np.zeros(len(bars))
        for state, strategy in self.by_state.items():
            out = np.where(states == state.value, strategy.targets(bars), out)
        return pd.Series(out, index=bars.index, name="target")

    def explain(self, history: pd.DataFrame) -> dict:
        """Estado tras la última barra cerrada, listo para JSON y para mostrar."""
        if history.empty:
            raise ValueError("no hay barras")
        measured = self.detector.classify(history)
        last = measured.iloc[-1]
        state = MarketState(last["state"])
        chosen = self.by_state.get(state)
        z, volatility = float(last["trend_z"]), float(last["volatility_ratio"])
        known = not (np.isnan(z) or np.isnan(volatility))
        close = history.index[-1] + pd.Timedelta(minutes=self.bar_minutes)
        end = history.index[-1].normalize() + pd.Timedelta(hours=16)
        return {
            "state": state.value,
            "strategy": chosen.name if chosen else None,
            "target": float(self._combine(history, measured["state"]).iloc[-1]),
            "reason": _reason(state, known, volatility),
            "trend_z": round(z, 2) if not np.isnan(z) else None,
            "volatility_ratio": round(volatility, 2) if not np.isnan(volatility) else None,
            "as_of": min(close, end).isoformat(),
        }


def _reason(state: MarketState, known: bool, volatility: float) -> str:
    if state is MarketState.TREND:
        return "Los movimientos tienden a continuar: se usa momentum."
    if state is MarketState.RANGE:
        return "Los movimientos tienden a deshacerse: se usa reversión a la media."
    if state is MarketState.TURBULENT:
        times = f"{volatility:.1f}".replace(".", ",")
        return f"La volatilidad es {times} veces la habitual: no se opera."
    if not known:
        return "Aún no hay datos suficientes para identificar el mercado: no se opera."
    return "No hay una señal clara de tendencia ni de lateral: no se opera."


def selector_variants(bar_minutes: int, vwap: bool = False) -> list[RegimeSelector]:
    """Variantes fijadas ANTES de ver resultados. La primera es la principal."""
    return [
        RegimeSelector(
            bar_minutes,
            RegimeDetector(bar_minutes, window=window),
            momentum=default_momentum(bar_minutes, vwap),
        )
        for window in (10, 5)
    ]
