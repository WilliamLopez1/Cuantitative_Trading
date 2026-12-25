"""Tendencia lenta en oro, petróleo y bonos, con precios diarios ajustados.

    python -m cuantitative_trading.backtest.trend download --prices DIR
    python -m cuantitative_trading.backtest.trend measure --prices DIR --out DIR
    python -m cuantitative_trading.backtest.trend run --prices DIR --out DIR [--core CSV]

Plan y resultados en `docs/tendencia.md`. Todos los rendimientos son excesos sobre el interés
del efectivo. Las sesiones desde HOLDOUT_START ni se descargan ni se leen.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd

from .daily import HOLDOUT_START
from .portfolio import drawdown_quantiles, sharpe_difference
from .stats import annual_sharpe, summarize

MAIN = {"oro": ("GC=F", "GLD"), "petroleo": ("USO",), "bonos": ("VUSTX", "TLT")}
"""Cada mercado: serie antigua y ETF que la sustituye en cuanto existe."""
OTHERS = ("SPY", "EFA", "EEM", "IWM", "SLV", "DBB", "DBA", "UNG", "IEF", "FXE", "FXY", "FXB", "FXA")
CASH = "^IRX"
START = "2001-09-01"
MEASURE_END = "2016-01-01"
MONTH = 21


@dataclass(frozen=True)
class TrendRule:
    """Compra lo que ha subido más que el efectivo y vende en corto lo que ha subido menos.

    La señal es la media de los signos del exceso acumulado en cada plazo. El peso es inverso
    a la volatilidad y la suma de posiciones nunca pasa del 100 % al ajustar.
    """

    lookbacks: tuple[int, ...] = (21, 63, 252)
    short: bool = True
    half_life: int = 60
    delay: int = 1
    """Sesiones entre la señal y la ejecución, siempre al cierre."""
    offset: int = 0
    """Sesiones después del último día del mes en que se decide."""

    def signal(self, excess: pd.DataFrame) -> pd.DataFrame:
        growth = np.log1p(excess).fillna(0).cumsum().where(excess.notna())
        signs = [np.sign(growth - growth.shift(k)) for k in self.lookbacks]
        mean = sum(signs) / len(signs)
        return mean if self.short else mean.clip(lower=0)

    def weights(self, excess: pd.DataFrame) -> pd.DataFrame:
        """Pesos objetivo decididos al cierre de cada sesión."""
        signal = self.signal(excess)
        variance = excess.pow(2).ewm(halflife=self.half_life, min_periods=self.half_life).mean()
        inverse = (1 / np.sqrt(variance)).where(signal.notna())
        return (signal * inverse.div(inverse.sum(axis=1), axis=0)).fillna(0.0)


VARIANTS = {
    "tendencia": TrendRule(),
    "tendencia_sin_cortos": TrendRule(short=False),
    "tendencia_12m": TrendRule(lookbacks=(252,)),
    "tendencia_12m_sin_cortos": TrendRule(lookbacks=(252,), short=False),
}
"""Fijadas ANTES de ver resultados. La primera es la principal."""

NEIGHBOURS = {
    "plazos_-20%": replace(VARIANTS["tendencia"], lookbacks=(17, 50, 202)),
    "plazos_+20%": replace(VARIANTS["tendencia"], lookbacks=(25, 76, 302)),
    "volatilidad_48": replace(VARIANTS["tendencia"], half_life=48),
    "volatilidad_72": replace(VARIANTS["tendencia"], half_life=72),
    "dia_+5": replace(VARIANTS["tendencia"], offset=5),
    "dia_+10": replace(VARIANTS["tendencia"], offset=10),
    "dia_+15": replace(VARIANTS["tendencia"], offset=15),
    "retraso_3": replace(VARIANTS["tendencia"], delay=3),
}
"""Solo diagnóstico: ninguno puede elegirse."""


@dataclass(frozen=True)
class TrendCosts:
    """Costos en fracción de lo negociado, más el mínimo por orden y el préstamo de cortos."""

    side: float = 0.0003
    minimum_usd: float = 1.0
    borrow: float = 0.01
    capital: float = 100_000.0
    multiplier: float = 1.0


def decision_days(index: pd.DatetimeIndex, offset: int = 0) -> np.ndarray:
    """Posición de la última sesión de cada mes, más `offset`. El último mes, incompleto, no."""
    month = index.to_period("M")
    ends = np.flatnonzero(month[:-1] != month[1:]) + offset
    return ends[ends < len(index)]


def simulate(
    excess: pd.DataFrame, rule: TrendRule, costs: TrendCosts | None = None
) -> tuple[pd.Series, pd.DataFrame, float]:
    """(rendimiento neto, posición al empezar cada sesión, rotación anual)."""
    costs = costs or TrendCosts()
    target = rule.weights(excess).to_numpy()
    returns = excess.fillna(0.0).to_numpy()
    trades = {d + rule.delay: d for d in decision_days(excess.index, rule.offset)}
    position = np.zeros(excess.shape[1])
    held = np.zeros_like(returns)
    out = np.zeros(len(returns))
    traded = 0.0
    for t in range(len(returns)):
        held[t] = position
        pnl = position @ returns[t]
        pnl -= costs.multiplier * costs.borrow / 252 * -position[position < 0].sum()
        position = position * (1 + returns[t]) / (1 + pnl)
        if t in trades:
            change = np.abs(target[trades[t]] - position)
            fee = np.maximum(change * costs.side, (change > 0) * costs.minimum_usd / costs.capital)
            pnl = (1 + pnl) * (1 - costs.multiplier * fee.sum()) - 1
            traded += change.sum()
            position = target[trades[t]].copy()
        out[t] = pnl
    index = excess.index
    years = len(index) / 252
    return (
        pd.Series(out, index=index),
        pd.DataFrame(held, index=index, columns=excess.columns),
        traded / years,
    )


def timing_excess(returns: pd.Series, held: pd.DataFrame, excess: pd.DataFrame) -> pd.Series:
    """Resta la posición media en cada mercado: deja solo el acierto al cambiarla."""
    average = held.where(excess.notna()).mean()
    return returns - (excess.fillna(0.0) * average).sum(axis=1)


def shift_test(position: pd.DataFrame, excess: pd.DataFrame, step: int = 5) -> dict[str, float]:
    """¿Gana la posición más por acertar el momento que desplazada en el tiempo?

    Se desplazan juntas las posiciones de todos los mercados, en círculo y dentro del historial
    de cada uno. Así se conservan la exposición, la tendencia de los precios y la inercia de las
    señales; solo se rompe la relación entre señal y fecha. `p` es unilateral.
    """
    pairs = []
    for name in excess:
        live = excess[name].notna().to_numpy()
        pairs.append((position[name].to_numpy()[live], excess[name].to_numpy()[live]))
    longest = max(len(p) for p, _ in pairs)

    def total(shift: int) -> float:
        return sum(float(np.roll(p, shift % len(p)) @ r) for p, r in pairs)

    observed = total(0)
    draws = np.array([total(k) for k in range(252, longest - 252, step)])
    p = (1 + (draws >= observed).sum()) / (1 + len(draws))
    score = (observed - draws.mean()) / draws.std(ddof=1)
    return {"p": float(p), "z": float(score), "shifts": len(draws)}


def load_excess(prices: Path, markets: dict[str, tuple[str, ...]]) -> pd.DataFrame:
    """Rendimiento diario total menos el interés del efectivo, uniendo series por rendimientos."""

    def close(symbol: str) -> pd.Series:
        series = pd.read_parquet(prices / f"{file_name(symbol)}.parquet")["adjclose"]
        return series[series.index < HOLDOUT_START]

    joined = {}
    for name, symbols in markets.items():
        series = close(symbols[-1]).pct_change().dropna()
        for symbol in reversed(symbols[:-1]):
            older = close(symbol).pct_change().dropna()
            series = pd.concat([older[older.index < series.index[0]], series])
        joined[name] = series
    frame = pd.concat(joined, axis=1, sort=True)
    # Sesiones de bolsa: las del ETF o fondo más antiguo; un futuro puede tener alguna más.
    rate = close(CASH).clip(lower=0) / 100 / 252
    cash = rate.shift(1).reindex(frame.index, method="ffill").fillna(0.0)
    started = frame.notna().cummax()
    return frame.fillna(0.0).where(started).sub(cash, axis=0)


def file_name(symbol: str) -> str:
    return symbol.replace("=", "_").replace("^", "")


def yahoo_daily(prices: Path, symbols: Iterable[str]) -> None:
    """Precios diarios de Yahoo, pedidos solo hasta la víspera del periodo reservado."""
    import requests

    prices.mkdir(parents=True, exist_ok=True)
    end = int(pd.Timestamp(HOLDOUT_START, tz="America/New_York").timestamp())
    for symbol in symbols:
        reply = requests.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
            params={"period1": -1_000_000_000, "period2": end, "interval": "1d"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=60,
        )
        reply.raise_for_status()
        data = reply.json()["chart"]["result"][0]
        quote = data["indicators"]["quote"][0]
        days = pd.to_datetime(data["timestamp"], unit="s", utc=True)
        frame = pd.DataFrame(
            {k: quote[k] for k in ("open", "high", "low", "close", "volume")},
            index=days.tz_convert("America/New_York").normalize().tz_localize(None),
        )
        adjusted = data["indicators"].get("adjclose")
        frame["adjclose"] = adjusted[0]["adjclose"] if adjusted else frame["close"]
        frame = frame[frame.index < HOLDOUT_START].dropna(subset=["adjclose"])
        frame[~frame.index.duplicated()].rename_axis("date").to_parquet(
            prices / f"{file_name(symbol)}.parquet"
        )


def measure(excess: pd.DataFrame, start: str | None, end: str) -> pd.DataFrame:
    """Paso 2: ¿sigue cada mercado su propia tendencia, y en qué plazo?

    Con riesgo igual por mercado, compara el signo del exceso pasado con el rendimiento diario
    siguiente y lo contrasta con `shift_test`. Sin costos: mide el mercado, no una regla.
    """
    rows = []
    vol = np.sqrt(excess.pow(2).ewm(halflife=60, min_periods=60).mean()).shift(1)
    scaled = excess / vol
    for days in (5, 21, 63, 252):
        position = TrendRule(lookbacks=(days,)).signal(excess).shift(2)
        ready = scaled.where(position.notna())
        ready = ready[(ready.index < end) & (ready.index >= (start or "1900"))]
        for name in [*excess, "conjunto"]:
            columns = list(excess) if name == "conjunto" else [name]
            y = ready[columns].dropna(how="all")
            x = position.loc[y.index, columns]
            daily = (x * y).mean(axis=1)
            test = shift_test(x, y)
            rows.append(
                {"market": name, "days": days, "sessions": len(y)}
                | {"sharpe": float(annual_sharpe(daily.to_numpy())), **test}
            )
    return pd.DataFrame(rows)


def evaluate(excess: pd.DataFrame, rule: TrendRule, start: str) -> tuple[dict, dict]:
    net, held, turnover = simulate(excess, rule)
    live = excess.index >= start
    net, held, market = net[live], held[live], excess[live]
    timing = timing_excess(net, held, market)
    row = {**summarize(net), **drawdown_quantiles(net), "turnover": turnover}
    row |= {f"timing_{k}": v for k, v in summarize(timing).items()}
    row |= {f"shift_{k}": v for k, v in shift_test(held, market).items()}
    row["mean_gross"] = held.abs().sum(axis=1).mean()
    for factor in (2.0, 3.0):
        stressed = simulate(excess, rule, TrendCosts(multiplier=factor))[0][live]
        row[f"sharpe_cost_x{factor:g}"] = float(annual_sharpe(stressed.to_numpy()))
    return row, {"net": net, "timing": timing, "held": held}


def noisy_sharpes(excess: pd.DataFrame, start: str, share: float, repeats: int) -> list[float]:
    """Añade a cada cierre un error con desviación `share` veces la volatilidad diaria."""
    found = []
    sd = excess.std()
    for seed in range(repeats):
        rng = np.random.default_rng(seed)
        error = pd.DataFrame(rng.standard_normal(excess.shape), excess.index, excess.columns)
        noisy = excess + (error * sd * share).diff().fillna(0.0)
        net = simulate(noisy, VARIANTS["tendencia"])[0]
        found.append(float(annual_sharpe(net[net.index >= start].to_numpy())))
    return found


def run(prices: Path, out: Path, core_path: Path | None) -> None:
    main_market = load_excess(prices, MAIN)
    others = load_excess(prices, {s: (s,) for s in OTHERS})
    rows, net, timing = [], {}, {}
    for name, rule in VARIANTS.items():
        row, series = evaluate(main_market, rule, START)
        rows.append({"name": name, **row})
        net[name], timing[name] = series["net"], series["timing"]
        if name == "tendencia":
            held = series["held"]
    alone = {}
    for market in MAIN:
        one = main_market[[market]].dropna()
        row, series = evaluate(one, VARIANTS["tendencia"], START)
        rows.append({"name": f"solo_{market}", **row})
        alone[market] = series["net"]
    row, series = evaluate(others, VARIANTS["tendencia"], START)
    rows.append({"name": "replica_13_mercados", **row})
    replica = series["net"]
    row, _ = evaluate(main_market[["bonos"]].dropna().loc[:START], VARIANTS["tendencia"], "1987-07")
    rows.append({"name": "bonos_1987_2001", **row})
    for name, rule in NEIGHBOURS.items():
        rows.append({"name": f"vecino_{name}", **evaluate(main_market, rule, START)[0]})

    noise = {
        f"{share:.0%}": float(np.median(noisy_sharpes(main_market, START, share, 20)))
        for share in (0.1, 0.2)
    }
    report: dict = {"median_sharpe_with_noise": noise}
    if core_path:
        core = pd.read_csv(core_path, index_col=0, parse_dates=True)["nucleo_riesgo"]
        trend = net["tendencia"].reindex(core.index).fillna(0.0)
        both = (core + trend) / 2
        for name, series in (("nucleo", core), ("tendencia_desde_2016", trend), ("mitad", both)):
            rows.append({"name": name, **summarize(series), **drawdown_quantiles(series)})
        report["mitad_menos_nucleo"] = sharpe_difference(both, core)
        report["correlacion_con_nucleo"] = float(core.corr(trend))

    summary = pd.DataFrame(rows)
    summary.to_csv(out / "summary.csv", index=False)
    pd.DataFrame(net).rename_axis("date").to_csv(out / "returns_variants.csv")
    pd.DataFrame(timing).rename_axis("date").to_csv(out / "returns_excess.csv")
    pd.DataFrame({**alone, "replica": replica}).rename_axis("date").to_csv(
        out / "returns_reference.csv"
    )
    held.rename_axis("date").to_csv(out / "positions.csv")
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    shown = ["name", "sessions", "annual_return", "annual_volatility", "sharpe", "sharpe_low"]
    shown += ["sharpe_high", "max_drawdown", "dd_mc_95", "timing_sharpe", "timing_sharpe_low"]
    shown += ["shift_p", "turnover", "mean_gross", "sharpe_cost_x3"]
    print(summary[shown].round(3).to_string(index=False))
    print(json.dumps(report, indent=1))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("action", choices=["download", "measure", "run"])
    parser.add_argument("--prices", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--core", type=Path, help="returns_variants.csv de la cartera")
    args = parser.parse_args(argv)
    if args.action == "download":
        return yahoo_daily(args.prices, {*sum(MAIN.values(), ()), *OTHERS, CASH})
    if args.out is None:
        parser.error("falta --out")
    args.out.mkdir(parents=True, exist_ok=True)
    if args.action == "run":
        return run(args.prices, args.out, args.core)
    groups = {"principales": MAIN, "otros": {s: (s,) for s in OTHERS}}
    tables = [
        measure(load_excess(args.prices, markets), None, MEASURE_END).assign(group=name)
        for name, markets in groups.items()
    ]
    table = pd.concat(tables)
    table.to_csv(args.out / "measure.csv", index=False)
    print(table.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
