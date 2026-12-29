import json
import sys
import zlib
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from shapely.geometry import box

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_sierra_west as s
    from check_snowrecon_privacy import check_sierra_west
    from snowrecon_inputs import stamped


def read(file):
    return json.loads((s.OUT / file).read_bytes())


def test_bounds_and_overlap():
    with patch.object(s.fiona, "open") as op:
        op.return_value.__enter__.return_value = [
            type(
                "County",
                (),
                dict(properties={"GEOID": code}, geometry=box(-121, 37, -119, 40).__geo_interface__),
            )
            for code in s.COUNTIES
        ]
        clip = s.land()
    for b in list(s.t.WINDOWS.values()) + [b for _, b in s.carson.WINDOWS.values()]:
        assert clip.intersection(box(*b)).area == 0
    assert clip.bounds == (-120.8, 38.0, -119.8, 39.1)


def test_fits_masks_and_counts():
    fits = read("fits.json")["rows"]
    masks = read("mask.json")["parts"]
    report = read("report.json")
    assert len(fits) == 12
    assert [r["cell"] for r in fits if r["floor_m"] is not None] == read("plan.json")["cells"]
    assert {(r["cell"], k) for r in fits if r["floor_m"] is not None for k in r["tiles"]} == {
        (m["cell"], m["key"].split("-")[1]) for m in masks
    }
    for m in masks:
        raw = zlib.decompress((s.OUT / "masks" / (m["key"] + ".bin")).read_bytes())
        assert np.unpackbits(np.frombuffer(raw, dtype=np.uint8)).sum() == m["query_cells"] <= m["high"]
    assert sum(sum(w["batches"]) for w in report["windows"].values()) == report["totals"]["records"] == 15
    assert report["screened"] + report["totals"]["duplicates"] == 15
    assert report["passes"] == report["distinct_pass_sites"] == 0
    assert len(report["evidence"]) == report["totals"]["binding_floor"] == 2
    for row in report["evidence"]:
        assert row["vert_above_snowline_m"] < s.us.screening_relief_m()
        assert row["tier"] == "fail"
    for entry in report["disk"]:
        assert entry["free_bytes"] >= 5 * s.GIB and entry["scratch_bytes"] <= 2 * s.GIB


def test_closed_fields():
    assert s.FIELDS == "PARCEL_APN,FIPS_CODE,COUNTYNAME"
    with pytest.raises(ValueError):
        s.check_feature({"properties": {**dict.fromkeys(s.FIELDS.split(",")), "extra": None}})
    check_sierra_west(s.OUT)
    assert read("plots.json") == stamped(s.PRODUCT, dict(rows=[]))


def test_connected_groups():
    lots = {("06003", str(i)): box(i * 30, 0, (i + 1) * 30, 20) for i in range(6)}
    lots["06003", "short"] = box(180, 0, 190, 19)
    groups = list(s.groups(lots))
    assert len(groups) == len(set(groups))
    assert max(map(len, groups)) == 5
    assert all(("06003", "short") not in g for g in groups if len(g) > 1)
    del lots["06003", "2"]
    assert not any(("06003", "1") in g and ("06003", "3") in g for g in s.groups(lots))
