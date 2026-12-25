"""Sharpe, su incertidumbre y bootstrap estacionario.

Los Sharpe de este archivo son por sesión, salvo que se anualicen explícitamente.
"""

from typing import NamedTuple

import numpy as np
from scipy import stats

SESSIONS_PER_YEAR = 252


def sharpe(x: np.ndarray) -> np.ndarray:
    """Sharpe por sesión de cada columna. Una serie sin movimiento vale 0."""
    x = np.asarray(x, dtype=float)
    sd = x.std(axis=0, ddof=1)
    return np.divide(x.mean(axis=0), sd, out=np.zeros_like(sd), where=sd > 0)


def max_drawdown(x: np.ndarray) -> float:
    """Mayor caída desde un máximo, como número negativo."""
    wealth = np.concatenate([[1.0], np.cumprod(1 + np.asarray(x, dtype=float))])
    return float((wealth / np.maximum.accumulate(wealth) - 1).min())


def probabilistic_sharpe(x: np.ndarray, threshold: float = 0.0) -> float:
    """Probabilidad de que el Sharpe verdadero supere `threshold` (Bailey y López de Prado, 2012).

    Corrige por asimetría y colas gruesas, pero no por autocorrelación.
    """
    x = np.asarray(x, dtype=float)
    if np.ptp(x) == 0:
        return 0.0
    sr = float(sharpe(x))
    skew = stats.skew(x)
    kurt = stats.kurtosis(x, fisher=False)
    variance = (1 - skew * sr + (kurt - 1) / 4 * sr**2) / (len(x) - 1)
    return float(stats.norm.cdf((sr - threshold) / np.sqrt(variance)))


def expected_max_sharpe(trial_sharpes: np.ndarray, n_trials: int) -> float:
    """Mejor Sharpe esperable por pura suerte tras `n_trials` intentos."""
    if n_trials < 2:
        return 0.0
    trial_sharpes = np.asarray(trial_sharpes, dtype=float)
    if len(trial_sharpes) < 2:
        raise ValueError("Hacen falta al menos dos variantes para estimar su dispersión.")
    q1 = stats.norm.ppf(1 - 1 / n_trials)
    q2 = stats.norm.ppf(1 - 1 / (n_trials * np.e))
    return float(trial_sharpes.std(ddof=1) * ((1 - np.euler_gamma) * q1 + np.euler_gamma * q2))


def deflated_sharpe(x: np.ndarray, trial_sharpes: np.ndarray, n_trials: int | None = None) -> float:
    """Sharpe deflactado (Bailey y López de Prado, 2014), con la dispersión acotada.

    Sin ventaja, los Sharpe de los intentos se dispersan como mucho 1/sqrt(sesiones). Una
    dispersión mayor viene de variantes que pierden de verdad, no de la suerte, y sin esta
    cota probar reglas muy malas haría imposible aceptar una buena.
    """
    n = len(trial_sharpes) if n_trials is None else n_trials
    threshold = expected_max_sharpe(trial_sharpes, n)
    if threshold > 0:
        threshold *= min(1.0, 1 / np.sqrt(len(x)) / np.std(trial_sharpes, ddof=1))
    return probabilistic_sharpe(x, threshold)


def optimal_block_length(x: np.ndarray) -> float:
    """Bloque medio para el bootstrap estacionario (Politis y White, 2004; corrección de 2009)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if np.ptp(x) == 0:
        return 1.0
    x = x - x.mean()
    k_n = max(5, int(np.ceil(np.sqrt(np.log10(n)))))
    m_max = min(int(np.ceil(np.sqrt(n))) + k_n, n - 1)
    autocov = np.array([x[: n - k] @ x[k:] / n for k in range(m_max + 1)])
    significant = np.abs(autocov[1:] / autocov[0]) > 2 * np.sqrt(np.log10(n) / n)

    # Primer rezago tras el cual k_n autocorrelaciones seguidas son despreciables.
    m = next(
        (i for i in range(m_max - k_n + 1) if not significant[i : i + k_n].any()),
        int(np.flatnonzero(significant)[-1]) + 1 if significant.any() else 0,
    )
    lags = np.arange(1, min(2 * max(m, 1), m_max) + 1)
    weights = np.clip(2 * (1 - lags / (2 * max(m, 1))), 0, 1)
    long_run = autocov[0] + 2 * np.sum(weights * autocov[lags])
    slope = 2 * np.sum(weights * lags * autocov[lags])
    if long_run <= 0:
        return 1.0
    block = (2 * slope**2 / (2 * long_run**2)) ** (1 / 3) * n ** (1 / 3)
    return float(np.clip(block, 1, np.ceil(min(3 * np.sqrt(n), n / 3))))


def stationary_indices(n: int, block: float, n_boot: int, rng: np.random.Generator) -> np.ndarray:
    """Índices (n_boot, n) del bootstrap estacionario de Politis y Romano (1994)."""
    new_block = rng.random((n_boot, n)) < 1 / block
    new_block[:, 0] = True
    starts = rng.integers(0, n, (n_boot, n))
    t = np.arange(n)
    last_start = np.maximum.accumulate(np.where(new_block, t, 0), axis=1)
    return (np.take_along_axis(starts, last_start, axis=1) + t - last_start) % n


class SharpeInterval(NamedTuple):
    sharpe: float
    low: float
    high: float
    p_value: float
    """Valor p unilateral de "el rendimiento medio no es positivo"."""


def bootstrap_sharpe(
    x: np.ndarray, confidence: float, n_boot: int, rng: np.random.Generator
) -> SharpeInterval:
    """Sharpe ANUALIZADO con intervalo bilateral y valor p, robustos a la dependencia temporal."""
    x = np.asarray(x, dtype=float)
    if np.ptp(x) == 0:
        return SharpeInterval(0.0, 0.0, 0.0, 1.0)
    idx = stationary_indices(len(x), optimal_block_length(x), n_boot, rng)
    boot = sharpe(x[idx].T)
    sr = float(sharpe(x))
    tail = (1 - confidence) / 2
    low, high = np.quantile(boot, [tail, 1 - tail])
    p_value = (1 + np.sum(boot - sr >= sr)) / (n_boot + 1)
    year = np.sqrt(SESSIONS_PER_YEAR)
    return SharpeInterval(sr * year, float(low) * year, float(high) * year, float(p_value))


def sessions_needed(annual_sharpe: float, alpha: float = 0.05, power: float = 0.8) -> float:
    """Sesiones para detectar ese Sharpe con la potencia dada (aproximación normal, una prueba)."""
    if annual_sharpe <= 0:
        return float("inf")
    z = stats.norm.ppf(1 - alpha) + stats.norm.ppf(power)
    return float((z / annual_sharpe) ** 2 * SESSIONS_PER_YEAR)
