"""Cartera sin apalancamiento: una parte comprada y mantenida, el resto en la estrategia."""

from __future__ import annotations

import pandas as pd

from .costs import CostModel


def core_and_active(
    core: pd.Series,
    active: pd.Series,
    close: pd.Series,
    core_weight: float,
    costs: CostModel,
    capital: float,
) -> pd.Series:
    """Rendimiento diario neto de dos subcuentas que reinvierten sus ganancias.

    `core` y `active` son rendimientos diarios netos; `close`, el cierre del ETF. Se
    vuelve a los pesos iniciales al cierre de la última sesión de cada año, pagando
    los costos de la compra o venta necesaria.
    """
    if not 0 < core_weight < 1:
        raise ValueError("core_weight debe estar entre 0 y 1")
    if not (core.index.equals(active.index) and core.index.equals(close.index)):
        raise ValueError("las series deben tener las mismas fechas")
    held, traded = core_weight * capital, (1 - core_weight) * capital
    previous, out = capital, []
    years = core.index.year
    for i in range(len(core)):
        held *= 1 + core.iloc[i]
        traded *= 1 + active.iloc[i]
        if i + 1 < len(core) and years[i + 1] != years[i]:
            total = held + traded
            shares = int((core_weight * total - held) / close.iloc[i])
            total -= costs.order(shares, float(close.iloc[i])).total
            held, traded = core_weight * total, (1 - core_weight) * total
        out.append((held + traded) / previous - 1)
        previous = held + traded
    return pd.Series(out, index=core.index)
