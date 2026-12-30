"""Fuentes de barras. Todas entregan precios ajustados solo por splits."""

import os
from typing import Protocol

import pandas as pd
import requests

from cuantitative_trading.data.http import DataSourceError, get_json
from cuantitative_trading.data.schema import COLUMNS, empty_bars, interval_minutes, to_bars


class Source(Protocol):
    name: str
    # Tiempo que debe pasar tras el cierre para que la sesión esté completa.
    delay: pd.Timedelta

    def max_history(self, interval: str) -> pd.Timedelta | None:
        """Antigüedad máxima que sirve la fuente; None si no es un plazo móvil."""

    def fetch(
        self, symbol: str, interval: str, start: pd.Timestamp, end: pd.Timestamp
    ) -> pd.DataFrame:
        """Barras con inicio en [start, end)."""

    def fetch_daily_close(self, symbol: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
        """Cierre diario por fecha entre start y end."""


class AlpacaSource:
    """Alpaca Market Data v2. Necesita claves gratuitas; histórico desde 2016.

    El plan gratuito sirve el feed consolidado (SIP) salvo los últimos 15 minutos.
    """

    name = "alpaca"
    delay = pd.Timedelta(minutes=16)
    url = "https://data.alpaca.markets/v2/stocks/bars"

    def __init__(
        self,
        session: requests.Session | None = None,
        feed: str = "sip",
        adjustment: str = "split",
    ):
        key, secret = os.environ.get("APCA_API_KEY_ID"), os.environ.get("APCA_API_SECRET_KEY")
        self.feed = feed
        self.adjustment = adjustment
        self.session = session or requests.Session()
        # Sin variables se envía la petición igualmente: en la nube, el proxy añade las claves.
        if key and secret:
            self.session.headers.update({"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})

    def max_history(self, interval):
        if interval == "60m":
            # Alpaca alinea las horas al reloj (09:00, 10:00), no a la apertura.
            raise ValueError("Alpaca no ofrece barras de 60m alineadas con la apertura")
        return None

    def fetch(self, symbol, interval, start, end):
        rows = self._rows(symbol, f"{interval_minutes(interval)}Min", start, end)
        if not rows:
            return empty_bars()
        frame = pd.DataFrame(rows).rename(
            columns={"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"}
        )
        frame.index = pd.to_datetime(frame["t"], utc=True)
        # La API incluye el extremo final.
        return to_bars(frame[frame.index < end])

    def fetch_daily_close(self, symbol, start, end):
        rows = self._rows(symbol, "1Day", start, end)
        index = pd.to_datetime([row["t"] for row in rows], utc=True).tz_convert("America/New_York")
        return pd.Series([row["c"] for row in rows], index=index.date, dtype="float64")

    def _rows(self, symbol, timeframe, start, end):
        params = {
            "symbols": symbol,
            "timeframe": timeframe,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "adjustment": self.adjustment,
            "feed": self.feed,
            "limit": 10_000,
        }
        rows = []
        while True:
            try:
                page = get_json(self.session, self.url, params)
            except DataSourceError as error:
                if error.status not in (401, 403):
                    raise
                raise DataSourceError(
                    "Alpaca rechazó el acceso. Revisa APCA_API_KEY_ID y APCA_API_SECRET_KEY. "
                    f"{error}"
                ) from error
            rows += (page.get("bars") or {}).get(symbol, [])
            if not page.get("next_page_token"):
                return rows
            params["page_token"] = page["next_page_token"]


class YahooSource:
    """API de gráficos de Yahoo Finance. Sin cuenta, no oficial y con poco histórico."""

    name = "yahoo"
    delay = pd.Timedelta(minutes=30)
    url = "https://query1.finance.yahoo.com/v8/finance/chart/"
    history = {
        "1m": pd.Timedelta(days=29),
        "2m": pd.Timedelta(days=58),
        "5m": pd.Timedelta(days=58),
        "60m": pd.Timedelta(days=728),
    }
    # Tramo máximo por petición; en 60m basta una para todo el histórico.
    chunk = pd.Timedelta(days=7)
    hourly_chunk = pd.Timedelta(days=728)

    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = "Mozilla/5.0"

    def max_history(self, interval):
        if interval not in self.history:
            raise ValueError(f"Yahoo no ofrece {interval}; usa {', '.join(self.history)}")
        return self.history[interval]

    def fetch(self, symbol, interval, start, end):
        self.max_history(interval)
        chunk = self.hourly_chunk if interval == "60m" else self.chunk
        parts = []
        while start < end:
            stop = min(start + chunk, end)
            part = self._chart(symbol, interval, start, stop)
            # Yahoo puede añadir la última cotización fuera del tramo pedido.
            parts.append(part[(part.index >= start) & (part.index < stop)])
            start = stop
        return pd.concat(parts) if parts else empty_bars()

    def fetch_daily_close(self, symbol, start, end):
        daily = self._chart(symbol, "1d", start, end)
        return pd.Series(daily["close"].to_numpy(), index=daily.index.date)

    def _chart(self, symbol, interval, start, end):
        params = {
            "interval": interval,
            "period1": int(start.timestamp()),
            "period2": int(end.timestamp()),
            "includePrePost": "false",
        }
        chart = get_json(self.session, self.url + symbol, params)["chart"]
        if chart.get("error"):
            raise DataSourceError(f"Yahoo: {chart['error']}")
        result = (chart.get("result") or [{}])[0]
        if not result.get("timestamp"):
            return empty_bars()
        frame = pd.DataFrame(
            result["indicators"]["quote"][0],
            index=pd.to_datetime(result["timestamp"], unit="s", utc=True),
            columns=COLUMNS,
        )
        # Yahoo marca con nulos los intervalos sin dato: son huecos, no barras.
        return to_bars(frame.dropna(how="all", subset=COLUMNS[:4]))


SOURCES = {"alpaca": AlpacaSource, "yahoo": YahooSource}
