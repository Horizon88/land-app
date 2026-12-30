"""Offline acceptance checks for the Idaho county forest-edge replay."""

import gzip
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_fs_edge_id_counties as c

report = c.read(c.INFO / "report.json")
entries = json.loads(gzip.decompress((c.INFO / "ledger.json.gz").read_bytes()))
rows = [r for a in entries for r in a["layouts"]]
cards = c.read(c.OUT / "id-counties.json")["rows"]


def test_shared_inputs_and_sweet_grass():
    assert (
        hashlib.sha256(Path(c.e.__file__).read_bytes()).hexdigest()
        == report["module_sha256"]
        == "b89635fc58b30d7a24630be490312c381ab89df736a0ac436c22e89d17c836b4"
    )
    assert (
        hashlib.sha256((c.OUT / "id.json").read_bytes()).hexdigest()
        == "2ae51e8a556bcaa97acd9f0d5ea9f5d4e9607f18bc3d54bf504b6ac2e0f8e895"
    )
    assert set(c.e.benchmark()) == set(report["benchmark"]) == c.e.rules.TRIO
    assert [a["fit"] for a in entries] == c.fits() and len(entries) == 32


@pytest.mark.parametrize("name", sorted(c.SERVICES))
def test_adapter_fields_and_memory_only_comparison(name, monkeypatch):
    allow = c.SERVICES[name][1].split(",")
    if name in c.COMPARE:
        allow += c.COMPARE[name].split(",")

    def request(county, **kw):
        assert county == name and kw["outFields"] == ",".join(allow)
        attrs = {k: "Synthetic comparison sentinel" for k in allow}
        attrs[allow[0]] = "12345678"
        return {"features": [{"properties": attrs, "geometry": None}]}

    monkeypatch.setattr(c, "original", request)
    ((row, token),) = c.parcel(name, [1])
    assert "sentinel" not in json.dumps(row)
    if name in c.COMPARE:
        assert "sentinel" in str(token)
    with pytest.raises(ValueError):
        c.call(name, outFields="*")


def test_complete_accounting():
    assert report["states"]["id"]["totals"] == json.loads(
        json.dumps(c.e.stats(entries))
    )
    assert len(report["cell_status"]) == 32
    for entry in entries:
        cell = entry["fit"]["cell"]
        queries = [v for v in report["county_queries"] if v["cell"] == cell]
        assert queries and entry["parity"]
        assert sum(v["records"] for v in queries) == len(entry["parcels"])
        assert report["cell_status"][str(cell)] in {q["status"] for q in queries}
        for q in queries:
            assert q["url"].startswith("https://")
            if q["status"] == "screened":
                assert q["outFields"] == c.fields(q["county"])
                assert q["batches"] and all(
                    b["count"] == b["unique"] for b in q["batches"]
                )
            else:
                assert q["status"] in ("restricted", "no_open_layer", "adapter_failed")
        roots = {k for b in entry["blocks"] for k in b["roots"]}
        assert roots == {
            r["county"] + ":" + r["pid"]
            for r in entry["parcels"]
            if r["outcome"] == "high_corner"
        }
        for b in entry["blocks"]:
            assert b["outcome"] and b["truncated_acres"] == 0
        for r in entry["parcels"]:
            assert r["outcome"] and set(r) <= {
                "county",
                "pid",
                "max_z",
                "contact_m",
                "basis",
                "acres",
                "outcome",
                "threshold_m",
                "overlap",
                "area_m2",
            }
            if r.get("overlap", {}).get("status") == "strip":
                assert r["overlap"]["max_depth_m"] <= 5


def test_lidar_and_claims():
    assert report["lidar"]["used"] <= report["lidar"]["limit"] == 2**31
    assert report["lidar"]["low"] >= 5 * 2**30
    checked = {k for d in report["sources"].values() for k in d["layouts"]}
    assert checked == {
        r["snowrecon_id"]
        for r in rows
        if not r["known_lots"]
        and r["tier_10m"] in ("pass", "discretion", "steep_review")
    }
    claims = c.read(c.shared.CLAIMS)
    prior = {
        k for key, v in claims.items() if v["lane"] != c.LANE for k in key.split("+")
    }
    measured = [
        k for key, v in claims.items() if v["lane"] == c.LANE for k in key.split("+")
    ]
    assert not prior.intersection(measured) and len(set(measured)) == len(measured)
    assert set(measured) == {
        lot.split(":")[1]
        for r in rows
        if r["snowrecon_id"] in checked and r["tier"] != "pending_lidar"
        for lot in r["lots"]
    }
    for r in rows:
        assert bool(r["known_lots"]) == (r["tier"] == "known_site_variant")
        if r["tier"] == "pending_lidar":
            assert r["missing_cells"] > 0
        if r["tier"] in ("pass", "steep_review", "discretion"):
            assert r["snowrecon_id"] in checked and r["lidar_class"] in (
                "confirmed",
                "weakened",
                "confirmed_with_steep_review",
                "no_lidar",
            )
            if r["check"]["steep_review"]:
                assert (
                    r["tier"] != "pass"
                    and r["cat_hits"] == r["return_hits"] == 0
                    and r["check"]["penalty_points"] > 0
                )
            if r["tier"] == "discretion":
                assert (
                    -5 <= r["shortfall"]["margin"] < 0
                    and sum(g["pass"] is False for g in r["gates"].values()) == 1
                )


def test_cards_and_privacy():
    assert Counter(r["tier"] for r in cards) == {
        "steep_review": 2,
        "discretion": 1,
        "near": 6,
        "pending_lidar": 1,
    }
    ids = {r["snowrecon_id"] for r in cards}
    assert (
        ids
        == set(report["states"]["id"]["totals"]["new_sites"])
        == {r["id"] for r in c.read(c.INFO / "handoff_dd.json")["sites"]}
    )
    access = c.read(c.INFO / "access.json")["plots"]
    assert ids == set(access)
    seen = set()
    for r in cards:
        assert not r["known_lots"] and not seen.intersection(r["lots"])
        seen.update(r["lots"])
        assert len(access[r["snowrecon_id"]]) == 22
        assert (
            r["block_basis"] and len(r["lots"]) <= 5 and r["cat_line"] and r["descent"]
        )
        if r["tier"] == "discretion":
            assert (
                r["return_m"] == 149.01953125
                and r["shortfall"]["margin"] == -0.98046875
            )
    for record in [
        entries,
        cards,
        report,
        c.read(c.INFO / "handoff_dd.json"),
        c.read(c.INFO / "access.json"),
    ]:
        raw = json.dumps(record).lower()
        for key in (
            "owner1",
            "owner2",
            "owner_1",
            "owner_full",
            "displaynam",
            "address",
            "situs",
            "mailing",
            "owner",
            "properties",
        ):
            assert '"' + key + '":' not in raw
        assert "synthetic comparison sentinel" not in raw
