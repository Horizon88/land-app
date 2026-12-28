from collections import Counter
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_honshu_corridors as corridors


@pytest.mark.parametrize(
    "values,tier",
    [
        ((145.0, 150, 140), "discretion"),
        ((144.99, 150, 140), "fail"),
        ((150.0, 150.0, 140.0), "pass"),
        ((150, 147, 140), "discretion"),
        ((147, 147, 140), "fail"),
        ((150, 147, 137), "fail"),
        ((150, 150, 135), "discretion"),
        ((150, 150, 134.999), "fail"),
        ((150, None, 140), "fail"),
        ((147, 78, 140), "fail"),
    ],
)
def test_vertical_cutoffs(values, tier):
    result = corridors.vertical_tier(*values)
    assert result["tier"] == tier
    assert result["snow_status"] == "unverified"
    if tier == "discretion":
        assert "included by discretion" in result["label"]
        assert result["shortfall_m"] is not None
    for kwargs in (dict(other=False), dict(snow="fail"), dict(provisional=True)):
        assert corridors.vertical_tier(*values, **kwargs)["tier"] == "fail"


def test_exact_shortfall_and_margin():
    r = corridors.vertical_tier(160, 147.31, 142)
    assert r["label"] == "return 147.31 m - 2.69 m under 150 m, included by discretion"
    assert r["shortfall_m"] == "2.69" and r["snow_status"] == "unverified"
    assert corridors.DISCRETION_MARGIN_M == 5
    gates = Path("scripts/snowrecon_us_gates.json")
    if gates.exists() and "discretion_margin_m" in corridors.read(gates):
        assert corridors.read(gates)["discretion_margin_m"] == corridors.DISCRETION_MARGIN_M


def test_edges_and_seams():
    # A component can cross tile 255/256 but cannot cross diagonals or wrap rows.
    x = np.array([255, 256, 257, 258, 259, 255])
    y = np.array([1, 1, 1, 2, 2, 3])
    z = np.array([0, 80, 145, 300, 305, 10])
    found = list(corridors.components(x, y, z))
    assert len(found) == 1 and set(found[0]) == {0, 1, 2}
    z[2] = 144
    assert list(corridors.components(x, y, z)) == []


def test_low_point_lot_and_eight_lot_limit(monkeypatch):
    grid = np.zeros((256, 256))
    monkeypatch.setattr(corridors, "screen_tile", lambda x, y: grid)
    for n in (8, 9):
        coords = [(138 + 0.002 * i, 37.0) for i in range(n)]
        gs = [sh.box(138 + 0.002 * (i - 0.5), 36.999, 138 + 0.002 * (i + 0.5), 37.001) for i in range(n)]
        grid.fill(0)
        grid[0, n - 1] = 145
        pixels = np.array([[i, 0] for i in range(n)])
        points = sh.points(coords)
        ids, reason = corridors.cover_ids(points, pixels, coords[0], sh.STRtree(gs))
        if n == 8:
            assert ids == list(range(n)) and not reason
        else:
            assert ids is None and reason == "no_connected_cover"
        assert corridors.cover_ids(points, pixels, coords[0], sh.STRtree(gs[1:]))[1] == "no_low_lot"


def test_public_funnel_and_privacy():
    data = corridors.batch.inputs.cached_payload(str(corridors.OUT))
    corridors.check(data)
    assert len(data["towns"]) == 28
    assert data["corridors"] == sorted(data["corridors"], key=corridors.rank)
    assert sum(t["corridors"] for t in data["towns"].values()) == len(data["corridors"])
    assert all(t["unmeasured"] == 0 for t in data["towns"].values())
    assert not data["snowbelt_replay"]
    assert all(r["registry"] == {"status": "hold"} for r in data["rows"])
    assert Counter(r["first_stop"] for r in data["corridors"]) == Counter(
        no_low_lot=392, no_high_lot=9, base_size=9, no_connected_cover=26, farm=3, national=3, protected_base=1
    )
    next(c for c in data["corridors"] if c["covered"])["lot_cover"][0]["owner"] = None
    with pytest.raises(ValueError):
        corridors.check(data)
