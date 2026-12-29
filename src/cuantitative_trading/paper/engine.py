"""Motor barra a barra con dinero ficticio, para uno o varios símbolos.

Sigue las reglas del motor de backtest (con un símbolo da el mismo resultado):

1. las órdenes decididas al cierre de una barra se ejecutan en la apertura siguiente;
2. la cuenta se valora al cierre y se comprueban los límites de pérdida;
3. la estrategia ve solo barras cerradas y fija el objetivo;
4. toda posición se cierra al terminar la sesión.

El estado se puede guardar y retomar: las barras ya procesadas se ignoran.
"""

from __future__ import annotations

import json
import math
import os
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from ..backtest import validate_bars
from ..data.calendar import sessions
from ..strategies import Strategy
from .alerts import Alert, Sink, number, percent
from .config import PaperConfig

STATE_VERSION = 1


@dataclass
class State:
    """Todo lo necesario para continuar la simulación; solo contiene tipos JSON."""

    cash: float
    peak: float
    last_time: str | None = None
    day: str | None = None
    day_start_equity: float = 0.0
    day_costs: float = 0.0
    stopped: bool = False
    """Sin nuevas entradas hoy por el límite diario."""
    halted: bool = False
    """Sin nuevas entradas nunca más por la caída máxima."""
    prices: dict[str, float] = field(default_factory=dict)
    positions: dict[str, int] = field(default_factory=dict)
    held: dict[str, float] = field(default_factory=dict)
    pending: dict[str, list] = field(default_factory=dict)
    """Por símbolo: [objetivo, acciones deseadas, motivo]."""
    day_orders: dict[str, int] = field(default_factory=dict)
    market: dict[str, dict] = field(default_factory=dict)
    market_changes: list[dict] = field(default_factory=list)
    intraday: list[list] = field(default_factory=list)
    days: list[dict] = field(default_factory=list)
    trades: list[dict] = field(default_factory=list)
    alerts: list[dict] = field(default_factory=list)
    monitor: dict = field(default_factory=dict)


class PaperEngine:
    def __init__(
        self,
        strategy: Strategy,
        config: PaperConfig | None = None,
        *,
        sinks: Iterable[Sink] = (),
        state: State | None = None,
        observer: Strategy | None = None,
    ) -> None:
        """``observer`` informa del estado del mercado con ``explain`` sin decidir órdenes."""
        self.strategy = strategy
        self.config = config or PaperConfig()
        self.sinks = list(sinks)
        self.observer = observer
        cash = self.config.initial_cash
        self.state = state or State(cash=cash, peak=cash)

    @property
    def equity(self) -> float:
        s = self.state
        return s.cash + sum(q * s.prices[sym] for sym, q in s.positions.items())

    def alert(self, when: str, level: str, kind: str, message: str) -> None:
        alert = Alert(when, level, kind, message)
        self.state.alerts.append(asdict(alert))
        for sink in self.sinks:
            sink(alert)

    # --- órdenes y sesiones -------------------------------------------------------

    def _fill(self, symbol: str, shares: int, price: float, when: str, reason: str) -> None:
        """Lleva la posición a ``shares`` acciones al precio dado, con costos."""
        s = self.state
        qty = shares - s.positions.get(symbol, 0)
        if qty == 0:
            return
        cost = self.config.costs.order(qty, price).total
        s.cash -= qty * price + cost
        s.day_costs += cost
        if shares:
            s.positions[symbol] = shares
        else:
            s.positions.pop(symbol, None)
        s.trades.append(
            {
                "time": when,
                "symbol": symbol,
                "qty": qty,
                "price": round(price, 4),
                "cost": round(cost, 2),
                "position": shares,
                "reason": reason,
            }
        )
        verb = "Compra" if qty > 0 else "Venta"
        self.alert(
            when,
            "info",
            "orden",
            f"{verb} ficticia de {abs(qty)} {symbol} a {number(price)} ({reason}). "
            f"Posición: {shares}.",
        )

    def _open_day(self, day: str) -> None:
        s = self.state
        s.day, s.day_start_equity, s.day_costs = day, s.cash, 0.0
        s.stopped = s.halted
        s.held, s.pending, s.day_orders, s.intraday = {}, {}, {}, []

    def _close_day(self, complete: bool) -> None:
        s = self.state
        for symbol in list(s.positions):
            self._fill(symbol, 0, s.prices[symbol], s.last_time, "fin de sesión")
            if not complete:
                self.alert(
                    s.last_time,
                    "warning",
                    "datos",
                    f"Faltaron las últimas barras del {s.day}: la posición en {symbol} se cerró "
                    "al último precio conocido.",
                )
        s.days.append(
            {
                "date": s.day,
                "equity": round(s.cash, 2),
                "ret": s.cash / s.day_start_equity - 1,
                "costs": round(s.day_costs, 2),
            }
        )
        s.peak = max(s.peak, s.cash)
        self._check_drawdown(s.cash)
        s.day = None

    def _check_drawdown(self, equity: float) -> bool:
        s, limit = self.state, self.config.limits.max_drawdown
        if s.halted or limit is None or equity > s.peak * (1 - limit):
            return False
        s.halted = True
        self.alert(
            s.last_time,
            "critical",
            "riesgo",
            f"Caída desde el máximo del {percent(1 - equity / s.peak)}, "
            f"límite {percent(limit)}. "
            "La simulación deja de abrir posiciones.",
        )
        return True

    # --- bucle ------------------------------------------------------------------

    def run(
        self,
        bars: dict[str, pd.DataFrame],
        on_day_close: Callable[[PaperEngine], None] | None = None,
        *,
        start: str | None = None,
        replay: bool = False,
    ) -> State:
        """Procesa las barras posteriores a la última ya vista.

        ``start`` es la primera fecha en que se opera; las barras anteriores solo dan
        historia a la estrategia. ``replay`` calcula todos los objetivos de una vez con
        ``strategy.targets``, mucho más rápido para periodos largos e idéntico siempre
        que la estrategia sea causal.
        """
        if not bars:
            raise ValueError("no hay símbolos")
        for df in bars.values():
            validate_bars(df)
        indexes = [df.index for df in bars.values()]
        times = indexes[0]
        for index in indexes[1:]:
            times = times.union(index)
        table = sessions(times[0], times[-1])["close"]
        closes = {day.date().isoformat(): close for day, close in table.items()}
        if self.state.last_time:
            times = times[times > pd.Timestamp(self.state.last_time)]
        if start:
            times = times[times >= pd.Timestamp(start, tz=times.tz)]

        feed = {
            sym: _Feed(df, self.strategy.targets(df).to_numpy() if replay else None)
            for sym, df in bars.items()
        }
        step = pd.Timedelta(minutes=self.config.bar_minutes)
        for ts in times:
            self._step(ts, feed, closes, step, on_day_close)
        return self.state

    def _step(self, ts, feed, closes, step, on_day_close) -> None:
        s = self.state
        day, when = ts.date().isoformat(), ts.isoformat()
        if day not in closes:
            raise ValueError(f"{day} no es día de bolsa")

        def close_day(complete: bool) -> None:
            self._close_day(complete)
            if on_day_close:
                on_day_close(self)

        if s.day is not None and s.day != day:
            close_day(complete=False)
        if s.day is None:
            self._open_day(day)
        rows = {sym: i for sym, f in feed.items() if (i := f.position(ts)) is not None}

        # 1. Apertura: se ejecuta lo decidido en la barra anterior.
        for sym, i in rows.items():
            if sym in s.pending:
                target, shares, reason = s.pending.pop(sym)
                if shares != s.positions.get(sym, 0):
                    self._fill(sym, shares, float(feed[sym].open[i]), when, reason)
                    if reason == "señal":
                        s.day_orders[sym] = s.day_orders.get(sym, 0) + 1
                s.held[sym] = target

        # 2. Cierre: se valora y se comprueban los límites.
        for sym, i in rows.items():
            s.prices[sym] = float(feed[sym].close[i])
        s.last_time = when
        equity = self.equity
        s.intraday.append([ts.strftime("%H:%M"), round(equity, 2)])
        known_at = min(ts + step, closes[day])
        for sym, i in rows.items():
            self._explain(sym, feed[sym], i, known_at)
        if known_at == closes[day]:
            close_day(complete=True)
            return
        s.peak = max(s.peak, equity)
        self._check_limits(when, equity)

        # 3. Decisión para la barra siguiente.
        for sym, i in rows.items():
            wanted = self._target(sym, feed[sym], i)
            if not s.stopped:
                self._decide(sym, wanted, equity / len(feed))

    def _check_limits(self, when: str, equity: float) -> None:
        s, limit = self.state, self.config.limits.max_daily_loss
        if s.stopped:
            return
        if limit is not None and equity <= s.day_start_equity * (1 - limit):
            s.stopped = True
            self.alert(
                when,
                "critical",
                "riesgo",
                f"Pérdida del día del {percent(1 - equity / s.day_start_equity, 2)}, "
                f"límite {percent(limit, 2)}. "
                "Se cierra todo y no hay nuevas entradas hasta la próxima sesión.",
            )
        s.stopped |= self._check_drawdown(equity)
        if s.stopped:
            s.pending = {sym: [0.0, 0, "límite de pérdida"] for sym in s.positions}

    def _target(self, symbol: str, feed: _Feed, i: int) -> float:
        if feed.targets is not None:
            target = float(feed.targets[i])
        else:
            target = float(self.strategy.target(feed.history(i, self.config.history_sessions)))
        if not -1 <= target <= 1:
            raise ValueError(f"{symbol}: objetivo fuera de [-1, 1]: {target}")
        return target

    def _decide(self, symbol: str, wanted: float, equity: float) -> None:
        """Encola una orden solo si cambia el objetivo, para no pagar por reajustes."""
        s, limits = self.state, self.config.limits
        held = s.held.get(symbol, 0.0)
        s.pending.pop(symbol, None)
        if wanted == held:
            return
        cap = limits.max_orders_per_day
        if cap is not None and s.day_orders.get(symbol, 0) >= cap and wanted != 0:
            if wanted * held > 0 or held == 0:
                return
            wanted = 0.0
        notional = abs(wanted) * limits.max_exposure * max(equity, 0.0)
        shares = int(math.copysign(math.floor(notional / s.prices[symbol]), wanted))
        s.pending[symbol] = [wanted, shares, "señal"]

    def _explain(self, symbol: str, feed: _Feed, i: int, known_at: pd.Timestamp) -> None:
        """Guarda el estado del mercado si la estrategia sabe explicarlo."""
        explain, every = (
            getattr(self.observer or self.strategy, "explain", None),
            self.config.explain_minutes,
        )
        if explain is None or not every or (known_at.hour * 60 + known_at.minute) % every:
            return
        s = self.state
        new = explain(feed.history(i, self.config.history_sessions))
        if self.observer:
            # La estrategia elegida y su motivo no aplican: aquí solo se informa.
            new = {**new, "strategy": None, "target": None, "reason": "", "informative": True}
        old = s.market.get(symbol)
        s.market[symbol] = new
        if old and (old["state"], old["strategy"]) == (new["state"], new["strategy"]):
            return
        when = known_at.isoformat()
        s.market_changes.append({"time": when, "symbol": symbol, **new})
        if self.observer:
            chosen = "Solo informativo."
        else:
            chosen = f"Estrategia: {new['strategy'] or 'ninguna'}. {new['reason']}"
        self.alert(
            when,
            "info",
            "mercado",
            f"{symbol}: mercado {new['state']}. {chosen}",
        )


class _Feed:
    """Acceso rápido a las barras de un símbolo."""

    def __init__(self, bars: pd.DataFrame, targets: np.ndarray | None) -> None:
        self.bars, self.targets = bars, targets
        self.open, self.close = bars["open"].to_numpy(), bars["close"].to_numpy()
        day = bars.index.normalize()
        self._starts = np.flatnonzero(np.r_[True, day[1:] != day[:-1]])
        self._rows = {ts: i for i, ts in enumerate(bars.index)}

    def position(self, ts: pd.Timestamp) -> int | None:
        return self._rows.get(ts)

    def history(self, i: int, previous_sessions: int) -> pd.DataFrame:
        """Barras cerradas hasta ``i``: la sesión actual y las ``previous_sessions`` previas."""
        session = int(np.searchsorted(self._starts, i, side="right")) - 1
        return self.bars.iloc[self._starts[max(0, session - previous_sessions)] : i + 1]


def save_state(state: State, path: Path) -> None:
    """Guarda de forma atómica: un corte a mitad no deja un archivo a medias."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    payload = {"version": STATE_VERSION, **asdict(state)}
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def load_state(path: Path) -> State:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.pop("version") != STATE_VERSION:
        raise ValueError(f"{path}: versión de estado incompatible")
    return State(**payload)
