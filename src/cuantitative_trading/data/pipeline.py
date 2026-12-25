"""Descarga, revisa y guarda las barras de un símbolo."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from cuantitative_trading.data.calendar import closed_sessions, in_regular_session
from cuantitative_trading.data.quality import QualityReport, check_bars, incomplete_sessions
from cuantitative_trading.data.schema import TIMEZONE
from cuantitative_trading.data.sources import Source
from cuantitative_trading.data.store import (
    bars_path,
    load_bars,
    load_excluded,
    merge_bars,
    save_bars,
)


@dataclass
class DownloadResult:
    report: QualityReport
    path: Path | None  # None si los datos no pasaron el control


def download(
    source: Source,
    symbol: str,
    interval: str,
    start,
    end=None,
    root: str | Path | None = None,
    now: pd.Timestamp | None = None,
    exclude_incomplete: bool = False,
) -> DownloadResult:
    """Descarga las sesiones terminadas entre dos fechas, inclusive.

    Se combina con lo guardado y se revisa el conjunto. Solo se guarda si no hay errores.
    Con ``exclude_incomplete``, las sesiones que la fuente entrega incompletas se descartan
    enteras y quedan anotadas en el informe.
    """
    now = now or pd.Timestamp.now(tz=TIMEZONE)
    table = closed_sessions(start, end or now, now - source.delay)
    limit = source.max_history(interval)
    if limit is not None:
        table = table[table["open"] > now - limit]
    if table.empty:
        raise ValueError("No hay sesiones terminadas que la fuente pueda servir en esas fechas")

    first, last = table["open"].iloc[0], table["close"].iloc[-1]
    bars = source.fetch(symbol, interval, first, last)
    # La sesión regular es la única que se guarda: fuera de ella no se opera.
    bars = bars[in_regular_session(bars.index, table).to_numpy()]

    requested, excluded = table, []
    if bars_path(symbol, interval, source.name, root).exists():
        old = load_bars(symbol, interval, source.name, root)
        bars = merge_bars(old, bars)
        # Revisa desde lo más antiguo guardado: un vacío entre descargas también es un hueco.
        first, last = min(first, old.index[0]), max(last, old.index[-1])
        table = closed_sessions(first, last, now - source.delay)
        excluded = load_excluded(symbol, interval, source.name, root)

    # Solo se descarta lo pedido ahora: un vacío entre dos descargas sigue siendo un error.
    fetched = set(requested.index.strftime("%Y-%m-%d"))
    excluded = [day for day in excluded if day not in fetched]
    if exclude_incomplete:
        excluded += incomplete_sessions(bars, interval, requested)
    bars = bars[~bars.index.strftime("%Y-%m-%d").isin(excluded)]

    daily = source.fetch_daily_close(symbol, first.normalize(), last)
    report = check_bars(bars, symbol, interval, table, daily, excluded)
    path = save_bars(bars, report, source.name, root) if report.ok else None
    return DownloadResult(report, path)
