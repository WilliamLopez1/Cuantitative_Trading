"""Biblioteca de «vectores»: una lógica, en un mercado y en una dirección.

Todos deciden con el cierre y operan en la apertura siguiente. Se simulan a la vez, con el tamaño
de cada operación fijado por la volatilidad del día de entrada: el resultado de un vector está en
«veces su riesgo diario», comparable entre mercados.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

VOL_SPAN = 20


@dataclass(frozen=True)
class Logic:
    """Parámetros en sesiones. `stop` en veces la volatilidad diaria de la entrada."""

    kind: str
    entry: float
    exit: float
    stop: float
    limit: int
    """Máximo de sesiones con la posición abierta."""

    def scaled(self, factor: float) -> Logic:
        """Vecino: todos los parámetros multiplicados por `factor`."""
        whole = self.kind in ("ruptura", "caidas", "bandas")
        entry = max(2, round(self.entry * factor)) if whole else self.entry * factor
        out = self.exit if self.kind in ("rsi", "bandas") else max(2, round(self.exit * factor))
        return replace(
            self,
            entry=entry,
            exit=out,
            stop=self.stop * factor,
            limit=max(2, round(self.limit * factor)),
        )


LIBRARY = {
    "ruptura_lenta": Logic("ruptura", 50, 25, 5, 250),
    "ruptura_media": Logic("ruptura", 20, 10, 4, 60),
    "ruptura_rapida": Logic("ruptura", 10, 5, 3, 20),
    "rebote_caidas": Logic("caidas", 3, 5, 4, 10),
    "rebote_rsi": Logic("rsi", 25, 55, 4, 10),
    "rebote_bandas": Logic("bandas", 20, 2, 4, 20),
    "golpe_seguir": Logic("golpe", 2, 5, 3, 5),
    "golpe_contra": Logic("golpe_contra", 2, 5, 3, 5),
}


def volatility(changes: np.ndarray, per_day: int = 1) -> np.ndarray:
    """Desviación exponencial por barra, con la mitad de la de un año como mínimo."""
    square = pd.DataFrame(changes).pow(2)
    span = VOL_SPAN * per_day
    fast = square.ewm(span=span, min_periods=span).mean()
    slow = square.rolling(250 * per_day, min_periods=60 * per_day).mean()
    return np.sqrt(np.fmax(fast, slow / 4)).where(fast.notna()).to_numpy()


def _rsi(changes: pd.DataFrame, days: int = 4) -> pd.DataFrame:
    up = changes.clip(lower=0).ewm(alpha=1 / days, min_periods=days).mean()
    down = (-changes.clip(upper=0)).ewm(alpha=1 / days, min_periods=days).mean()
    return 100 * up / (up + down).where(up + down > 0)


def long_signals(changes: np.ndarray, vol: np.ndarray, logic: Logic) -> tuple:
    """(entrar, salir) del lado comprador. El vendedor usa los cambios con el signo opuesto."""
    moves = pd.DataFrame(changes)
    path = moves.fillna(0.0).cumsum().where(moves.notna())
    if logic.kind == "ruptura":
        enter = path > path.shift().rolling(int(logic.entry)).max()
        leave = path < path.shift().rolling(int(logic.exit)).min()
    elif logic.kind == "caidas":
        trend = path.rolling(200).mean()
        falls = (moves < 0).rolling(int(logic.entry)).sum() == logic.entry
        enter = falls & (trend > trend.shift())
        leave = path > path.rolling(int(logic.exit)).mean()
    elif logic.kind == "rsi":
        rsi = _rsi(moves)
        enter = rsi < logic.entry
        leave = rsi > logic.exit
    elif logic.kind == "bandas":
        window = path.rolling(int(logic.entry))
        enter = path < window.mean() - logic.exit * window.std()
        leave = path > window.mean()
    else:
        previous = pd.DataFrame(vol).shift().to_numpy()
        with np.errstate(invalid="ignore"):
            hit = changes > logic.entry * previous
            if logic.kind == "golpe_contra":
                hit = changes < -logic.entry * previous
        return hit & np.isfinite(vol), np.zeros_like(hit)
    return enter.to_numpy() & np.isfinite(vol), leave.to_numpy()


def hold(path, vol, enter, leave, stop, limit) -> tuple[np.ndarray, np.ndarray]:
    """(posición decidida en cada cierre, volatilidad de la entrada). Recorre las sesiones.

    `path` y `vol` son del lado comprador; todas las matrices son sesiones por vectores.
    """
    sessions, count = path.shape
    position = np.zeros((sessions, count), dtype=bool)
    size = np.full((sessions, count), np.nan)
    inside = np.zeros(count, dtype=bool)
    price, risk, days = np.zeros(count), np.ones(count), np.zeros(count)
    for t in range(sessions):
        days += inside
        out = inside & (leave[t] | (path[t] - price < -stop * risk) | (days >= limit))
        new = enter[t] & ~inside
        inside = (inside & ~out) | new
        price = np.where(new, path[t], price)
        risk = np.where(new, vol[t], risk)
        days = np.where(new, 0, days)
        position[t] = inside
        size[t] = risk
    return position, size


@dataclass
class Trades:
    """Resultado de muchos vectores: diario y por operación, en veces el riesgo diario."""

    daily: np.ndarray
    owner: np.ndarray
    """Vector de cada operación, y a continuación su sesión de cierre y su resultado."""
    closed: np.ndarray
    result: np.ndarray
    units: np.ndarray
    """Unidades de precio que se tienen durante la sesión, por unidad de riesgo; cero si no hay."""


def settle(position, size, night, session, roll, cost, late: bool = False) -> Trades:
    """Resultado neto. `cost` por lado; mantener al cambiar de contrato paga dos lados.

    Con `late`, opera en el cierre de la sesión siguiente en vez de en su apertura.
    """
    before = np.vstack([np.zeros((1, position.shape[1]), bool), position[:-1]])
    older = np.vstack([np.zeros((2, position.shape[1]), bool), position[:-2]])
    now, last = (older, np.vstack([older[:1], older[:-1]])) if late else (before, older)
    held_risk = np.vstack([size[:1], size[:-1]])
    if late:
        held_risk = np.vstack([held_risk[:1], held_risk[:-1]])
    gone_risk = np.vstack([held_risk[:1], held_risk[:-1]])
    night, session = np.nan_to_num(night), np.nan_to_num(session)
    if late:
        gain = now * (night + session) / held_risk
        gain -= cost * (now & ~last) / held_risk + 2 * cost * (now & (roll > 0)) / held_risk
        ends = now & ~np.vstack([now[1:], np.zeros((1, now.shape[1]), bool)])
        gain -= cost * ends / held_risk
        daily = np.nan_to_num(gain)
        opened = now & ~last
    else:
        opened, ends = now & ~last, last & ~now
        kept = now & last
        daily = np.where(now, session / held_risk, 0.0)
        daily += np.where(kept, night / held_risk, 0.0) + np.where(ends, night / gone_risk, 0.0)
        daily -= cost * (opened / held_risk + np.where(ends, 1 / gone_risk, 0.0))
        daily -= np.where(kept & (roll > 0), 2 * cost / held_risk, 0.0)
        daily = np.nan_to_num(daily)
    units = np.nan_to_num(np.where(now, 1 / held_risk, 0.0))
    total = np.cumsum(daily, axis=0)
    prior = np.vstack([np.zeros((1, daily.shape[1])), total[:-1]])
    owner, closed = np.nonzero(ends.T)
    first_owner, first = np.nonzero(opened.T)
    # Una operación aún abierta al final no se cuenta. Entradas y salidas se alternan.
    counts = np.bincount(owner, minlength=daily.shape[1])
    order = (
        np.arange(len(first))
        - np.r_[0, np.cumsum(np.bincount(first_owner, minlength=daily.shape[1]))][first_owner]
    )
    first = first[order < counts[first_owner]]
    return Trades(daily, owner, closed, total[closed, owner] - prior[first, owner], units)
