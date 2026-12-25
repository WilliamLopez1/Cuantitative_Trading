"""Mide cuántas veces acierta el validador sobre SERIES SIMULADAS.

python scripts/calibrate_validation.py --runs 500
"""

import argparse
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from cuantitative_trading.validation import Decision, evaluate
from cuantitative_trading.validation.simulate import simulated_returns

ONE_GOOD = [0.0] * 19
SCENARIOS = {
    "Sin ventaja, 1 variante": dict(n_variants=1),
    "Sin ventaja, 20 variantes": dict(),
    "Sin ventaja, 100 variantes poco correlacionadas": dict(n_variants=100, correlation=0.1),
    "Pierde por costos (Sharpe -1), 20 variantes": dict(annual_sharpe=-1.0),
    "Ventaja que desaparece al 80 % (Sharpe 2)": dict(annual_sharpe=2.0, edge_until=0.8),
    "Ventaja real, Sharpe 1, 20 variantes": dict(annual_sharpe=1.0),
    "Ventaja real, Sharpe 2, 20 variantes": dict(annual_sharpe=2.0),
    "Ventaja real, Sharpe 3, 20 variantes": dict(annual_sharpe=3.0),
    "Una buena (Sharpe 2) entre 20": dict(annual_sharpe=[2.0, *ONE_GOOD]),
    "Una buena (Sharpe 2) y 19 que pierden (Sharpe -2)": dict(annual_sharpe=[2.0] + [-2.0] * 19),
    "Una sin ventaja y 19 que pierden (Sharpe -2)": dict(annual_sharpe=[0.0] + [-2.0] * 19),
    "Una buena (Sharpe 3) entre 20": dict(annual_sharpe=[3.0, *ONE_GOOD]),
}


def run(job: tuple[str, int]) -> tuple[str, Decision, bool, tuple[bool, ...]]:
    scenario, seed = job
    with tempfile.TemporaryDirectory() as folder:
        data = simulated_returns(seed=seed, **SCENARIOS[scenario])
        report = evaluate(data, scenario, Path(folder) / "ledger.json")
    return (
        scenario,
        report.decision,
        report.holdout_opened,
        tuple(c.passed for c in report.checks[:3]),
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=500)
    runs = parser.parse_args().runs
    jobs = [(s, seed) for s in SCENARIOS for seed in range(runs)]
    decisions, gates = Counter(), Counter()
    with ProcessPoolExecutor() as pool:
        for scenario, decision, opened, passed in pool.map(run, jobs, chunksize=10):
            decisions[scenario, decision] += 1
            gates[scenario, "opened"] += opened
            for i, ok in enumerate(passed):
                gates[scenario, i] += ok
    print(f"SERIES SIMULADAS, 1260 sesiones, {runs} repeticiones por caso\n")
    print(
        "| Caso | Acepta | No concluyente | Descarta "
        "| Pasa SPA | Pasa DSR | Pasa walk-forward | Abre reserva |"
    )
    print("|---|---|---|---|---|---|---|---|")
    for s in SCENARIOS:
        row = [decisions[s, d] for d in (Decision.ACCEPT, Decision.INCONCLUSIVE, Decision.REJECT)]
        row += [gates[s, g] for g in (0, 1, 2, "opened")]
        print(f"| {s} | " + " | ".join(f"{100 * c / runs:.1f} %" for c in row) + " |")


if __name__ == "__main__":
    main()
