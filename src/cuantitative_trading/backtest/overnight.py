"""Simulación con barras diarias para reglas que mantienen la posición entre sesiones.

El motor intradía (`engine.py`) cierra todo al final del día. Este sigue sus mismas reglas
de tiempo: lo decidido al cierre de una sesión se ejecuta en la apertura de la siguiente,
con el tamaño calculado al decidir, y las ganancias se reinvierten.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .costs import CostModel
from .engine import BacktestResult


def run_overnight(
    days: pd.DataFrame, targets: pd.Series, costs: CostModel, capital: float
) -> BacktestResult:
    """Simula una exposición de 0 o 1 sin límites de pérdida ni intereses del efectivo.

    La posición abierta se vende al cierre de la última sesión. `daily` trae el
    rendimiento neto, el capital, el costo y la fracción invertida al cierre.
    """
    if not targets.index.equals(days.index):
        raise ValueError("targets debe tener el mismo índice que days")
    if not targets.isin([0.0, 1.0]).all():
        raise ValueError("los objetivos deben ser 0 o 1")
    if not capital > 0:
        raise ValueError("capital debe ser > 0")
    open_, close = days["open"].to_numpy(float), days["close"].to_numpy(float)
    wanted = targets.to_numpy()
    cash, shares, previous = float(capital), 0, float(capital)
    pending = 0
    orders, rows = [], []

    def fill(quantity: int, price: float, when: pd.Timestamp, reason: str) -> float:
        nonlocal cash, shares
        c = costs.order(quantity, price)
        cash -= quantity * price + c.total
        shares += quantity
        orders.append(
            (when, quantity, price, c.commission, c.regulatory, c.spread, c.slippage, reason)
        )
        return c.total

    for i, when in enumerate(days.index):
        paid = 0.0
        if pending != shares:
            paid += fill(pending - shares, open_[i], when, "signal")
        value = shares * close[i]
        invested = value / (cash + value)
        if i == len(days) - 1 and shares:
            paid += fill(-shares, close[i], when, "end")
        equity = cash + shares * close[i]
        rows.append((equity / previous - 1, equity, paid, invested))
        previous = equity
        if (wanted[i] > 0) != (shares > 0):
            pending = int(equity // close[i]) if wanted[i] else 0
        else:
            pending = shares

    columns = ["timestamp", "shares", "price", "commission", "regulatory", "spread", "slippage"]
    return BacktestResult(
        pd.DataFrame(rows, index=days.index, columns=["return", "equity", "cost", "invested"]),
        pd.DataFrame(orders, columns=[*columns, "reason"]),
        float(capital),
    )


def round_trips(orders: pd.DataFrame) -> np.ndarray:
    """Rendimiento neto de cada operación completa, sobre el valor de entrada.

    Una orden que pasa de comprado a corto cierra una operación y abre otra; sus costos
    se reparten según las acciones de cada parte.
    """
    out = []
    held, flow, entry = 0, 0.0, 0.0
    cost = orders[["commission", "regulatory", "spread", "slippage"]].sum(axis=1)
    for shares, price, paid in zip(orders["shares"], orders["price"], cost, strict=True):
        closing = -held if held * (held + shares) < 0 else shares
        for quantity in (closing, shares - closing):
            if not quantity:
                continue
            if held == 0:
                flow, entry = 0.0, abs(quantity) * price
            flow -= quantity * price + paid * quantity / shares
            held += quantity
            if held == 0:
                out.append(flow / entry)
    return np.array(out)
