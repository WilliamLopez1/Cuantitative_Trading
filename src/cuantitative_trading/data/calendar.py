"""Horario de la bolsa de Nueva York: festivos y cierres anticipados incluidos."""

from functools import lru_cache

import exchange_calendars as xcals
import pandas as pd

from cuantitative_trading.data.schema import TIMEZONE, interval_minutes

FIRST_DATE = "2010-01-01"


@lru_cache(maxsize=1)
def _calendar() -> xcals.ExchangeCalendar:
    return xcals.get_calendar("XNYS", start=FIRST_DATE)


def sessions(start, end) -> pd.DataFrame:
    """Apertura y cierre (hora de Nueva York) de cada sesión entre dos fechas, inclusive."""
    schedule = _calendar().schedule.loc[str(_day(start).date()) : str(_day(end).date())]
    return pd.DataFrame(
        {
            "open": schedule["open"].dt.tz_convert(TIMEZONE),
            "close": schedule["close"].dt.tz_convert(TIMEZONE),
        }
    )


def closed_sessions(start, end, as_of: pd.Timestamp) -> pd.DataFrame:
    """Sesiones ya terminadas en el instante ``as_of``."""
    table = sessions(start, end)
    return table[table["close"] <= as_of]


def expected_index(table: pd.DataFrame, interval: str) -> pd.DatetimeIndex:
    """Inicio de todas las barras que deberían existir en las sesiones dadas."""
    step = pd.Timedelta(minutes=interval_minutes(interval))
    parts = [
        pd.date_range(row.open, row.close, freq=step, inclusive="left").as_unit("ns")
        for row in table.itertuples()
    ]
    if not parts:
        return pd.DatetimeIndex([], tz=TIMEZONE, name="timestamp").as_unit("ns")
    return parts[0].append(parts[1:]).rename("timestamp")


def in_regular_session(index: pd.DatetimeIndex, table: pd.DataFrame) -> pd.Series:
    """Indica qué marcas de tiempo caen en [apertura, cierre) de alguna sesión dada."""
    days = index.tz_localize(None).normalize()
    opens = table["open"].reindex(days).array
    closes = table["close"].reindex(days).array
    return pd.Series((index >= opens) & (index < closes), index=index)


def _day(value) -> pd.Timestamp:
    stamp = pd.Timestamp(value)
    if stamp.tz is not None:
        stamp = stamp.tz_convert(TIMEZONE).tz_localize(None)
    return stamp.normalize()
