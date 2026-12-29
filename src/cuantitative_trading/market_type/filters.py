"""Filtros estadísticos. El valor en t solo usa datos hasta t."""

from __future__ import annotations

import numpy as np
import pandas as pd
from hmmlearn.hmm import GaussianHMM
from scipy.signal import lfilter


def standardize(returns: pd.Series, halflife: int = 20) -> pd.Series:
    """Rendimiento / volatilidad estimada hasta el día anterior."""
    variance = (returns**2).ewm(halflife=halflife, min_periods=halflife).mean().shift(1)
    return (returns / np.sqrt(variance)).clip(-5, 5)


class Kalman:
    """Tendencia oculta que vuelve despacio a su media: m_t = c + phi (m_{t-1} - c) + ruido.

    Los parámetros se eligen por máxima verosimilitud en la forma estacionaria del filtro.
    """

    def fit(self, z: np.ndarray) -> Kalman:
        self.center = float(z.mean())
        best = -np.inf
        for phi in (0.9, 0.95, 0.97, 0.98, 0.99, 0.995):
            for share in (0.002, 0.005, 0.01, 0.02, 0.04, 0.08):
                # `share`: parte de la varianza de z que se debe a la tendencia.
                gain, forecast_var = self._steady(phi, share)
                errors = z - self._forecast(z, phi, gain)
                scale = np.mean(errors**2 / forecast_var)
                likelihood = -0.5 * len(z) * (np.log(forecast_var) + np.log(scale))
                if likelihood > best:
                    best, self.phi, self.share = likelihood, phi, share
        return self

    @staticmethod
    def _steady(phi: float, share: float) -> tuple[float, float]:
        noise, shock = 1 - share, share * (1 - phi**2)
        p = share
        for _ in range(500):
            p = phi**2 * p * noise / (p + noise) + shock
        return p / (p + noise), p + noise

    def _filtered(self, z: np.ndarray, phi: float, gain: float) -> np.ndarray:
        return lfilter([gain], [1, -phi * (1 - gain)], z - self.center) + self.center

    def _forecast(self, z: np.ndarray, phi: float, gain: float) -> np.ndarray:
        previous = np.r_[self.center, self._filtered(z, phi, gain)[:-1]]
        return self.center + phi * (previous - self.center)

    def transform(self, z: np.ndarray) -> np.ndarray:
        """Tendencia estimada, en desviaciones de su propio error."""
        gain, _ = self._steady(self.phi, self.share)
        error = np.sqrt(gain * (1 - self.share))
        return self._filtered(z, self.phi, gain) / error


def change_point(z: np.ndarray, expected: float = 60, prior_sd: float = 0.15) -> np.ndarray:
    """Detección bayesiana de puntos de cambio (Adams y MacKay, 2007).

    Cada fase tiene su propia media, N(0, prior_sd²), y dura `expected` sesiones de media.
    Devuelve la tendencia de la fase actual en desviaciones y el logaritmo de su antigüedad.
    """
    longest = 500
    hazard = 1 / expected
    weight = np.array([1.0])
    precision = np.array([prior_sd**-2])
    total = np.array([0.0])
    age = np.array([0.0])
    out = np.empty((len(z), 2))
    for t, value in enumerate(z):
        mean, variance = total / precision, 1 + 1 / precision
        density = np.exp(-0.5 * (value - mean) ** 2 / variance) / np.sqrt(variance)
        grown = weight * density * (1 - hazard)
        fresh = (weight * density).sum() * hazard
        weight = np.r_[fresh, grown]
        # La fase nueva empieza mañana: todavía no ha visto ningún dato.
        precision = np.r_[prior_sd**-2, precision + 1]
        total = np.r_[0.0, total + value]
        age = np.r_[0.0, age + 1]
        if len(weight) > longest:
            weight, precision, total, age = (a[:longest] for a in (weight, precision, total, age))
        weight = weight / weight.sum()
        mean, var = total / precision, 1 / precision
        center = weight @ mean
        spread = np.sqrt(weight @ (var + mean**2) - center**2)
        out[t] = center / spread, np.log1p(weight @ age)
    return out


class HiddenMarkov:
    """Markov oculto gaussiano de 3 estados sobre rendimiento y volatilidad reciente."""

    def __init__(self, states: int = 3, seed: int = 0) -> None:
        self.states, self.seed = states, seed

    def fit(self, x: np.ndarray) -> HiddenMarkov:
        self.center, self.scale = x.mean(axis=0), x.std(axis=0)
        x = (x - self.center) / self.scale
        model = GaussianHMM(
            self.states, covariance_type="full", n_iter=50, tol=1.0, random_state=self.seed
        ).fit(x)
        order = np.argsort(model.means_[:, 0])
        self.start = model.startprob_[order]
        self.move = model.transmat_[np.ix_(order, order)]
        self.means, self.covs = model.means_[order], model.covars_[order]
        return self

    def transform(self, x: np.ndarray) -> np.ndarray:
        """Probabilidades FILTRADAS. No usa las suavizadas de hmmlearn, que ven el futuro."""
        x = (x - self.center) / self.scale
        log_density = np.empty((len(x), self.states))
        for k in range(self.states):
            diff = x - self.means[k]
            inverse = np.linalg.inv(self.covs[k])
            log_density[:, k] = -0.5 * (
                np.einsum("ij,jk,ik->i", diff, inverse, diff) + np.linalg.slogdet(self.covs[k])[1]
            )
        density = np.exp(log_density - log_density.max(axis=1, keepdims=True))
        out = np.empty_like(density)
        belief = self.start
        for t in range(len(x)):
            belief = (belief if t == 0 else belief @ self.move) * density[t]
            belief = belief / belief.sum()
            out[t] = belief
        return out
