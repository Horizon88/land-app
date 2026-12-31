"""Offline checks for the western index audit."""

import json
import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_lidar69 as a
    from check_snowrecon_story import safe

DATA = a.read(a.OUT / "index.json")
SITES = DATA["sites"]


def test_only_indexes_and_disk(monkeypatch, tmp_path):
    monkeypatch.setattr(a, "W", tmp_path, raising=False)
    with patch.object(a.requests, "request") as fetch:
        with pytest.raises(ValueError):
            a.get("tile", a.e.S3 + "resources.tif")
        fetch.assert_not_called()
    m = DATA["meter"]
    assert m["bytes"] == sum(l["bytes"] for l in m["log"]) < 2**31
    assert m["minimum_free"] == min(l["free"] for l in m["log"]) >= 5 * 2**30
    assert sum(l["key"] == "wa" for l in m["log"]) == 1
    assert all(
        re.fullmatch(
            r"(wa|aws|ak|ept|projects|hits|homer_2019_(hydro_)?dtm|((route|half)-)?\d+-(lpc|dem|tile|mt)(-(0|1|retry))?)",
            l["key"],
        )
        for l in m["log"]
    )


def test_scope_and_privacy():
    assert [v["id"] for v in SITES] == a.IDS and len(set(a.IDS)) == 13
    assert "ASM-MT-25DD0E4B1540D163" not in a.IDS
    safe(DATA)
    assert not re.search(
        r'"[^"]*(?:owner|address|street|mailing|taxpayer|registry|parcel_name|tier|claim|score|assessment|pass|lead|account)[^"]*"\s*:',
        json.dumps(DATA),
        re.IGNORECASE,
    )
    assert all(len(v["travel_km"]) == 7 for v in SITES + DATA["utah"]["sites"])


def test_own_footprints():
    rows = a.rows()
    for i, v in enumerate(SITES):
        p, crs, b = a.footprint(rows[v["id"]])
        assert list(b) == v["footprint_query"]
        assert a.mask_counter(p, crs)[0] == v["required"]
        c = a.sh.geometry.shape(rows[v["id"]]["geometry"]).centroid
        assert [c.x, c.y] == v["fit"]["centroid"]
        if i == 12:
            assert a.fit(rows[v["id"]], True) == v["fit"]
            assert v["fit"]["floor_m"] is None and not any(
                t["lidar"] for t in v["state"]
            )
        else:
            assert v["fit"]["n"] >= 6 and v["fit"]["r2"] >= 0.4
            assert v["route_checks"] == {"dem": "checked", "lpc": "checked"}


def test_closure_and_gates():
    assert a.coverage_gate(99, 100) and not a.coverage_gate(989, 1000)
    assert not a.coverage_gate(0, 0)
    for v in SITES:
        audit = v["lidar_recheck"]
        assert (
            audit["status"] == "no_new_product"
            and audit["date"] == v["closed"] == "2026-12-31"
        )
        groups = v["dem"] + v["lpc"]
        assert (
            max((j["published"] for g in groups for j in g["products"]), default=None)
            == v["newest_publication"]
        )
        for g in groups:
            assert not g["after_closure"]
            assert g["coverage_pct"] == 100 * g["coverage_cells"] / v["required"]
            assert g["at_least_99"] == a.coverage_gate(
                g["coverage_cells"], v["required"]
            )
        assert all(
            g["previously_indexed"] or g["coverage_cells"] == 0 for g in v["dem"]
        )
        a.check_disposition(v)
    assert DATA["controls"] == a.prior_controls()
    assert not any(v["accepted"] for v in DATA["controls"].values())
    controls = a.evidence("rank_mt61/deerlodge")["msl"]["projects"]["POWELL"][
        "controls"
    ]
    assert not a.two_controls([controls[0]] * 2)
    assert SITES[9]["prior"]["missing"] == 14


def test_backup():
    u = DATA["utah"]
    assert u["sha"] == "b9b95575b187de49da99604a61e1e814f9c156b5"
    assert len(u["sites"]) == len({x["rank"] for x in u["sites"]}) == 25
    for r in u["sites"]:
        assert 560 < r["rank"] <= u["last_rank"] and "UT" in r["id"].split("-")
        assert (r["floor_m"] is not None) == (r["n"] >= 6 and r["r2"] >= 0.4)
    assert [x["rank"] for x in u["sites"] if x["floor_m"] is None] == [591]
    assert u["sites"][0]["r2"] == 0.39002026540032825
