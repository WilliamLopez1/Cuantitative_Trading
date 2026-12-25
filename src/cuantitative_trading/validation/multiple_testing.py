"""Pruebas que tienen en cuenta que se eligió la mejor de muchas variantes."""

from itertools import combinations

import numpy as np

from .stats import optimal_block_length, stationary_indices


def spa_pvalue(returns: np.ndarray, n_boot: int, rng: np.random.Generator) -> float:
    """Prueba SPA de Hansen (2005), versión consistente, frente a no operar.

    Hipótesis nula: ninguna variante tiene rendimiento medio positivo. Remuestrea todas
    las variantes a la vez, así que respeta la correlación entre ellas.
    """
    x = np.asarray(returns, dtype=float)
    x = x[:, np.ptp(x, axis=0) > 0]
    n, k = x.shape
    if k == 0:
        return 1.0
    block = max(optimal_block_length(x[:, j]) for j in range(k))
    idx = stationary_indices(n, block, n_boot, rng)
    counts = np.stack([np.bincount(row, minlength=n) for row in idx])
    mean = x.mean(axis=0)
    boot_mean = counts @ x / n
    se = np.sqrt(np.mean((boot_mean - mean) ** 2, axis=0))

    observed = max(0.0, float((mean / se).max()))
    # Las variantes claramente malas no se recentran, para que no resten potencia.
    keep = mean >= -se * np.sqrt(2 * np.log(np.log(n)))
    boot = np.maximum(0.0, ((boot_mean - mean * keep) / se).max(axis=1))
    return float((1 + np.sum(boot >= observed)) / (n_boot + 1)) if observed > 0 else 1.0


def backtest_overfitting_probability(returns: np.ndarray, n_blocks: int = 10) -> float:
    """PBO por validación cruzada combinatoria (Bailey y otros, 2015).

    Frecuencia con que la mejor variante en una mitad de los datos queda por debajo de la
    mediana en la otra. Si todas las variantes son igual de buenas también ronda 0,5, así
    que sirve como diagnóstico y no como prueba de que falte ventaja.
    """
    x = np.asarray(returns, dtype=float)
    k = x.shape[1]
    if k < 2:
        return float("nan")
    blocks = np.array_split(x, n_blocks)
    size = np.array([len(b) for b in blocks])
    total = np.array([b.sum(axis=0) for b in blocks])
    squares = np.array([(b**2).sum(axis=0) for b in blocks])

    def block_sharpe(chosen: list[int]) -> np.ndarray:
        n = size[chosen].sum()
        mean = total[chosen].sum(axis=0) / n
        sd = np.sqrt(np.maximum(squares[chosen].sum(axis=0) - n * mean**2, 0) / (n - 1))
        return np.divide(mean, sd, out=np.zeros_like(sd), where=sd > 0)

    below = []
    for chosen in combinations(range(n_blocks), n_blocks // 2):
        best = int(np.argmax(block_sharpe(list(chosen))))
        out = block_sharpe([i for i in range(n_blocks) if i not in chosen])
        rank = np.sum(out < out[best]) + (np.sum(out == out[best]) + 1) / 2
        below.append(rank / (k + 1) <= 0.5)
    return float(np.mean(below))
