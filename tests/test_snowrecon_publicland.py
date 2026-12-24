"""Metric fixtures only. No private scans, registries or network required."""
from types import SimpleNamespace
from unittest.mock import Mock

import pyogrio
import pytest
import shapely as sh

from scripts import snowrecon_publicland as land
from scripts import snowrecon_west as west
from scripts.check_snowrecon_privacy import check_public

PLOT = sh.box(0, 0, 300, 300)
FOREST = ("USFS", "Boise National Forest", sh.box(300, 0, 600, 300))


def test_forest_boundary_uses_model():
    result = land.measure(PLOT, [FOREST, FOREST])
    assert result["edge_m"] == 300
    assert result["track"] == "private-base+usfs-sup"
    model = SimpleNamespace(land=Mock(return_value=(None, object(), [], [])))
    assert west.federal_term(model, "fixture", result) is model.land.return_value[1]
    model.land.assert_called_once_with("fixture", {"fs_rec_edge_m": 0}, False)


@pytest.mark.parametrize("code", ["WA", "IRA"])
def test_restricted_only(code):
    result = land.measure(PLOT, [FOREST, (code, None, FOREST[2])])
    assert result["track"] == "private-base+blocked"
    assert result["shared_m"] == 300 and result["edge_m"] == 0
    assert west.federal_term(None, "fixture", result) == 0


def test_cutoff_gap_and_overlapping_land():
    for x in [299, 301]:
        result = land.measure(PLOT, [("BLM", None, sh.box(x, 0, 600, 300))])
        assert result["track"] == "private-only"
    for cut, label in [(100, "private-base+usfs-sup"), (101, "private-only")]:
        result = land.measure(PLOT, [FOREST, ("IRA", None, sh.box(300, 0, 600, cut))])
        assert result["track"] == label
        assert result["edge_m"] == 300 - cut
    assert land.measure(PLOT, [])["fee_m"] is None


def test_missing_designation_layer(tmp_path):
    import numpy as np
    pyogrio.raw.write(tmp_path / "PADUS4_0_ID.gpkg", sh.to_wkb([PLOT, FOREST[2]]),
                      [np.array(["USFS", "BLM"]), np.array(["", ""])],
                      ["Own_Name", "Unit_Nm"], layer="Fee", geometry_type="Polygon",
                      crs="EPSG:32611", driver="GPKG")
    rows = [{"area": "McCall", "snowrecon_id": "ORID-001"}]
    data = land.screen(tmp_path, rows, {"ORID-001": PLOT})
    evidence = data["plots"]["ORID-001"]
    assert evidence is None
    assert west.public_fields(evidence) == {"track": None, "public_land": None}
    assert west.federal_term(None, "fixture", evidence) == 0


def test_unknown_public_attribute_rejected():
    entry = land.measure(PLOT, [FOREST])
    data = dict(version="4.0", sha256={}, plots={"ORID-001": entry})
    check_public(data)
    entry["unlisted"] = True
    with pytest.raises(ValueError, match="PAD-US fields"):
        check_public(data)
