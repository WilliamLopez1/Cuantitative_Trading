"""python -m cuantitative_trading.validation rendimientos.csv --name momentum"""

import argparse
import json
import sys
from pathlib import Path

from .holdout import HoldoutAlreadyUsed
from .returns import load_returns
from .verdict import Criteria, evaluate


def main() -> int:
    parser = argparse.ArgumentParser(description="Valida si la ventaja de una estrategia es real.")
    parser.add_argument("csv", help="Rendimientos diarios netos, una columna por variante")
    parser.add_argument("--name", required=True, help="Nombre estable de la estrategia")
    parser.add_argument(
        "--ledger", default="validation_ledger.json", help="Registro de periodos usados"
    )
    parser.add_argument(
        "--n-trials", type=int, help="Intentos totales, si son más que las columnas"
    )
    parser.add_argument("--holdout-start", help="Inicio del periodo reservado (AAAA-MM-DD)")
    parser.add_argument("--baseline", type=Path, help="Archivo JSON donde guardar la referencia")
    args = parser.parse_args()
    try:
        report = evaluate(
            load_returns(args.csv),
            args.name,
            args.ledger,
            Criteria(holdout_start=args.holdout_start),
            args.n_trials,
        )
    except (HoldoutAlreadyUsed, ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(report.to_markdown(), end="")
    if args.baseline and report.out_of_sample is not None:
        args.baseline.parent.mkdir(parents=True, exist_ok=True)
        args.baseline.write_text(
            json.dumps(report.to_baseline(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
