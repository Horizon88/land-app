"""Offline checks against the sibling evidence only. Do not import or change live tiers."""

from pathlib import Path
import re
import sys
from unittest.mock import patch
import numpy as np
import pytest
import shapely as sh
from shapely.ops import transform
from pyproj import Transformer

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_r2_route_detail as d


@pytest.fixture(scope="module")
def data():
    return d.read(d.OUT)


def test_scope(data):
    assert data["diagnostic"] and data["shadow_only"]
    rows = data["rows"]
    assert len(rows) == len({r["id"] for r in rows}) == 25
    assert [(r["state"], r["parcels"]) for r in rows] == d.selection()
    assert [len(r["parcels"]) for r in rows[:12]] == [1] * 9 + [2, 2, 3]
    assert [r["state"] for r in rows[12:]] == ["ID"] * 8 + ["WA"] * 4 + ["ID"]
    assert data["disk_bytes"]["lowest_observed"] > 4 * 2**30
    assert data["disk_bytes"]["scratch"] < 1.5 * 2**30
    assert not re.search(
        r'"(?:tier|passed|owner[^"]*|address|situs|accountno|mailing[^"]*|registry)"\s*:',
        d.OUT.read_text(),
        re.I,
    )
    assert all(r["shadow_only"] for r in rows)


@pytest.mark.parametrize(
    "vertical,label", [(144.99, "fail"), (145.0, "discretion"), (149.996, "discretion"), (150.0, "pass")]
)
def test_exact_discretion(vertical, label):
    above = dict(vert_above_floor_m=180, ski_ac_above_floor=500)
    result = d.verdict(200, vertical, 100, False, True, above)
    assert result["shadow_verdict"] == label
    if label == "discretion":
        assert result["shortfall"]["value"] == vertical
        assert result["shortfall"]["margin"] == pytest.approx(vertical - 150)
        assert d.verdict(200, vertical, 100, True, True, above)["shadow_verdict"] == "fail"
        assert (
            d.verdict(
                200, vertical, 100, False, True, dict(vert_above_floor_m=None, ski_ac_above_floor=None)
            )["shadow_verdict"]
            == "unverified"
        )


def test_route_constraints_and_evidence(data):
    for r in data["rows"]:
        assert r["source"]["tiles"] and re.fullmatch("[a-f0-9]{64}", r["source"]["sha256"])
        if r["dem"] == "1m":
            assert (
                r["grid_m"] == 3 and r["catalog"]["missing_m2"] == 0 and r["source"]["fallback"] is None
            )
            assert r["lidar_flip"] == r["verdict_changed"]
        else:
            assert (
                r["dem"] == "10m"
                and r["grid_m"] == 10
                and r["source"]["fallback"]
                and r["lidar_flip"] is None
            )
        assert r["verdict_changed"] == (r["shadow_verdict"] != "pass")
        assert r["steep_delta_m"] == r["steep_max_run_m"] - r["baseline_steep_m"]
        assert r["steep_sustained"] == (r["steep_max_run_m"] >= 100)
        assert 0 <= r["pct_35p"] <= 100
        assert isinstance(r["tbar"]["feasible"], bool)
        fwd = Transformer.from_crs(4326, r["epsg"], always_xy=True).transform
        p = transform(fwd, sh.geometry.shape(r["private_geometry"]))
        ret = r["return_line"]
        assert r["return_delta_m"] == (ret["vertical_m"] if ret else 0) - r["baseline_return_m"]
        for name, limit in [("cat", 25), ("tracked", 15), ("return_line", 25)]:
            route = r[name]
            if route is None:
                assert (
                    name == "tracked"
                    or ("transport" if name == "cat" else "intermediate") in r["failed"]
                )
                continue
            points = route["polyline"]
            assert len(route["grade_deg"]) == len(points) - 1
            line = transform(fwd, sh.LineString(points))
            assert p.covers(line)
            assert route["length_m"] == pytest.approx(line.length, abs=1e-5)
            grades = np.array(route["grade_deg"])
            assert max(abs(grades)) == route["max_deg"] <= limit
            lengths = np.linalg.norm(np.diff(line.coords, axis=0), axis=1)
            assert abs(np.dot(lengths, np.tan(np.radians(grades)))) == pytest.approx(
                route["vertical_m"], abs=1e-5
            )
            if name == "return_line":
                assert points[-1] == r["base"] and max(grades) <= -15
            else:
                assert points[0] == r["base"] and points[-1] == r["high"]


def test_max_drop_then_shortest_and_hole():
    z = np.array([0.0, 1.0, 1.2, 2.0, 3.0])
    edges = (
        np.array([0, 1, 2, 3]),
        np.array([1, 3, 3, 4]),
        np.array([3.0, 3.0, 3.0, 3.0]),
        np.array([18.0, 18.0, 15.0, 18.0]),
    )
    assert d.descent(edges, z, np.full_like(z, 18.0), 0) == [4, 3, 1, 0]
    p = sh.box(2, 2, 8, 8).difference(sh.box(4.9, 2.1, 5.1, 7.9))
    grid = d.Affine(1, 0, 0, 0, -1, 10)
    z = np.zeros((10, 10))
    mask = d.geometry_mask([p], z.shape, grid, invert=True)
    edges = d.links(z, mask, p, grid)
    assert not d.ascent(edges, z, 54, 55, 25)


def test_publish_only_writes_route_companion(data, monkeypatch):
    writes = []
    rows = data["rows"]
    by_id = {r["id"]: r for r in rows}
    monkeypatch.setattr(d, "inputs", lambda: [{"snowrecon_id": key} for key in by_id])
    monkeypatch.setattr(d, "guard", lambda: (5 * 2**30, 0))
    monkeypatch.setattr(d, "read", lambda path: 5 * 2**30 if path.name == "before" else by_id[path.stem])
    monkeypatch.setattr(d, "save", lambda path, obj: writes.append((path, obj["rows"])))
    d.publish()
    assert writes == [(d.ROOT / "data/snowrecon_us_r2_route_detail.json", rows)]
