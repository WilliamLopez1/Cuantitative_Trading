import numpy as np
import pandas as pd
import pytest

from cuantitative_trading.data.calendar import sessions
from cuantitative_trading.data.quality import check_bars

START, END = "2026-11-23", "2026-12-04"


def run(bars, daily=None, interval="5m"):
    return check_bars(bars, "SPY", interval, sessions(START, END), daily)


def errors(report):
    return {issue.check for issue in report.issues if issue.level == "error"}


def warnings(report):
    return {issue.check for issue in report.issues if issue.level == "aviso"}


def test_clean_bars_pass(make_bars):
    bars = make_bars()
    daily = bars["close"].groupby(bars.index.date).last()
    report = run(bars, daily)
    assert report.ok and not report.issues
    assert report.missing_bars == 0
    assert report.daily_close_checked == report.sessions == 9


def test_single_gap_is_a_warning(make_bars):
    report = run(make_bars().drop(make_bars().index[10]))
    assert report.ok
    assert warnings(report) == {"huecos"}
    assert report.missing_bars == 1


def test_missing_session_is_an_error(make_bars):
    bars = make_bars()
    report = run(bars[bars.index.date != pd.Timestamp("2026-12-01").date()])
    assert errors(report) == {"sesiones incompletas"}


def test_duplicates_and_order(make_bars):
    bars = make_bars()
    assert errors(run(pd.concat([bars, bars.iloc[[-1]]]))) == {"duplicados"}
    assert errors(run(bars.iloc[::-1])) == {"orden"}


def test_out_of_hours_bar(make_bars):
    bars = make_bars()
    late = bars.iloc[[-1]].set_axis(bars.index[[-1]] + pd.Timedelta(minutes=5))
    assert errors(run(pd.concat([bars, late]))) == {"horario"}


def test_misaligned_bar(make_bars):
    bars = make_bars()
    shifted = bars.iloc[[5]].set_axis(bars.index[[5]] + pd.Timedelta(minutes=2))
    assert errors(run(pd.concat([bars, shifted]).sort_index())) == {"alineación"}


@pytest.mark.parametrize("value", [np.nan, 0.0, -1.0, np.inf])
def test_invalid_price(make_bars, value):
    bars = make_bars()
    bars.iloc[20, bars.columns.get_loc("low")] = value
    assert "valores" in errors(run(bars))


def test_incoherent_ohlc(make_bars):
    bars = make_bars()
    bars.iloc[20, bars.columns.get_loc("high")] = bars["low"].iloc[20] * 0.99
    assert errors(run(bars)) == {"OHLC"}


def test_extreme_move_is_a_warning(make_bars):
    bars = make_bars()
    bars.iloc[20, bars.columns.get_loc("close")] *= 1.05
    bars.iloc[20, bars.columns.get_loc("high")] *= 1.06
    report = run(bars)
    assert report.ok and "atípicos" in warnings(report)


def test_unadjusted_split(make_bars):
    bars = make_bars()
    bars.loc["2026-12-01":, ["open", "high", "low", "close"]] /= 2
    assert errors(run(bars)) == {"posible split sin ajustar"}


def test_daily_close_mismatch_catches_wrong_scale(make_bars):
    bars = make_bars()
    daily = bars["close"].groupby(bars.index.date).last() * 1.02
    assert errors(run(bars, daily)) == {"cierre diario"}


def test_empty_bars_fail(make_bars):
    assert "sin datos" in errors(run(make_bars().iloc[:0]))


def test_isolated_daily_close_gap_is_a_warning_unless_large(make_bars):
    bars = make_bars()
    daily = bars["close"].groupby(bars.index.date).last()
    day = pd.Timestamp("2026-12-01").date()
    report = run(bars, daily.where(daily.index != day, daily * 1.03))
    assert report.ok and warnings(report) == {"cierre diario"}
    assert errors(run(bars, daily.where(daily.index != day, daily * 1.06))) == {"cierre diario"}
