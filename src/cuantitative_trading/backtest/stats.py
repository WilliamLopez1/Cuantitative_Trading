"""Resumen estadístico de rendimientos diarios."""

from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

SESSIONS_PER_YEAR = 252


def annual_sharpe(returns: np.ndarray, axis: int = -1) -> np.ndarray:
    """Sharpe anualizado, con tipo sin riesgo cero. NaN si no hay variación."""
    sd = returns.std(axis=axis, ddof=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = returns.mean(axis=axis) / sd * np.sqrt(SESSIONS_PER_YEAR)
    return np.where(sd > 0, ratio, np.nan)


@lru_cache(maxsize=1)
def bootstrap_indices(n: int, samples: int, mean_block: int, seed: int) -> np.ndarray:
    """Bootstrap estacionario (Politis y Romano): bloques de longitud aleatoria."""
    rng = np.random.default_rng(seed)
    out = np.empty((samples, n), dtype=np.int64)
    out[:, 0] = rng.integers(n, size=samples)
    for t in range(1, n):
        restart = rng.random(samples) < 1 / mean_block
        out[:, t] = np.where(restart, rng.integers(n, size=samples), (out[:, t - 1] + 1) % n)
    out.flags.writeable = False  # se comparte entre llamadas
    return out


def summarize(
    returns: pd.Series,
    reference: pd.Series | None = None,
    samples: int = 5000,
    mean_block: int = 5,
    seed: int = 7,
) -> dict[str, float]:
    """Métricas con intervalos del 95 %. `reference` se compara día a día (pareada)."""
    r = returns.to_numpy(float)
    equity = np.r_[1.0, np.cumprod(1 + r)]
    out = {
        "sessions": len(r),
        "total_return": equity[-1] - 1,
        "annual_return": equity[-1] ** (SESSIONS_PER_YEAR / len(r)) - 1,
        "annual_volatility": r.std(ddof=1) * np.sqrt(SESSIONS_PER_YEAR) if len(r) > 1 else np.nan,
        "sharpe": float(annual_sharpe(r)) if len(r) > 1 else np.nan,
        "max_drawdown": float((1 - equity / np.maximum.accumulate(equity)).max()),
    }
    if len(r) < 20:
        return out
    idx = bootstrap_indices(len(r), samples, mean_block, seed)
    sharpes = annual_sharpe(r[idx])
    if np.isfinite(sharpes).any():
        out["sharpe_low"], out["sharpe_high"] = np.nanpercentile(sharpes, [2.5, 97.5])
    out["mean_daily_low"], out["mean_daily_high"] = np.percentile(r[idx].mean(axis=1), [2.5, 97.5])
    if reference is not None:
        if not reference.index.equals(returns.index):
            raise ValueError("la referencia debe tener las mismas fechas")
        diff = r - reference.to_numpy(float)
        out["excess_daily"] = diff.mean()
        out["excess_daily_low"], out["excess_daily_high"] = np.percentile(
            diff[idx].mean(axis=1), [2.5, 97.5]
        )
    return out
