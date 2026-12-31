import sys
from pathlib import Path
import pytest
import numpy as np
from rasterio.transform import from_origin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_crb_station as s
from check_snowrecon_crb_station import check


def test_diagnostics():
    check()
    d = s.r.read("crb_station")
    assert d["failed"] == []
    h = d["controls"]["HB-035"]
    assert round(h["recorded"]["median"], 2) == 120.21
    assert round(h["recorded"]["p25"], 2) == 119.68
    assert h["recorded"]["median"] < h["best"]["median"] < 145
    assert h["old_votes"] == 0 and h["best"]["votes"] == 16


@pytest.mark.parametrize(
    "votes,area,road,resort,expected",
    [
        (11, 3, 1000, False, "agreement"),
        (12, 3, 1000, False, "eligible"),
        (16, 2.999, 1000, False, "base area"),
        (16, 3, 1000.001, False, "road"),
        (16, 3, 0, True, "resort or club land"),
    ],
)
def test_agreement(votes, area, road, resort, expected):
    count = s.crb_station_votes(dict(estimates=[20] * votes + [0] * (16 - votes)))
    assert s.belt.station_gate(count, area, road, True, resort) == expected


@pytest.mark.parametrize(
    "kind", ["national forest", "protected forest", "inside mapped ski area (OSM)"]
)
def test_land(kind):
    assert not s.belt.clear(dict(kind=kind, blocks=[]))


def test_climb():
    c = s.crb
    base = (596, 10)
    gr = c.prepare(c.sh.box(0, 0, 600, 20), base)
    x = np.arange(320) * 2
    h = np.tile(np.maximum(0, 500 - x) * 0.36 + (600 - x) * 0.01, (12, 1))
    tf = from_origin(-1, 21, 2, 2)
    assert c.search(gr, base, h, tf)["m"] > 150
    h[:, 270:] += 30
    assert (
        s.crb_station_votes(dict(estimates=[c.search(gr, base, h, tf)["m"]] * 16)) == 0
    )


def test_retained_options():
    p = s.r.read("crb_belt")["nested"]["same_station"]
    m = s.r.read("crb")["measurements"]
    assert len(p) >= 120
    for i, j in p:
        assert all(a <= b for a, b in zip(m[i]["estimates"], m[j]["estimates"]))


def test_hb_control_checks_both_conditions():
    from copy import deepcopy

    controls = s.r.read("crb_station")["controls"]
    assert not s.diagnostics(controls)
    changed = deepcopy(controls)
    changed["HB-035"]["recorded"]["median"] += 0.00001
    assert s.diagnostics(changed) == ["HB-035"]
    changed = deepcopy(controls)
    changed["HB-035"]["trials"].append(dict(gate="eligible", median=150, p25=135))
    assert s.diagnostics(changed) == ["HB-035"]


def test_scope():
    import subprocess

    if (
        subprocess.check_output(["git", "branch", "--show-current"], text=True).strip()
        == "snowrecon/crb-station-r138"
    ):
        paths = subprocess.check_output(
            [
                "git",
                "diff",
                "--name-only",
                "9b4ee9263f196cdf0fac0d6aecbef27b242b2c3d",
                "--",
            ],
            text=True,
        ).splitlines()
        assert all(
            "snowrecon_crb_station" in name
            or name.startswith("docs/evidence/run138/")
            or name
            in {
                "scripts/check_snowrecon_privacy.py",
                "scripts/snowrecon_inputs.py",
                ".github/workflows/snowrecon-checks.yml",
            }
            for name in paths
        )


def test_added_steep_land_preserves_smaller_pass():
    # Exercise portfolio retention separately from fixed-station grid monotonicity.
    a = dict(
        status="pass",
        lots=[1],
        lot_count=1,
        binding="pass",
        km={"niseko": 10},
        shape="small",
    )
    b = dict(
        a, lots=[1, 2], lot_count=2, shape="expanded", warning="steep terrain review"
    )
    assert s.choose([b, a]) == [a, b]
    assert b["alternative_to"] == a["shape"] and "alternative_to" not in a
    b.update(status="fail", binding="steep contact")
    assert s.choose([b, a]) == [a] and a["status"] == "pass"


def test_pass_precedes_higher_median_with_failed_quartile():
    g = s.sh.box(140, 43, 140.01, 43.01)
    trials = [
        dict(point=[140.005, 43.005], votes=16, median=151, p25=q) for q in (129, 135)
    ]
    trials[0]["median"] = 157
    assert (
        s.select({"g": g}, {"trials": trials}, lambda p: (100, p))["return_status"]
        == "pass"
    )
