"""Control de calidad de barras intradía.

Los errores invalidan los datos; los avisos piden revisión, pero no los invalidan.
"""

from collections.abc import Collection
from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd

from cuantitative_trading.data.calendar import expected_index, in_regular_session
from cuantitative_trading.data.schema import COLUMNS, PRICE_COLUMNS, TIMEZONE

# Fracción de barras ausentes por sesión a partir de la cual la sesión es un error.
MAX_MISSING_PER_SESSION = 0.02
# Un ETF amplio no abre un 30 % lejos del cierre previo; un split sin ajustar, sí.
MAX_OVERNIGHT_MOVE = 0.30
# Diferencia máxima entre el último precio intradía y el cierre diario de la fuente.
MAX_DAILY_CLOSE_DIFF = 0.01
# En días muy volátiles la subasta de cierre se aleja más del último precio. Hasta esta
# fracción del rango del día es un aviso; un ajuste erróneo la supera con mucho.
MAX_CLOSE_DIFF_IN_RANGE = 0.25
# Rentabilidad de una barra, en desviaciones robustas (MAD), para avisar.
OUTLIER_SCORE = 25
MAX_EXAMPLES = 5


@dataclass
class Issue:
    level: str  # "error" o "aviso"
    check: str
    count: int
    detail: str
    examples: list[str] = field(default_factory=list)


@dataclass
class QualityReport:
    symbol: str
    interval: str
    first: str | None
    last: str | None
    sessions: int
    bars: int
    expected_bars: int
    missing_bars: int
    daily_close_checked: int
    excluded_sessions: list[str] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(issue.level == "error" for issue in self.issues)

    def to_dict(self) -> dict:
        return {"ok": self.ok, **asdict(self)}

    def summary(self) -> str:
        coverage = 1 - self.missing_bars / self.expected_bars if self.expected_bars else 0.0
        lines = [
            f"{self.symbol} {self.interval}: {'CORRECTO' if self.ok else 'CON ERRORES'}",
            f"  {self.first} a {self.last}",
            f"  {self.bars} barras en {self.sessions} sesiones, cobertura {coverage:.2%}",
            f"  cierres diarios contrastados: {self.daily_close_checked}",
        ]
        for issue in self.issues:
            examples = f" (ej.: {', '.join(issue.examples)})" if issue.examples else ""
            lines.append(f"  [{issue.level}] {issue.check}: {issue.detail}{examples}")
        return "\n".join(lines)


def missing_fraction(bars: pd.DataFrame, interval: str, sessions: pd.DataFrame) -> pd.Series:
    """Fracción de barras ausentes por fecha, solo para las sesiones con alguna ausente."""
    expected = expected_index(sessions, interval)
    missing = expected.difference(bars.index)
    total = pd.Series(1, index=expected).groupby(expected.date).sum()
    lost = pd.Series(1, index=missing).groupby(missing.date).sum()
    return lost / total.reindex(lost.index)


def incomplete_sessions(bars: pd.DataFrame, interval: str, sessions: pd.DataFrame) -> list[str]:
    """Fechas de las sesiones a las que les faltan demasiadas barras."""
    fraction = missing_fraction(bars, interval, sessions)
    return [str(day) for day in fraction.index[fraction > MAX_MISSING_PER_SESSION]]


def check_bars(
    bars: pd.DataFrame,
    symbol: str,
    interval: str,
    sessions: pd.DataFrame,
    daily_close: pd.Series | None = None,
    excluded: Collection[str] = (),
) -> QualityReport:
    """Revisa las barras contra las sesiones que deberían cubrir.

    ``sessions`` es la tabla de ``calendar.sessions`` y ``daily_close`` el cierre
    diario por fecha, ajustado por splits, para contrastar el ajuste. ``excluded`` son
    fechas descartadas a propósito: no cuentan como huecos, pero siempre salen en el informe.
    """
    if list(bars.columns) != COLUMNS:
        raise ValueError(f"Columnas inesperadas: {list(bars.columns)}")
    index = bars.index
    if not isinstance(index, pd.DatetimeIndex) or str(index.tz) != TIMEZONE:
        raise ValueError(f"El índice debe ser DatetimeIndex en {TIMEZONE}")

    dates = sessions.index.strftime("%Y-%m-%d")
    skipped = [day for day in dates if day in set(excluded)]
    sessions = sessions[~dates.isin(skipped)]
    expected = expected_index(sessions, interval)
    missing = expected.difference(index)
    report = QualityReport(
        symbol=symbol,
        interval=interval,
        first=index.min().isoformat() if len(index) else None,
        last=index.max().isoformat() if len(index) else None,
        sessions=len(sessions),
        bars=len(bars),
        expected_bars=len(expected),
        missing_bars=len(missing),
        daily_close_checked=0,
        excluded_sessions=skipped,
    )

    def add(level, check, where, detail):
        where = list(where)
        if where:
            examples = [str(item) for item in where[:MAX_EXAMPLES]]
            report.issues.append(Issue(level, check, len(where), detail, examples))

    add("aviso", "sesiones excluidas", skipped, f"{len(skipped)} sesiones descartadas")
    if not len(expected):
        report.issues.append(Issue("error", "sin sesiones", 0, "no hay sesiones que revisar"))
    if bars.empty:
        report.issues.append(Issue("error", "sin datos", 0, "la fuente no devolvió barras"))
        return report

    # Tiempo
    duplicated = index[index.duplicated()]
    add("error", "duplicados", duplicated, f"{len(duplicated)} marcas de tiempo repetidas")
    if not index.is_monotonic_increasing:
        report.issues.append(Issue("error", "orden", 1, "las barras no están en orden temporal"))
    inside = in_regular_session(index, sessions).to_numpy()
    add("error", "horario", index[~inside], f"{(~inside).sum()} barras fuera de sesión")
    misaligned = index[inside & ~index.isin(expected)]
    add("error", "alineación", misaligned, f"{len(misaligned)} barras fuera de la rejilla")

    # Huecos
    if len(missing):
        fraction = missing_fraction(bars, interval, sessions)
        severe = fraction[fraction > MAX_MISSING_PER_SESSION]
        add(
            "error",
            "sesiones incompletas",
            [f"{day} ({value:.0%})" for day, value in severe.items()],
            f"{len(severe)} sesiones sin más del {MAX_MISSING_PER_SESSION:.0%} de sus barras",
        )
        minor = missing[~pd.Index(missing.date).isin(severe.index)]
        add("aviso", "huecos", minor, f"{len(minor)} barras sueltas ausentes")

    # Valores
    invalid = ~np.isfinite(bars).all(axis=1) | (bars[PRICE_COLUMNS] <= 0).any(axis=1)
    invalid |= bars["volume"] < 0
    add("error", "valores", index[invalid], f"{invalid.sum()} barras con valores no válidos")
    # Tolerancia mínima: algunas fuentes redondean en float32.
    slack = bars["close"].abs() * 1e-6
    incoherent = (bars["high"] < bars[["open", "close", "low"]].max(axis=1) - slack) | (
        bars["low"] > bars[["open", "close", "high"]].min(axis=1) + slack
    )
    add("error", "OHLC", index[incoherent], f"{incoherent.sum()} barras incoherentes")
    no_volume = bars["volume"] == 0
    add("aviso", "volumen", index[no_volume], f"{no_volume.sum()} barras con volumen cero")

    clean = bars[~invalid.to_numpy() & inside]
    clean = clean[~clean.index.duplicated()].sort_index()
    if clean.empty:
        return report
    day = pd.Index(clean.index.date)

    # Atípicos dentro de la sesión
    returns = np.log(clean["close"]).groupby(day).diff().dropna()
    mad = (returns - returns.median()).abs().median() * 1.4826 if len(returns) else 0.0
    if mad > 0:
        outliers = returns[(returns - returns.median()).abs() > OUTLIER_SCORE * mad]
        add("aviso", "atípicos", outliers.index, f"{len(outliers)} movimientos extremos")

    # Ajustes
    first_open = clean["open"].groupby(day).first()
    last_close = clean["close"].groupby(day).last()
    overnight = (first_open / last_close.shift() - 1).dropna()
    jumps = overnight[overnight.abs() > MAX_OVERNIGHT_MOVE]
    add(
        "error",
        "posible split sin ajustar",
        [f"{date} ({move:+.0%})" for date, move in jumps.items()],
        f"{len(jumps)} saltos entre sesiones de más del {MAX_OVERNIGHT_MOVE:.0%}",
    )
    if daily_close is not None:
        reference = daily_close.copy()
        reference.index = pd.Index([pd.Timestamp(item).date() for item in reference.index])
        difference = (last_close / reference.reindex(last_close.index) - 1).dropna()
        report.daily_close_checked = len(difference)
        daily_range = clean["high"].groupby(day).max() / clean["low"].groupby(day).min() - 1
        apart = difference.abs() > MAX_DAILY_CLOSE_DIFF
        plausible = difference.abs() <= MAX_CLOSE_DIFF_IN_RANGE * daily_range.reindex(
            difference.index
        )
        volatile = difference[apart & plausible]
        add(
            "aviso",
            "cierre diario",
            [f"{date} ({value:+.2%})" for date, value in volatile.items()],
            f"{len(volatile)} sesiones muy volátiles cierran lejos del último precio",
        )
        wrong = difference[apart & ~plausible]
        add(
            "error",
            "cierre diario",
            [f"{date} ({value:+.2%})" for date, value in wrong.items()],
            f"{len(wrong)} sesiones no cuadran con el cierre diario",
        )
        if len(difference) < len(last_close):
            absent = last_close.index.difference(difference.index)
            add("aviso", "cierre diario", absent, f"{len(absent)} sesiones sin cierre de contraste")
    return report
