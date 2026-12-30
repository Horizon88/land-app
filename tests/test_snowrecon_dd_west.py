"""Western evidence must remain separate from terrain decisions."""

import json
import os
import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from shapely.geometry import shape

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_dd_west as w

INDEX = w.read(w.OUT / "west/index.json")
CARDS = w.read(w.CARDS)
ROWS = [w.read(w.OUT / (s["id"] + ".json")) for s in INDEX]
ITEMS = set("winter_access owner_type easements land_exchange_or_deed_limits sale_status summary".split())


def test_scope_and_decisions():
    sites = w.sites()  # verifies tier and passed against the source deck
    assert [s["state"] for s in sites] == ["ID", "ID", "NV"] + ["UT"] * 16
    assert list(CARDS) == [s["id"] for s in sites] == [x["id"] for x in ROWS]
    assert set(CARDS) == {x["id"] for x in w.read(w.LIDAR)["rows"] if x["lidar_pass"] is True}
    for x, s, i in zip(ROWS, sites, INDEX):
        assert x["parcels"] == s["parcels"] and x["lidar"] == s["audit"]["lidar_check"]["status"]
        assert not {"tier", "passed", "gates", "score"} & x.keys()
        assert x["steep_review"] == (x["lidar"] == "confirmed_with_steep_review")
        assert CARDS[x["id"]] == w.card(x) and len(w.card(x)["lines"]) == 6
        assert set(i["items"]) == ITEMS
        for k, status in i["items"].items():
            item = x[k]
            assert status == item.get("check", item["status"])
            assert status == "checked" or (status == "not_checked" and item["reason"])
            assert item["sources"]
            for src in item["sources"]:
                assert src["url"].startswith("https://") and src["query"] and src["date"] == x["date"]
                assert src["status"] == "checked" or (src["status"] == "not_checked" and src["reason"])
        assert x["sale_status"]["value"] == "no_listing_found"
        assert all(
            a["point_hits"] == a["token_hits"] == 0 and a["rows"] for a in x["sale_status"]["sources"]
        )
    assert "steep terrain review" in CARDS["UT-MORGAN-00-0000-1238"]["lines"][-1]


def test_classes_and_privacy():
    assert [x["owner_type"]["owners_count"] for x in ROWS[:2]] == [1, 2]
    assert all(x["owner_type"]["value"] in w.TYPES for x in ROWS)
    nv = ROWS[2]["owner_type"]
    assert nv["value"] == "unknown" and nv["owners_count"] is None
    assert nv["sources"][0]["query"]["outFields"] == "APN,Acres,County,PIN"
    text = json.dumps([ROWS, INDEX, CARDS]).replace("pin,propclsdescr,owner1,owner2", "")
    for key in ("owner_type", "owners_count", "land_exchange_or_deed_limits", "deed_restrictions"):
        text = text.replace('"' + key + '"', "")
    text = text.replace('"legal_access":', ':')
    assert not re.search("owner|mail|situs|deed|lastsell|locationad|legal|not for sale", text, re.I)
    with pytest.raises(ValueError):
        w.privacy({"MASKED_VALUE"}, ["masked_value"])


@pytest.mark.skipif(os.getenv("DD_WEST_LIVE") != "1", reason="opt-in public county query")
def test_in_memory_labels():
    sensitive = set()
    for s in w.sites()[:2]:
        result = w.ownership(s, sensitive)
        if not result["owners_count"]:
            raise AssertionError("County comparison unavailable")
    w.privacy(sensitive, [ROWS, INDEX, CARDS])


def test_routes_and_clips():
    overlaps = 0
    for x, s in zip(ROWS, w.sites()):
        a = x["winter_access"]
        if s["state"] == "UT":
            source = a["sources"][0]
            assert source["url"] == w.UDOT + "/query" and source["hits"] > 0
            gap = a["boundary_gap_m"]
            for edge in a["segments"]:
                if edge["source"]:
                    assert edge["source"] == "UDOT"
                    break
                gap += edge["length_m"]
            else:
                pytest.fail("no published service edge")
            assert a["status"] == "partly_plowed" and gap == a["nearest_published_plowed_m"]
        else:
            assert a["status"] == "unknown" and a["nearest_published_plowed_m"] is None
        for f in x["easements"]["features"]:
            assert f["nced_linked"] and f["overlap_m2"] > 0
            assert shape(s["geometry"]).buffer(1e-6).covers(shape(f["geometry"]))
            overlaps += 1
    assert overlaps == 3


def test_mapped_shares_and_warnings():
    for site, share, holder, warning in [
        ("UT-CACHE-17-006-0005", "99.28%", "state-held", True),
        ("UT-SUMMIT-PP-61--PP-65-A", "83.50%", "NGO-held", True),
        ("UT-CACHE-17-009-0001--17-009-0002", "1.39%", "state-held", False),
    ]:
        line = CARDS[site]["lines"][2]
        assert line.startswith(share + " of the site") and holder in line and "rights unverified" in line
        assert ("likely rules out a ski operation" in line) == warning
