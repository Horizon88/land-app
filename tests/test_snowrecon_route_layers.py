"""The field can examine more alignments but cannot promote a lift."""

import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pytest
import shapely as sh
from affine import Affine

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
with patch.object(sys, "path", [str(SCRIPTS), *sys.path]):
    import snowrecon_route_layers as routes
    import snowrecon_tbar as lift
    import snowrecon_inputs as inputs


@pytest.mark.parametrize("cross", [0, 20])
def test_full_field_preserves_default_and_legacy_diagnosis(cross):
    def height(a):
        return a @ np.tan(np.radians([16, cross]))

    g = sh.box(0, 0, 800, 100)
    old = lift.search(g, height)
    _, legacy = lift.search(g, height, diagnose=True)
    result, details = lift.search(g, height, diagnose="pairs")
    pairs = details.pop("pairs")
    assert len(pairs) > 512 and details == legacy
    if cross:
        assert old is result is None
    else:
        assert old[0] == result[0]
        for i in (1, 2):
            assert old[i].tobytes() == result[i].tobytes()
        _, a, b, _ = next(p for p in pairs if p[-1] is None)
        np.testing.assert_array_equal(result[1], [a, b])
    assert len({p[0] for p in pairs}) > 1


def test_patch_relief_is_not_downhill_run():
    # A saddle separates a high and a low point in the same connected mask.
    z = np.array([[8.0, 3.0, 6.0, 1.0]])
    path = routes.descent(z, np.ones_like(z, bool), Affine.identity())
    assert np.ptp(z) == 7 and np.ptp(path[:, 2]) == 5


def test_pitch_boundaries_and_chainage():
    assert [routes.pitch_class(a) for a in [0, 8, 15, 25, 35, 36]] == [0, 1, 2, 3, 3, 4]
    path = np.array([[0, 0, 10], [6, 0, 8], [6, 6, 6], [6, 16, 5.0]])
    features = []
    result = routes.strips(path, "graded", 4326, features)
    assert [f["properties"]["length"] for f in features] == [10, 10, 2]
    assert len(features[0]["geometry"]["coordinates"]) == 3
    assert result["vertical"] == 5 and result["longest"] == 3.33


def test_site_inventory_and_stamps():
    report = json.loads(routes.SUMMARY.read_bytes())
    assert report["_inputs"] == routes.stamps()
    rows = report["sites"]
    assert set(rows) == {
        r["id"]
        for r in inputs.cached_payload(inputs.FLOOR_CURRENCY)["sites"]
        if r["G02-22"]["verdict"] == "pass"
    }
    assert {key for key, v in rows.items() if v["lift"]["reason"] is None} == {"HB-026", "HB-029"}
    for pid, site in rows.items():
        geom = json.loads((routes.FOLDER / (pid + ".geojson")).read_bytes())
        paths = site["routes"]
        assert abs(paths["m0_m"] - paths["return_15_25_m"]) <= 0.5
        assert {f["properties"]["layer"] for f in geom["features"]} == {
            "returnPitch",
            "liftFit",
            "liftGap",
        }
        assert (
            len([f for f in geom["features"] if f["properties"].get("kind") == "bottom"])
            == site["lift"]["bottoms"]
        )
    lift33 = rows["HB-033"]["lift"]
    assert lift33["reason"] == "clearance" and lift33["pitch_margin"] > 0
    assert not lift33["gap"]["lots"] and lift33["gap"]["area_m2"] == lift33["gap"]["unmapped_m2"] > 0


def test_existing_lift_publication():
    from scripts.snowrecon_shard import encode

    rows = inputs.cached_payload(lift.PRODUCT)
    name = "docs/snowrecon_tbar.json"
    assert encode(inputs.stamped(name, rows)) == (inputs.ROOT / name).read_bytes()
