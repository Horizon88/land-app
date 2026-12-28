"""Offline checks for Bighorn, Snowy Range and Idaho backup searches."""

from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_wyoming as wy


def test_cadastral_projection():
    for zone, (state, _, _) in wy.ZONES.items():
        _, key, where, order = wy.source(zone)
        assert (key, order) == {"ID": ("PARCEL_ID", "OBJECTID"), "WY": ("parcelnb", "FID")}[state]
        if state == "ID":
            assert "VAL_LAND" not in where
    assert "BIGHORN" in wy.source("Shell")[2]


def test_relief_mask_separates_components():
    class Grid:
        def read(self, band, masked):
            return np.ma.array([[1000.0, 1145.0, np.nan, 1200.0, 1344.0]])

    assert wy.terrain_mask(Grid(), {"floor_m": 1000, "se_m": 0}).tolist() == [
        [True, True, False, False, False]
    ]
    assert not wy.terrain_mask(Grid(), {"floor_m": 1001, "se_m": 5}).any()


@pytest.mark.parametrize(
    "floor,capacity,expected",
    [(True, True, "discretion"), (None, None, "unverified"), (True, False, "fail"), (False, True, "fail")],
)
def test_return_shortfall(floor, capacity, expected):
    row = dict(gates=dict(intermediate=False, floor=floor, capacity=capacity), return_15_25_m=149.125)
    tier, _, note = wy.decide(row, wy.CFG)
    assert tier == expected
    if note:
        assert note["shortfall_m"] == "0.875"


def test_report_rejects_dropped_options(monkeypatch):
    monkeypatch.setattr(wy, "ZONES", {"sample": ("WY", "Test", ())})
    row = dict(rejected={"road": 0, "floor": 0, "return": 0}, evaluated=0, relief_options=1)
    with pytest.raises(ValueError, match="accounting"):
        wy.report({"sample": row})


def test_atlas_geometry_and_privacy():
    with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
        import snowrecon_wyoming_map as atlas

        atlas.check()


@pytest.mark.parametrize("change", ["extra", "foreign_lines", "promote", "corrupt_gate"])
def test_atlas_rejects_invalid_evidence(change, tmp_path):
    import json

    with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
        import snowrecon_wyoming_map as atlas

        for f in atlas.OUT.glob("*.png"):
            (tmp_path / f.name).symlink_to(f)
        data = json.loads((atlas.OUT / "screen.json").read_bytes())
        row = data["rows"][0]
        if change == "extra":
            row["parcels"][0]["properties"] = {"unexpected": True}
        elif change == "foreign_lines":
            row["neighbors"] = [[[0, 0], [1, 1]]]
        elif change == "promote":
            row["tier"] = "pass"
        else:
            row["binding_gate"] = "road"
            row["road_m"] = 0
        (tmp_path / "screen.json").write_text(json.dumps(data))
        with pytest.raises(ValueError):
            atlas.check(tmp_path)
