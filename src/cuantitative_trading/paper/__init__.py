"""Simulación con dinero ficticio, alertas y vigilancia de reentrenamiento.

Este paquete no contiene ningún conector con brókers: las órdenes solo existen
dentro de :class:`~.engine.PaperEngine`.
"""

from .alerts import Alert
from .baseline import Baseline
from .config import MonitorConfig, PaperConfig
from .engine import PaperEngine
from .monitor import Monitor

__all__ = [
    "Alert",
    "Baseline",
    "Monitor",
    "MonitorConfig",
    "PaperConfig",
    "PaperEngine",
]
