"""Envío de alertas por la API oficial de WhatsApp (Cloud API de Meta).

WhatsApp exige una plantilla aprobada para escribir a alguien que no ha enviado un
mensaje en las últimas 24 horas, así que siempre se usa una con un solo hueco, {{1}}.
Todas las alertas nuevas van en un mensaje, porque Meta cobra por mensaje.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import requests

from .alerts import LEVELS
from .engine import State

API = "https://graph.facebook.com/v23.0"
MAX_TEXT = 900
VARIABLES = {
    "token": "WHATSAPP_TOKEN",
    "phone_number_id": "WHATSAPP_PHONE_NUMBER_ID",
    "to": "WHATSAPP_TO",
}


class WhatsAppError(RuntimeError):
    """El mensaje no se pudo enviar."""


@dataclass(frozen=True)
class WhatsApp:
    token: str = field(repr=False)
    phone_number_id: str
    to: str = field(repr=False)
    template: str = "alerta_simulacion"
    language: str = "es"

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> WhatsApp:
        if missing := [name for name in VARIABLES.values() if not env.get(name)]:
            raise WhatsAppError(f"faltan variables de entorno: {', '.join(missing)}")
        return cls(
            **{key: env[name] for key, name in VARIABLES.items()},
            template=env.get("WHATSAPP_TEMPLATE") or cls.template,
            language=env.get("WHATSAPP_LANGUAGE") or cls.language,
        )

    def send(self, text: str) -> None:
        # Los huecos de una plantilla no admiten saltos de línea ni espacios seguidos.
        text = " ".join(text.split())
        if len(text) > MAX_TEXT:
            text = text[: MAX_TEXT - 1] + "…"
        body = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": self.to,
            "type": "template",
            "template": {
                "name": self.template,
                "language": {"code": self.language},
                "components": [{"type": "body", "parameters": [{"type": "text", "text": text}]}],
            },
        }
        try:
            response = requests.post(
                f"{API}/{self.phone_number_id}/messages",
                json=body,
                headers={"Authorization": f"Bearer {self.token}"},
                timeout=20,
            )
        except requests.RequestException as error:
            raise WhatsAppError(f"sin conexión con WhatsApp ({type(error).__name__})") from error
        if not response.ok:
            try:
                reason = response.json()["error"]["message"]
            except (ValueError, KeyError, TypeError):
                reason = "sin detalle"
            raise WhatsAppError(f"WhatsApp respondió {response.status_code}: {reason}")


def notify(client: WhatsApp, state: State, record: Path, already_seen: int) -> int:
    """Envía las alertas importantes aún no enviadas y devuelve cuántas eran.

    ``record`` recuerda hasta cuál se envió; si un envío falla, se reintenta la próxima
    vez. ``already_seen`` vale solo la primera vez, para no enviar las históricas.
    """
    done = json.loads(record.read_text())["sent"] if record.exists() else already_seen
    if not record.exists():
        record.write_text(json.dumps({"sent": done}))
    minimum = LEVELS.index("warning")
    new = [a for a in state.alerts[done:] if LEVELS.index(a["level"]) >= minimum]
    if new:
        # Las más recientes primero, por si el texto se recorta.
        client.send(
            " | ".join(f"{a['time'][:16].replace('T', ' ')}: {a['message']}" for a in reversed(new))
        )
    record.write_text(json.dumps({"sent": len(state.alerts)}))
    return len(new)
