"""Nunca se envía nada: todas las peticiones están interceptadas."""

import json

import pytest
import requests

from cuantitative_trading.paper import cli, whatsapp
from cuantitative_trading.paper.engine import State
from cuantitative_trading.paper.whatsapp import WhatsApp, WhatsAppError, notify

ENV = {"WHATSAPP_TOKEN": "secreto", "WHATSAPP_PHONE_NUMBER_ID": "111", "WHATSAPP_TO": "222"}


class Meta:
    """Sustituye a la API y guarda lo que recibiría."""

    def __init__(self):
        self.calls, self.status = [], 200

    def post(self, url, json, headers, timeout):
        self.calls.append((url, json, headers))
        response = requests.Response()
        response.status_code = self.status
        response._content = b'{"error": {"message": "token caducado"}}'
        return response

    @property
    def texts(self):
        return [
            body["template"]["components"][0]["parameters"][0]["text"] for _, body, _ in self.calls
        ]


@pytest.fixture
def meta(monkeypatch):
    fake = Meta()
    monkeypatch.setattr(whatsapp.requests, "post", fake.post)
    return fake


def alert(level, message):
    return {"time": "2026-12-28T10:00:00-05:00", "level": level, "kind": "x", "message": message}


def test_message_format(meta):
    WhatsApp.from_env(ENV).send("uno\n\tdos    tres " + "x" * 2000)
    url, body, headers = meta.calls[0]
    assert url.endswith("/111/messages") and headers["Authorization"] == "Bearer secreto"
    assert body["to"] == "222" and body["template"]["name"] == "alerta_simulacion"
    assert meta.texts[0].startswith("uno dos tres x") and len(meta.texts[0]) == 900


def test_missing_settings_and_secrets_stay_out_of_messages():
    with pytest.raises(WhatsAppError, match="WHATSAPP_TO"):
        WhatsApp.from_env({**ENV, "WHATSAPP_TO": ""})
    assert "secreto" not in repr(WhatsApp.from_env(ENV))


def test_sends_only_new_important_alerts_once_and_retries(meta, tmp_path):
    client, record = WhatsApp.from_env(ENV), tmp_path / "w.json"
    state = State(cash=1, peak=1, alerts=[alert("critical", "antigua")])
    assert notify(client, state, record, already_seen=1) == 0 and not meta.calls

    state.alerts += [alert("info", "orden"), alert("warning", "A"), alert("critical", "B")]
    meta.status = 401
    with pytest.raises(WhatsAppError, match="token caducado"):
        notify(client, state, record, already_seen=4)
    meta.status = 200
    assert notify(client, state, record, already_seen=4) == 2
    assert meta.texts[-1] == "2026-12-28 10:00: B | 2026-12-28 10:00: A"
    count = len(meta.calls)
    assert notify(client, state, record, already_seen=4) == 0 and len(meta.calls) == count
    assert json.loads(record.read_text()) == {"sent": 4}


def test_test_command(meta, monkeypatch, capsys):
    for name in ENV:
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(SystemExit, match="WHATSAPP_TOKEN"):
        cli.main(["whatsapp-test"])
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    cli.main(["whatsapp-test"])
    assert len(meta.calls) == 1 and "aceptó" in capsys.readouterr().out
