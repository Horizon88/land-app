import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_niseko_midlot as run
import check_snowrecon_niseko_midlot as check


@pytest.fixture
def report():
    return json.loads((run.ROOT / run.inputs.NISEKO_MIDLOT).read_bytes())


def test_replay(report):
    check.validate(report)
    kut, rank = report["seeds"]
    assert run.outcome(kut)[2]["shortfall_m"] == "0.2246264301034"
    assert run.vertical(rank) == max(map(run.vertical, report["variants"]))
    assert len({r["outline"] for r in report["variants"]}) == 25


def test_natural_and_graded_are_separate(report):
    row = report["seeds"][0]
    assert run.outcome(dict(row, graded_5m=145))[0] == "discretion"
    assert run.outcome(dict(row, graded_5m=144.9999))[0] == "return"
    assert run.outcome(dict(row, graded_3m=149))[0] == "return"
    assert run.outcome(dict(row, graded_5m=150))[0] == "pass"
    assert run.outcome(dict(row, median=150, p25=135))[1] == "natural"


@pytest.mark.parametrize("gate", ["steep", "road", "cat", "snow"])
def test_no_bypass(gate):
    row = dict(coverage_ratio=1, median=110, gate=gate)
    assert run.screen(row) == gate
    row.update(gate="return", median=109, graded_3m=120, graded_5m=119.999)
    assert run.screen(row) == "vertical"


def test_no_duplicate(report):
    report["variants"].append(report["variants"][0])
    with pytest.raises(ValueError, match="duplicate"):
        check.validate(report)


def test_deny_other_hosts_and_low_disk():
    with pytest.raises(ValueError):
        run.allowed("https://example.invalid/17/1/1.png")
    with patch.object(run.shutil, "disk_usage") as usage:
        usage.return_value.free = 4 * 1024**3
        with pytest.raises(ValueError):
            run.space()


def test_width_cutoff_and_disconnected_parts(monkeypatch):
    # Metric fixtures avoid a geographic reprojection at the inclusive boundary.
    monkeypatch.setattr(run.b.core, "to_metres", lambda g, crs: g)
    sh = run.sh
    lot = sh.box(0, 0, 20, 20)
    clip = sh.union_all([sh.box(0, 0, 5, 5), sh.box(16, 16, 20, 20)])
    assert run.overlap_metrics(lot, clip) == dict(
        area_m2=41, pct=10.25, width_m=5, review=True
    )
    assert not run.overlap_metrics(lot, sh.box(0, 0, 5.001, 5.001))["review"]


def test_all_neighbors_and_holds(report):
    kut, rank = report["seeds"]
    assert len(kut["neighbors"]) == 4 and len(rank["neighbors"]) == 8
    assert all(
        h["source"] == "farmland" and h["width_m"] > 5
        for hits in kut["overlaps"].values()
        for h in hits
    )
    assert len(report["diagnostics"]) == 10
    assert not report["sites"]
    assert len(run.packet(report).splitlines()) == 1


def test_wrong_overlap(report):
    hit = next(iter(report["seeds"][0]["overlaps"].values()))[0]
    hit["width_m"] = 0
    with pytest.raises(ValueError, match="overlap metrics"):
        check.validate(report)


def test_cap_is_accounted_for(report):
    assert len(report["untested"]) == 11
    report["untested"].pop()
    with pytest.raises(ValueError, match="cap census"):
        check.validate(report)
