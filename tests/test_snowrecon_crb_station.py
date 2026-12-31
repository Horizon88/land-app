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
    assert d["failed"] == ["HB-035"]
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
