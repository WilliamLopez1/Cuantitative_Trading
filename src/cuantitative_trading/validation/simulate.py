"""SERIES SIMULADAS para probar el validador. No son datos de mercado."""

import numpy as np
import pandas as pd


def simulated_returns(
    n_sessions: int = 1260,
    n_variants: int = 20,
    annual_sharpe: float | list[float] = 0.0,
    correlation: float = 0.5,
    daily_vol: float = 0.005,
    edge_until: float = 1.0,
    seed: int = 0,
) -> pd.DataFrame:
    """Rendimientos con colas gruesas (t de 5 grados) y volatilidad agrupada.

    `annual_sharpe` es el Sharpe verdadero, común o por variante. `edge_until` es la
    fracción de la muestra tras la cual la ventaja desaparece.
    """
    rng = np.random.default_rng(seed)
    scale = np.sqrt(3 / 5)  # Deja la t de 5 grados con varianza 1.
    common = rng.standard_t(5, (n_sessions, 1)) * scale
    own = rng.standard_t(5, (n_sessions, n_variants)) * scale
    noise = np.sqrt(correlation) * common + np.sqrt(1 - correlation) * own

    log_vol = np.zeros(n_sessions)
    shocks = rng.normal(0, 0.1, n_sessions)
    for t in range(1, n_sessions):
        log_vol[t] = 0.95 * log_vol[t - 1] + shocks[t]
    vol = np.exp(log_vol - 0.1**2 / (1 - 0.95**2))  # E[vol²] = 1

    edge = np.broadcast_to(np.asarray(annual_sharpe, dtype=float), n_variants) / np.sqrt(252)
    active = (np.arange(n_sessions) < edge_until * n_sessions)[:, None]
    values = daily_vol * (vol[:, None] * noise + edge * active)
    return pd.DataFrame(
        values,
        index=pd.bdate_range("2000-01-03", periods=n_sessions, name="date"),
        columns=[f"SIMULADA_{i:02d}" for i in range(n_variants)],
    )
