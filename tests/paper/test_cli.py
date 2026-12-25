"""De principio a fin: referencia, simulación, alertas, reanudación y página."""

import json
import re

import pytest

from cuantitative_trading.paper import cli
from cuantitative_trading.paper.synthetic import synthetic_bars
from cuantitative_trading.regime.run import HOLDOUT_START


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    folder = tmp_path_factory.mktemp("demo") / "run"
    cli.main(["demo", "--out", str(folder)])
    return folder


def test_demo_warns_only_after_the_change(demo):
    report = read(demo / "report.json")
    assert report["data"] == "synthetic"
    alerts = [json.loads(line) for line in (demo / "alerts.jsonl").open(encoding="utf-8")]
    assert alerts[0]["kind"] == "validacion"
    retrain = [a for a in alerts if a["kind"] == "reentrenamiento" and a["level"] == "critical"]
    assert len(retrain) == 1
    changed = report["days"][40][0]  # el cambio ocurre 40 sesiones después de empezar
    assert retrain[0]["time"][:10] > changed
    assert report["monitor"]["level"] == "reentrenar" and report["monitor"]["reason"]


def test_page_embeds_the_data_safely(demo, tmp_path):
    report = read(demo / "report.json")
    report["title"] = "</script><b>x"
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "report.json").write_text(json.dumps(report))
    out = tmp_path / "p.html"
    cli.main(["page", str(tmp_path / "a"), str(demo), "--out", str(out)])
    html = out.read_text(encoding="utf-8")
    assert "</script><b>x" not in html
    data = re.search(r'type="application/json">(.*?)</script>', html, re.S).group(1)
    assert [r["title"] for r in json.loads(data)] == ["</script><b>x", "Demostración"]


@pytest.fixture(scope="module")
def stored():
    return synthetic_bars(230, start="2024-12-02", seed=4)


def save(bars, folder, days=None):
    folder.mkdir(exist_ok=True)
    for symbol, df in bars.items():
        if days:
            df = df[df.index.normalize() <= df.index.normalize().unique()[days - 1]]
        df.to_parquet(folder / f"{symbol}.parquet")


def start(bars, out, live_from, *extra):
    cli.main(
        ["start", "--bars", str(bars), "--interval", "5m", "--strategy", "momentum"]
        + ["--live-from", live_from, "--out", str(out), *extra]
    )


def validation(tmp_path, bars, first, last):
    days = [d.date().isoformat() for d in bars["SPY"].index.normalize().unique()[first:last]]
    path = tmp_path / "validation.json"
    returns = {d: 0.001 if i % 2 else -0.0008 for i, d in enumerate(days)}
    path.write_text(
        json.dumps(
            {
                "strategy": "otro nombre",
                "status": "accepted",
                "validated_from": days[0],
                "validated_to": days[-1],
                "daily_returns": returns,
            }
        )
    )
    return path


def test_historical_run_never_reaches_the_holdout(stored, tmp_path):
    save(stored, tmp_path / "bars")
    assert stored["SPY"].index[-1].date().isoformat() > HOLDOUT_START
    start(tmp_path / "bars", tmp_path / "run", "2025-08-01")
    report = read(tmp_path / "run" / "report.json")
    assert report["days"][0][0] == "2025-08-01"
    assert report["days"][-1][0] < HOLDOUT_START
    with pytest.raises(SystemExit, match="histórica"):
        cli.main(["update", str(tmp_path / "run")])
    with pytest.raises(SystemExit, match="ya contiene"):
        start(tmp_path / "bars", tmp_path / "run", "2025-08-01")


def test_update_equals_running_everything_at_once(tmp_path):
    bars = synthetic_bars(180, start="2025-06-02", seed=6)
    ref = validation(tmp_path, bars, 0, 130)
    begin = bars["SPY"].index.normalize().unique()[140].date().isoformat()
    assert begin > HOLDOUT_START
    save(bars, tmp_path / "bars", days=165)
    start(tmp_path / "bars", tmp_path / "a", begin, "--validation", str(ref))
    save(bars, tmp_path / "bars")
    cli.main(["update", str(tmp_path / "a")])
    start(tmp_path / "bars", tmp_path / "b", begin, "--validation", str(ref))
    assert read(tmp_path / "a" / "state.json") == read(tmp_path / "b" / "state.json")
    assert (tmp_path / "a" / "alerts.jsonl").read_text() == (
        tmp_path / "b" / "alerts.jsonl"
    ).read_text()


def test_rejects_validation_that_overlaps_the_simulation(stored, tmp_path):
    save(stored, tmp_path / "bars")
    ref = validation(tmp_path, stored, 0, 200)
    with pytest.raises(SystemExit, match="ya vistos"):
        start(tmp_path / "bars", tmp_path / "run", "2025-08-01", "--validation", str(ref))
