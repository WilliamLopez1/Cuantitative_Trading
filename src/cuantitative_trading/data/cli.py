"""Línea de comandos: ``ct-data download`` y ``ct-data check``."""

import argparse
import sys

import pandas as pd

from cuantitative_trading.data.calendar import sessions
from cuantitative_trading.data.http import DataSourceError
from cuantitative_trading.data.pipeline import download
from cuantitative_trading.data.quality import check_bars
from cuantitative_trading.data.schema import INTERVALS, TIMEZONE
from cuantitative_trading.data.sources import SOURCES
from cuantitative_trading.data.store import AdjustmentChangedError, load_bars, load_excluded

# Supuesto inicial del proyecto: ETF líquidos de EE. UU.
DEFAULT_SYMBOLS = ["SPY", "QQQ"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ct-data", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in [
        ("download", "descarga, revisa y guarda"),
        ("check", "revisa lo guardado sin conectarse"),
    ]:
        command = commands.add_parser(name, help=text)
        command.add_argument("symbols", nargs="*", default=DEFAULT_SYMBOLS)
        command.add_argument("--source", choices=SOURCES, default="alpaca")
        command.add_argument("--interval", choices=INTERVALS, default="5m")
        command.add_argument("--data-dir", help="raíz de datos (CT_DATA_DIR o ./data)")
        if name == "download":
            command.add_argument("--start", help="AAAA-MM-DD (por defecto, hace 28 días)")
            command.add_argument("--end", help="AAAA-MM-DD, inclusive")
            command.add_argument(
                "--exclude-incomplete",
                action="store_true",
                help="descarta enteras las sesiones que la fuente da incompletas y lo anota",
            )
    args = parser.parse_args(argv)

    failed = False
    for symbol in [item.upper() for item in args.symbols]:
        try:
            report = _download(args, symbol) if args.command == "download" else _check(args, symbol)
        except (DataSourceError, AdjustmentChangedError, ValueError, FileNotFoundError) as error:
            print(f"{symbol}: {error}", file=sys.stderr)
            failed = True
            continue
        print(report.summary())
        failed |= not report.ok
    return int(failed)


def _download(args, symbol):
    start = args.start or pd.Timestamp.now(tz=TIMEZONE) - pd.Timedelta(days=28)
    source = SOURCES[args.source]()
    result = download(
        source,
        symbol,
        args.interval,
        start,
        args.end,
        args.data_dir,
        exclude_incomplete=args.exclude_incomplete,
    )
    print(f"Guardado en {result.path}" if result.path else "No se guardó por errores de calidad")
    return result.report


def _check(args, symbol):
    bars = load_bars(symbol, args.interval, args.source, args.data_dir)
    excluded = load_excluded(symbol, args.interval, args.source, args.data_dir)
    table = sessions(bars.index[0], bars.index[-1])
    return check_bars(bars, symbol, args.interval, table, excluded=excluded)


if __name__ == "__main__":
    sys.exit(main())
