"""Detecta el estado del mercado y elige la estrategia que corresponde."""

from .detector import MarketState, RegimeDetector
from .selector import RegimeSelector, selector_variants

__all__ = ["MarketState", "RegimeDetector", "RegimeSelector", "selector_variants"]
