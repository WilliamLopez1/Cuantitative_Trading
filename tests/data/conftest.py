import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.data.calendar import expected_index, sessions
from cuantitative_trading.data.schema import to_bars


@pytest.fixture
def make_bars():
    """Barras sintéticas válidas para todas las sesiones entre dos fechas."""

    def make(start="2026-11-23", end="2026-12-04", interval="5m", seed=0):
        index = expected_index(sessions(start, end), interval)
        rng = np.random.default_rng(seed)
        close = 600 * np.exp(np.cumsum(rng.normal(0, 5e-4, len(index))))
        open_ = np.r_[600, close[:-1]]
        frame = pd.DataFrame(
            {
                "open": open_,
                "high": np.maximum(open_, close) * 1.0002,
                "low": np.minimum(open_, close) * 0.9998,
                "close": close,
                "volume": rng.integers(1_000, 90_000, len(index)),
            },
            index=index,
        )
        return to_bars(frame)

    return make
