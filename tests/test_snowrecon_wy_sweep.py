import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

import numpy as np
import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_wy_sweep as sweep
    from check_snowrecon_privacy import check_us_metrics


def load(path):
    return json.loads(path.read_bytes())


def test_grid():
    rows = load(sweep.OUT / "fits.json")["rows"]
    assert len(rows) == 221 and len(sweep.selected(sweep.WY)) == 63
    assert [(r["lat"], r["lon"]) for r in rows] == sweep.WY.grid
    by_center = {(r["lat"], r["lon"]): r for r in rows}
    for center, expected in {
        (43.24, -111): (1981, 41),
        (43.88, -111): (1850, 77),
        (44.2, -111): (1907, 76),
        (42.92, -111): (2155, 56),
        (41.64, -111): (2229, 39),
        (44.84, -109.8): (2249, 33),
        (44.84, -110.2): (2280, 38),
        (44.84, -109.4): (2263, 45),
    }.items():
        assert tuple(round(by_center[center][k]) for k in ("floor_m", "se_m")) == expected
    assert len(sweep.ID.counties) == 10
    assert not set(sweep.ID.counties).intersection({"Boise", "Valley", "Washington", "Clearwater", "Latah"})


@pytest.mark.parametrize(
    "config,fields",
    [
        (sweep.WY, "parcelnb,jurisdicti,landgrossa,taxyear"),
        (sweep.ID, "PARCEL_ID,County,FIPS,ASR_ACRES,PUBLIC_STD,ASR_CATS"),
        (sweep.MT, "PARCELID,COUNTYCD,GISAcres,PropType,ForestAcres,GrazingAcres"),
    ],
)
def test_allowlist_and_batch_parity(tmp_path, monkeypatch, config, fields):
    monkeypatch.setattr(sweep.State, "work", property(lambda self: tmp_path))
    path = tmp_path / "0.json"
    mask = load(sweep.OUT / "report.json")["cells"][0]
    sweep.mt.save(path, mask)
    np.savez(path.with_suffix(".npz"), candidate=np.array([[True, False], [False, False]]))
    results = []

    def query(s, params):
        assert s == config
        if "objectIds" in params:
            assert params["outFields"] == fields and params["objectIds"] == "1"
            return {"features": results}
        assert "outFields" not in params and params["geometryType"] == "esriGeometryPolygon"
        assert len(json.loads(params["geometry"])["rings"]) == 1
        return {"count": 1} if "returnCountOnly" in params else {"objectIds": [1]}

    monkeypatch.setattr(sweep, "query", query)
    with pytest.raises(ValueError):
        sweep.acquire(config, path)
    results.append(dict(properties=dict.fromkeys(fields.split(",")), geometry=None))
    sweep.acquire(config, path)
    assert load(tmp_path / (config.prefix + "-0.json"))["counts"] == [1]


def test_published_sweep():
    sweep.check_privacy(sweep.OUT, check_us_metrics)
    rows = load(sweep.OUT / "index.json")["rows"]
    sweep.check_geometry(rows)
    for s in (sweep.WY, sweep.ID):
        report = load(s.folder / "report.json")
        old = sweep.existing(s)
        for row in rows:
            if not row["zone"].startswith(s.code + "-"):
                continue
            for pid in row["parcel"].split("+"):
                assert pid not in old and (s != sweep.WY or pid[:12] not in old)
            if row["tier"] == "discretion":
                assert not row["passed"]
                g = row["calibration"]["shortfall"]
                assert -sweep.us.CFG["discretion_margin_m"] <= g["margin"] < 0
                assert row["calibration"]["floor_m"] is not None
        for c in report["cells"]:
            assert c["records"] == c["prior"] + c["new_ids"]
            assert c["screened"] == sum(c[k] for k in ("public", "private", "tribal", "ambiguous"))
            assert c["singles"] + c["assemblies"] == sum(
                c[k] for k in ("road_reject", "relief_reject", "invalid", "routed")
            )
            assert c["routed"] == sum(c[k] for k in sweep.swan.TIERS)
            assert sum(v for k, v in c.items() if k.startswith("binding_")) == c["routed"] - c["passes"]
            if not c["query_cells"]:
                assert c["records"] == 0
    for path in sweep.OUT.rglob("*.json"):
        assert not re.search(
            "ownername|mailaddres|mailcity|mailstate|mailzipcod|locationad|legal|actualvalu|assessedva|DEFAULTTAX",
            path.read_text(),
            re.I,
        )


def test_idaho_publication_recheck():
    report = load(sweep.ID.folder / "report.json")
    previous = sweep.existing(sweep.ID)
    for pid in ("RP06N43E227800", "RP06N43E270050"):
        assert "id-sweep" in previous[pid]
        assert "id-sweep" in report["also_in"][pid]
    totals = report["totals"]
    assert totals["prior"] == len(report["also_in"])
    assert totals["new_ids"] + totals["prior"] == totals["records"]
    assert totals["prior_after_screen"] <= totals["prior"]
