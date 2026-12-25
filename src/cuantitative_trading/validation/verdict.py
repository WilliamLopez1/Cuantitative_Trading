"""Decisión final: aceptar, descartar o no concluyente."""

import hashlib
import math
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path

import numpy as np
import pandas as pd

from .holdout import open_holdout
from .multiple_testing import backtest_overfitting_probability, spa_pvalue
from .returns import check_returns
from .stats import (
    SharpeInterval,
    bootstrap_sharpe,
    deflated_sharpe,
    max_drawdown,
    sessions_needed,
    sharpe,
)
from .walk_forward import walk_forward


class Decision(StrEnum):
    ACCEPT = "ACEPTAR"
    REJECT = "DESCARTAR"
    INCONCLUSIVE = "NO CONCLUYENTE"


STATUS = {
    Decision.ACCEPT: "accepted",
    Decision.REJECT: "rejected",
    Decision.INCONCLUSIVE: "inconclusive",
}


@dataclass(frozen=True)
class Criteria:
    """Umbrales. Deben fijarse antes de ver los resultados."""

    holdout_fraction: float = 0.2
    holdout_start: str | None = None
    """Fecha ISO de inicio del periodo reservado. Si se indica, sustituye a la fracción."""
    train_sessions: int = 252
    test_sessions: int = 63
    embargo_sessions: int = 1
    expanding: bool = True
    min_walk_forward_sessions: int = 126
    min_holdout_sessions: int = 63
    alpha: float = 0.05
    """Error admitido en cada prueba del periodo de desarrollo."""
    holdout_alpha: float = 0.10
    """Error admitido en la prueba final, dividido entre las estrategias que ya la usaron."""
    n_boot: int = 2000
    seed: int = 0

    def __post_init__(self):
        if not (
            0 < self.holdout_fraction < 1 and 0 < self.alpha < 1 and 0 < self.holdout_alpha < 1
        ):
            raise ValueError("Las fracciones y los niveles de error deben estar entre 0 y 1.")


@dataclass(frozen=True)
class Check:
    name: str
    value: str
    rule: str
    passed: bool


@dataclass(frozen=True)
class Report:
    name: str
    decision: Decision
    reason: str
    n_variants: int
    n_trials: int
    development: tuple[str, str]
    holdout: tuple[str, str] | None
    """None si los datos terminan antes del periodo reservado."""
    holdout_opened: bool
    best_variant: str | None = None
    walk_forward: SharpeInterval | None = None
    checks: list[Check] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    out_of_sample: pd.Series | None = None
    """Rendimientos no usados para elegir: walk-forward y, si se abrió, periodo reservado."""

    def to_baseline(self) -> dict:
        """Referencia en formato JSON para vigilar en vivo si hay que reentrenar."""
        if self.out_of_sample is None:
            raise ValueError("Sin datos suficientes no hay referencia que exportar.")
        start, end = _span(self.out_of_sample.index)
        return {
            "strategy": self.name,
            "variant": self.best_variant,
            "status": STATUS[self.decision],
            "validated_from": start,
            "validated_to": end,
            "daily_returns": {
                d.date().isoformat(): float(r) for d, r in self.out_of_sample.items()
            },
            "criteria": [asdict(c) for c in self.checks],
        }

    def to_markdown(self) -> str:
        if self.holdout is None:
            holdout = "- Periodo reservado: no incluido en los datos"
        else:
            opened = "abierto" if self.holdout_opened else "sin abrir"
            holdout = f"- Periodo reservado ({opened}): {self.holdout[0]} a {self.holdout[1]}"
        lines = [
            f"# Validación: {self.name}",
            "",
            f"**{self.decision}.** {self.reason}",
            "",
            f"- Variantes evaluadas: {self.n_variants} (intentos declarados: {self.n_trials})",
            f"- Desarrollo: {self.development[0]} a {self.development[1]}",
            holdout,
        ]
        if self.best_variant is not None:
            lines.append(f"- Variante candidata: {self.best_variant}")
        if self.checks:
            lines += ["", "| Prueba | Resultado | Criterio | ¿Pasa? |", "|---|---|---|---|"]
            lines += [
                f"| {c.name} | {c.value} | {c.rule} | {'Sí' if c.passed else 'No'} |"
                for c in self.checks
            ]
        if self.notes:
            lines += ["", *[f"- {n}" for n in self.notes]]
        return "\n".join(lines) + "\n"


def _span(index: pd.DatetimeIndex) -> tuple[str, str]:
    return index[0].date().isoformat(), index[-1].date().isoformat()


def _fingerprint(holdout: pd.Series, criteria: Criteria) -> str:
    digest = hashlib.sha256(repr((holdout.name, criteria)).encode())
    digest.update(",".join(d.date().isoformat() for d in holdout.index).encode())
    digest.update(holdout.to_numpy().tobytes())
    return digest.hexdigest()


def _interval(ci: SharpeInterval) -> str:
    return f"{ci.sharpe:.2f} [{ci.low:.2f}, {ci.high:.2f}]"


def evaluate(
    returns: pd.DataFrame | pd.Series,
    name: str,
    ledger: str | Path,
    criteria: Criteria = Criteria(),
    n_trials: int | None = None,
) -> Report:
    """Valida una familia de variantes de una estrategia.

    `returns` sigue el formato de `returns.py`. `ledger` es el archivo JSON que recuerda
    qué periodos reservados se han usado. `n_trials` permite declarar más intentos que
    columnas, si se probaron variantes cuyos rendimientos no se guardaron.
    """
    frame = check_returns(returns)
    n, k = frame.shape
    trials = k if n_trials is None else n_trials
    if trials < k:
        raise ValueError("n_trials no puede ser menor que el número de variantes.")
    if trials > 1 and k == 1:
        raise ValueError("Con varios intentos hay que incluir los rendimientos de más variantes.")

    if criteria.holdout_start is not None:
        cut = int(frame.index.searchsorted(pd.Timestamp(criteria.holdout_start)))
    else:
        cut = n - round(n * criteria.holdout_fraction)
    if cut == 0 or (cut == n and criteria.holdout_start is None):
        raise ValueError("El corte no deja sesiones de desarrollo o de periodo reservado.")
    dev, reserved = frame.iloc[:cut], frame.iloc[cut:]
    base = dict(
        name=name,
        n_variants=k,
        n_trials=trials,
        development=_span(dev.index),
        holdout=_span(reserved.index) if len(reserved) else None,
    )

    need_dev = (
        criteria.train_sessions + criteria.embargo_sessions + criteria.min_walk_forward_sessions
    )
    if len(dev) < need_dev or 0 < len(reserved) < criteria.min_holdout_sessions:
        return Report(
            **base,
            decision=Decision.INCONCLUSIVE,
            reason=(
                f"Faltan datos: hay {len(dev)} sesiones de desarrollo y {len(reserved)} "
                f"reservadas, y se piden al menos {need_dev} y {criteria.min_holdout_sessions}."
            ),
            holdout_opened=False,
        )

    rng = np.random.default_rng(criteria.seed)
    confidence = 1 - 2 * criteria.alpha
    values = dev.to_numpy()
    trial_sharpes = sharpe(values)
    best = int(np.argmax(trial_sharpes))
    best_name = dev.columns[best]

    spa = spa_pvalue(values, criteria.n_boot, rng)
    dsr = deflated_sharpe(values[:, best], trial_sharpes, trials)
    wf = walk_forward(
        dev,
        criteria.train_sessions,
        criteria.test_sessions,
        criteria.embargo_sessions,
        criteria.expanding,
    )
    wf_ci = bootstrap_sharpe(wf.returns.to_numpy(), confidence, criteria.n_boot, rng)
    level = f"{confidence:.0%}"
    checks = [
        Check(
            "SPA de Hansen (alguna variante gana)",
            f"p = {spa:.4f}",
            f"p < {criteria.alpha:g}",
            spa < criteria.alpha,
        ),
        Check(
            f"Sharpe deflactado por {trials} intentos",
            f"{dsr:.3f}",
            f"> {1 - criteria.alpha:g}",
            bool(dsr > 1 - criteria.alpha),
        ),
        Check(
            f"Sharpe anual en walk-forward [IC {level}]",
            _interval(wf_ci),
            "límite inferior > 0",
            bool(wf_ci.low > 0),
        ),
    ]
    notes = [
        f"Walk-forward: {len(wf.returns)} sesiones fuera de muestra, caída máxima "
        f"{max_drawdown(wf.returns):.1%}, variante más elegida: {wf.chosen.mode().iloc[0]}."
    ]
    pbo = backtest_overfitting_probability(values)
    if not math.isnan(pbo):
        notes.append(f"Probabilidad de sobreajuste (PBO): {pbo:.0%}. Es informativa, no decide.")
    common = dict(base, best_variant=best_name, walk_forward=wf_ci, checks=checks, notes=notes)

    failed = [c.name for c in checks if not c.passed]
    if failed:
        needed = sessions_needed(wf_ci.sharpe, criteria.alpha)
        if needed > len(wf.returns) and math.isfinite(needed):
            notes.append(
                f"Si el Sharpe verdadero fuera {wf_ci.sharpe:.2f}, harían falta unas "
                f"{needed:.0f} sesiones fuera de muestra para detectarlo el 80 % de las veces."
            )
        return Report(
            **common,
            decision=Decision.REJECT,
            reason="No supera: " + "; ".join(failed) + ". El periodo reservado queda intacto.",
            holdout_opened=False,
            out_of_sample=wf.returns,
        )

    if reserved.empty:
        return Report(
            **common,
            decision=Decision.INCONCLUSIVE,
            reason="Supera el desarrollo. Falta la prueba final sobre el periodo reservado.",
            holdout_opened=False,
            out_of_sample=wf.returns,
        )

    final = reserved.iloc[:, best]
    prior = open_holdout(ledger, name, *base["holdout"], _fingerprint(final, criteria))
    final_alpha = criteria.holdout_alpha / (prior + 1)
    final_ci = bootstrap_sharpe(final.to_numpy(), confidence, criteria.n_boot, rng)
    passed = bool(final_ci.p_value < final_alpha)
    checks.append(
        Check(
            f"Sharpe anual en el periodo reservado [IC {level}]",
            f"{_interval(final_ci)}, p = {final_ci.p_value:.4f}",
            f"p < {final_alpha:.3g}",
            passed,
        )
    )
    if prior:
        notes.append(f"Otras {prior} estrategias ya usaron este periodo; el criterio se endureció.")
    if passed:
        decision = Decision.ACCEPT
        reason = (
            "Supera todas las pruebas, incluida la final. El siguiente paso es dinero ficticio."
        )
    elif final_ci.sharpe <= 0:
        decision = Decision.REJECT
        reason = "La ventaja desaparece en el periodo reservado."
    else:
        decision = Decision.INCONCLUSIVE
        reason = (
            "Gana en el periodo reservado, pero no lo bastante para descartar la suerte. "
            "Hacen falta sesiones nuevas; no se debe repetir la prueba sobre estas."
        )
    return Report(
        **common,
        decision=decision,
        reason=reason,
        holdout_opened=True,
        out_of_sample=pd.concat([wf.returns, final]).rename("out_of_sample"),
    )
