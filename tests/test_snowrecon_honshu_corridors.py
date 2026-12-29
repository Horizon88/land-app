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
        ((150, None, 140), "unverified"),
        ((147, 72, 140), "fail"),
    ],
)
def test_vertical_cutoffs(values, tier):
    pending = corridors.vertical_tier(*values)
    assert pending["tier"] == ("fail" if tier == "fail" else "unverified")
    result = corridors.vertical_tier(*values, snow="pass", capacity_verified=True)
    assert result["tier"] == tier
    assert pending["snow_status"] == "unverified"
    if tier == "discretion":
        assert "included by discretion" in result["label"]
        assert result["shortfall_m"] is not None
    assert corridors.vertical_tier(*values, other=False)["tier"] == "fail"
    for kwargs in (
        dict(capacity_verified=True, snow="fail"),
        dict(snow="pass"),
        dict(provisional=True, snow="pass", capacity_verified=True),
    ):
        assert corridors.vertical_tier(*values, **kwargs)["tier"] == pending["tier"]


def test_exact_shortfall_and_margin():
    r = corridors.vertical_tier(160, 147.31, 142, snow="pass", capacity_verified=True)
    assert r["label"] == "return 147.31 m - 2.69 m under 150 m, included by discretion"
    assert r["shortfall_m"] == "2.69" and r["snow_status"] == "pass"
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


def example(**changes):
    row = dict(
        code="15225",
        snow_g02_22_cm=170,
        snow_v2="pass",
        capacity_verified=True,
        dem="DEM1A",
        provisional_dem=False,
        lane="strict",
        p1=True,
        p2=True,
        registry={"status": "cleared"},
        relief_m=150,
        robustness=dict(median_m=150, p25_m=140, max_steep_m=99, passed=True),
        gates={f"G{i}": True for i in range(9)},
    )
    row.update(changes)
    return row


@pytest.mark.parametrize(
    "changes",
    [
        {"snow_g02_22_cm": 150},
        {"snow_g02_22_cm": None},
        {"snow_v2": "marginal"},
        {"capacity_verified": None},
        {"p1": False},
        {"p2": None},
        {"lane": "base+ski-through"},
        {"dem": "DEM5A"},
        {"registry": {"status": "hold"}},
    ],
)
@pytest.mark.parametrize("relief", [150, 147])
def test_unverified_evidence(changes, relief):
    r = example(relief_m=relief, **changes)
    r["gates"]["G4"] = relief >= 150
    corridors.adjudicate(r)
    assert r["tier"] == "unverified" and len(corridors.packet([r]).splitlines()) == 1
    if changes.get("snow_g02_22_cm") == 150:
        assert r["gates"]["G7"] is False
    if relief < 150:
        assert r["shortfall_m"] == "3" and r["label"] == "relief 147.00 m - 3.00 m under 150 m"


def test_adjudicate_requires_every_gate():
    r = example()
    corridors.adjudicate(r)
    assert r["tier"] == "pass"
    r["gates"]["G6"] = False
    r["robustness"]["p25_m"] = 137.00999999999996
    corridors.adjudicate(r)
    assert r["tier"] == "discretion"
    assert r["label"] == "p25 137.01 m - 2.99 m under 140 m, included by discretion"
    assert r["shortfall_m"] == "2.99000000000004"
    for i in (0, 1, 2, 3, 4, 5, 6, 8):
        test = example()
        test["gates"][f"G{i}"] = None
        corridors.adjudicate(test)
        assert test["tier"] == "unverified"
    r["gates"]["G5"] = False
    corridors.adjudicate(r)
    assert r["tier"] == "fail" and r["first_stop"] == "steep"


def test_row_allowlist():
    r = dict.fromkeys(corridors.ROW_FIELDS)
    r.update(example(registry={"status": "hold"}))
    r["parcels"] = [
        dict(所在="test", 地番="1", through=False, area_m2=1000, geometry=dict(type="Polygon", coordinates=[]))
    ]
    r["key"] = corridors.belt.fingerprint(r["code"], r["parcels"])
    corridors.adjudicate(r)
    corridors.check_row(r, {r["code"]})
    for change in (dict(owner=None), dict(tier="verified"), dict(key="bad")):
        with pytest.raises(ValueError):
            corridors.check_row(dict(r, **change), {r["code"]})
    r["parcels"][0]["owner"] = None
    with pytest.raises(ValueError):
        corridors.check_row(r, {r["code"]})


def test_beam_keeps_alternate_parents_and_limits_width():
    adj = {0: set(range(1, 11)), 11: set()}
    adj.update({i: {0, 11} for i in range(1, 11)})
    found = corridors.beam_paths([0], adj, [True] * 12, [1] * 12, lambda path: path[-1] == 11)
    assert found == [(0, i, 11) for i in range(1, 9)]
    assert corridors.beam_paths([0], adj, [True] * 12, [1] * 12, lambda path: path == (0, 2, 11)) == [
        (0, 2, 11)
    ]
