"""Series diarias continuas de futuros a partir del contrato más próximo que publica Yahoo.

Yahoo encadena vencimientos sin ajustar. El día en que cambia de contrato, la diferencia entre el
cierre anterior y la apertura no la gana nadie. Aquí se localiza ese día con las reglas de
vencimiento de cada mercado y se elimina ese salto; el movimiento de la sesión se conserva.

Se trabaja con cambios de precio, no con porcentajes: el petróleo cerró en negativo en 2020.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .daily import HOLDOUT_START
from .trend import file_name

COMMISSION = 2.5
"""USD por contrato y lado."""


@dataclass(frozen=True)
class Contract:
    name: str
    group: str
    multiplier: float
    """USD por cada unidad de precio de Yahoo."""
    tick: float
    slippage_ticks: float = 1.0
    micro: float | None = None
    """Multiplicador del contrato más pequeño que cotiza, si es menor que el normal."""

    @property
    def side_cost(self) -> float:
        """Costo de una compra o una venta, en unidades de precio."""
        return self.tick * self.slippage_ticks + COMMISSION / self.multiplier


CONTRACTS = {
    "ES=F": Contract("S&P 500", "índices", 50, 0.25, micro=5),
    "NQ=F": Contract("Nasdaq 100", "índices", 20, 0.25, micro=2),
    "GC=F": Contract("Oro", "metales", 100, 0.1, micro=10),
    "SI=F": Contract("Plata", "metales", 5000, 0.005, micro=1000),
    "HG=F": Contract("Cobre", "metales", 25000, 0.0005, micro=2500),
    "PL=F": Contract("Platino", "metales", 50, 0.1, 3),
    "PA=F": Contract("Paladio", "metales", 100, 0.5, 2),
    "CL=F": Contract("Petróleo", "energía", 1000, 0.01, micro=100),
    "NG=F": Contract("Gas natural", "energía", 10000, 0.001, micro=1000),
    "HO=F": Contract("Gasóleo", "energía", 42000, 0.0001, 3),
    "RB=F": Contract("Gasolina", "energía", 42000, 0.0001, 3),
    "ZC=F": Contract("Maíz", "agrícolas", 50, 0.25, micro=5),
    "ZS=F": Contract("Soja", "agrícolas", 50, 0.25, micro=5),
    "ZW=F": Contract("Trigo", "agrícolas", 50, 0.25, micro=5),
    "KC=F": Contract("Café", "agrícolas", 375, 0.05, 2),
    "SB=F": Contract("Azúcar", "agrícolas", 1120, 0.01),
    "CT=F": Contract("Algodón", "agrícolas", 500, 0.01, 3),
    "OJ=F": Contract("Jugo de naranja", "agrícolas", 150, 0.05, 6),
    "LE=F": Contract("Ganado vivo", "agrícolas", 400, 0.025),
    "HE=F": Contract("Cerdo", "agrícolas", 400, 0.025),
    "ZN=F": Contract("Bono a 10 años", "bonos", 1000, 1 / 64),
    "ZB=F": Contract("Bono a 30 años", "bonos", 1000, 1 / 32),
    "6E=F": Contract("Euro", "divisas", 125000, 0.00005, micro=12500),
    "6J=F": Contract("Yen", "divisas", 12500000, 0.0000005, micro=1250000),
    "6B=F": Contract("Libra", "divisas", 62500, 0.0001, micro=6250),
    "6A=F": Contract("Dólar australiano", "divisas", 100000, 0.0001, micro=10000),
    "6C=F": Contract("Dólar canadiense", "divisas", 100000, 0.00005, micro=10000),
}
VOLATILITY = "VIXY"
"""ETF de futuros del VIX: sustituye al futuro, del que no hay historia gratuita."""
SPREADS = {
    "HO-CL": ("HO=F", "CL=F"),
    "GC-SI": ("GC=F", "SI=F"),
    "ZB-ZN": ("ZB=F", "ZN=F"),
}
"""Los tres pares que él cita. Cada lado lleva el mismo riesgo."""

_QUARTER = (3, 6, 9, 12)
_MONTHS = {
    "ES=F": _QUARTER,
    "NQ=F": _QUARTER,
    "ZC=F": (3, 5, 7, 9, 12),
    "ZW=F": (3, 5, 7, 9, 12),
    "ZS=F": (1, 3, 5, 7, 8, 9, 11),
    "KC=F": (3, 5, 7, 9, 12),
    "SB=F": (2, 4, 6, 9),
    "CT=F": (3, 5, 7, 10, 12),
    "OJ=F": (1, 3, 5, 7, 9, 11),
    "LE=F": (2, 4, 6, 8, 10, 12),
    "HE=F": (2, 4, 5, 6, 7, 8, 10, 12),
    "ZN=F": _QUARTER,
    "ZB=F": _QUARTER,
    **{k: _QUARTER for k in ("6E=F", "6J=F", "6B=F", "6A=F", "6C=F")},
}
_FROM_END = {
    **{k: 2 for k in ("GC=F", "SI=F", "HG=F", "PL=F", "PA=F", "NG=F")},
    **{k: 0 for k in ("HO=F", "RB=F", "SB=F", "LE=F")},
    "KC=F": 8,
    "CT=F": 16,
    "OJ=F": 14,
    "ZN=F": 7,
    "ZB=F": 7,
}
"""Último día de negociación, contado en sesiones desde el final del mes."""
_BEFORE_DAY = {"CL=F": (25, 3), "ZC=F": (15, 1), "ZW=F": (15, 1), "ZS=F": (15, 1)}
"""(día del mes, sesiones antes de ese día)."""
_THIRD_WEEKDAY = {
    "ES=F": (4, 0),
    "NQ=F": (4, 0),
    "6C=F": (2, 1),
    **{k: (2, 2) for k in ("6E=F", "6J=F", "6B=F", "6A=F")},
}
"""(tercer día de la semana del mes, sesiones antes)."""
STARTS = {"PL=F": "2010-02-01", "PA=F": "2010-02-01"}
"""Antes, casi la mitad de los precios de platino y paladio están repetidos."""


def roll_days(symbol: str, days: pd.DatetimeIndex) -> pd.Series:
    """True en la primera sesión de cada contrato nuevo: la siguiente al vencimiento."""
    flags = np.zeros(len(days), dtype=bool)
    positions = pd.Series(np.arange(len(days)), index=days)
    for (year, month), group in positions.groupby([days.year, days.month]):
        if month not in _MONTHS.get(symbol, range(1, 13)):
            continue
        where = group.to_numpy()
        if symbol in _FROM_END:
            if group.index[-1] == days[-1]:
                continue  # el mes no ha terminado
            offset = len(where) - 1 - _FROM_END[symbol]
        elif symbol in _BEFORE_DAY:
            day, back = _BEFORE_DAY[symbol]
            offset = np.searchsorted(group.index.day, day) - back
        elif symbol in _THIRD_WEEKDAY:
            weekday, back = _THIRD_WEEKDAY[symbol]
            first = pd.Timestamp(year, month, 1)
            third = first + pd.Timedelta(days=(weekday - first.weekday()) % 7 + 14)
            offset = group.index.searchsorted(third, side="right") - 1 - back
        else:  # cerdo: décima sesión del mes
            offset = 9
        if 0 <= offset < len(where) and where[offset] + 1 < len(days):
            flags[where[offset] + 1] = True
    return pd.Series(flags, index=days)


def load_changes(prices: Path) -> dict[str, pd.DataFrame]:
    """Cambios de cada mercado en un calendario común: `night`, `session` y `roll`.

    `night` va del cierre anterior a la apertura y vale cero al cambiar de contrato. Una fila es
    una sesión del S&P 500; las que un mercado no abrió quedan con cambio cero.
    """

    def read(symbol: str) -> pd.DataFrame:
        frame = pd.read_parquet(prices / f"{file_name(symbol)}.parquet")
        frame = frame[frame.index < HOLDOUT_START].dropna(subset=["open", "close"])
        frame = frame[frame.index >= STARTS.get(symbol, "2000")]
        typo = (frame["close"] < frame["low"] / 2) | (frame["close"] > frame["high"] * 2)
        inside = frame["close"].clip(frame["low"], frame["high"])
        # Una apertura fuera del rango del día es un precio viejo.
        opened = frame["open"].clip(frame["low"], frame["high"])
        return frame.assign(open=opened, close=frame["close"].mask(typo & (inside > 0), inside))

    calendar = read("ES=F").index
    parts = {}
    for symbol in [*CONTRACTS, VOLATILITY]:
        frame = read(symbol)
        roll = pd.Series(False, index=frame.index)
        if symbol == VOLATILITY:
            # Rendimientos: su precio cae sin parar y se reagrupa cada pocos años.
            previous = frame["close"].shift()
            night = frame["open"] / previous - 1
            session = frame["close"] / previous - 1 - night
        else:
            roll = roll_days(symbol, frame.index)
            # Con festivos, Yahoo cambia a veces una sesión antes o después de lo previsto.
            jump = frame["close"].diff().abs()
            usual = jump.rolling(60, min_periods=20).median().shift()
            near = roll | roll.shift(1, fill_value=False) | roll.shift(-1, fill_value=False)
            roll |= near & (jump > 10 * usual)
            night = (frame["open"] - frame["close"].shift()).mask(roll, 0.0)
            session = frame["close"] - frame["open"]
        parts[symbol] = pd.DataFrame({"night": night, "session": session, "roll": roll}).iloc[1:]
    out = {}
    for field in ("night", "session", "roll"):
        table = pd.DataFrame({k: v[field] for k, v in parts.items()}).astype(float)
        started = table.notna().astype(int).cummax()
        # Lo que se mueve un mercado cuando el S&P 500 no abre pasa a la sesión siguiente.
        grouped = calendar[np.minimum(calendar.searchsorted(table.index), len(calendar) - 1)]
        rows = table.groupby(grouped)
        table = rows.max() if field == "roll" else rows.sum(min_count=1)
        started = started.groupby(grouped).max()
        out[field] = table.fillna(0.0).where(started.astype(bool))
    return out


def side_costs(columns: pd.Index) -> np.ndarray:
    """Costo por lado en las unidades de cada mercado."""
    return np.array([0.0005 if c == VOLATILITY else CONTRACTS[c].side_cost for c in columns])
