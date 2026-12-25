import pandas as pd
import pytest

from cuantitative_trading.data.http import DataSourceError, get_json
from cuantitative_trading.data.sources import AlpacaSource, YahooSource

TZ = "America/New_York"


class FakeResponse:
    def __init__(self, payload=None, status=200):
        self.payload, self.status_code, self.text = payload, status, str(payload)
        self.ok = status < 400

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, responses):
        self.responses, self.calls, self.headers = list(responses), [], {}

    def get(self, url, params, timeout):
        self.calls.append((url, dict(params)))
        return self.responses.pop(0)


def ts(text):
    return pd.Timestamp(text, tz=TZ)


def alpaca_bar(time, close):
    return {"t": time, "o": 1, "h": 3, "l": 1, "c": close, "v": 10, "n": 2, "vw": 1.5}


def test_alpaca_paginates_and_asks_for_split_adjustment(monkeypatch):
    monkeypatch.setenv("APCA_API_KEY_ID", "clave")
    monkeypatch.setenv("APCA_API_SECRET_KEY", "secreto")
    pages = [
        {"bars": {"SPY": [alpaca_bar("2026-12-01T14:30:00Z", 2)]}, "next_page_token": "x"},
        {
            "bars": {
                "SPY": [
                    alpaca_bar("2026-12-01T14:35:00Z", 3),
                    alpaca_bar("2026-12-01T21:00:00Z", 1),
                ]
            },
            "next_page_token": None,
        },
    ]
    session = FakeSession([FakeResponse(page) for page in pages])
    bars = AlpacaSource(session).fetch("SPY", "5m", ts("2026-12-01 09:30"), ts("2026-12-01 16:00"))
    assert [str(item) for item in bars.index.time] == ["09:30:00", "09:35:00"]
    assert bars["close"].tolist() == [2, 3]
    first, second = (params for _, params in session.calls)
    assert first["adjustment"] == "split" and first["timeframe"] == "5Min"
    assert second["page_token"] == "x"


def test_alpaca_explains_rejected_access(monkeypatch):
    monkeypatch.delenv("APCA_API_KEY_ID", raising=False)
    session = FakeSession([FakeResponse("no", status=401)])
    with pytest.raises(DataSourceError, match="APCA_API_KEY_ID"):
        AlpacaSource(session).fetch("SPY", "5m", ts("2026-12-01 09:30"), ts("2026-12-01 16:00"))
    assert "APCA-API-KEY-ID" not in session.headers


def yahoo_page(times, closes):
    quote = {name: list(closes) for name in ["open", "high", "low", "close", "volume"]}
    stamps = [int(ts(time).timestamp()) for time in times]
    result = {"timestamp": stamps, "indicators": {"quote": [quote]}}
    return FakeResponse({"chart": {"result": [result], "error": None}})


def test_yahoo_splits_range_and_drops_null_bars():
    session = FakeSession(
        [
            yahoo_page(["2026-12-01 09:30", "2026-12-01 09:35"], [5, None]),
            yahoo_page(["2026-12-08 09:30", "2026-12-08 16:00"], [6, 7]),
        ]
    )
    bars = YahooSource(session).fetch("SPY", "5m", ts("2026-12-01 09:30"), ts("2026-12-08 16:00"))
    assert len(session.calls) == 2
    assert bars["close"].tolist() == [5, 6]


def test_yahoo_rejects_unavailable_interval():
    with pytest.raises(ValueError, match="3m"):
        YahooSource(FakeSession([])).max_history("3m")


def test_retries_then_succeeds():
    waits = []
    session = FakeSession([FakeResponse(status=429), FakeResponse({"a": 1})])
    assert get_json(session, "u", {}, sleep=waits.append) == {"a": 1}
    assert waits == [2]


def test_client_error_is_not_retried():
    session = FakeSession([FakeResponse("no", status=403)])
    with pytest.raises(DataSourceError, match="403"):
        get_json(session, "u", {})
    assert len(session.calls) == 1


def test_hourly_history_uses_one_request_and_is_not_offered_by_alpaca(monkeypatch):
    session = FakeSession([yahoo_page(["2026-12-01 09:30"], [5])])
    YahooSource(session).fetch("SPY", "60m", ts("2025-01-02 09:30"), ts("2026-12-08 16:00"))
    assert len(session.calls) == 1
    monkeypatch.setenv("APCA_API_KEY_ID", "clave")
    monkeypatch.setenv("APCA_API_SECRET_KEY", "secreto")
    with pytest.raises(ValueError, match="60m"):
        AlpacaSource(FakeSession([])).max_history("60m")
