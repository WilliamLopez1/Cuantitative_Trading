"""Prueba las reglas inspiradas en Oliver Vélez y los porcentajes de acierto que publica.

    python -m cuantitative_trading.backtest.velez --bars DIR --out DIR

DIR contiene barras de 1 minuto, un archivo <SIMBOLO>.parquet por símbolo. Las sesiones
desde `--holdout-start` se descartan nada más leerlas: son para una única prueba final.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd

from ..strategies import NoiseAreaMomentum, Strategy
from ..strategies.velez import (
    BODY_SHARE,
    candle_signals,
    group_candles,
    velez_variants,
)
from .costs import CostModel
from .darvas import HOLDOUT_START, trade_stats
from .engine import RiskLimits, run_backtest
from .run import common_sessions, run


def one_strategy(
    symbol: str, bars: pd.DataFrame, strategy: Strategy, costs: CostModel, capital: float
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Rendimientos, referencias y resumen de una regla con el motor y los límites comunes."""
    limits = RiskLimits()
    minutes = strategy.bar_minutes
    variants, references, summary = run(
        {symbol: bars}, minutes, costs, limits, capital, 0.0, strategies=[strategy]
    )
    targets = strategy.targets(bars)
    # Sin la parada definitiva, solo como comprobación: una regla detenida pronto apenas
    # se ha probado.
    unhalted = replace(limits, max_drawdown=None)
    extra = trade_stats(run_backtest(bars, targets, costs, limits, capital))
    for factor in (1, 0):
        result = run_backtest(bars, targets, costs.scaled(factor), unhalted, capital)
        stats = trade_stats(result)
        extra |= {
            f"no_halt_cost_x{factor}_total_return": result.daily["equity"].iloc[-1] / capital - 1,
            **{f"no_halt_cost_x{factor}_{key}": value for key, value in stats.items()},
        }
    summary = summary.join(pd.DataFrame({strategy.name: extra}).T, on="strategy")
    return variants, references, summary


def claims(symbol: str, bars: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """Con qué frecuencia continúa el precio tras cada formación, sin costos.

    - `next_same_color`: la vela siguiente de la misma sesión cierra en la dirección de la
      señal. Es como Vélez define el 65 % de la vela elefante.
    - `target_first`: el precio avanza el tamaño de la vela antes de retroceder lo mismo,
      ese día. Si nada ocurre no se cuenta; si ocurre en el mismo minuto, cuenta la mitad.
      Sin ventaja sale cerca del 50 %.
    """
    candles = group_candles(bars, minutes)
    signals = candle_signals(candles)
    color = np.sign(candles["close"] - candles["open"])
    day = candles.index.normalize()
    following = color.shift(-1).where(np.r_[day[1:] == day[:-1], False])
    size = candles["high"] - candles["low"]
    solid = (candles["close"] - candles["open"]).abs() >= BODY_SHARE * size
    tail = signals["any_tail"]
    same_day = pd.Series(np.r_[False, day[1:] == day[:-1]], index=candles.index)
    groups = {
        "any_candle": color,
        "solid_candle": color.where(solid, 0.0),
        "elephant": signals["elephant"],
        "elephant_plus": signals["elephant_plus"],
        "elephant_narrow_clearing": signals["clearing"],
        "elephant_plus_narrow_clearing": signals["clearing"].where(
            signals["elephant_plus"] != 0, 0.0
        ),
        "tail": tail,
        "tail_at_average": signals["tail"],
        "two_tails": tail.where((tail == tail.shift(1)) & same_day, 0.0),
    }
    minute_day = bars.index.normalize()
    ends = np.flatnonzero(np.r_[minute_day[1:] != minute_day[:-1], True]) + 1
    high, low = bars["high"].to_numpy(), bars["low"].to_numpy()
    rows = []
    for name, side in groups.items():
        valid = (side != 0) & following.notna() & candles["complete"]
        next_same = (following[valid] == side[valid]).mean()
        row = {"symbol": symbol, "candle": f"{minutes}m", "group": name, "cases": int(valid.sum())}
        row["next_same_color"] = next_same
        if name not in ("any_candle", "solid_candle"):
            wins = resolved = 0.0
            for at, s, price, step in zip(
                candles["last"][valid],
                side[valid],
                candles["close"][valid],
                size[valid],
                strict=True,
            ):
                rest = slice(at + 1, ends[np.searchsorted(ends, at, side="right")])
                up = np.flatnonzero(high[rest] >= price + step)
                down = np.flatnonzero(low[rest] <= price - step)
                a = up[0] if len(up) else np.inf
                b = down[0] if len(down) else np.inf
                if a == b == np.inf:
                    continue
                resolved += 1
                wins += 0.5 if a == b else float((a < b) == (s > 0))
            row |= {"target_first": wins / resolved, "resolved": int(resolved)}
        rows.append(row)
    return pd.DataFrame(rows)


def five_minutes(bars: pd.DataFrame) -> pd.DataFrame:
    """Barras de 5 minutos para comparar con momentum tal como se probó."""
    candles = group_candles(bars, 5)
    out = candles[["open", "high", "low", "close"]].copy()
    first = np.r_[0, candles["last"].to_numpy()[:-1] + 1]
    out["volume"] = np.add.reduceat(bars["volume"].to_numpy(), first)
    minutes = (out.index.minute % 5).to_numpy()
    out.index = out.index - pd.to_timedelta(minutes, unit="min")
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--bars", type=Path, required=True)
    parser.add_argument("--symbols", nargs="+", default=["SPY", "QQQ"])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--capital", type=float, default=100_000.0)
    parser.add_argument("--holdout-start", default=HOLDOUT_START, help="AAAA-MM-DD")
    args = parser.parse_args(argv)

    paths = {s: args.bars / f"{s}.parquet" for s in args.symbols}
    loaded = {}
    for symbol, path in paths.items():
        bars = pd.read_parquet(path)
        loaded[symbol] = bars[bars.index < pd.Timestamp(args.holdout_start, tz=bars.index.tz)]
    data, dropped = common_sessions(loaded)
    costs = CostModel()
    momentum = NoiseAreaMomentum(5)
    with ProcessPoolExecutor() as pool:
        jobs, extra, checks = [], [], []
        for symbol, bars in data.items():
            for strategy in velez_variants():
                jobs.append(pool.submit(one_strategy, symbol, bars, strategy, costs, args.capital))
            extra.append(
                pool.submit(one_strategy, symbol, five_minutes(bars), momentum, costs, args.capital)
            )
            checks += [pool.submit(claims, symbol, bars, minutes) for minutes in (2, 5)]
        tested = [job.result() for job in jobs]
        compared = [job.result() for job in extra]
        frequencies = pd.concat([job.result() for job in checks], ignore_index=True)

    variants = pd.concat([part[0] for part in tested], axis=1)
    references = pd.concat([part[1] for part in tested] + [part[0] for part in compared], axis=1)
    references = references.loc[:, ~references.columns.duplicated()]
    summary = pd.concat([part[2] for part in tested + compared], ignore_index=True)
    summary = summary.drop_duplicates(["symbol", "strategy"])

    args.out.mkdir(parents=True, exist_ok=True)
    variants.to_csv(args.out / "returns_variants.csv")
    references.to_csv(args.out / "returns_reference.csv")
    summary.to_csv(args.out / "summary.csv", index=False)
    frequencies.to_csv(args.out / "claims.csv", index=False)
    manifest = {
        "bars": {
            s: {"file": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
            for s, p in paths.items()
        },
        "holdout_start": args.holdout_start,
        "first_session": str(variants.index[0].date()),
        "last_session": str(variants.index[-1].date()),
        "sessions_dropped_not_shared": dropped,
        "variants_tested": variants.shape[1],
        "capital": args.capital,
        "costs": asdict(costs),
        "limits": asdict(RiskLimits()),
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )
    shown = ["symbol", "strategy", "annual_return", "max_drawdown", "sharpe", "trades", "win_rate"]
    shown += ["halted_on", "no_halt_cost_x1_total_return", "no_halt_cost_x0_total_return"]
    print(summary.reindex(columns=shown).round(3).to_string(index=False))
    print(frequencies.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
