"""Formato único de las barras en todo el proyecto.

- Índice ``timestamp``: DatetimeIndex en America/New_York con el INICIO de la barra.
- Columnas ``open, high, low, close, volume`` en float64.
- Precios ajustados por splits, no por dividendos.
- Los huecos no se rellenan: una barra ausente queda ausente.
"""

import pandas as pd

TIMEZONE = "America/New_York"
COLUMNS = ["open", "high", "low", "close", "volume"]
PRICE_COLUMNS = COLUMNS[:4]

# Minutos por barra, contados desde la apertura. 4m no está porque no divide los 390 minutos
# de la sesión. En 60m la última barra es más corta: la de las 15:30 dura media hora.
INTERVALS = {"1m": 1, "2m": 2, "3m": 3, "5m": 5, "60m": 60}


def interval_minutes(interval: str) -> int:
    try:
        return INTERVALS[interval]
    except KeyError:
        raise ValueError(
            f"Intervalo {interval!r} no admitido; usa {', '.join(INTERVALS)}"
        ) from None


def to_bars(frame: pd.DataFrame) -> pd.DataFrame:
    """Lleva un DataFrame con índice temporal con zona al formato del proyecto.

    Solo cambia la forma. No ordena ni elimina duplicados, para que el control de
    calidad pueda verlos.
    """
    index = pd.DatetimeIndex(frame.index)
    if index.tz is None:
        raise ValueError("El índice de las barras debe tener zona horaria")
    bars = frame[COLUMNS].astype("float64")
    bars.index = index.tz_convert(TIMEZONE).as_unit("ns").rename("timestamp")
    return bars


def empty_bars() -> pd.DataFrame:
    return to_bars(pd.DataFrame(columns=COLUMNS, index=pd.DatetimeIndex([], tz="UTC")))
