import numpy as np
import pandas as pd

from cuantitative_trading.market_type.levels import NAMES, levels, pooled, study


def market(seed=0, n=4000):
    rng = np.random.default_rng(seed)
    sigma = np.full(n, 0.007)
    for start in np.arange(700, n - 120, 290):
        sigma[start : start + 90] = 0.025
    index = pd.bdate_range("2005-01-03", periods=n)
    return pd.Series(100 * np.exp(np.cumsum(sigma * rng.standard_normal(n))), index=index)


def test_levels_do_not_use_the_future():
    close = market()
    full = levels(close)
    pd.testing.assert_frame_equal(levels(close.iloc[:2500]), full.iloc[:2500])


def test_levels_follow_the_two_rules():
    days = levels(market()).dropna()
    assert set(days["nivel"]) == {0, 1, 2}
    assert ((days["nivel"] == 2) == (days["actual"] == 1)).all()
    assert (days.loc[days["nivel"] == 1, "rapida"] == 1).all()


def test_pooled_matches_a_single_market():
    row, days, events = study(market())
    joint = pooled({"a": days}, {"a": events}, samples=200)
    for name in NAMES:
        assert np.isclose(joint.loc[f"agitado_tras_{name}", "valor"], row[f"agitado_tras_{name}"])
    for name in ("actual", "rapida"):
        assert np.isclose(
            joint.loc[f"primera_semana_{name}", "valor"], row[f"primera_semana_{name}"]
        )


def test_fast_rule_is_seen_as_earlier():
    row, _, _ = study(market())
    assert row["retraso_rapida"] <= row["retraso_actual"]
    assert row["agitado_tras_confirmado"] > row["agitado_tras_calma"]
