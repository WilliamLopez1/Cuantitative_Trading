import json

import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.backtest import CostModel, RiskLimits, run_backtest
from cuantitative_trading.paper import PaperConfig, PaperEngine
from cuantitative_trading.paper.engine import load_state, save_state
from cuantitative_trading.paper.synthetic import synthetic_bars
from cuantitative_trading.strategies import NoiseAreaMomentum, Strategy


@pytest.fixture(scope="module")
def bars():
    return synthetic_bars(40, seed=3)


class Scripted(Strategy):
    """Objetivos pseudoaleatorios que dependen solo de la hora de cada barra."""

    name = "guion"

    def __init__(self, every=1):
        super().__init__(5)
        self.every = every

    def targets(self, bars):
        slot = bars.index.asi8 // 10**9 // (300 * self.every)
        return pd.Series((slot * 7919 % 13) % 5 / 2 - 1, index=bars.index)


@pytest.mark.parametrize(
    "strategy, limits",
    [
        (NoiseAreaMomentum(5), RiskLimits()),
        (Scripted(), RiskLimits(max_orders_per_day=7, max_daily_loss=None, max_drawdown=None)),
        (Scripted(3), RiskLimits(max_daily_loss=0.003, max_drawdown=0.05)),
    ],
)
def test_matches_backtest_with_one_symbol(bars, strategy, limits):
    spy = bars["SPY"].drop(bars["SPY"].index[[100, 311, 500]])  # con huecos
    expected = run_backtest(spy, strategy.targets(spy), CostModel(), limits, 100_000)
    state = PaperEngine(strategy, PaperConfig(limits=limits)).run({"SPY": spy}, replay=True)
    assert len(expected.orders) > 0
    assert [t["qty"] for t in state.trades] == expected.orders["shares"].tolist()
    np.testing.assert_allclose([d["ret"] for d in state.days], expected.returns, atol=1e-12)


def test_bar_by_bar_equals_replay(bars):
    short = {s: b.iloc[: 78 * 18] for s, b in bars.items()}
    slow = PaperEngine(NoiseAreaMomentum(5)).run(short)
    fast = PaperEngine(NoiseAreaMomentum(5)).run(short, replay=True)
    assert slow.trades and slow == fast


def test_resuming_mid_session_gives_the_same_result(bars, tmp_path):
    whole = PaperEngine(NoiseAreaMomentum(5)).run(bars, replay=True)
    cut = bars["SPY"].index[78 * 20 + 41]
    first = PaperEngine(NoiseAreaMomentum(5))
    first.run({s: b[b.index <= cut] for s, b in bars.items()}, replay=True)
    save_state(first.state, tmp_path / "s.json")
    again = PaperEngine(NoiseAreaMomentum(5), state=load_state(tmp_path / "s.json"))
    assert again.run(bars, replay=True) == whole
    before = json.dumps(whole.trades)
    assert json.dumps(again.run(bars, replay=True).trades) == before  # sin barras nuevas


def test_never_holds_overnight_and_shares_the_exposure(bars):
    state = PaperEngine(Scripted(6)).run(bars, replay=True)
    position = {}
    for t in state.trades:
        position[t["symbol"]] = t["position"]
        assert abs(t["position"]) * t["price"] < 0.52 * 100_000 * 1.2
        if t["reason"] == "fin de sesión":
            assert t["time"][11:16] in ("15:55", "12:55")
    assert not any(position.values()) and not state.positions


def test_missing_last_bars_close_and_warn(bars):
    spy = bars["SPY"]
    first_day = spy.index.normalize() == spy.index[0].normalize()
    spy = spy[~first_day | (np.arange(len(spy)) < 60)]
    state = PaperEngine(Scripted(1000)).run({"SPY": spy.iloc[:100]}, replay=True)
    assert any(a["kind"] == "datos" for a in state.alerts)
    assert len(state.days) == 1


def test_daily_loss_limit_stops_the_day():
    index = pd.date_range("2024-01-02 09:30", periods=78, freq="5min", tz="America/New_York")
    price = np.r_[np.full(10, 100.0), np.linspace(100, 90, 20), np.full(48, 90.0)]
    df = pd.DataFrame({c: price for c in ("open", "high", "low", "close")}, index=index)
    df["volume"] = 1000.0

    class Long(Scripted):
        def targets(self, bars):
            return pd.Series(1.0, index=bars.index)

    state = PaperEngine(Long()).run({"SPY": df})
    assert [a["kind"] for a in state.alerts if a["level"] == "critical"] == ["riesgo"]
    assert [t["reason"] for t in state.trades] == ["señal", "límite de pérdida"]
    assert -0.02 < state.days[0]["ret"] < -0.01


def test_market_state_changes_are_recorded_once(bars):
    class Explained(Scripted):
        def explain(self, history):
            state = "tendencia" if history.index[-1].hour < 12 else "lateral"
            return {"state": state, "strategy": None, "reason": "prueba"}

    one_day = {"SPY": bars["SPY"].iloc[:78]}
    state = PaperEngine(Explained()).run(one_day)
    assert [c["state"] for c in state.market_changes] == ["tendencia", "lateral"]
    assert sum(a["kind"] == "mercado" for a in state.alerts) == 2


def test_rejects_targets_out_of_range(bars):
    class Broken(Scripted):
        def target(self, history):
            return float("nan")

    with pytest.raises(ValueError, match="fuera de"):
        PaperEngine(Broken()).run({"SPY": bars["SPY"].iloc[:78]})


def test_observer_informs_without_changing_orders(bars):
    class Observer:
        def explain(self, history):
            return {"state": "lateral", "strategy": "otra", "target": 1.0, "reason": "se usa otra"}

    data = {s: b.iloc[: 78 * 20] for s, b in bars.items()}
    alone = PaperEngine(NoiseAreaMomentum(5)).run(data, replay=True)
    seen = PaperEngine(NoiseAreaMomentum(5), observer=Observer()).run(data, replay=True)
    assert alone.trades and seen.trades == alone.trades
    assert seen.market["SPY"]["state"] == "lateral" and seen.market["SPY"]["strategy"] is None
    assert not any("otra" in a["message"] for a in seen.alerts)
