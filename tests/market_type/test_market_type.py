import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.market_type import intraday, run
from cuantitative_trading.market_type.evaluate import score, shuffled
from cuantitative_trading.market_type.filters import HiddenMarkov, Kalman, change_point
from cuantitative_trading.market_type.labels import HALF, direction, trend_t, truth
from cuantitative_trading.market_type.models import walk_forward

from ..backtest.synthetic_bars import random_walk


def phases(sessions=3200, drift=0.25, length=80, seed=0):
    """Mercado SINTÉTICO con fases alcistas, laterales y bajistas de `length` sesiones."""
    rng = np.random.default_rng(seed)
    state = rng.choice([-1, 0, 1], sessions // length + 1).repeat(length)[:sessions]
    returns = 0.01 * (drift * state + rng.normal(size=sessions))
    index = pd.bdate_range("2005-01-03", periods=sessions)
    return pd.Series(100 * np.exp(np.cumsum(returns)), index=index)


def test_truth_uses_the_stated_windows():
    returns = np.log(phases(600)).diff()
    answers = truth(returns)
    day = 300
    centered = returns.iloc[day - HALF : day + HALF + 1]
    following = returns.iloc[day + 1 : day + HALF + 1]
    for name, part in (("now_direction", centered), ("next_direction", following)):
        t = part.sum() / (part.std() * np.sqrt(len(part)))
        assert answers[name].iloc[day] == direction(pd.Series([t]))[0]
    assert answers["now_direction"].iloc[-HALF:].isna().all()
    assert answers["next_direction"].iloc[-HALF:].isna().all()


@pytest.mark.parametrize("name", ["kalman", "cambio", "markov"])
def test_filters_do_not_see_the_future(name):
    rng = np.random.default_rng(1)
    z = rng.normal(size=600)
    pair = np.c_[z, rng.normal(size=600)]
    transform = {
        "kalman": lambda n: Kalman().fit(z[:300]).transform(z[:n]),
        "cambio": lambda n: change_point(z[:n]),
        "markov": lambda n: HiddenMarkov().fit(pair[:300]).transform(pair[:n]),
    }[name]
    np.testing.assert_allclose(transform(600)[:450], transform(450))


def test_change_point_follows_a_change():
    rng = np.random.default_rng(2)
    z = np.r_[rng.normal(0.4, 1, 150), rng.normal(-0.4, 1, 150)]
    trend = change_point(z)[:, 0]
    assert trend[149] > 1.5 and trend[-1] < -1.5


def test_daily_walk_forward_is_causal():
    close = phases(3100)
    models = ["regla", "logistica"]
    full, _ = walk_forward(close, models=models)
    short, _ = walk_forward(close.iloc[:2850], models=models)
    np.testing.assert_allclose(full.loc[short.index], short)


def test_recognises_real_phases_and_not_shuffled_ones():
    close = phases(6000, drift=0.4)
    scores = {}
    for name, series in (("real", close), ("control", shuffled(close, 1))):
        probabilities, answers = walk_forward(series, models=["regla", "kalman"])
        scores[name] = score(probabilities, answers, "next_direction", samples=200)
    # Solo donde hay fases de verdad se puede anticipar.
    assert scores["real"].loc["kalman", "skill_low"] > 0.05
    assert scores["control"].loc["kalman", "skill"] < 0.02


def test_intraday_walk_forward_is_causal(monkeypatch):
    monkeypatch.setattr(intraday, "FIRST_TRAIN", 150)
    bars = random_walk(400, minutes=5, seed=4)
    models = ["regla", "logistica"]
    full = intraday.walk_forward(bars, models)
    last = bars.index.normalize().unique()[-40]
    short = intraday.walk_forward(bars[bars.index < last], models)
    for check in intraday.CHECKS:
        probabilities = short[check][0]
        assert len(probabilities) > 50
        np.testing.assert_allclose(full[check][0].loc[probabilities.index], probabilities)


def test_intraday_knows_only_the_closed_bars():
    bars = random_walk(200, minutes=5, seed=5)
    changed = bars.copy()
    minute = bars.index.hour * 60 + bars.index.minute
    today = bars.index.normalize() == bars.index[-1].normalize()
    changed.loc[today & (minute >= 720), ["open", "close"]] *= 1.05
    rows = []
    for data in (bars, changed):
        table = intraday.bar_table(data)
        rows.append(intraday.session_features(data, table, 30).iloc[-1])
    answers = intraday.TARGETS
    pd.testing.assert_series_equal(rows[0].drop(answers), rows[1].drop(answers))


def test_load_hides_the_reserved_period(tmp_path):
    index = pd.bdate_range("2025-10-20", periods=20)
    pd.DataFrame({"adjclose": np.arange(20.0)}, index=index).to_parquet(tmp_path / "X.parquet")
    assert run.load(tmp_path / "X.parquet").index[-1] == pd.Timestamp("2025-10-28")


def test_trend_t_of_a_random_walk_is_standard():
    returns = pd.Series(np.random.default_rng(3).normal(size=200_000))
    assert abs((trend_t(returns, 41).abs() >= 1).mean() - 0.32) < 0.02
