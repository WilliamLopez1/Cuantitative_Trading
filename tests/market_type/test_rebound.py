import numpy as np
import pandas as pd

from cuantitative_trading.market_type.rebound import by_date, rebound_table, summary


def prices(pull, n=3000, seed=0):
    """Con pull > 0, lo que se movió en 5 sesiones se deshace en parte."""
    rng = np.random.default_rng(seed)
    sigma = np.where((np.arange(n) // 120) % 3 == 2, 0.02, 0.007)
    r = sigma * rng.standard_normal(n)
    for t in range(5, n):
        r[t] -= pull * r[t - 5 : t].sum()
    close = pd.Series(100 * np.exp(np.cumsum(r)), pd.bdate_range("2005-01-03", periods=n))
    return pd.DataFrame({"open": close.shift(1).fillna(100), "close": close, "adjclose": close})


def test_rebound_is_found_only_when_it_exists():
    found = summary(by_date({"a": rebound_table(prices(0.12))}), samples=500)
    assert found.loc["caida_menos_subida", "bajo"] > 0
    # En 400 mundos sin rebote el intervalo queda sobre cero un 5 a 7 % de las veces.
    lucky = [
        summary(by_date({"a": rebound_table(prices(0.0, seed=s))}), samples=200).loc[
            "caida_menos_subida", "bajo"
        ]
        > 0
        for s in range(20)
    ]
    assert sum(lucky) <= 5


def test_state_and_side_do_not_use_the_future():
    whole = prices(0.0)
    part = rebound_table(whole.iloc[:2000])
    columns = ["agitado", "cayo"]
    pd.testing.assert_frame_equal(
        part[columns], rebound_table(whole)[columns].reindex(part.index), check_freq=False
    )


def test_repeating_a_market_adds_no_evidence():
    table = rebound_table(prices(0.05))
    one, many = by_date({"a": table}), by_date({k: table for k in "abc"})
    pd.testing.assert_frame_equal(one, many)
