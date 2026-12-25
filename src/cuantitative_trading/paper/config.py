"""Parámetros de la simulación. Los valores por defecto son supuestos, no recomendaciones."""

from __future__ import annotations

from dataclasses import dataclass, field

from ..backtest import CostModel, RiskLimits


@dataclass(frozen=True)
class MonitorConfig:
    annual_false_alarm: float = 0.10
    """Probabilidad buscada de un falso aviso de reentrenamiento en un año sin cambios."""
    annual_false_watch: float = 0.30
    """Lo mismo para el nivel intermedio, «vigilar»."""
    horizon_days: int = 252
    feature_window: int = 40
    persistence_days: int = 5
    """Días seguidos que debe durar una desviación de los datos."""
    return_block: int = 5
    feature_block: int = 40
    min_reference_days: int = 120
    simulations: int = 2000
    seed: int = 7


@dataclass(frozen=True)
class PaperConfig:
    initial_cash: float = 100_000.0
    bar_minutes: int = 5
    history_sessions: int = 40
    """Sesiones previas que recibe la estrategia en cada decisión."""
    explain_minutes: int = 30
    """Cada cuánto se pregunta a la estrategia por el estado del mercado; 0 para no hacerlo."""
    costs: CostModel = field(default_factory=CostModel)
    limits: RiskLimits = field(default_factory=RiskLimits)
    """``max_exposure`` es el total de la cuenta y se reparte por igual entre símbolos."""
    monitor: MonitorConfig = field(default_factory=MonitorConfig)
