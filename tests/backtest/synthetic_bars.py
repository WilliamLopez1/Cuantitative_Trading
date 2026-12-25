"""Barras SINTÉTICAS para las pruebas. Nunca deben presentarse como resultados."""

import numpy as np
import pandas as pd


def day_bars(date: str, opens, closes=None, volume=1000.0, minutes=5, start="09:30"):
    """Barras de una sesión a partir de aperturas y cierres."""
    opens = np.asarray(opens, float)
    closes = opens if closes is None else np.asarray(closes, float)
    index = pd.date_range(
        f"{date} {start}",
        periods=len(opens),
        freq=f"{minutes}min",
        tz="America/New_York",
        name="timestamp",
    )
    return pd.DataFrame(
        {
            "open": opens,
            "high": np.maximum(opens, closes),
            "low": np.minimum(opens, closes),
            "close": closes,
            "volume": volume,
        },
        index=index,
    )


def random_walk(sessions=40, minutes=5, seed=0, vol=0.0006, start="2024-01-02"):
    """Paseo aleatorio sin ninguna ventaja, con saltos entre sesiones."""
    rng = np.random.default_rng(seed)
    n = 390 // minutes
    price, frames = 100.0, []
    for date in pd.bdate_range(start, periods=sessions):
        price *= np.exp(rng.normal(0, 0.004))
        path = price * np.exp(np.r_[0, np.cumsum(rng.normal(0, vol, n))])
        frame = day_bars(str(date.date()), path[:-1], path[1:], minutes=minutes)
        frame["volume"] = rng.integers(500, 5000, n).astype(float)
        frame["high"] *= 1 + rng.random(n) * vol
        frame["low"] *= 1 - rng.random(n) * vol
        frames.append(frame)
        price = path[-1]
    return pd.concat(frames)
