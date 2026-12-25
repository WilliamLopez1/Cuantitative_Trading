"""Referencia validada contra la que se compara la simulación.

El archivo de validación es un JSON con ``strategy``, ``status``, ``validated_from``,
``validated_to`` y ``daily_returns`` (fecha ISO a retorno neto fuera de muestra). Debe
corresponder a los mismos símbolos y al mismo reparto que se simulan. Las características
de los datos se calculan aquí con las barras del mismo periodo.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

STATUSES = ("accepted", "inconclusive", "rejected", "example")
FEATURES = ("volatilidad", "tendencia")


def day_features(df: pd.DataFrame) -> list[float]:
    """Resumen de una sesión: volatilidad (en logaritmo) y tendencia.

    La tendencia es el movimiento neto del día dividido por la suma de los movimientos
    de cada barra: 1 es una línea recta y 0 es ir y volver. El volumen no se usa porque
    algunas fuentes, como Yahoo, no lo dan fiable.
    """
    steps = np.diff(np.log(np.r_[df["open"].iat[0], df["close"].to_numpy()]))
    path = np.abs(steps).sum()
    return [
        float(np.log(np.sqrt(np.mean(steps**2)) + 1e-6)),
        float(abs(steps.sum()) / path) if path > 0 else 0.0,
    ]


def feature_names(symbols: list[str]) -> list[str]:
    return [f"{s} {f}" for s in sorted(symbols) for f in FEATURES]


def features_on(bars: dict[str, pd.DataFrame], day: str) -> list[float] | None:
    """Características de todos los símbolos en ``day``; ``None`` si falta alguno."""
    out: list[float] = []
    for sym in sorted(bars):
        df = bars[sym]
        start = pd.Timestamp(day, tz=df.index.tz)
        lo, hi = df.index.searchsorted([start, start + pd.DateOffset(days=1)])
        if lo == hi:
            return None
        out += day_features(df.iloc[lo:hi])
    return out


@dataclass(frozen=True)
class Baseline:
    strategy: str
    status: str
    validated_from: str
    validated_to: str
    daily_returns: list[float]
    feature_names: list[str]
    features: list[list[float]]

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError(f"status debe ser uno de {STATUSES}, no {self.status!r}")
        if date.fromisoformat(self.validated_from) > date.fromisoformat(self.validated_to):
            raise ValueError("validated_from es posterior a validated_to")
        if not np.isfinite(self.daily_returns).all():
            raise ValueError("daily_returns contiene valores no numéricos")

    @property
    def id(self) -> str:
        text = json.dumps(asdict(self), sort_keys=True)
        return hashlib.sha256(text.encode()).hexdigest()[:12]

    @classmethod
    def build(cls, validation: dict, bars: dict[str, pd.DataFrame]) -> Baseline:
        first, last = validation["validated_from"], validation["validated_to"]
        days = sorted(
            {d.date().isoformat() for df in bars.values() for d in df.index.normalize().unique()}
        )
        rows = [features_on(bars, d) for d in days if first <= d <= last]
        return cls(
            strategy=validation["strategy"],
            status=validation["status"],
            validated_from=first,
            validated_to=last,
            daily_returns=[float(r) for _, r in sorted(validation["daily_returns"].items())],
            feature_names=feature_names(list(bars)),
            features=[r for r in rows if r is not None],
        )

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self)), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> Baseline:
        return cls(**json.loads(path.read_text(encoding="utf-8")))
