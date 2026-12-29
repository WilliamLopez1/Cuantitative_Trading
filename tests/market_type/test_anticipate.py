import numpy as np
import pandas as pd

from cuantitative_trading.market_type.anticipate import (
    EVENTS,
    by_calendar,
    by_curve,
    calendar,
    predict,
    session_table,
)

DAYS = pd.bdate_range("2016-01-04", periods=1300)


def bars(effect, seed=0):
    """Barras de 5 minutos; los días de la Fed la tarde se mueve `effect` veces más."""
    rng = np.random.default_rng(seed)
    fed = calendar(DAYS)["fed"].to_numpy()
    scale = np.full((len(DAYS), 78), 0.001) * np.exp(0.2 * rng.standard_normal((len(DAYS), 1)))
    scale[:, 54:] *= np.where(fed == 1, effect, 1.0)[:, None]
    close = 100 * np.exp(np.cumsum((scale * rng.standard_normal(scale.shape)).ravel()))
    index = pd.DatetimeIndex(
        np.concatenate(
            [pd.date_range(d + pd.Timedelta("9h30min"), periods=78, freq="5min") for d in DAYS]
        )
    ).tz_localize("America/New_York")
    return pd.DataFrame({"open": np.r_[100, close[:-1]], "close": close}, index=index)


def test_calendar_only_has_scheduled_events():
    marks = calendar(pd.bdate_range("2016-01-01", "2025-10-28"))
    assert marks["fed"].groupby(marks.index.year).sum().drop([2020, 2025]).eq(8).all()
    for unscheduled in ("2019-10-04", "2020-03-03", "2020-03-16", "2020-03-18", "2025-08-22"):
        assert marks.loc[unscheduled, "fed"] == 0
    assert list(marks) == EVENTS


def test_calendar_helps_only_when_the_event_moves_the_market():
    moved, _ = by_calendar(bars(4.0), samples=300)
    still, _ = by_calendar(bars(1.0), samples=300)
    assert moved.loc["12:00", "logloss_bajo"] > 0
    assert not still.loc["12:00", "logloss_bajo"] > 0


def test_nothing_uses_the_future():
    data = bars(2.0)
    cut = data[data.index < pd.Timestamp(DAYS[1100], tz="America/New_York")]
    full, part = session_table(data), session_table(cut)
    pd.testing.assert_frame_equal(part, full.loc[part.index])
    used = ["ayer", "media5", *EVENTS]
    a = predict(full, full["tarde"], used, 750, 0)
    b = predict(part, part["tarde"], used, 750, 0)
    pd.testing.assert_series_equal(b, a.loc[b.index])


def test_curve_that_knows_earlier_is_recognised():
    n = 5000
    rng = np.random.default_rng(3)
    sigma = np.full(n, 0.007)
    t = 600
    while t < n - 150:
        sigma[t : t + 80] = 0.025
        t += int(rng.integers(170, 420))
    index = pd.bdate_range("2003-01-01", periods=n)
    close = pd.Series(100 * np.exp(np.cumsum(sigma * rng.standard_normal(n))), index)
    flat = pd.Series(20 * np.exp(0.02 * rng.standard_normal(n)), index)
    ahead = pd.Series(np.where(np.roll(sigma, -15) > 0.01, 1.2, 0.9), index) * flat
    table, alarm, _, _ = by_curve(close, ahead, flat, samples=100, shifts=300)
    assert table.loc["curva_sobre_base", "bajo"] > 0
    # Algún inicio detectado es ruido de la simulación y la curva no puede verlo.
    assert alarm["antes"] > 0.6 and alarm["p_antes"] < 0.05
