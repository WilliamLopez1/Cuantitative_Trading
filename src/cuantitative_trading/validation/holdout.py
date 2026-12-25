"""Registro del periodo final reservado, para que solo se use una vez."""

import json
from datetime import UTC, datetime
from pathlib import Path


class HoldoutAlreadyUsed(RuntimeError):
    """La estrategia ya gastó su prueba final sobre estas fechas."""


def open_holdout(path: str | Path, name: str, start: str, end: str, fingerprint: str) -> int:
    """Anota la apertura y devuelve cuántas otras estrategias usaron antes esas fechas.

    Repetir exactamente la misma evaluación está permitido. Cambiar la estrategia o los
    criterios y volver a mirar las mismas fechas, no. Las fechas van en formato ISO.
    """
    path = Path(path)
    entries = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    overlapping = [e for e in entries if e["start"] <= end and start <= e["end"]]
    for entry in overlapping:
        if entry["name"] == name and entry["fingerprint"] == fingerprint:
            return entry["prior_uses"]
    for entry in overlapping:
        if entry["name"] == name:
            raise HoldoutAlreadyUsed(
                f"'{name}' ya usó el periodo reservado del {entry['start']} al {entry['end']}. "
                "Para otra prueba final hacen falta sesiones nuevas: "
                f"fija holdout_start después del {entry['end']}."
            )
    prior_uses = len({e["name"] for e in overlapping})
    entries.append(
        {
            "name": name,
            "start": start,
            "end": end,
            "fingerprint": fingerprint,
            "prior_uses": prior_uses,
            "opened_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return prior_uses
