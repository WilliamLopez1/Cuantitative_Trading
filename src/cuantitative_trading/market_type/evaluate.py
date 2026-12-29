"""Notas de los modelos, con intervalos por bootstrap de bloques."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..backtest.stats import bootstrap_indices
from .labels import direction
from .models import decide

DAILY_BLOCK = 63


def _balanced(hit: np.ndarray, y: np.ndarray, classes: np.ndarray) -> np.ndarray:
    """Acierto medio por clase. Admite una matriz de remuestreos (muestras, días)."""
    rates = []
    for c in classes:
        mask = y == c
        with np.errstate(invalid="ignore", divide="ignore"):
            rates.append((hit * mask).sum(axis=-1) / mask.sum(axis=-1))
    return np.nanmean(rates, axis=0)


def score(
    probabilities: pd.DataFrame,
    answers: pd.DataFrame,
    target: str,
    block: int = DAILY_BLOCK,
    samples: int = 1000,
) -> pd.DataFrame:
    """Una fila por modelo. Los intervalos son del 95 % y las diferencias, frente a la regla."""
    y = answers[target].dropna()
    p = probabilities.loc[y.index]
    truth = y.to_numpy().astype(int)
    classes = np.unique(truth)
    idx = bootstrap_indices(len(y), samples, block, seed=7)
    rows = np.arange(len(y))

    def losses(model):
        return -np.log(np.clip(p[target][model].to_numpy()[rows, truth], 1e-6, 1))

    base = losses("base")
    hits, out = {}, []
    models = [m for m in p[target].columns.get_level_values(0).unique() if m != "base"]
    for model in models:
        guess = decide(p, target, model)
        if model == "regla" and "direction" in target:
            guess = direction(answers["rule_t"].loc[y.index])
        hits[model] = (guess.to_numpy() == truth).astype(float)
    for model in models:
        loss = losses(model)
        hit = hits[model]
        balanced = _balanced(hit[idx], truth[idx], classes)
        gain = balanced - _balanced(hits["regla"][idx], truth[idx], classes)
        skill = 1 - loss[idx].mean(axis=1) / base[idx].mean(axis=1)
        row = {
            "model": model,
            "days": len(y),
            "accuracy": hit.mean(),
            "balanced": _balanced(hit, truth, classes),
            "skill": 1 - loss.mean() / base.mean(),
        }
        for name, draws in (("balanced", balanced), ("gain", gain), ("skill", skill)):
            row[f"{name}_low"], row[f"{name}_high"] = np.percentile(draws, [2.5, 97.5])
        row["gain"] = row["balanced"] - _balanced(hits["regla"], truth, classes)
        out.append(row)
    return pd.DataFrame(out).set_index("model")


def shuffled(close: pd.Series, seed: int) -> pd.Series:
    """Mismo mercado sin fases de dirección: baraja los rendimientos normalizados.

    Conserva el recorrido de la volatilidad y la subida media.
    """
    returns = np.log(close).diff().iloc[1:]
    volatility = np.sqrt((returns**2).ewm(halflife=20).mean())
    noise = np.random.default_rng(seed).permutation((returns / volatility).to_numpy())
    path = np.exp(np.r_[0.0, np.cumsum(noise * volatility.to_numpy())])
    return pd.Series(close.iloc[0] * path, index=close.index)
