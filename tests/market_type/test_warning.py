import numpy as np
import pandas as pd

from cuantitative_trading.market_type.warning import (
    auc,
    delays,
    evaluate,
    fall_suffered,
    measures,
    onsets,
    warnings,
)


def changes(n=4500):
    """Inicios verdaderos, siempre los mismos y sin periodo fijo."""
    gaps = np.random.default_rng(1).integers(170, 420, size=n // 170)
    starts = 200 + np.r_[0, np.cumsum(gaps)]
    return starts[starts < n - 120]


def market(n=4500, seed=0, lead=0):
    """Fases agitadas de 90 sesiones a intervalos irregulares; el VIX las ve `lead` antes."""
    rng = np.random.default_rng(seed)
    sigma = np.full(n, 0.007)
    for start in changes(n):
        sigma[start : start + 90] = 0.025
    close = pd.Series(
        100 * np.exp(np.cumsum(sigma * rng.standard_normal(n))),
        index=pd.bdate_range("2005-01-03", periods=n),
    )
    vix = pd.Series(
        1600 * np.roll(sigma, -lead) * np.exp(0.1 * rng.standard_normal(n)), close.index
    )
    return close, vix


def test_onsets_are_found_near_the_change():
    close, _ = market()
    found = np.array(onsets(np.log(close).diff()))
    assert len(found) >= 8
    offset = np.abs(found[:, None] - changes()).min(axis=1)
    assert np.median(offset) <= 2
    assert (offset <= 10).mean() > 0.9


def test_warnings_do_not_use_the_future():
    close, vix = market(3000)
    full = warnings(measures(close, vix))
    part = warnings(measures(close.iloc[:2400], vix.iloc[:2400]))
    pd.testing.assert_frame_equal(part, full.iloc[:2400])


def test_delay_and_fall_by_hand():
    on = np.zeros(200, dtype=bool)
    on[[49, 103]] = True
    assert np.array_equal(delays(on, [50, 100, 20]), [-1, 3, 29])
    assert np.isnan(delays(on, [120])).all()
    close = np.r_[100, 95, 90, 80, 85]
    assert np.isclose(fall_suffered(close, 1, 1), 0.5)
    assert np.isclose(auc(np.array([1, 2, 3, 4]), np.array([0, 0, 1, 1])), 1)


def test_a_vix_that_knows_earlier_is_recognised():
    ahead = evaluate(*market(lead=15), samples=100, shifts=300)["table"]
    same = evaluate(*market(lead=0), samples=100, shifts=300)["table"]
    assert ahead.loc["vix", "before"] > 0.8 and ahead.loc["vix", "p_before"] < 0.05
    assert ahead.loc["modelo_con_vix", "vix_gain_low"] > 0
    assert same.loc["regla", "p_before"] > 0.05
