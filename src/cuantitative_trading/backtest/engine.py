"""Motor de backtest intradía para un símbolo.

Reglas de tiempo, para no usar información futura:

1. La estrategia decide con barras cerradas. El objetivo fijado al cierre de la
   barra t se ejecuta en la apertura de la siguiente barra de la misma sesión.
2. El tamaño se calcula con el cierre de la barra t, no con el precio de ejecución.
3. Los límites de pérdida se comprueban al cierre de cada barra y la salida se
   ejecuta en la apertura siguiente, así que la pérdida real puede superar el límite.
4. Toda posición se cierra al cierre de la última barra de la sesión. Es una orden
   incondicional, equivalente a una orden al cierre. Nunca se duerme con posición.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .costs import CostModel

COLUMNS = ["open", "high", "low", "close", "volume"]


@dataclass(frozen=True)
class RiskLimits:
    """Límites de riesgo. Las fracciones son del capital."""

    max_exposure: float = 1.0
    """Valor máximo de la posición / capital al abrirla. 1.0 = sin apalancamiento."""
    max_daily_loss: float | None = 0.01
    """Al superarla, cierra y no vuelve a operar hasta la sesión siguiente."""
    max_drawdown: float | None = 0.20
    """Al superarla, cierra y deja de operar definitivamente."""
    max_orders_per_day: int | None = 20
    """Tope de órdenes de la estrategia; los cierres siempre se permiten."""

    def __post_init__(self) -> None:
        if not self.max_exposure > 0:
            raise ValueError("max_exposure debe ser > 0")
        for name in ("max_daily_loss", "max_drawdown"):
            value = getattr(self, name)
            if value is not None and not 0 < value <= 1:
                raise ValueError(f"{name} debe estar en (0, 1]")
        if self.max_orders_per_day is not None and self.max_orders_per_day < 1:
            raise ValueError("max_orders_per_day debe ser >= 1")


@dataclass
class BacktestResult:
    daily: pd.DataFrame
    """Una fila por sesión: return, gross_pnl, costos, orders, equity, daily_stop."""
    orders: pd.DataFrame
    initial_capital: float
    halted_on: pd.Timestamp | None = field(default=None)
    """Sesión en la que saltó max_drawdown, si saltó."""

    @property
    def returns(self) -> pd.Series:
        return self.daily["return"]


def validate_bars(bars: pd.DataFrame) -> None:
    """Lanza ValueError si las barras no cumplen el contrato acordado."""
    missing = [c for c in COLUMNS if c not in bars.columns]
    if missing:
        raise ValueError(f"faltan columnas: {missing}")
    index = bars.index
    if not isinstance(index, pd.DatetimeIndex) or str(index.tz) != "America/New_York":
        raise ValueError("el índice debe ser DatetimeIndex en America/New_York")
    if len(bars) == 0:
        raise ValueError("no hay barras")
    if not index.is_monotonic_increasing or index.has_duplicates:
        raise ValueError("el índice debe ser creciente y sin duplicados")
    minutes = index.hour * 60 + index.minute
    if minutes.min() < 570 or minutes.max() >= 960:
        raise ValueError("solo se admite la sesión regular, de 09:30 a 16:00")
    prices = bars[["open", "high", "low", "close"]].to_numpy()
    if not np.isfinite(prices).all() or (prices <= 0).any():
        raise ValueError("hay precios vacíos o no positivos")


def run_backtest(
    bars: pd.DataFrame,
    targets: pd.Series,
    costs: CostModel | None = None,
    limits: RiskLimits | None = None,
    initial_capital: float = 100_000.0,
) -> BacktestResult:
    """Simula `targets` (exposición deseada en [-1, 1] al cierre de cada barra).

    La exposición se multiplica por `limits.max_exposure`. Solo se envía una orden
    cuando cambia el objetivo; no se reajusta por las variaciones del precio.
    """
    costs = costs or CostModel()
    limits = limits or RiskLimits()
    validate_bars(bars)
    if not initial_capital > 0:
        raise ValueError("initial_capital debe ser > 0")
    if not targets.index.equals(bars.index):
        raise ValueError("targets debe tener el mismo índice que bars")
    target = targets.to_numpy(dtype=float)
    if not np.isfinite(target).all() or (np.abs(target) > 1).any():
        raise ValueError("los objetivos deben estar en [-1, 1], sin NaN")

    open_, close = bars["open"].to_numpy(float), bars["close"].to_numpy(float)
    timestamps = bars.index
    days = timestamps.normalize()
    starts = np.flatnonzero(np.r_[True, days[1:] != days[:-1]])
    ends = np.r_[starts[1:], len(bars)]

    cash = peak = float(initial_capital)
    halted_on = None
    order_rows: list[tuple] = []
    daily_rows: list[tuple] = []

    for start, end in zip(starts, ends, strict=True):
        day_equity = cash
        shares = 0
        held_target = pending = 0.0
        pending_shares = 0
        stopped = halted_on is not None
        strategy_orders = 0
        stop_today = False
        first_order = len(order_rows)

        def fill(quantity: int, price: float, when, reason: str) -> None:
            nonlocal cash, shares
            c = costs.order(quantity, price)
            cash -= quantity * price + c.total
            shares += quantity
            order_rows.append(
                (when, quantity, price, c.commission, c.regulatory, c.spread, c.slippage, reason)
            )

        reason = "signal"
        for i in range(start, end):
            # 1) Apertura: se ejecuta lo decidido al cierre de la barra anterior.
            if pending != held_target or (stopped and shares):
                if pending_shares != shares:
                    fill(pending_shares - shares, open_[i], timestamps[i], reason)
                    strategy_orders += reason == "signal"
                held_target = pending
            if i == end - 1:
                break
            # 2) Cierre: se valora, se comprueban límites y se decide.
            equity = cash + shares * close[i]
            peak = max(peak, equity)
            if not stopped:
                daily_hit = limits.max_daily_loss is not None and equity <= day_equity * (
                    1 - limits.max_daily_loss
                )
                drawdown_hit = limits.max_drawdown is not None and equity <= peak * (
                    1 - limits.max_drawdown
                )
                if daily_hit or drawdown_hit:
                    stopped = stop_today = True
                    reason = "risk"
                    if drawdown_hit:
                        halted_on = days[i]
            if stopped:
                pending, pending_shares = 0.0, 0
                continue
            wanted = target[i]
            if wanted == held_target:
                continue
            capped = (
                limits.max_orders_per_day is not None
                and strategy_orders >= limits.max_orders_per_day
            )
            if capped and wanted != 0:
                # Sin órdenes disponibles: se cierra si la señal cambió de lado.
                if wanted * held_target > 0 or held_target == 0:
                    pending, pending_shares = held_target, shares
                    continue
                wanted = 0.0
            pending = wanted
            notional = abs(wanted) * limits.max_exposure * max(equity, 0.0)
            pending_shares = int(math.copysign(math.floor(notional / close[i]), wanted))

        # 3) Cierre de sesión.
        if shares:
            fill(-shares, close[end - 1], timestamps[end - 1], "session_close")
        peak = max(peak, cash)
        if (
            halted_on is None
            and limits.max_drawdown is not None
            and cash <= peak * (1 - limits.max_drawdown)
        ):
            halted_on = days[start]

        rows = order_rows[first_order:]
        parts = [sum(r[k] for r in rows) for k in (3, 4, 5, 6)]
        pnl = cash - day_equity
        daily_rows.append(
            (
                pnl / day_equity if day_equity > 0 else 0.0,
                pnl + sum(parts),
                *parts,
                len(rows),
                sum(abs(r[1]) * r[2] for r in rows),
                cash,
                stop_today,
            )
        )

    dates = pd.DatetimeIndex(days[starts]).tz_localize(None)
    dates.name = "date"
    daily = pd.DataFrame(
        daily_rows,
        index=dates,
        columns=[
            "return",
            "gross_pnl",
            "commission",
            "regulatory",
            "spread",
            "slippage",
            "orders",
            "traded_value",
            "equity",
            "daily_stop",
        ],
    )
    orders = pd.DataFrame(
        order_rows,
        columns=[
            "timestamp",
            "shares",
            "price",
            "commission",
            "regulatory",
            "spread",
            "slippage",
            "reason",
        ],
    )
    return BacktestResult(daily, orders, float(initial_capital), halted_on)
