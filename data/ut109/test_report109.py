import json, subprocess, hashlib
from pathlib import Path
from collections import Counter
from check_snowrecon_story import safe

D = Path(__file__).parent


def load(k):
    return json.loads((D / (k + ".json")).read_text())


def test_report():
    report = load("comparison")
    records = report["records"]
    assert not report["claims"] and not report["changes"]
    assert Counter((r["old"], r["new"]) for r in records) == {
        ("discretion", "discretion"): 28,
        ("fail", "fail"): 102,
    }
    assert len(set((r["source"], tuple(r["path"])) for r in records)) == 130
    for r in records:
        assert any(
            0 < v <= 5
            for k, v in r["shortfall_m"].items()
            if k in ("floor", "vertical")
        )
        assert (len(r["failed"]) == 1) == (r["new"] == "discretion")
    assert (
        load("controls")["True"]
        == load("controls")["False"]
        == load("../ut108/review")["controls"]
    )


def test_sources():
    for f in D.glob("*.json"):
        safe(json.loads(f.read_text()))
    data = load("sources")
    assert set(data) == {"Weber", "Cache", "Summit"}
    for v in data.values():
        assert len(v["recent_layers"]) == 2
        assert all(
            not r["entity_field"] and not r["mailing_field"] for r in v["recent_layers"]
        )
    log = load("disk")
    assert len(log["before"]) == len(log["root"]) == log["checks"]
    assert min(map(int, log["before"])) >= 6 * 2**20 and log["acquired_bytes"] < 2**30
    assert (
        len(load("../ut101/comparisons")) == 24
        and load("../ut100/cache")["remaining"] == 20
    )
    manual = Path("docs/snowrecon_us/manual-batch/ut-nv.md").read_text()
    assert "Ruby 6510019" in manual and "Steep review" in manual
