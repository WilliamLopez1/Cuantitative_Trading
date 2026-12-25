"""Modelo de costos por orden. Todos los importes están en USD y son >= 0."""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class OrderCosts:
    commission: float
    regulatory: float
    spread: float
    slippage: float

    @property
    def total(self) -> float:
        return self.commission + self.regulatory + self.spread + self.slippage


@dataclass(frozen=True)
class CostModel:
    """Costos por defecto para SPY y QQQ. Son supuestos: ajústalos a tu bróker.

    - Comisión: tarifa fija de IBKR Pro (0,005 USD/acción, mínimo 1 USD por orden,
      máximo 1 % del valor).
    - Tasas regulatorias, solo en ventas: SEC (20,60 USD por millón) y FINRA TAF
      (0,000195 USD/acción, tope 9,79 USD). Se aplican las tasas actuales a todo el
      histórico, aunque han variado con los años.
    - Spread: 1 centavo; cada orden paga la mitad.
    - Deslizamiento: 0,5 puntos básicos por orden, además del medio spread.
    """

    commission_per_share: float = 0.005
    commission_min: float = 1.0
    commission_max_pct: float = 0.01
    sec_fee_per_million: float = 20.60
    taf_per_share: float = 0.000195
    taf_max: float = 9.79
    spread_usd: float = 0.01
    slippage_bps: float = 0.5
    multiplier: float = 1.0

    def __post_init__(self) -> None:
        for name, value in self.__dict__.items():
            if not value >= 0:
                raise ValueError(f"{name} debe ser >= 0, no {value}")

    def scaled(self, factor: float) -> CostModel:
        """El mismo modelo con todos los costos multiplicados por `factor`."""
        return replace(self, multiplier=self.multiplier * factor)

    def order(self, shares: int, price: float) -> OrderCosts:
        """Costos de una orden; `shares` > 0 compra, < 0 vende."""
        n = abs(shares)
        if n == 0:
            return OrderCosts(0.0, 0.0, 0.0, 0.0)
        notional = n * price
        commission = min(
            max(n * self.commission_per_share, self.commission_min),
            notional * self.commission_max_pct,
        )
        regulatory = 0.0
        if shares < 0:
            regulatory = notional * self.sec_fee_per_million / 1e6
            regulatory += min(n * self.taf_per_share, self.taf_max)
        m = self.multiplier
        return OrderCosts(
            commission=m * commission,
            regulatory=m * regulatory,
            spread=m * n * self.spread_usd / 2,
            slippage=m * notional * self.slippage_bps / 1e4,
        )
