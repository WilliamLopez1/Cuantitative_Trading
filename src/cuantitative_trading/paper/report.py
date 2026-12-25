"""Convierte una simulación en los datos del resumen y genera la página."""

from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

import pandas as pd

from .engine import State
from .monitor import Monitor

MAX_ALERTS, MAX_TRADES, MAX_CHANGES = 40, 30, 12


def buy_and_hold(bars: dict[str, pd.DataFrame], first: str, last: str) -> float:
    """Retorno de comprar todos los símbolos a partes iguales, sin costos ni dividendos."""
    total = 0.0
    for df in bars.values():
        period = df[first : f"{last} 23:59"]
        total += period["close"].iloc[-1] / period["open"].iloc[0] - 1
    return total / len(bars)


def build_report(meta: dict, state: State, monitor: Monitor, bars: dict[str, pd.DataFrame]) -> dict:
    """``meta`` lleva id, title, data («real» o «synthetic»), source, interval e initial_cash."""
    base, cal = monitor.baseline, monitor.calibration
    days = [d for d in state.days if d["date"] > base.validated_to]
    if not days:
        raise ValueError("todavía no hay ninguna sesión simulada completa")
    n = min(len(days), monitor.cfg.horizon_days)
    visible = [a for a in state.alerts if a["kind"] not in ("orden", "mercado")]
    return {
        **meta,
        "strategy": base.strategy,
        "status": base.status,
        "validated": [base.validated_from, base.validated_to],
        "symbols": sorted(bars),
        "days": [[d["date"], d["equity"], d["ret"], d["costs"]] for d in days],
        "cone": {k: v[:n] for k, v in cal.cone.items()},
        "monitor": {k: state.monitor[k] for k in ("level", "since", "reason", "result")},
        "detection": cal.detection,
        "budget": monitor.cfg.annual_false_alarm,
        "buy_and_hold": buy_and_hold(bars, days[0]["date"], days[-1]["date"]),
        "market": state.market,
        "market_changes": state.market_changes[-MAX_CHANGES:][::-1],
        "alerts": visible[-MAX_ALERTS:][::-1],
        "trades": state.trades[-MAX_TRADES:][::-1],
        "trade_count": len(state.trades),
        "costs": round(sum(d["costs"] for d in days), 2),
        "updated": state.last_time,
    }


def write_page(reports: list[dict], path: Path) -> None:
    """Una sola página HTML con todos los datos dentro; se abre en teléfono y ordenador."""
    template = resources.files(__package__).joinpath("page.html").read_text(encoding="utf-8")
    # «<» escapado: ningún texto de los datos puede cerrar la etiqueta <script>.
    data = json.dumps(reports, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(template.replace("__REPORTS__", data), encoding="utf-8")
