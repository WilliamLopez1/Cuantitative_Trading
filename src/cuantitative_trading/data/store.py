"""Almacén de barras: un Parquet por fuente, intervalo y símbolo."""

import json
import os
from pathlib import Path

import pandas as pd

from cuantitative_trading.data.quality import QualityReport
from cuantitative_trading.data.schema import interval_minutes, to_bars

DEFAULT_ROOT = "data"
# Si el precio guardado y el nuevo difieren más que esto, cambió el ajuste.
MAX_REVISION = 0.01


class AdjustmentChangedError(RuntimeError):
    """Los datos guardados y los nuevos usan ajustes de precio distintos."""


def bars_path(symbol: str, interval: str, source: str, root: str | Path | None = None) -> Path:
    """Ruta del Parquet. La raíz es ``root``, ``CT_DATA_DIR`` o ``./data``."""
    interval_minutes(interval)
    base = Path(root or os.environ.get("CT_DATA_DIR") or DEFAULT_ROOT)
    return base / "bars" / source / interval / f"{symbol.upper()}.parquet"


def load_bars(
    symbol: str, interval: str, source: str, root: str | Path | None = None
) -> pd.DataFrame:
    return to_bars(pd.read_parquet(bars_path(symbol, interval, source, root)))


def load_excluded(
    symbol: str, interval: str, source: str, root: str | Path | None = None
) -> list[str]:
    """Fechas que se descartaron al guardar, según el informe de calidad."""
    report = bars_path(symbol, interval, source, root).with_suffix(".quality.json")
    return json.loads(report.read_text(encoding="utf-8"))["excluded_sessions"]


def merge_bars(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Une dos descargas; donde coinciden, vale la nueva.

    Tras un split, la fuente reescala todo el histórico. Unir ambas escalas crearía
    un salto falso, así que en ese caso se exige descargar todo de nuevo.
    """
    shared = old.index.intersection(new.index)
    if len(shared):
        ratio = (new.loc[shared, "close"] / old.loc[shared, "close"]).median()
        if abs(ratio - 1) > MAX_REVISION:
            raise AdjustmentChangedError(
                f"Los precios nuevos son {ratio:.4f} veces los guardados: probable split. "
                "Borra el archivo y descarga todo el histórico."
            )
    return pd.concat([old[~old.index.isin(new.index)], new]).sort_index()


def save_bars(
    bars: pd.DataFrame, report: QualityReport, source: str, root: str | Path | None = None
) -> Path:
    """Guarda las barras y, al lado, su informe de calidad. Rechaza datos con errores."""
    if not report.ok:
        raise ValueError(f"No se guardan datos con errores de calidad:\n{report.summary()}")
    path = bars_path(report.symbol, report.interval, source, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".parquet.tmp")
    bars.to_parquet(temporary)
    os.replace(temporary, path)
    path.with_suffix(".quality.json").write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return path
