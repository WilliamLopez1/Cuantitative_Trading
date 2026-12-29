"""Tipo de sesión: ¿el día de hoy es alcista, bajista o lateral?

    python -m cuantitative_trading.market_type.intraday --bars DIR --out DIR

Usa barras de 5 minutos. A cada hora de consulta solo conoce las barras ya cerradas.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from ..regime.detector import RegimeDetector
from .evaluate import score
from .filters import HiddenMarkov, Kalman, change_point
from .labels import direction, trend_t
from .models import MODELS, predict_block

HOLDOUT_START = "2025-10-29"
CHECKS = {"10:30": 12, "12:00": 30, "14:00": 54}
"""Hora de consulta y número de barras de 5 minutos ya cerradas."""
FIRST_TRAIN = 750
TARGETS = ["now_direction", "next_direction", "now_volatility", "next_volatility"]
BLOCK = 5

COMBINED = [
    *("day_t", "first_t", "last_t", "gap", "efficiency", "range_place", "vol_today"),
    *("prev_t", "t5", "t20", "vol_ratio", "cp_trend", "cp_age", "kalman"),
    *("hmm0", "hmm1", "hmm2"),
]
COLUMNS = {
    "regla": ["rule0", "rule2"],
    "markov": ["hmm0", "hmm1", "hmm2"],
    "kalman": ["kalman"],
    "cambio": ["cp_trend"],
    "logistica": COMBINED,
    "arboles": COMBINED,
}


def session_t(returns: np.ndarray) -> float:
    spread = returns.std(ddof=1) * np.sqrt(len(returns))
    return returns.sum() / spread if spread > 0 else np.nan


def full_sessions(bars: pd.DataFrame) -> pd.DataFrame:
    """Sesiones de 78 barras; admite hasta 8 ausentes, si ya abrió a las 09:30."""
    day = bars.index.normalize()
    minute = pd.Series(bars.index.hour * 60 + bars.index.minute, index=bars.index)
    sizes = minute.groupby(day).agg(["size", "min", "max"])
    good = (sizes["size"] >= 70) & (sizes["min"] == 570) & (sizes["max"] == 955)
    return bars[day.isin(sizes.index[good])]


def bar_table(bars: pd.DataFrame) -> pd.DataFrame:
    """Una fila por barra: rendimiento, versión normalizada y filtro de punto de cambio."""
    day = bars.index.normalize()
    out = pd.DataFrame(index=bars.index)
    # La primera barra cuenta desde su apertura: el salto nocturno va aparte.
    previous = bars["close"].groupby(day).shift().fillna(bars["open"])
    out["r"] = np.log(bars["close"] / previous)
    out["u"] = RegimeDetector(5).normalized_returns(bars).clip(-5, 5)
    out = out.dropna()
    local = out["u"].abs().ewm(halflife=12).mean()
    out["log_vol"] = np.log(local.clip(lower=1e-3))
    # Una fase intradía dura por término medio media sesión.
    out[["cp_trend", "cp_age"]] = change_point(out["u"].to_numpy(), expected=39)
    return out


def session_features(bars: pd.DataFrame, table: pd.DataFrame, closed: int) -> pd.DataFrame:
    """Una fila por sesión con lo que se sabe tras `closed` barras, y las respuestas."""
    daily = bars.groupby(bars.index.normalize()).agg(
        open=("open", "first"), close=("close", "last")
    )
    daily_r = np.log(daily["close"]).diff()
    limit = 570 + 5 * closed
    rows = {}
    for day, frame in table.groupby(table.index.normalize()):
        minute = frame.index.hour * 60 + frame.index.minute
        past, rest = frame[minute < limit], frame[minute >= limit]
        if len(past) < max(6, closed - 4) or len(rest) < 12:
            continue
        r = past["r"].to_numpy()
        path = np.r_[0.0, np.cumsum(r)]
        span = path.max() - path.min()
        rows[day] = {
            "last_bar": past.index[-1],
            "day_t": session_t(r),
            "first_t": session_t(r[:6]),
            "last_t": session_t(r[-6:]),
            "efficiency": abs(path[-1]) / np.abs(r).sum() if np.abs(r).sum() else 0.0,
            "range_place": (path[-1] - path.min()) / span if span else 0.5,
            "vol_today": np.log(np.sqrt((past["u"] ** 2).mean()) + 1e-3),
            "full_vol": np.sqrt((frame["u"] ** 2).mean()),
            "rest_vol": np.sqrt((rest["u"] ** 2).mean()),
            "full_t": session_t(frame["r"].to_numpy()),
            "rest_t": session_t(rest["r"].to_numpy()),
        }
    out = pd.DataFrame.from_dict(rows, orient="index")
    volatility = daily_r.rolling(20).std()
    before = pd.DataFrame(
        {
            "t5": trend_t(daily_r, 5),
            "t20": trend_t(daily_r, 20),
            "vol_ratio": np.log(volatility / daily_r.rolling(120).std()),
            "vol": volatility,
            "prev_close": daily["close"],
        }
    ).shift(1)
    out = out.join(before)
    out["prev_t"] = out["full_t"].shift(1)
    out["gap"] = np.log(daily["open"] / out.pop("prev_close")).reindex(out.index) / out.pop("vol")
    rule = direction(out["day_t"])
    out["rule0"], out["rule2"] = (rule == 0).astype(float), (rule == 2).astype(float)
    out["cp_trend"] = table["cp_trend"].reindex(out["last_bar"]).to_numpy()
    out["cp_age"] = table["cp_age"].reindex(out["last_bar"]).to_numpy()
    out["now_direction"] = direction(out.pop("full_t"))
    out["next_direction"] = direction(out.pop("rest_t"))
    out["vol_rank"] = out["vol_today"].expanding(min_periods=100).rank(pct=True)
    for target, name in (("now_volatility", "full_vol"), ("next_volatility", "rest_vol")):
        measured = out.pop(name)
        # El umbral solo usa sesiones anteriores.
        usual = measured.expanding(min_periods=100).quantile(0.67).shift(1)
        out[target] = (measured > usual).astype(float).where(usual.notna())
    return out.dropna()


def walk_forward(
    bars: pd.DataFrame,
    models: list[str] = MODELS,
    targets: list[str] = TARGETS,
    refit: int = 252,
) -> dict:
    """Para cada hora de consulta: (probabilidades fuera de muestra, respuestas)."""
    bars = full_sessions(bars)
    table = bar_table(bars)
    features = {name: session_features(bars, table, n) for name, n in CHECKS.items()}
    shared = sorted(set.intersection(*(set(f.index) for f in features.values())))
    u, pair = table["u"].to_numpy(), table[["u", "log_vol"]].to_numpy()
    parts = {name: [] for name in CHECKS}
    for start in range(FIRST_TRAIN, len(shared), refit):
        # Todo lo anterior a la primera sesión de prueba ya terminó.
        cut = int(np.searchsorted(table.index, shared[start]))
        stop = min(start + refit, len(shared))
        hmm = HiddenMarkov().fit(pair[:cut]).transform(pair)
        kalman = Kalman().fit(u[:cut]).transform(u)
        fitted = pd.DataFrame(hmm, index=table.index, columns=["hmm0", "hmm1", "hmm2"])
        fitted["kalman"] = kalman
        for name, frame in features.items():
            seen = frame.loc[shared[:stop]]
            state = fitted.reindex(seen["last_bar"]).set_index(seen.index)
            seen = seen.join(state)
            known = seen[targets].iloc[:start]
            parts[name].append(predict_block(seen, known, seen.iloc[start:], models, COLUMNS))
    out = {}
    for name, blocks in parts.items():
        probabilities = pd.concat(blocks).fillna(0.0)
        answers = features[name].loc[probabilities.index, [*targets, "day_t"]]
        out[name] = probabilities, answers.rename(columns={"day_t": "rule_t"})
    return out


def random_signs(bars: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Mismas magnitudes con dirección al azar: un mercado sin tendencias intradía."""
    rng = np.random.default_rng(seed)
    day = bars.index.normalize()
    previous = bars["close"].groupby(day).shift().fillna(bars["open"])
    steps = np.log(bars["close"] / previous) * rng.choice([-1.0, 1.0], len(bars))
    start = bars["open"].groupby(day).transform("first")
    close = start * np.exp(steps.groupby(day).cumsum())
    opens = close.groupby(day).shift().fillna(start)
    return pd.DataFrame({"open": opens, "close": close})


def job(task):
    symbol, path, models, targets, seed = task
    bars = pd.read_parquet(path)[["open", "close"]]
    bars = bars[bars.index < pd.Timestamp(HOLDOUT_START, tz=bars.index.tz)]
    if seed is not None:
        bars = random_signs(full_sessions(bars), seed)
    results = walk_forward(bars, models, targets)
    scores = {
        (name, target): score(probabilities, answers, target, BLOCK)
        for name, (probabilities, answers) in results.items()
        for target in targets
    }
    return symbol, seed, results, pd.concat(scores, names=["check", "target"])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--symbols", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--models", nargs="+", default=MODELS)
    parser.add_argument("--shuffles", type=int, default=0, help="controles sin fases por símbolo")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--targets", nargs="+", default=TARGETS, choices=TARGETS)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    models = args.models if "regla" in args.models else ["regla", *args.models]
    tasks = [
        (symbol, args.bars / f"{symbol}.parquet", models, args.targets, seed)
        for seed in [None, *range(args.shuffles)]
        for symbol in args.symbols
    ]
    args.out.mkdir(parents=True, exist_ok=True)
    real, control = {}, {}
    with ProcessPoolExecutor(args.workers) as pool:
        for symbol, seed, results, scores in pool.map(job, tasks):
            if seed is not None:
                control[symbol, seed] = scores
                continue
            real[symbol] = scores
            for name, (probabilities, answers) in results.items():
                probabilities.columns = ["|".join(map(str, c)) for c in probabilities.columns]
                file = f"{symbol}_{name.replace(':', '')}.parquet"
                probabilities.join(answers).to_parquet(args.out / file)
    table = pd.concat(real, names=["symbol"])
    table.to_csv(args.out / "scores.csv")
    shown = ["days", "accuracy", "balanced", "gain", "gain_low", "gain_high"]
    print(table[[*shown, "skill", "skill_low", "skill_high"]].round(3).to_string())
    if control:
        noise = pd.concat(control, names=["symbol", "seed"])
        noise.to_csv(args.out / "control.csv")
        keys = ["symbol", "check", "target", "model"]
        print(noise.groupby(keys)[["balanced", "skill"]].mean().round(3).to_string())


if __name__ == "__main__":
    main()
