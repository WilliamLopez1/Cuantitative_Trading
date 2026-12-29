"""Vigilancia estadística: ¿sigue comportándose la estrategia como se validó?

Tres comprobaciones, cada una con un umbral calibrado por simulación:

* **rendimiento**: CUSUM de los retornos diarios frente a la media validada;
* **caída**: caída máxima desde el pico;
* **datos**: distancia de Kolmogórov-Smirnov entre los últimos días y la referencia,
  mantenida varios días seguidos.

Los umbrales salen de remuestrear por bloques la propia referencia, incluyendo el error
con que se estimaron su media y su desviación. Se fijan para que la probabilidad de que
salte *cualquiera* de las tres en un año sin cambios no supere ``annual_false_alarm``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from .baseline import Baseline
from .config import MonitorConfig

Array = NDArray[np.float64]
CHECKS = ("rendimiento", "caida", "datos")
LEVELS = ("ok", "vigilar", "reentrenar")


def _blocks(rng, n: int, size: tuple[int, int], block: int) -> NDArray[np.int64]:
    """Índices de un remuestreo circular por bloques, de forma ``size``."""
    sims, length = size
    count = -(-length // block)
    starts = rng.integers(0, n, size=(sims, count, 1))
    return ((starts + np.arange(block)) % n).reshape(sims, -1)[:, :length]


def cusum(returns: Array, mean, sd, slack: float) -> Array:
    """Evidencia acumulada de que la media ha bajado; una fila por serie."""
    z = (np.atleast_2d(returns) - mean) / sd
    out = np.empty_like(z)
    s = np.zeros(len(z))
    for t in range(z.shape[1]):
        s = np.maximum(0.0, s - z[:, t] - slack)
        out[:, t] = s
    return out


def drawdown(returns: Array) -> Array:
    """Caída desde el pico (positiva), contando el capital inicial como primer pico."""
    wealth = np.cumprod(1 + np.atleast_2d(returns), axis=1)
    peak = np.maximum(1.0, np.maximum.accumulate(wealth, axis=1))
    return 1 - wealth / peak


def drift(reference: Array, live: Array, window: int, persistence: int) -> Array:
    """Distancia KS sostenida, de forma (días evaluables, características)."""
    days, k = len(live) - window + 1, reference.shape[1]
    if days < persistence:
        return np.empty((0, k))
    # Se evalúa en los cuantiles de la referencia, suficiente con ventanas cortas.
    levels = np.linspace(0.05, 0.95, 19)
    grid = np.quantile(reference, levels, axis=0)
    ref_cdf = (reference[:, None, :] <= grid).mean(axis=0)
    below = (live[:, None, :] <= grid).astype(np.float64)
    total = np.concatenate([np.zeros((1, *below.shape[1:])), below.cumsum(axis=0)])
    rolling = (total[window:] - total[:-window]) / window
    distance = np.abs(rolling - ref_cdf).max(axis=1)
    return np.lib.stride_tricks.sliding_window_view(distance, persistence, axis=0).min(axis=-1)


@dataclass(frozen=True)
class Calibration:
    alarm: dict[str, float]
    watch: dict[str, float]
    mean: float
    sd: float
    slack: float
    cone: dict[str, list[float]]
    """Percentiles 5, 50 y 95 del capital esperado, por día en vivo."""
    detection: float | None
    """Probabilidad de avisar en un año si la ventaja desaparece. ``None`` si la referencia
    no ganaba: no hay ventaja que perder."""


def calibrate(baseline: Baseline, cfg: MonitorConfig) -> Calibration:
    returns = np.asarray(baseline.daily_returns, dtype=np.float64)
    features = np.asarray(baseline.features, dtype=np.float64)
    if min(len(returns), len(features)) < cfg.min_reference_days:
        raise ValueError(
            f"la referencia necesita al menos {cfg.min_reference_days} días; "
            f"tiene {len(returns)} retornos y {len(features)} días de datos"
        )
    mean, sd = float(returns.mean()), float(returns.std(ddof=1))
    if sd < 1e-12:
        raise ValueError("los retornos de referencia no varían")
    # Mitad del cambio que se quiere detectar (perder toda la ventaja): óptimo del CUSUM.
    slack = max(mean / sd / 2, 0.05)

    rng = np.random.default_rng(cfg.seed)
    size = (cfg.simulations, cfg.horizon_days)
    ref = returns[_blocks(rng, len(returns), (cfg.simulations, len(returns)), cfg.return_block)]
    ref_mean, ref_sd = ref.mean(axis=1, keepdims=True), ref.std(axis=1, ddof=1, keepdims=True)
    live = returns[_blocks(rng, len(returns), size, cfg.return_block)]

    # Datos: la referencia simulada y los días «en vivo» salen de mitades distintas. Si
    # compartieran días se parecerían demasiado y habría más falsos avisos de lo previsto.
    data_sims = min(cfg.simulations, 1000)
    n, half = len(features), len(features) // 2
    cut = rng.integers(0, n, size=(data_sims, 1))
    ref_ix = _blocks(rng, half, (data_sims, n), cfg.feature_block) + cut
    live_ix = _blocks(rng, half, (data_sims, cfg.horizon_days), cfg.feature_block) + cut + half
    null = {
        "rendimiento": cusum(live, ref_mean, ref_sd, slack).max(axis=1),
        "caida": drawdown(live).max(axis=1),
        "datos": np.array(
            [
                drift(
                    features[a % n], features[b % n], cfg.feature_window, cfg.persistence_days
                ).max()
                for a, b in zip(ref_ix, live_ix, strict=True)
            ]
        ),
    }

    def limits(probability: float) -> dict[str, float]:
        # Bonferroni: el presupuesto de falsos avisos se reparte entre las comprobaciones.
        q = 1 - probability / len(CHECKS)
        return {k: float(np.quantile(v, q, method="higher")) for k, v in null.items()}

    alarm = limits(cfg.annual_false_alarm)

    def detected() -> float:
        path = live - mean
        hit = (cusum(path, ref_mean, ref_sd, slack).max(axis=1) > alarm["rendimiento"]) | (
            drawdown(path).max(axis=1) > alarm["caida"]
        )
        return float(hit.mean())

    cone = np.quantile(np.cumprod(1 + live, axis=1), [0.05, 0.5, 0.95], axis=0)
    return Calibration(
        alarm=alarm,
        watch=limits(cfg.annual_false_watch),
        mean=mean,
        sd=sd,
        slack=slack,
        cone={k: v.round(5).tolist() for k, v in zip(("p5", "p50", "p95"), cone, strict=True)},
        detection=detected() if mean > 0 else None,
    )


class Monitor:
    def __init__(self, baseline: Baseline, cfg: MonitorConfig | None = None) -> None:
        self.baseline = baseline
        self.cfg = cfg or MonitorConfig()
        self.calibration = calibrate(baseline, self.cfg)
        self._reference = np.asarray(baseline.features, dtype=np.float64)

    def evaluate(self, returns: list[float], features: list[list[float]]) -> dict:
        """Estado actual con los días posteriores a la validación."""
        cal, cfg = self.calibration, self.cfg
        live = np.asarray(returns, dtype=np.float64)
        values: dict[str, float | None] = {
            "rendimiento": float(cusum(live, cal.mean, cal.sd, cal.slack)[0, -1]),
            # La caída máxima, no la actual: es lo que se calibró.
            "caida": float(drawdown(live).max()),
            "datos": None,
        }
        details = {"rendimiento": "", "caida": "", "datos": ""}
        if features:
            stat = drift(
                self._reference,
                np.asarray(features, dtype=np.float64),
                cfg.feature_window,
                cfg.persistence_days,
            )
            if len(stat):
                worst = int(stat[-1].argmax())
                values["datos"] = float(stat[-1, worst])
                details["datos"] = self.baseline.feature_names[worst]
        checks = {}
        for name in CHECKS:
            value, level = values[name], "ok"
            if value is None:
                level = "sin datos"
            elif value > cal.alarm[name]:
                level = "reentrenar"
            elif value > cal.watch[name]:
                level = "vigilar"
            checks[name] = {
                "value": value,
                "watch": cal.watch[name],
                "alarm": cal.alarm[name],
                "level": level,
                "detail": details[name],
            }
        levels = [c["level"] for c in checks.values() if c["level"] in LEVELS]
        expired = len(live) > cfg.horizon_days
        if expired:
            levels.append("vigilar")
        return {
            "level": max(levels, key=LEVELS.index),
            "checks": checks,
            "live_days": len(live),
            "expired": expired,
        }
