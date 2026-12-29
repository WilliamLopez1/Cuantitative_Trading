import numpy as np
import pandas as pd

from cuantitative_trading.market_type.bearing import (
    DAILY,
    HOLD,
    INTRADAY,
    assess,
    daily_signals,
    daily_table,
    holm,
    intraday_table,
    judge,
    learned,
)


def world(n=2600, seed=0):
    rng = np.random.default_rng(seed)
    index = pd.bdate_range("2005-01-03", periods=n)
    sigma = np.where((np.arange(n) // 120) % 3 == 2, 0.02, 0.007)

    def path(scale):
        return pd.Series(100 * np.exp(np.cumsum(scale * rng.standard_normal(n))), index)

    close = path(sigma)
    prices = pd.DataFrame({"open": close.shift(1).fillna(100), "close": close, "adjclose": close})
    sectors = pd.DataFrame({k: path(sigma) for k in range(9)})
    vix = pd.Series(sigma * 1600 * np.exp(0.1 * rng.standard_normal(n)), index)
    return prices, sectors, path(0.003), path(0.003), vix


def test_signals_do_not_use_the_future():
    prices, *rest = world()
    full = daily_signals(prices["adjclose"], *rest)
    part = daily_signals(prices["adjclose"].iloc[:1800], *(r.iloc[:1800] for r in rest))
    pd.testing.assert_frame_equal(part, full.iloc[:1800])


def test_future_starts_at_the_next_open():
    prices, *rest = world()
    table = daily_table(prices, daily_signals(prices["adjclose"], *rest))
    day = table.index[50]
    t = prices.index.get_loc(day)
    expected = prices["open"].iloc[t + 1 + HOLD] / prices["open"].iloc[t + 1] - 1
    assert np.isclose(table.loc[day, "futuro"], expected)


def test_learned_only_sees_answers_already_known():
    prices, *rest = world()
    table = daily_table(prices, daily_signals(prices["adjclose"], *rest))
    whole = learned(table, DAILY, HOLD + 1)
    cut = len(table) - 300
    changed = table.copy()
    changed.iloc[cut:, changed.columns.get_loc("futuro")] = 1.0
    before = whole.index[:cut]
    pd.testing.assert_series_equal(learned(changed, DAILY, HOLD + 1)[before], whole[before])


def test_judge_tells_signal_from_noise():
    rng = np.random.default_rng(1)
    noise, future = rng.standard_normal(800), 0.01 * rng.standard_normal(800)
    useless = judge(noise, future, 2e-4, 20, shifts=500, samples=500)
    useful = judge(future + 0.02 * noise, future, 2e-4, 20, shifts=500, samples=500)
    assert useless["p"] > 0.05 and useful["p"] < 0.01
    assert useful["neto_bajo"] > 0 > useless["neto_bajo"]
    assert np.allclose(holm(pd.Series([0.01, 0.04, 0.03])), [0.03, 0.06, 0.06])


def test_random_worlds_rarely_show_direction():
    # Medido en 800 mundos de este tamaño: 7 % de falsos positivos, no 5 %.
    lucky = 0
    for seed in range(40):
        prices, *rest = world(seed=seed)
        table = daily_table(prices, daily_signals(prices["adjclose"], *rest))
        table = table[table["agitado"] == 1]
        vote = table[DAILY].mean(axis=1).to_numpy()
        row = judge(vote, table["futuro"].to_numpy(), 4e-4, 63, shifts=300, samples=100)
        lucky += row["p"] < 0.05
    assert lucky <= 8


def test_assess_reports_every_signal():
    prices, *rest = world()
    table = daily_table(prices, daily_signals(prices["adjclose"], *rest))
    result, _ = assess(table, DAILY, 4e-4, 63, HOLD + 1)
    assert set(DAILY) <= set(result.loc["agitado"].index)
    assert (
        result.loc["agitado"].loc[DAILY, "p_holm"] >= result.loc["agitado"].loc[DAILY, "p"]
    ).all()


def minute_bars(days=420, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2019-01-02", periods=days, tz="America/New_York")
    index = pd.DatetimeIndex(
        [d + pd.Timedelta(minutes=570 + 5 * k) for d in dates for k in range(78)]
    )
    close = 100 * np.exp(np.cumsum(0.001 * rng.standard_normal(len(index))))
    opening = np.r_[100, close[:-1]]
    opening[::78] *= np.exp(0.004 * rng.standard_normal(days))
    return pd.DataFrame(
        {
            "open": opening,
            "high": np.maximum(opening, close),
            "low": np.minimum(opening, close),
            "close": close,
            "volume": rng.integers(100, 1000, len(index)).astype(float),
        },
        index=index,
    )


def test_intraday_signals_stop_at_noon():
    bars, risky, safe = (minute_bars(seed=s) for s in range(3))
    table = intraday_table(bars, risky, safe)
    last = bars.index.normalize()[-1]
    late = (bars.index.normalize() == last) & (bars.index.hour >= 12)
    changed = bars.copy()
    changed.loc[late, ["open", "high", "low", "close"]] *= 1.05
    changed.loc[late, "volume"] *= 9
    other = intraday_table(changed, risky, safe)
    columns = [*INTRADAY, "agitado"]
    pd.testing.assert_frame_equal(other[columns], table[columns])
    day = bars[bars.index.normalize() == last]
    noon = day[day.index.hour >= 12]
    expected = noon["close"].iloc[-1] / noon["open"].iloc[0] - 1
    assert np.isclose(table["futuro"].iloc[-1], expected)
