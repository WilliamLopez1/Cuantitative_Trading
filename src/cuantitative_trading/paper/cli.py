"""Simulación con dinero ficticio. Nunca envía órdenes reales.

    ct-paper demo --out runs/demo
    ct-paper start --bars DIR --interval 5m --live-from 2025-03-01 --out runs/real
    ct-paper update runs/real --whatsapp
    ct-paper whatsapp-test
    ct-paper page runs/real runs/demo --out runs/resumen.html

``start`` usa las barras anteriores a --live-from como referencia, salvo que se indique
un archivo de validación, y simula desde esa fecha. Si --live-from es anterior al periodo
reservado, la simulación se detiene antes de tocarlo. ``update`` procesa las barras nuevas.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path

import pandas as pd

from ..data.schema import to_bars
from ..regime import RegimeSelector, selector_variants
from ..regime.run import HOLDOUT_START
from ..strategies import NoiseAreaMomentum
from .alerts import console_sink, file_sink
from .baseline import STATUSES, Baseline
from .config import PaperConfig
from .engine import PaperEngine, State, load_state, save_state
from .monitor import Monitor
from .report import build_report, write_page
from .session import run_session
from .synthetic import synthetic_bars
from .whatsapp import WhatsApp, WhatsAppError, notify

STRATEGIES = ("momentum", "selector")
WARMUP = 20
"""Sesiones iniciales que solo dan historia a la estrategia."""


def _strategy(meta: dict):
    """Estrategia y, si no explica el mercado por sí misma, quién informa de su estado."""
    minutes, vwap = int(meta["interval"][:-1]), meta["vwap"]
    if meta["strategy_key"] == "selector":
        return selector_variants(minutes, vwap=vwap)[0], None
    observer = None if meta["data"] == "synthetic" else RegimeSelector(minutes)
    check = max(30, minutes)
    return NoiseAreaMomentum(minutes, vwap_stop=vwap, check_minutes=check), observer


def _load(meta: dict) -> dict[str, pd.DataFrame]:
    if meta["data"] == "synthetic":
        return synthetic_bars(**meta["synthetic"])
    bars = {
        s: to_bars(pd.read_parquet(Path(meta["bars"]) / f"{s}.parquet")) for s in meta["symbols"]
    }
    if meta["until"]:
        limit = pd.Timestamp(meta["until"], tz="America/New_York")
        bars = {s: b[b.index < limit] for s, b in bars.items()}
    return bars


def _config(meta: dict) -> PaperConfig:
    return PaperConfig(initial_cash=meta["initial_cash"], bar_minutes=int(meta["interval"][:-1]))


def _reference(
    meta: dict, bars: dict[str, pd.DataFrame], strategy, status: str, before: str
) -> Baseline:
    """Referencia calculada aquí mismo cuando no hay archivo de validación."""
    limit = pd.Timestamp(before, tz="America/New_York")
    past = {s: b[b.index < limit] for s, b in bars.items()}
    days = sorted({d for b in past.values() for d in b.index.normalize().unique()})
    if len(days) <= WARMUP:
        raise SystemExit(f"No hay sesiones suficientes antes de {before} para la referencia.")
    engine = PaperEngine(strategy, replace(_config(meta), explain_minutes=0))
    state = engine.run(past, start=days[WARMUP].date().isoformat(), replay=True)
    validation = {
        "strategy": strategy.name,
        "status": status,
        "validated_from": state.days[0]["date"],
        "validated_to": state.days[-1]["date"],
        "daily_returns": {d["date"]: d["ret"] for d in state.days},
    }
    return Baseline.build(validation, past)


def _simulate(folder: Path, meta: dict, bars, baseline: Baseline, state=None) -> State:
    strategy, observer = _strategy(meta)
    config = _config(meta)
    sinks = [console_sink(), file_sink(folder / "alerts.jsonl")]
    engine = PaperEngine(strategy, config, sinks=sinks, state=state, observer=observer)
    monitor = Monitor(baseline, config.monitor)
    # Al empezar hay muchas sesiones por recorrer; después, solo las barras nuevas.
    done = run_session(engine, monitor, bars, start=meta["live_from"], replay=state is None)
    save_state(done, folder / "state.json")
    report = build_report(
        {k: meta[k] for k in ("id", "title", "data", "source", "interval", "initial_cash")},
        done,
        monitor,
        bars,
    )
    (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    write_page([report], folder / "index.html")
    print(f"{len(report['days'])} sesiones, capital {done.cash:,.2f} USD ficticios.")
    print(f"Vigilancia: {done.monitor['level']}. Resumen en {folder / 'index.html'}")
    return done


def _new_run(folder: Path, meta: dict, bars, baseline: Baseline) -> None:
    if (folder / "state.json").exists():
        raise SystemExit(f"{folder} ya contiene una simulación; usa «update» u otra carpeta.")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    baseline.save(folder / "baseline.json")
    _simulate(folder, meta, bars, baseline)


def demo(args) -> None:
    synthetic = {"days": 700, "change_day": 560, "seed": 1}
    meta = {
        "id": "demo",
        "title": "Demostración",
        "data": "synthetic",
        "synthetic": synthetic,
        "source": "generadas por ordenador",
        "interval": "5m",
        "strategy_key": "momentum",
        "vwap": True,
        "initial_cash": args.capital,
    }
    bars = _load(meta)
    days = bars["SPY"].index.normalize().unique()
    meta["live_from"] = days[520].date().isoformat()
    strategy, _ = _strategy(meta)
    _new_run(args.out, meta, bars, _reference(meta, bars, strategy, "example", meta["live_from"]))


def start(args) -> None:
    protected = args.live_from < HOLDOUT_START
    meta = {
        "id": args.strategy,
        "title": args.title,
        "data": "real",
        "bars": str(args.bars.resolve()),
        "symbols": args.symbols,
        "source": args.source,
        "interval": args.interval,
        "strategy_key": args.strategy,
        "vwap": not args.unreliable_volume,
        "initial_cash": args.capital,
        "live_from": args.live_from,
        "until": HOLDOUT_START if protected else None,
    }
    bars = _load(meta)
    strategy, _ = _strategy(meta)
    if args.validation:
        validation = json.loads(args.validation.read_text(encoding="utf-8"))
        # El archivo puede llevar el nombre del informe, no el de la clase.
        validation["strategy"] = strategy.name
        baseline = Baseline.build(validation, bars)
    else:
        before = min(args.live_from, HOLDOUT_START)
        baseline = _reference(meta, bars, strategy, args.status, before)
    if baseline.validated_to >= args.live_from:
        raise SystemExit("La validación termina después de --live-from: usaría datos ya vistos.")
    _new_run(args.out, meta, bars, baseline)


def update(args) -> None:
    folder = args.folder
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    if meta["data"] == "synthetic" or meta["until"]:
        raise SystemExit("Esta simulación es histórica y ya terminó; empieza otra con «start».")
    client = _whatsapp() if args.whatsapp else None  # si falta algo, falla antes de simular
    state = load_state(folder / "state.json")
    seen = len(state.alerts)
    done = _simulate(folder, meta, _load(meta), Baseline.load(folder / "baseline.json"), state)
    if client:
        try:
            print(f"WhatsApp: {notify(client, done, folder / 'whatsapp.json', seen)} alertas.")
        except WhatsAppError as error:
            raise SystemExit(f"Simulación guardada, pero no se avisó: {error}") from None


def _whatsapp() -> WhatsApp:
    try:
        return WhatsApp.from_env()
    except WhatsAppError as error:
        raise SystemExit(str(error)) from None


def whatsapp_test(args) -> None:
    try:
        _whatsapp().send("Mensaje de prueba. Las alertas llegarán a este chat.")
    except WhatsAppError as error:
        raise SystemExit(str(error)) from None
    print("WhatsApp aceptó el mensaje de prueba.")


def page(args) -> None:
    reports = [json.loads((f / "report.json").read_text(encoding="utf-8")) for f in args.folders]
    if len({r["id"] for r in reports}) < len(reports):
        reports = [{**r, "id": f"{r['id']}-{i}"} for i, r in enumerate(reports, 1)]
    write_page(reports, args.out)
    print(args.out)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(required=True)

    p = commands.add_parser("demo", help="datos sintéticos con un cambio de mercado")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--capital", type=float, default=100_000.0)
    p.set_defaults(run=demo)

    p = commands.add_parser("start", help="empieza una simulación con barras guardadas")
    p.add_argument("--bars", type=Path, required=True, help="carpeta con <SIMBOLO>.parquet")
    p.add_argument("--interval", choices=["1m", "5m", "60m"], required=True)
    p.add_argument("--symbols", nargs="+", default=["SPY", "QQQ"])
    p.add_argument("--strategy", choices=STRATEGIES, default="momentum")
    p.add_argument(
        "--unreliable-volume", action="store_true", help="no usa el volumen (datos de Yahoo)"
    )
    p.add_argument("--live-from", required=True, help="AAAA-MM-DD")
    p.add_argument("--validation", type=Path, help="JSON del módulo de validación")
    p.add_argument("--status", choices=STATUSES, default="inconclusive")
    p.add_argument("--capital", type=float, default=100_000.0)
    p.add_argument("--source", default="barras guardadas")
    p.add_argument("--title", default="Datos reales")
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(run=start)

    p = commands.add_parser("update", help="procesa las barras nuevas")
    p.add_argument("folder", type=Path)
    p.add_argument("--whatsapp", action="store_true", help="envía las alertas nuevas")
    p.set_defaults(run=update)

    p = commands.add_parser("whatsapp-test", help="envía un mensaje de prueba")
    p.set_defaults(run=whatsapp_test)

    p = commands.add_parser("page", help="une varias simulaciones en una página")
    p.add_argument("folders", type=Path, nargs="+")
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(run=page)

    args = parser.parse_args(argv)
    args.run(args)


if __name__ == "__main__":
    main()
