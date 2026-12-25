"""Barras SINTÉTICAS para probar el sistema. No dicen nada sobre mercados reales.

Cada día tiene un factor común con volatilidad persistente. En el régimen inicial una
parte del movimiento de la primera media hora continúa después, así que seguir la
tendencia gana por construcción. Desde ``change_day`` ese efecto se invierte y sube la
volatilidad, para comprobar que el aviso de reentrenamiento salta.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..data.calendar import sessions
from ..data.schema import COLUMNS

BETAS = {"SPY": (1.0, 480.0, 9e5), "QQQ": (1.25, 410.0, 6e5)}


def synthetic_bars(
    days: int, *, change_day: int | None = None, start: str = "2024-01-02", seed: int = 1
) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    table = sessions(start, pd.Timestamp(start) + pd.Timedelta(days=2 * days + 10)).iloc[:days]
    prices = {s: p for s, (_, p, _) in BETAS.items()}
    parts: dict[str, list[pd.DataFrame]] = {s: [] for s in BETAS}
    log_vol = 0.0
    for d, day in enumerate(table.itertuples()):
        changed = change_day is not None and d >= change_day
        log_vol = 0.9 * log_vol + rng.normal(0, 0.1)
        vol = 0.008 * np.exp(log_vol) * (2.2 if changed else 1.0)
        index = pd.date_range(day.open, day.close, freq="5min", inclusive="left").as_unit("ns")
        n = len(index)
        shape = 0.6 + 1.6 * np.linspace(-1, 1, n) ** 2
        noise = vol / np.sqrt(n) * np.sqrt(shape / shape.mean())
        market = rng.normal(0, 1, n) * noise
        market[6:] += (-0.5 if changed else 0.35) * market[:6].sum() / (n - 6)
        for sym, (beta, _, volume) in BETAS.items():
            steps = beta * market + rng.normal(0, 0.3, n) * noise
            closes = prices[sym] * np.exp(np.cumsum(steps))
            opens = np.r_[prices[sym], closes[:-1]]
            wick = np.abs(rng.normal(0, 0.3, (2, n))) * noise
            traded = volume * shape * np.exp(0.5 * log_vol + rng.normal(0, 0.25, n))
            frame = np.c_[
                opens,
                np.maximum(opens, closes) * (1 + wick[0]),
                np.minimum(opens, closes) * (1 - wick[1]),
                closes,
                np.round(traded),
            ]
            parts[sym].append(pd.DataFrame(frame, index=index, columns=COLUMNS))
            prices[sym] = closes[-1] * np.exp(rng.normal(0, 0.003))
    return {s: pd.concat(p).rename_axis("timestamp") for s, p in parts.items()}
