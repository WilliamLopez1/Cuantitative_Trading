"""Alertas y destinos. Un destino es cualquier función que reciba una alerta."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

LEVELS = ("info", "warning", "critical")


@dataclass(frozen=True)
class Alert:
    time: str
    level: str
    kind: str
    message: str

    def __post_init__(self) -> None:
        if self.level not in LEVELS:
            raise ValueError(f"nivel de alerta desconocido: {self.level}")


def percent(value: float, digits: int = 1) -> str:
    """Porcentaje escrito como en español: 1,25 %."""
    return f"{value * 100:.{digits}f} %".replace(".", ",")


def number(value: float) -> str:
    return f"{value:.2f}".replace(".", ",")


Sink = Callable[[Alert], None]


def console_sink(minimum: str = "warning") -> Sink:
    """Escribe en la terminal las alertas de nivel ``minimum`` o superior."""

    def send(alert: Alert) -> None:
        if LEVELS.index(alert.level) >= LEVELS.index(minimum):
            print(f"[{alert.level}] {alert.time} {alert.message}", file=sys.stderr)

    return send


def file_sink(path: Path) -> Sink:
    """Añade cada alerta como una línea JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)

    def send(alert: Alert) -> None:
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(alert), ensure_ascii=False) + "\n")

    return send
