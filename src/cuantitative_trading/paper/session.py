"""Une el motor y la vigilancia: evalúa cada cierre de sesión y emite las alertas."""

from __future__ import annotations

import pandas as pd

from .baseline import features_on
from .engine import PaperEngine, State
from .monitor import LEVELS, Monitor

EXPLAIN = {
    "rendimiento": "los resultados diarios están por debajo de lo validado",
    "caida": "la caída desde el máximo supera lo esperable según la validación",
    "datos": "los datos del mercado ya no se parecen a los de la validación",
}


def _reasons(result: dict, level: str) -> str:
    parts = []
    for name, check in result["checks"].items():
        if check["level"] == level:
            detail = f" ({check['detail']})" if check["detail"] else ""
            parts.append(EXPLAIN[name] + detail)
    if not parts and result["expired"]:
        parts.append("la validación tiene más de un año de sesiones")
    return "; ".join(parts)


STATUS_TEXT = {
    "example": "es un ejemplo sin validar",
    "inconclusive": "no tiene una ventaja demostrada",
    "rejected": "fue descartada en la validación",
}


def run_session(
    engine: PaperEngine,
    monitor: Monitor,
    bars: dict[str, pd.DataFrame],
    *,
    start: str | None = None,
    replay: bool = False,
) -> State:
    """Procesa las barras nuevas. Un aviso de reentrenamiento se mantiene hasta que
    cambie la referencia; la simulación continúa para seguir reuniendo evidencia."""
    base, state = monitor.baseline, engine.state
    if engine.strategy.name != base.strategy:
        raise ValueError(f"la referencia es de «{base.strategy}», no de «{engine.strategy.name}»")
    if state.monitor.get("baseline") != base.id:
        state.monitor = {
            "baseline": base.id,
            "level": "ok",
            "features": [],
            "result": None,
            "since": None,
            "reason": "",
        }
        if base.status != "accepted":
            engine.alert(
                state.last_time or start or min(df.index[0] for df in bars.values()).isoformat(),
                "warning",
                "validacion",
                f"La estrategia «{base.strategy}» {STATUS_TEXT[base.status]}. "
                "No usar con dinero real.",
            )

    def on_day_close(eng: PaperEngine) -> None:
        memory, day = eng.state.monitor, eng.state.days[-1]
        if day["date"] <= base.validated_to:
            return
        row = features_on(bars, day["date"])
        if row is None:
            eng.alert(
                eng.state.last_time,
                "warning",
                "datos",
                f"Falta algún símbolo el {day['date']}: el día no cuenta para los datos.",
            )
        else:
            memory["features"].append(row)
        live = [d["ret"] for d in eng.state.days if d["date"] > base.validated_to]
        result = monitor.evaluate(live, memory["features"])
        memory["result"] = result
        old, new = memory["level"], result["level"]
        if old == "reentrenar" or old == new:
            return
        memory["level"] = new
        memory["since"] = day["date"]
        memory["reason"] = _reasons(result, new)
        if new == "reentrenar":
            eng.alert(
                eng.state.last_time,
                "critical",
                "reentrenamiento",
                f"Conviene reentrenar: {_reasons(result, new)}.",
            )
        elif LEVELS.index(new) > LEVELS.index(old):
            eng.alert(
                eng.state.last_time,
                "warning",
                "reentrenamiento",
                f"Vigilar: {_reasons(result, new)}.",
            )
        else:
            eng.alert(
                eng.state.last_time,
                "info",
                "reentrenamiento",
                "La vigilancia vuelve a la normalidad.",
            )

    return engine.run(bars, on_day_close, start=start, replay=replay)
