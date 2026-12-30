"""Recompute the three diligence records from their public evidence."""

import json
import os
from pathlib import Path
import re
import sys
from unittest.mock import patch

from pyproj import Transformer
import pytest
import shapely as sh
from shapely.ops import transform

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_dd_deep_3 as s

app = s.read(s.SHARD)
cards = {r["snowrecon_id"]: r for r in s.sites() if r["key"] in s.MONTANA}
cards[s.UT] = app["monte_cristo"]
records = {key: s.read(s.OUT / (key + ".json")) for key in cards}


def test_scope_access_and_tiers():
    assert set(cards) == set(app["lines"]) == {*s.MONTANA, s.UT}
    for key, card in cards.items():
        d = records[key]
        assert d["lots"] == card["lots"] and d["id"] == card["snowrecon_id"]
        assert card["tier"] == d["published_tier"] == ("steep_review" if key == s.UT else "pass")
        assert app["lines"][key] == s.render(d)
        assert d["disk"]["scratch_bytes"] < 300 * 2**20 and d["disk"]["free_bytes"] > 5 * 2**30
        table = app["travel"] if key == s.UT else s.read(s.DECK / "mt/access.json")
        row = table["plots"][key]
        assert len(row) == 22
        assert all(
            0 <= i < len(table["points"]) and distance > 0 for i, distance in zip(row[::2], row[1::2])
        )
        assert d["sale_status"] == "no_listing_found"
        assert all(not v["point_hits"] and not v["token_hits"] for v in d["listing_search"])
        assert d["deed"]["status"] == "not_available_public"
        assert d["deed"]["url"] == s.RECORDER[d["county"]]
        assert len(d["access_lines"]) == 13
        for src in [
            *d["projects"],
            *d["winter"]["sources"],
            *d["owner"]["sources"],
            *d["access_lines"].values(),
        ]:
            source = src.get("source", src)
            assert source["url"].startswith("https://") and source["date"] and source["query"]
            assert source["status"] == "checked" or (
                source["status"] == "not_checked" and source["reason"]
            )


def test_polygons():
    for key, card in cards.items():
        e = records[key]["easements"]
        q = e["source"]["query"]
        p = transform(
            Transformer.from_crs(4326, q["crs"], always_xy=True).transform,
            sh.geometry.shape(card["geometry"]),
        )
        hits = []
        for item in e["polygons"]:
            g = sh.geometry.shape(item["polygon"])
            assert g.distance(p) <= q["buffer_m"] == 1000
            assert g.intersection(p).area == pytest.approx(item["overlap_m2"])
            hits.append(g)
        assert e["easement_pct"] == pytest.approx(100 * sh.union_all(hits).intersection(p).area / p.area)
        if key != s.UT:
            assert e["easement_pct"] == pytest.approx(
                s.prior(card)["easements"]["pad_4_0"]["pad"]["percent"]
            )


def test_winter_evidence():
    for key, card in cards.items():
        w = records[key]["winter"]
        assert w["road_lot"] == card["road_lot"]
        p, _, fwd, _ = s.mt.winter.frame(card)
        geom = card["parcel_shapes"][card["lots"].index(w["road_lot"])]
        start = sh.Point(*fwd(*w["segments"][0]["line"][0]))
        assert transform(fwd, sh.geometry.shape(geom)).distance(start) == pytest.approx(
            w["boundary_gap_m"], abs=1
        )
        total = unknown = w["boundary_gap_m"]
        for segment in w["segments"]:
            length = transform(fwd, sh.LineString(segment["line"])).length
            assert length == pytest.approx(segment["length_m"], abs=0.1)
            total += length
            if segment["source"]:
                assert any(
                    v.get("name") == segment["source"] and v["status"] == "checked" for v in w["sources"]
                )
            else:
                unknown += length
        assert w["total_m"] == pytest.approx(total, abs=0.5)
        assert w["unverified_m"] == pytest.approx(unknown, abs=0.5)
        if w["status"] == "plowed":
            assert not unknown
        if key in s.MONTANA:
            assert abs(total - s.prior(card)["winter"]["nearest_published_plowed_m"]) < 500
            assert w["status"] == "partly_plowed"
        else:
            assert w["status"] == "seasonal_closure"
            assert any(v["url"] == s.CLOSURE and v["status"] == "checked" for v in w["sources"])


def test_privacy():
    text = json.dumps([records, app])
    assert "not for sale" not in text.lower()
    assert not re.search(
        r'"(?:ownername|mailaddr|situs|address|phone|email|lastsell|legal)"\s*:', text, re.I
    )
    ut = records[s.UT]["owner"]
    assert (
        ut["value"] == "unknown" and ut["owners_count"] is None and ut["source_classes"] == ["Private"]
    )
    with pytest.raises(ValueError):
        s.west.privacy(["opaque sentinel"], ["opaque sentinel"])
    if os.getenv("DD_MT_LIVE") == "1":
        classes, values = s.mt.ownership([cards[k] for k in s.MONTANA])
        assert values and set(classes) == set(s.MONTANA)
        s.west.privacy(values, [records, app])
