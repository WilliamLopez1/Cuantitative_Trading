import json

import pandas as pd
import pytest

from cuantitative_trading.data import cli
from cuantitative_trading.data.pipeline import download
from cuantitative_trading.data.store import AdjustmentChangedError, bars_path, load_bars

NOW = pd.Timestamp("2026-12-07 08:00", tz="America/New_York")


class FakeSource:
    name = "falsa"
    delay = pd.Timedelta(minutes=15)

    def __init__(self, bars, history=None):
        self.bars, self.history = bars, history

    def max_history(self, interval):
        return self.history

    def fetch(self, symbol, interval, start, end):
        return self.bars[(self.bars.index >= start) & (self.bars.index < end)]

    def fetch_daily_close(self, symbol, start, end):
        return self.bars["close"].groupby(self.bars.index.date).last()


def test_round_trip_and_report(make_bars, tmp_path):
    bars = make_bars()
    result = download(FakeSource(bars), "SPY", "5m", "2026-11-23", root=tmp_path, now=NOW)
    assert result.report.ok
    pd.testing.assert_frame_equal(load_bars("SPY", "5m", "falsa", tmp_path), bars, check_freq=False)
    assert json.loads(result.path.with_suffix(".quality.json").read_text())["ok"] is True


def test_incremental_download_extends_file(make_bars, tmp_path):
    source = FakeSource(make_bars())
    download(source, "SPY", "5m", "2026-11-23", "2026-12-01", root=tmp_path, now=NOW)
    result = download(source, "SPY", "5m", "2026-12-01", root=tmp_path, now=NOW)
    assert result.report.ok and result.report.sessions == 9
    assert len(load_bars("SPY", "5m", "falsa", tmp_path)) == len(source.bars)


def test_gap_between_downloads_is_rejected_and_file_kept(make_bars, tmp_path):
    source = FakeSource(make_bars())
    download(source, "SPY", "5m", "2026-11-23", "2026-11-24", root=tmp_path, now=NOW)
    before = load_bars("SPY", "5m", "falsa", tmp_path)
    result = download(source, "SPY", "5m", "2026-12-02", root=tmp_path, now=NOW)
    assert result.path is None and not result.report.ok
    pd.testing.assert_frame_equal(load_bars("SPY", "5m", "falsa", tmp_path), before)


def test_bad_data_is_not_saved(make_bars, tmp_path):
    bars = make_bars()
    bars.iloc[3, 0] = -1
    result = download(FakeSource(bars), "SPY", "5m", "2026-11-23", root=tmp_path, now=NOW)
    assert result.path is None
    assert not bars_path("SPY", "5m", "falsa", tmp_path).exists()


def test_split_after_saving_requires_full_download(make_bars, tmp_path):
    bars = make_bars()
    download(FakeSource(bars), "SPY", "5m", "2026-11-23", root=tmp_path, now=NOW)
    halved = bars.copy()
    halved[["open", "high", "low", "close"]] /= 2
    with pytest.raises(AdjustmentChangedError):
        download(FakeSource(halved), "SPY", "5m", "2026-12-01", root=tmp_path, now=NOW)


def test_history_limit_drops_old_sessions(make_bars, tmp_path):
    source = FakeSource(make_bars(), history=pd.Timedelta(days=5))
    result = download(source, "SPY", "5m", "2026-11-23", root=tmp_path, now=NOW)
    assert result.report.sessions == 3  # 2, 3 y 4 de diciembre


def test_cli_check_reads_saved_file(make_bars, tmp_path, monkeypatch, capsys):
    download(FakeSource(make_bars()), "SPY", "5m", "2026-11-23", root=tmp_path, now=NOW)
    monkeypatch.setitem(cli.SOURCES, "falsa", FakeSource)
    args = ["check", "SPY", "--source", "falsa", "--data-dir", str(tmp_path)]
    assert cli.main(args) == 0
    assert "CORRECTO" in capsys.readouterr().out
    args[1] = "QQQ"  # no hay archivo
    assert cli.main(args) == 1


def test_incomplete_session_is_excluded_only_on_request(make_bars, tmp_path):
    bars = make_bars()
    source = FakeSource(bars.drop(bars.loc["2026-11-27"].index[-3:]))
    assert download(source, "SPY", "5m", "2026-11-23", root=tmp_path, now=NOW).path is None

    result = download(
        source, "SPY", "5m", "2026-11-23", root=tmp_path, now=NOW, exclude_incomplete=True
    )
    assert result.report.ok and result.report.excluded_sessions == ["2026-11-27"]
    assert load_bars("SPY", "5m", "falsa", tmp_path).loc["2026-11-27"].empty

    # La exclusión se recuerda en las descargas siguientes y se retira si la fuente se corrige.
    later = download(source, "SPY", "5m", "2026-12-03", root=tmp_path, now=NOW)
    assert later.report.ok and later.report.excluded_sessions == ["2026-11-27"]
    fixed = download(FakeSource(bars), "SPY", "5m", "2026-11-23", root=tmp_path, now=NOW)
    assert fixed.report.ok and fixed.report.excluded_sessions == []


def test_exclusion_does_not_hide_gap_between_downloads(make_bars, tmp_path):
    source = FakeSource(make_bars())
    download(source, "SPY", "5m", "2026-11-23", "2026-11-24", root=tmp_path, now=NOW)
    result = download(
        source, "SPY", "5m", "2026-12-02", root=tmp_path, now=NOW, exclude_incomplete=True
    )
    assert result.path is None
