import pandas as pd

from cuantitative_trading.data.calendar import (
    closed_sessions,
    expected_index,
    in_regular_session,
    sessions,
)


def test_normal_session_has_390_minutes():
    index = expected_index(sessions("2026-12-01", "2026-12-01"), "1m")
    assert len(index) == 390
    assert str(index[0]) == "2026-12-01 09:30:00-05:00"
    assert str(index[-1]) == "2026-12-01 15:59:00-05:00"


def test_holiday_weekend_and_early_close():
    table = sessions("2026-11-26", "2026-11-29")  # Acción de Gracias a domingo
    assert [str(day.date()) for day in table.index] == ["2026-11-27"]
    assert len(expected_index(table, "5m")) == 42  # cierra a las 13:00


def test_opening_hour_survives_daylight_saving_change():
    index = expected_index(sessions("2026-03-06", "2026-03-09"), "5m")
    opens = index[index.strftime("%H:%M") == "09:30"]
    assert [stamp.utcoffset().total_seconds() / 3600 for stamp in opens] == [-5, -4]


def test_open_session_is_not_closed():
    now = pd.Timestamp("2026-12-02 12:00", tz="America/New_York")
    table = closed_sessions("2026-12-01", "2026-12-02", now)
    assert [str(day.date()) for day in table.index] == ["2026-12-01"]


def test_in_regular_session_excludes_close_and_holidays():
    table = sessions("2026-11-25", "2026-11-27")
    index = pd.DatetimeIndex(
        ["2026-11-25 09:29", "2026-11-25 09:30", "2026-11-26 10:00", "2026-11-27 13:00"]
    ).tz_localize("America/New_York")
    assert in_regular_session(index, table).tolist() == [False, True, False, False]


def test_hourly_bars_start_at_the_open_and_end_with_a_half_hour():
    index = expected_index(sessions("2026-11-25", "2026-11-27"), "60m")
    times = index.strftime("%d %H:%M").tolist()
    assert times[0] == "25 09:30" and times[6] == "25 15:30"
    assert times[7:] == ["27 09:30", "27 10:30", "27 11:30", "27 12:30"]


def test_market_halt_is_not_a_gap():
    index = expected_index(sessions("2020-03-09", "2020-03-09"), "1m").strftime("%H:%M")
    # Suspensión de 09:34:13 a 09:49:13: hubo negociación en los minutos de los extremos.
    assert len(index) == 390 - 14
    assert "09:34" in index and "09:35" not in index
    assert "09:48" not in index and "09:49" in index
