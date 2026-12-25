"""Validación estadística de estrategias. Ver docs/validacion.md."""

from .holdout import HoldoutAlreadyUsed
from .returns import check_returns, load_returns
from .verdict import Check, Criteria, Decision, Report, evaluate
from .walk_forward import walk_forward, walk_forward_splits

__all__ = [
    "Check",
    "Criteria",
    "Decision",
    "HoldoutAlreadyUsed",
    "Report",
    "check_returns",
    "evaluate",
    "load_returns",
    "walk_forward",
    "walk_forward_splits",
]
