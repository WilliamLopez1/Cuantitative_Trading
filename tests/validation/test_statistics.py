"""Todas las series de este archivo son simuladas."""

import numpy as np
import pytest
from scipy import stats

from cuantitative_trading.validation.multiple_testing import (
    backtest_overfitting_probability,
    spa_pvalue,
)
from cuantitative_trading.validation.simulate import simulated_returns
from cuantitative_trading.validation.stats import (
    bootstrap_sharpe,
    deflated_sharpe,
    expected_max_sharpe,
    max_drawdown,
    optimal_block_length,
    probabilistic_sharpe,
    sharpe,
    stationary_indices,
)


def test_probabilistic_sharpe_reproduces_published_example():
    # Bailey y López de Prado (2014): SR 2.5 anual, 5 años, asimetría -3, curtosis 10,
    # 100 intentos con varianza 0.5 anual. SR0 = 0.1132 diario y DSR = 0.9004.
    sr0 = np.sqrt(0.5 / 250) * expected_max_sharpe(np.array([0, np.sqrt(2)]), 100)
    assert sr0 == pytest.approx(0.1132, abs=1e-4)
    sr = 2.5 / np.sqrt(250)
    z = (sr - sr0) * np.sqrt(1249) / np.sqrt(1 + 3 * sr + 9 / 4 * sr**2)
    assert stats.norm.cdf(z) == pytest.approx(0.9004, abs=1e-4)


def test_probabilistic_sharpe_matches_formula_and_penalizes_bad_tails():
    x = np.random.default_rng(0).gamma(2, 1, 1000)
    x = x - x.mean()
    shift = 0.1
    # Misma media y varianza, asimetría opuesta.
    assert probabilistic_sharpe(-x + shift) < probabilistic_sharpe(x + shift)
    assert probabilistic_sharpe(x) == pytest.approx(0.5)


def test_real_losers_do_not_raise_the_luck_threshold():
    x = simulated_returns(2500, 1, annual_sharpe=1.5, seed=2).to_numpy()[:, 0]
    luck = np.random.default_rng(0).normal(0, 1 / np.sqrt(2500), 19)
    mild = deflated_sharpe(x, np.append(luck * 3, sharpe(x)))
    awful = deflated_sharpe(x, np.append(luck * 30, sharpe(x)))
    assert awful == pytest.approx(mild, abs=0.01)
    assert deflated_sharpe(x, luck) < probabilistic_sharpe(x)


def test_expected_max_sharpe_matches_simulation():
    draws = np.random.default_rng(0).normal(size=(4000, 50))
    trial = draws[0]
    expected = expected_max_sharpe(trial, 50) / trial.std(ddof=1)
    assert expected == pytest.approx(draws.max(axis=1).mean(), abs=0.05)


def test_stationary_indices_have_requested_block_length():
    idx = stationary_indices(500, 10, 400, np.random.default_rng(0))
    assert idx.min() >= 0 and idx.max() < 500
    continues = (np.diff(idx, axis=1) % 500 == 1).mean()
    assert continues == pytest.approx(0.9, abs=0.01)


def test_block_length_grows_with_dependence():
    noise = np.random.default_rng(0).normal(size=2000)
    ar = np.zeros(2000)
    for t in range(1, 2000):
        ar[t] = 0.7 * ar[t - 1] + noise[t]
    assert optimal_block_length(noise) < 5 < optimal_block_length(ar)


def test_bootstrap_interval_covers_true_sharpe():
    covered = 0
    for seed in range(200):
        x = simulated_returns(750, 1, annual_sharpe=1.0, seed=seed).to_numpy()[:, 0]
        ci = bootstrap_sharpe(x, 0.9, 500, np.random.default_rng(seed))
        covered += ci.low <= 1.0 <= ci.high
    assert 0.84 <= covered / 200 <= 0.96


def test_flat_series_never_looks_good():
    flat = np.zeros(300)
    assert sharpe(flat) == 0
    assert probabilistic_sharpe(flat) == 0
    assert bootstrap_sharpe(flat, 0.9, 100, np.random.default_rng(0)).p_value == 1
    assert spa_pvalue(np.zeros((300, 3)), 100, np.random.default_rng(0)) == 1


def test_max_drawdown_counts_initial_loss():
    assert max_drawdown([-0.1, 0.5, -0.5]) == pytest.approx(-0.5)
    assert max_drawdown([-0.1, 0.05]) == pytest.approx(-0.1)


def test_spa_controls_false_positives_where_naive_test_fails():
    spa_hits = naive_hits = 0
    for seed in range(200):
        x = simulated_returns(500, 30, correlation=0.2, seed=seed).to_numpy()
        spa_hits += spa_pvalue(x, 300, np.random.default_rng(seed)) < 0.05
        naive_hits += stats.ttest_1samp(x, 0, alternative="greater").pvalue.min() < 0.05
    assert naive_hits / 200 > 0.4
    assert spa_hits / 200 < 0.10


def test_spa_finds_one_real_edge_among_bad_variants():
    x = simulated_returns(1000, 20, annual_sharpe=[3.0] + [-2.0] * 19, seed=1).to_numpy()
    assert spa_pvalue(x, 1000, np.random.default_rng(0)) < 0.01


def test_overfitting_probability_separates_noise_from_a_clear_winner():
    noise = np.mean(
        [
            backtest_overfitting_probability(simulated_returns(seed=s).to_numpy(), 6)
            for s in range(30)
        ]
    )
    winner = simulated_returns(annual_sharpe=[4.0] + [0.0] * 19, seed=0).to_numpy()
    assert 0.35 < noise < 0.65
    assert backtest_overfitting_probability(winner) < 0.05
