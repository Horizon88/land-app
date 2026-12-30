"""Offline evidence replay, with optional live in-memory leak check."""

import json, os, sys
from pathlib import Path
from unittest.mock import patch
import pytest
import shapely as sh
from shapely.ops import transform

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_dd_new_leads as dd

sites = dd.sites()
index = dd.read(dd.OUT / "new-leads.json")
cards = dd.read(dd.DISPLAY)
records = {r["id"]: dd.read(dd.OUT / (r["id"] + ".json")) for r in sites}


def test_scope():
    assert list(records) == list(cards) == [r["id"] for r in index["rows"]]
    assert [r["state"] for r in sites] == ["ID", "UT", "ID", "WA", "WA", "WA", "MT", "MT"]
    assert (
        index["dem_bytes"] == 0
        and index["free_bytes"] > 5 * 2**30
        and index["scratch_bytes"] < 300 * 2**20
    )
    for r in sites:
        x = records[r["id"]]
        assert cards[x["id"]]["lines"] == dd.card(x)
        assert x["owner_type"].get("value", x["owner_type"].get("result")) in dd.west.TYPES
        if r["state"] in ["WA", "UT"]:
            assert x["owner_type"]["value"] == "unknown" and x["owner_type"]["owners_count"] is None
        if r["state"] == "UT":
            assert x["owner_type"]["class_field"] == "OWN_TYPE"
        if r["state"] == "MT":
            assert x["copied_from"] == dd.MT
            assert x["lidar"] == "confirmed"
        else:
            assert x["lidar"] == r["lidar_class"]
            assert x["steep_review"] == (r["tier"] == "steep terrain review")
            if x["steep_review"]:
                assert "sustained >35°" in x["summary"]["line"]
            if x["winter_access"]["value"] == "partly_plowed":
                path = x["winter_access"]["path"]
                assert path["destination"] == "winter route"
                assert any(s["source"] for s in path["segments"])
        for item in dd.ITEMS + ["easement_pct"]:
            v = x[item]
            assert v["checked_on"] and v["status"] in ("checked", "not_checked")
            if v["status"] == "not_checked":
                assert v["reason"]
            else:
                for source in v.get("sources", [v]):
                    assert source["url"] and source["query"]
        assert x["sale_status"].get("value", x["sale_status"].get("result")) == "no_listing_found"


def test_coverage_union():
    for r in sites:
        x = records[r["id"]]
        p, fwd, _ = dd.frame(r)
        layers = x["polygons"]
        assert all(a["source"]["status"] == "checked" for a in layers)
        cuts = [transform(fwd, sh.geometry.shape(v["geometry"])) for a in layers for v in a["features"]]
        pct = x["easement_pct"]["value"]
        assert 0 <= pct <= 100
        assert pct == pytest.approx(100 * sh.union_all(cuts).intersection(p).area / p.area)
    assert records["ASM-MT-BC680900DA48F490"]["easement_pct"]["value"] > 99


def test_privacy_and_no_decisions():
    def walk(v):
        if isinstance(v, dict):
            assert not {
                "owner",
                "ownername",
                "mailing",
                "situs",
                "address",
                "tier",
                "passed",
                "gates",
                "score",
            } & {k.lower() for k in v}
            for val in v.values():
                walk(val)
        if isinstance(v, list):
            for val in v:
                walk(val)

    walk([index, records, cards])
    assert "not for sale" not in json.dumps([index, records, cards]).lower()
    with pytest.raises(ValueError, match="private value"):
        dd.west.privacy({"Shoshone"}, records)


@pytest.mark.skipif(not os.getenv("DD_NEW_LIVE"), reason="live cadastral checks on rebuild")
def test_live_privacy():
    names = set()
    for r in sites[:6]:
        result = dd.ownership(r, names)
        assert result["value"] == records[r["id"]]["owner_type"]["value"]
    assert names
    dd.west.privacy(names, [records, index, cards])


def test_no_changes_to_covered_decisions():
    # The pinned input is available in the builder's checkout. Shallow CI can
    # still check the dossier against the published row and DD-MT status index.
    mt_index = {x["id"]: x["items"] for x in dd.read(dd.OUT / "index.json")["rows"]}
    for r in sites:
        data = records[r["id"]]
        if r["state"] == "MT":
            assert all(data[item]["status"] == mt_index[r["id"]][item] for item in dd.ITEMS)
        else:
            if r["id"] == "OBW-ID-D3FC52A63B4DA93F":
                assert r["tier"] == "discretion" and r["shortfall"]["margin"] == -0.0467529296875
            else:
                assert r["tier"] in ("pass", "steep terrain review")
            assert r["passed"] == (r["tier"] == "pass")
            assert r["lots"] == data["parcels"]
            assert not data["summary"]["revisit"]
