"""Todas las series de este archivo son simuladas."""

import json
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.validation import (
    Criteria,
    Decision,
    HoldoutAlreadyUsed,
    check_returns,
    evaluate,
    walk_forward,
    walk_forward_splits,
)
from cuantitative_trading.validation.simulate import simulated_returns

FAST = Criteria(n_boot=500)


@pytest.fixture
def ledger(tmp_path):
    return tmp_path / "ledger.json"


@pytest.mark.parametrize(
    "scenario",
    [
        dict(n_variants=1),
        dict(n_variants=20),
        dict(n_variants=60, correlation=0.1),
        dict(n_variants=20, annual_sharpe=-1.0),
    ],
)
def test_rejects_strategies_without_edge(scenario, ledger):
    accepted = 0
    for seed in range(40):
        report = evaluate(simulated_returns(seed=seed, **scenario), f"s{seed}", ledger, FAST)
        accepted += report.decision is Decision.ACCEPT
    assert accepted <= 1


def test_accepts_strong_real_edge(tmp_path):
    accepted = 0
    for seed in range(20):
        data = simulated_returns(annual_sharpe=3.0, seed=seed)
        report = evaluate(data, "buena", tmp_path / f"{seed}.json", FAST)
        accepted += report.decision is Decision.ACCEPT
    assert accepted >= 16


def test_holdout_catches_edge_that_disappeared(tmp_path):
    opened = accepted = 0
    for seed in range(40):
        data = simulated_returns(annual_sharpe=3.0, edge_until=0.8, seed=seed)
        report = evaluate(data, "caduca", tmp_path / f"{seed}.json", FAST)
        opened += report.holdout_opened
        accepted += report.decision is Decision.ACCEPT
    assert opened >= 36
    assert accepted <= 10


def test_failed_development_never_touches_holdout(ledger):
    data = simulated_returns(annual_sharpe=-1.0)
    report = evaluate(data, "mala", ledger, FAST)
    assert report.decision is Decision.REJECT and not report.holdout_opened
    assert not ledger.exists()
    changed = data.copy()
    changed.iloc[1008:] = 0.0
    assert evaluate(changed, "mala", ledger, FAST).to_markdown() == report.to_markdown()


def test_holdout_is_single_use(ledger):
    data = simulated_returns(annual_sharpe=3.0)
    first = evaluate(data, "momentum", ledger, FAST)
    assert first.holdout_opened
    # Repetir lo mismo es reproducible y no gasta otro uso.
    assert evaluate(data, "momentum", ledger, FAST).to_markdown() == first.to_markdown()
    assert len(json.loads(ledger.read_text())) == 1
    with pytest.raises(HoldoutAlreadyUsed):
        evaluate(data * 0.9, "momentum", ledger, FAST)
    with pytest.raises(HoldoutAlreadyUsed):
        evaluate(data, "momentum", ledger, Criteria(n_boot=500, holdout_alpha=0.5))
    # Otra estrategia sobre las mismas fechas afronta un umbral más duro.
    other = evaluate(data * 0.9, "otra", ledger, FAST)
    assert first.checks[-1].rule == "p < 0.1"
    assert other.checks[-1].rule == "p < 0.05"


def test_new_dates_allow_a_new_final_test(ledger):
    data = simulated_returns(1600, annual_sharpe=3.0)
    evaluate(data.iloc[:1260], "momentum", ledger, FAST)
    start = data.index[1260].date().isoformat()
    report = evaluate(data, "momentum", ledger, Criteria(n_boot=500, holdout_start=start))
    assert report.holdout[0] == start and report.holdout_opened


def test_short_history_is_inconclusive(ledger):
    report = evaluate(simulated_returns(300, annual_sharpe=3.0), "corta", ledger, FAST)
    assert report.decision is Decision.INCONCLUSIVE
    assert not report.holdout_opened
    with pytest.raises(ValueError):
        report.to_baseline()


def test_development_can_be_judged_without_holdout_data(ledger):
    criteria = Criteria(n_boot=500, holdout_start="2010-01-01")
    good = evaluate(simulated_returns(annual_sharpe=3.0), "buena", ledger, criteria)
    bad = evaluate(simulated_returns(annual_sharpe=-1.0), "mala", ledger, criteria)
    assert good.decision is Decision.INCONCLUSIVE and "Falta la prueba final" in good.reason
    assert bad.decision is Decision.REJECT
    assert "no incluido en los datos" in good.to_markdown()
    assert not ledger.exists()


def test_declaring_more_trials_makes_it_harder(ledger):
    data = simulated_returns(annual_sharpe=[1.5] + [0.0] * 19, seed=3)
    few = evaluate(data, "a", ledger, FAST)
    many = evaluate(data, "b", ledger, FAST, n_trials=100_000)
    assert float(many.checks[1].value) < float(few.checks[1].value)
    with pytest.raises(ValueError):
        evaluate(data, "c", ledger, FAST, n_trials=2)
    with pytest.raises(ValueError):
        evaluate(data.iloc[:, 0], "d", ledger, FAST, n_trials=5)


@pytest.mark.parametrize("expanding", [True, False])
def test_splits_never_train_on_the_future(expanding):
    splits = list(walk_forward_splits(500, 200, 60, 2, expanding))
    covered = np.concatenate([np.arange(500)[out] for _, out in splits])
    assert covered.tolist() == list(range(202, 500))
    for fit, out in splits:
        assert out.start - fit.stop == 2
        assert fit.start == (0 if expanding else fit.stop - 200)


def test_walk_forward_choice_ignores_later_data():
    data = simulated_returns(600, 5)
    full = walk_forward(data, 252, 63)
    cut = walk_forward(data.iloc[:400], 252, 63)
    pd.testing.assert_series_equal(
        full.returns.iloc[: len(cut.returns)], cut.returns, check_freq=False
    )
    changed = data.copy()
    changed.iloc[400:] = np.random.default_rng(1).normal(0, 0.01, (200, 5))
    assert walk_forward(changed, 252, 63).chosen.iloc[:3].tolist() == full.chosen.iloc[:3].tolist()


def test_input_errors_are_explained():
    good = simulated_returns(100, 2)
    bad = {
        "fechas de sesión": good.reset_index(drop=True),
        "sin hora": good.set_index(good.index + pd.Timedelta(hours=10)),
        "orden creciente": good.iloc[::-1],
        "vacíos": good.replace(good.iloc[3, 0], np.nan),
        "porcentaje": good * 1000,
        "constante": good.assign(x=0.001),
        "repetido": good.set_axis(["a", "a"], axis=1),
    }
    for message, frame in bad.items():
        with pytest.raises(ValueError, match=message):
            check_returns(frame)
    assert check_returns(good.tz_localize("America/New_York")).index.equals(good.index)


def test_command_line_writes_report_and_baseline(tmp_path):
    csv, baseline = tmp_path / "r.csv", tmp_path / "out" / "base.json"
    simulated_returns(annual_sharpe=3.0).to_csv(csv)
    command = [
        sys.executable, "-m", "cuantitative_trading.validation", str(csv),
        "--name", "demo", "--ledger", str(tmp_path / "l.json"), "--baseline", str(baseline),
    ]  # fmt: skip
    result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
    assert result.returncode == 0, result.stderr
    assert "# Validación: demo" in result.stdout
    data = json.loads(baseline.read_text(encoding="utf-8"))
    assert data["status"] == "accepted"
    assert len(data["daily_returns"]) == 1260 - 253
    assert list(data["daily_returns"])[0] == data["validated_from"]
