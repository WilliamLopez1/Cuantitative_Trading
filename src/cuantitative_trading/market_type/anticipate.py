"""¿Ayudan el calendario y la curva del VIX? Protocolo: docs/anticipar-agitacion.md

python -m cuantitative_trading.market_type.anticipate --prices DIR --bars DIR --vix DIR --out DIR
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from ..backtest.stats import bootstrap_indices
from .intraday import CHECKS, HOLDOUT_START, bar_table, full_sessions
from .labels import truth
from .levels import CALM, levels
from .models import PENALTY
from .run import load
from .warning import HORIZON, OWN, SOON, WINDOW, auc, delays, onsets

EVENTS = ["fed", "inflacion", "empleo"]
CURVE = ["curva", "curva_cambio"]
FIRST, REFIT = 750, 252
HERE = Path(__file__).parent


def calendar(days: pd.DatetimeIndex) -> pd.DataFrame:
    """Una marca por tipo de evento programado en cada sesión."""
    table = pd.read_csv(HERE / "events.csv", parse_dates=["date"])
    return pd.DataFrame(
        {e: days.isin(table.loc[table["event"] == e, "date"]).astype(float) for e in EVENTS},
        index=days,
    )


def predict(x: pd.DataFrame, y: pd.Series, used: list[str], first: int, gap: int) -> pd.Series:
    """Probabilidad fuera de muestra. `gap`: respuestas finales aún desconocidas al entrenar."""
    out = pd.Series(np.nan, index=x.index)
    for start in range(first, len(x), REFIT):
        seen = y.iloc[: start - gap].dropna()
        model = make_pipeline(StandardScaler(), LogisticRegression(**PENALTY, max_iter=1000))
        model.fit(x.loc[seen.index, used].to_numpy(), seen.astype(int))
        test = x.iloc[start : start + REFIT]
        out[test.index] = model.predict_proba(test[used].to_numpy())[:, 1]
    return out


def session_table(bars: pd.DataFrame) -> pd.DataFrame:
    """Volatilidad normalizada de cada sesión y de sus dos tramos, y las respuestas."""
    bars = full_sessions(bars)
    u2 = bar_table(bars)["u"] ** 2
    day = u2.index.normalize().tz_localize(None)
    morning = u2.index.hour * 60 + u2.index.minute < 570 + 5 * CHECKS["12:00"]
    whole = np.sqrt(u2.groupby(day).mean())
    out = pd.DataFrame(index=whole.index)
    log = np.log(whole)
    out["ayer"] = log.shift(1)
    out["media5"], out["media20"] = log.rolling(5).mean().shift(1), log.rolling(20).mean().shift(1)
    out["manana"] = np.log(np.sqrt(u2[morning].groupby(day[morning]).mean()))
    rest = np.sqrt(u2[~morning].groupby(day[~morning]).mean())
    for name, measured in (("sesion", whole), ("tarde", rest)):
        usual = measured.expanding(min_periods=100).quantile(0.67).shift(1)
        out[name] = (measured > usual).astype(float).where(usual.notna())
    return out.join(calendar(out.index)).dropna()


def loss(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -np.where(y == 1, np.log(p), np.log(1 - p))


def by_calendar(bars: pd.DataFrame, samples: int = 5000) -> tuple[pd.DataFrame, pd.DataFrame]:
    table = session_table(bars)
    base = ["ayer", "media5", "media20"]
    rows, kept = {}, {}
    for name, answer, used in (
        ("vispera", "sesion", base),
        ("12:00", "tarde", [*base, "manana"]),
    ):
        # La respuesta de la sesión anterior ya se conoce.
        p0 = predict(table, table[answer], used, FIRST, 0)
        p1 = predict(table, table[answer], [*used, *EVENTS], FIRST, 0)
        ok = p0.notna()
        y, a, b = table.loc[ok, answer].to_numpy(), p0[ok].to_numpy(), p1[ok].to_numpy()
        idx = bootstrap_indices(len(y), samples, WINDOW, seed=7)
        la, lb = loss(a, y), loss(b, y)
        gain = 1 - lb[idx].sum(axis=1) / la[idx].sum(axis=1)
        aucs = np.array([auc(b[i], y[i]) - auc(a[i], y[i]) for i in idx[:1000]])
        row = {
            "sesiones": len(y),
            "auc_base": auc(a, y),
            "auc_calendario": auc(b, y),
            "auc_mejora": auc(b, y) - auc(a, y),
            "auc_bajo": np.percentile(aucs, 2.5),
            "auc_alto": np.percentile(aucs, 97.5),
            "logloss_mejora": 1 - lb.sum() / la.sum(),
            "logloss_bajo": np.percentile(gain, 2.5),
            "logloss_alto": np.percentile(gain, 97.5),
        }
        marks = table.loc[ok, EVENTS]
        for event in EVENTS:
            on = marks[event].to_numpy() == 1
            row[f"{event}_n"] = on.sum()
            row[f"{event}_agitado"] = y[on].mean()
            row[f"{event}_base"], row[f"{event}_calendario"] = a[on].mean(), b[on].mean()
        none = marks.sum(axis=1).to_numpy() == 0
        row["sin_evento_agitado"] = y[none].mean()
        rows[name] = row
        kept[f"{name}_base"], kept[f"{name}_calendario"] = p0[ok], p1[ok]
        kept[f"{name}_respuesta"] = table.loc[ok, answer]
    return pd.DataFrame(rows).T, pd.DataFrame(kept).join(table[EVENTS])


def by_curve(
    close: pd.Series, vix: pd.Series, vix3m: pd.Series, samples: int = 2000, shifts: int = 5000
) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame, pd.DataFrame]:
    returns = np.log(close).diff()
    x = pd.DataFrame({f"log_v{w}": np.log(returns.rolling(w).std()) for w in (5, 20, 60)})
    x["last"] = returns / returns.rolling(WINDOW).std()
    x["log_vix"] = np.log(vix.reindex(close.index).ffill())
    x["curva"] = x["log_vix"] - np.log(vix3m.reindex(close.index).ffill())
    x["curva_cambio"] = x["curva"].diff(5)
    level, answer = levels(close)["nivel"], truth(returns)["next_volatility"]
    x = x[level.notna()].dropna()
    y = answer.reindex(x.index)
    if y.iloc[:FIRST].isna().any():
        x = x.loc[y.first_valid_index() :]
        y = y.reindex(x.index)
    sets = {
        "base": OWN,
        "base_curva": [*OWN, *CURVE],
        "vix": [*OWN, "log_vix"],
        "vix_curva": [*OWN, "log_vix", *CURVE],
    }
    p = pd.DataFrame({k: predict(x, y, used, FIRST, WINDOW) for k, used in sets.items()})
    p["curva_sola"] = x["curva"].where(p["base"].notna())
    p = p.assign(respuesta=y, nivel=level.reindex(x.index), curva=x["curva"]).iloc[FIRST:]
    p = p[p["respuesta"].notna()]
    calm = (p["nivel"] == CALM).to_numpy()
    truthy = p["respuesta"].to_numpy()
    idx = bootstrap_indices(len(p), samples, 63, seed=7)
    draws = {
        k: np.array([auc(p[k].to_numpy()[i][calm[i]], truthy[i][calm[i]]) for i in idx])
        for k in [*sets, "curva_sola"]
    }
    rows = {}
    for k, v in draws.items():
        low, high = np.nanpercentile(v, [2.5, 97.5])
        value = auc(p[k].to_numpy()[calm], truthy[calm])
        rows[k] = {"auc": value, "bajo": low, "alto": high, "dias": calm.sum()}
    for name, a, b in (
        ("curva_sobre_base", "base_curva", "base"),
        ("curva_sobre_vix", "vix_curva", "vix"),
    ):
        low, high = np.nanpercentile(draws[a] - draws[b], [2.5, 97.5])
        rows[name] = {"auc": rows[a]["auc"] - rows[b]["auc"], "bajo": low, "alto": high}

    # La alarma no necesita entrenamiento: usa todo el periodo con datos de la curva.
    on = (x["curva"] > 0).to_numpy()
    first = close.index.get_loc(x.index[0])
    starts = [t - first for t in onsets(returns) if t - first >= 1]
    late = delays(on, starts)
    early = (late == -1).mean()
    rng = np.random.default_rng(7)
    before = np.array(starts) - 1
    lucky = np.array(
        [on[(before - s) % len(on)].mean() for s in rng.integers(63, len(on) - 63, size=shifts)]
    )
    future = answer.reindex(x.index).to_numpy()
    lit = np.flatnonzero(on[1:] & ~on[:-1]) + 1
    lit = lit[np.isfinite(future[lit])]
    chosen = on & (level.reindex(x.index).to_numpy() == CALM) & np.isfinite(future)
    quiet = ~on & (level.reindex(x.index).to_numpy() == CALM) & np.isfinite(future)
    alarm = pd.Series(
        {
            "inicios": len(starts),
            "antes": early,
            "a_tiempo": ((late >= 0) & (late < SOON)).mean(),
            "tarde": (late >= SOON).mean(),
            "nunca": np.isnan(late).mean(),
            "retraso_mediano": np.median(np.where(np.isnan(late), HORIZON, late)),
            "suerte": lucky.mean(),
            "p_antes": (1 + (lucky >= early).sum()) / (1 + shifts),
            "tiempo_encendida": on.mean(),
            "alarmas_ano": len(lit) / (len(on) / 252),
            "falsas_ano": (future[lit] == 0).sum() / (len(on) / 252),
            "dias_calma_invertida": chosen.sum(),
            "agitado_calma_invertida": future[chosen].mean() if chosen.any() else np.nan,
            "agitado_calma_normal": future[quiet].mean(),
        }
    )
    events = pd.DataFrame({"retraso": late}, index=pd.Index(x.index[starts], name="inicio"))
    return pd.DataFrame(rows).T, alarm, events, p


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices", type=Path, required=True)
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--vix", type=Path, required=True)
    parser.add_argument("--symbols", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    vix, vix3m = load(args.vix / "VIX.parquet"), load(args.vix / "VIX3M.parquet")
    days, curves, alarms = {}, {}, {}
    for symbol in args.symbols:
        bars = pd.read_parquet(args.bars / f"{symbol}.parquet")[["open", "close"]]
        bars = bars[bars.index < pd.Timestamp(HOLDOUT_START, tz=bars.index.tz)]
        days[symbol], kept = by_calendar(bars)
        kept.to_parquet(args.out / f"{symbol}_calendario.parquet")
        close = load(args.prices / f"{symbol}.parquet")
        curves[symbol], alarms[symbol], events, series = by_curve(close, vix, vix3m)
        events.to_csv(args.out / f"{symbol}_curva_inicios.csv")
        series.to_parquet(args.out / f"{symbol}_curva.parquet")
        print(symbol, series.index[0].date(), events.T.to_string())
    tables = {
        "calendario": pd.concat(days, names=["simbolo", "hora"]),
        "curva": pd.concat(curves, names=["simbolo", "medida"]),
        "alarma": pd.DataFrame(alarms),
    }
    for name, table in tables.items():
        table.to_csv(args.out / f"{name}.csv")
        print(table.astype(float).round(3).T.to_string() if name != "alarma" else table.round(3))


if __name__ == "__main__":
    main()
