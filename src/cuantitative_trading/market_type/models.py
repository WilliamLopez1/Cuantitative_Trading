"""Modelos del tipo de mercado y su evaluación reentrenando cada año."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .filters import HiddenMarkov, Kalman, change_point, standardize
from .labels import HALF, direction, trend_t, truth

FIRST_TRAIN = 2000
# scikit-learn 1.10 cambia C por alpha = 1 / C; Python 3.11 se queda en la 1.9.
PENALTY = {"alpha": 10.0} if "alpha" in LogisticRegression().get_params() else {"C": 0.1}
MODELS = ["regla", "markov", "kalman", "cambio", "logistica", "arboles"]


def static_features(close: pd.Series, vix: pd.Series | None = None) -> pd.DataFrame:
    """Medidas que no necesitan entrenamiento. Cada fila solo usa datos hasta ese día."""
    returns = np.log(close).diff()
    z = standardize(returns)
    out = pd.DataFrame(index=close.index)
    out["ret"], out["z"] = returns, z
    for window in (5, 10, 20, 60, 120):
        out[f"t{window}"] = trend_t(returns, window)
    rule = direction(out["t20"])
    for value in (0, 2):
        out[f"rule{value}"] = (rule == value).astype(float).where(rule.notna())
    volatility = returns.rolling(20).std()
    out["log_vol"] = np.log(volatility)
    out["vol_ratio"] = np.log(volatility / returns.rolling(250).std())
    out["vol_short"] = np.log(returns.rolling(5).std() / volatility)
    out["vol_rank"] = volatility.expanding(min_periods=500).rank(pct=True)
    out["ma200"] = np.log(close / close.rolling(200).mean()) / (volatility * np.sqrt(200))
    out["drawdown"] = np.log(close / close.rolling(250).max()) / (volatility * np.sqrt(250))
    if vix is not None:
        level = np.log(vix.reindex(close.index).ffill())
        out["vix"], out["vix_change"] = level, level - level.rolling(20).mean()
    valid = z.notna().to_numpy()
    cp = np.full((len(z), 2), np.nan)
    cp[valid] = change_point(z[valid].to_numpy())
    out["cp_trend"], out["cp_age"] = cp.T
    return out


COMBINED = [
    *(f"t{w}" for w in (5, 10, 20, 60, 120)),
    *("vol_ratio", "vol_short", "vol_rank", "ma200", "drawdown"),
    *("cp_trend", "cp_age", "kalman", "hmm0", "hmm1", "hmm2"),
]


def columns(model: str, vix: bool) -> list[str]:
    combined = [*COMBINED, "vix", "vix_change"] if vix else COMBINED
    return {
        "regla": ["rule0", "rule2"],
        "markov": ["hmm0", "hmm1", "hmm2"],
        "kalman": ["kalman"],
        "cambio": ["cp_trend"],
        "logistica": combined,
        "arboles": combined,
    }[model]


def classifier(model: str):
    if model == "arboles":
        return HistGradientBoostingClassifier(
            learning_rate=0.03,
            max_iter=150,
            max_depth=3,
            min_samples_leaf=200,
            early_stopping=False,
            random_state=0,
        )
    return make_pipeline(StandardScaler(), LogisticRegression(**PENALTY, max_iter=1000))


def predict_block(
    seen: pd.DataFrame,
    known: pd.DataFrame,
    test: pd.DataFrame,
    models: list[str],
    used: dict[str, list[str]],
) -> pd.DataFrame:
    """Entrena con las respuestas ya conocidas (`known`) y predice `test`.

    Columnas (objetivo, modelo, clase). El modelo `base` son las frecuencias pasadas.
    """
    block = {}
    for target in known:
        y = known[target].dropna()
        for label in (0, 1, 2) if "direction" in target else (0, 1):
            block[target, "base", label] = np.full(len(test), (y == label).mean())
        for model in models:
            names = used[model]
            if "volatility" in target and model == "regla":
                names = ["vol_rank"]
            fitted = classifier(model).fit(seen.loc[y.index, names].to_numpy(), y.astype(int))
            probability = fitted.predict_proba(test[names].to_numpy())
            for k, label in enumerate(fitted.classes_):
                block[target, model, label] = probability[:, k]
    return pd.DataFrame(block, index=test.index)


def walk_forward(
    close: pd.Series,
    vix: pd.Series | None = None,
    models: list[str] = MODELS,
    targets: tuple[str, ...] = ("now_direction", "next_direction"),
    refit: int = 252,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Probabilidades diarias fuera de muestra y respuestas correctas."""
    base = static_features(close, vix).dropna()
    answers = truth(np.log(close).diff()).reindex(base.index)
    used = {model: columns(model, vix is not None) for model in models}
    parts = []
    for start in range(FIRST_TRAIN, len(base), refit):
        seen = base.iloc[: min(start + refit, len(base))].copy()
        pair = seen[["ret", "log_vol"]].to_numpy()
        hmm = HiddenMarkov().fit(pair[:start])
        seen[["hmm0", "hmm1", "hmm2"]] = hmm.transform(pair)
        z = seen["z"].to_numpy()
        seen["kalman"] = Kalman().fit(z[:start]).transform(z)
        # Las respuestas de las últimas HALF sesiones aún no se conocían.
        known = answers[list(targets)].iloc[: start - HALF]
        parts.append(predict_block(seen, known, seen.iloc[start:], models, used))
    out = pd.concat(parts).fillna(0.0)
    return out, answers.reindex(out.index).assign(rule_t=base["t20"])


def decide(probabilities: pd.DataFrame, target: str, model: str) -> pd.Series:
    """Clase más probable en relación con su frecuencia pasada (acierto equilibrado)."""
    ratio = probabilities[target][model] / probabilities[target]["base"]
    return ratio.idxmax(axis=1).astype(float)
