"""¿Cuánto tarda el aviso de agitación? Protocolo: docs/aviso-de-agitacion.md

python -m cuantitative_trading.market_type.warning --prices DIR --vix ARCHIVO --out DIR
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
from .labels import truth
from .models import PENALTY
from .run import load

USUAL, WINDOW, HALF, JUMP = 0.67, 20, 10, 1.5
FIRST_TRAIN, REFIT, HORIZON, SOON = 1000, 252, 60, 5
OWN = ["log_v5", "log_v20", "log_v60", "last"]
MODELS = {"modelo_sin_vix": OWN, "modelo_con_vix": [*OWN, "log_vix", "vix_change"]}
WARNINGS = ["regla", "regla_rapida", "vix", *MODELS]


def _runs(flag: np.ndarray) -> list[tuple[int, int, bool]]:
    edges = np.flatnonzero(np.r_[True, flag[1:] != flag[:-1], True])
    return [(a, b, bool(flag[a])) for a, b in zip(edges[:-1], edges[1:], strict=True)]


def onsets(returns: pd.Series) -> list[int]:
    """Posición de la primera sesión de cada periodo agitado. USA EL FUTURO."""
    volatility = returns.rolling(WINDOW).std()
    usual = volatility.expanding(min_periods=500).quantile(USUAL)
    centred = returns.rolling(2 * HALF + 1).std().shift(-HALF)
    flag = (centred > usual).to_numpy(copy=True)
    known = (centred.notna() & usual.notna()).to_numpy()
    for a, b, agitated in _runs(flag):
        if not agitated and b - a < 10 and a > 0 and b < len(flag):
            flag[a:b] = True
    r, found = returns.to_numpy(), []
    runs = _runs(flag)
    for (a0, b0, _), (a, b, agitated) in zip(runs[:-1], runs[1:], strict=True):
        if not agitated or b - a < 10 or b0 - a0 < 20 or not known[a - 20 : a].all():
            continue
        t = split(r, a)
        # Un cruce del umbral por ruido no es un cambio: la volatilidad debe saltar.
        if r[t : t + 20].std() >= JUMP * r[max(t - 40, 1) : t].std():
            found.append(t)
    return found


def split(r: np.ndarray, start: int) -> int:
    """Sesión que mejor separa calma de agitación, por verosimilitud normal."""
    best, chosen = -np.inf, start
    for t in range(start, min(start + 2 * HALF + 1, len(r) - 5)):
        before, after = r[max(t - 40, 1) : t], r[t : t + 20]
        # Tramo común a todos los candidatos: de `start - 20` a `start + 41`.
        low, high = np.mean(before**2), np.mean(after**2)
        span = r[max(start - 20, 1) : start + 41]
        cut = t - max(start - 20, 1)
        score = -0.5 * (np.log(low) + span[:cut] ** 2 / low).sum()
        score -= 0.5 * (np.log(high) + span[cut:] ** 2 / high).sum()
        if high > low and score > best:
            best, chosen = score, t
    return chosen


def measures(close: pd.Series, vix: pd.Series) -> pd.DataFrame:
    """Medidas de cada aviso al cierre, sin futuro. Los modelos, fuera de muestra."""
    returns = np.log(close).diff()
    out = pd.DataFrame(index=close.index)
    out["regla"] = returns.rolling(WINDOW).std()
    out["regla_rapida"] = np.sqrt((returns**2).ewm(halflife=5).mean())
    out["vix"] = vix.reindex(close.index).ffill()
    x = pd.DataFrame({f"log_v{w}": np.log(returns.rolling(w).std()) for w in (5, 20, 60)})
    x["last"] = returns / out["regla"]
    x["log_vix"] = np.log(out["vix"])
    x["vix_change"] = x["log_vix"].diff(5)
    y = truth(returns)["next_volatility"]
    x = x.dropna()
    y = y.reindex(x.index)
    first = int(np.argmax(y.notna()))
    for name, used in MODELS.items():
        values = pd.Series(np.nan, index=close.index)
        for start in range(first + FIRST_TRAIN, len(x), REFIT):
            # Las últimas 20 respuestas aún no se conocían.
            seen = y.iloc[first : start - WINDOW]
            model = make_pipeline(StandardScaler(), LogisticRegression(**PENALTY, max_iter=1000))
            model.fit(x.loc[seen.index, used].to_numpy(), seen.astype(int))
            test = x.iloc[start : start + REFIT]
            values[test.index] = model.decision_function(test[used].to_numpy())
        out[name] = values
    return out


def warnings(measured: pd.DataFrame) -> pd.DataFrame:
    """Encendido si la medida supera el percentil 67 de su propia historia."""
    ranks = measured.apply(lambda s: s.expanding(min_periods=250).rank(pct=True))
    return (ranks > USUAL).astype(float).where(ranks.notna())


def delays(on: np.ndarray, starts: list[int]) -> np.ndarray:
    """Sesiones entre el inicio y el cierre del aviso; -1 antes, NaN nunca."""
    out = np.full(len(starts), np.nan)
    for i, t in enumerate(starts):
        if on[t - 1]:
            out[i] = -1
        elif on[t : t + HORIZON].any():
            out[i] = np.argmax(on[t : t + HORIZON])
    return out


def fall_suffered(close: np.ndarray, t: int, delay: float) -> float:
    """Parte de la caída máxima ya ocurrida al avisar. NaN si cayó menos del 5 %."""
    path = close[t : t + HORIZON] / close[t - 1] - 1
    if path.min() > -0.05:
        return np.nan
    if delay < 0:
        return 0.0
    if np.isnan(delay):
        return 1.0
    return float(min(0.0, path[: int(delay) + 1].min()) / path.min())


def auc(score: np.ndarray, answer: np.ndarray) -> float:
    ranks = pd.Series(score).rank().to_numpy()
    good = answer == 1
    n, m = good.sum(), (~good).sum()
    return (ranks[good].sum() - n * (n + 1) / 2) / (n * m) if n and m else np.nan


def evaluate(close: pd.Series, vix: pd.Series, samples: int = 1000, shifts: int = 5000) -> dict:
    returns = np.log(close).diff()
    measured = measures(close, vix)
    signal = warnings(measured)
    ready = signal.notna().all(axis=1).to_numpy()
    first = int(np.argmax(ready))
    answer = truth(returns)["next_volatility"].iloc[first:].to_numpy()
    starts = [t - first for t in onsets(returns) if t - first >= 1]
    price = close.iloc[first:].to_numpy()
    signal, measured = signal.iloc[first:], measured.iloc[first:]
    years = len(signal) / 252
    rng = np.random.default_rng(7)
    calm = (signal["regla"] == 0).to_numpy() & np.isfinite(answer)
    idx = bootstrap_indices(len(signal), samples, 63, seed=7)
    rows, events, draws = {}, {}, {}
    for name in WARNINGS:
        on = signal[name].to_numpy() == 1
        late = delays(on, starts)
        early = (late == -1).mean()
        moves = rng.integers(63, len(on) - 63, size=shifts)
        before = np.array(starts) - 1
        lucky = np.array([on[(before - s) % len(on)].mean() for s in moves])
        lit = np.flatnonzero(on[1:] & ~on[:-1]) + 1
        lit = lit[np.isfinite(answer[lit])]
        score = measured[name].to_numpy()
        draws[name] = np.array([auc(score[i][calm[i]], answer[i][calm[i]]) for i in idx])
        suffered = [fall_suffered(price, t, d) for t, d in zip(starts, late, strict=True)]
        rows[name] = {
            "onsets": len(starts),
            "before": early,
            "on_time": ((late >= 0) & (late < SOON)).mean(),
            "late": (late >= SOON).mean(),
            "never": np.isnan(late).mean(),
            "median_delay": np.median(np.where(np.isnan(late), HORIZON, late)),
            "luck": lucky.mean(),
            "p_before": (1 + (lucky >= early).sum()) / (1 + shifts),
            "fall_suffered": np.nanmedian(suffered) if np.isfinite(suffered).any() else np.nan,
            "falls": int(np.isfinite(suffered).sum()),
            "time_on": on.mean(),
            "alarms_year": len(lit) / years,
            "false_share": (answer[lit] == 0).mean(),
            "false_year": (answer[lit] == 0).sum() / years,
            "auc_calm": auc(score[calm], answer[calm]),
            "auc_low": np.nanpercentile(draws[name], 2.5),
            "auc_high": np.nanpercentile(draws[name], 97.5),
        }
        events[name] = late
        events[f"{name}_caida"] = suffered
    gain = draws["modelo_con_vix"] - draws["modelo_sin_vix"]
    rows["modelo_con_vix"]["vix_gain"] = (
        rows["modelo_con_vix"]["auc_calm"] - rows["modelo_sin_vix"]["auc_calm"]
    )
    low, high = np.nanpercentile(gain, [2.5, 97.5])
    rows["modelo_con_vix"] |= {"vix_gain_low": low, "vix_gain_high": high}
    dates = pd.Index(signal.index[starts], name="inicio")
    return {
        "table": pd.DataFrame(rows).T,
        "events": pd.DataFrame(events, index=dates),
        "series": signal.assign(respuesta=answer, precio=price),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices", type=Path, required=True)
    parser.add_argument("--vix", type=Path, required=True)
    parser.add_argument("--symbols", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    vix, tables = load(args.vix), {}
    for symbol in args.symbols:
        result = evaluate(load(args.prices / f"{symbol}.parquet"), vix)
        tables[symbol] = result["table"]
        result["events"].to_csv(args.out / f"{symbol}_inicios.csv")
        result["series"].to_parquet(args.out / f"{symbol}_avisos.parquet")
        print(symbol, result["series"].index[0].date(), result["events"].round(2).to_string())
    table = pd.concat(tables, names=["symbol", "warning"])
    table.to_csv(args.out / "resultados.csv")
    print(table.round(3).T.to_string())


if __name__ == "__main__":
    main()
