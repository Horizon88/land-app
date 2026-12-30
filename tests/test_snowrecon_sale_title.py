"""Check the sale and title audit without live sources or personal registry data."""

from collections import Counter
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

import pytest
import shapely as sh

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_sale_title as title

index = title.read(title.DATA / "sites.json")
cards = title.read(title.CARDS)
records = {k: title.read(title.DD / (k + ".title.json")) for k in index}


@pytest.mark.parametrize(
    "x,status", [(5, "inside"), (10, "inside"), (150, "nearby"), (260, "nearby"), (260.001, None)]
)
def test_geometry_in_metres(x, status):
    polygon = sh.box(0, 0, 10, 10)
    assert title.match(polygon, sh.Point(x, 5), False) == (status, max(0, x - 10))
    assert title.match(polygon, sh.Point(300, 5), True) == ("parcel_id", 290)
    assert title.match(polygon, None, True) == ("parcel_id", None)
    assert title.match(polygon, None, False) == (None, None)


def test_complete_inventory_and_only_expected_sibling_items():
    assert records.keys() == cards.keys()
    assert len(records) == 141
    assert all(set(r) == {"listing_match", "title_history", "subsurface"} for r in records.values())
    assert all(title.line(d) == cards[k] for k, d in records.items())
    assert all("tier" not in d for d in records.values())
    for key, s in index.items():
        assert (title.ROOT / s["proof"]).exists() or key.startswith("FSE-359-ID-")
        if key.startswith("FSE-359-ID-"):
            continue  # Pinned on the parallel Boundary branch.
        r = title.deck(s["source"])[key]
        assert r["area"][-2:] != "WA"
        if s["status"] == "no_lidar":
            assert (r.get("tier") or r["calibration"]["tier"]) == "pass"
        if s["status"] == "measured_1m":
            assert r["tier"] in ("pass", "steep terrain review", "steep_review")
        lots = [v.strip() for v in r["parcel"].split("+")] if r.get("parcel") else r["parcels"]
        assert lots == [x["lot"] for x in records[key]["title_history"]["lots"]]
    assert {k for k in index if k.startswith("FSE-359-ID-")} == {
        "FSE-359-ID-5670D8949325050E",
        "FSE-359-ID-F3218DECFD50891F",
    }
    assert not any(k.startswith(("UT-IRON-", "UT-WEBER-230440009", "UT-WEBER-230120211")) for k in index)


def test_listing_results_are_snapshot_only():
    assert Counter(v["listing_match"]["result"] for v in records.values()) == {
        "no_listing_found_in_repo_sources": 140,
        "nearby_listing_only": 1,
    }
    for k, r in records.items():
        sale = r["listing_match"]
        assert sale["radius_m"] == 250 and not sale["listed_count"]
        for m in sale["matches"]:
            assert (
                m["url"].startswith("https://" + m["source"] + "/") and m["first_seen"] <= m["last_seen"]
            )
            assert m["basis"] == "nearby" and 0 < m["distance_m"] <= 250
            assert m["price_usd"] > 0
            assert m["acreage_ratio"] == (m["acres"] / sale["site_acres"] if m["acres"] else None)
        old = title.DD / (k + ".json")
        if old.exists():
            assert "not for sale" not in json.dumps(title.read(old).get("sale_status", {})).lower()
    assert len(records["NV-WASHOE-12601060--13001009"]["listing_match"]["matches"]) == 7
    src = title.read(title.DATA / "sources.json")
    assert len(src["listing_inputs"]) >= 4 and all(
        x["refreshed"] and "stale" in x for x in src["listing_inputs"]
    )
    assert (
        src["disk"]["scratch_bytes"] < title.LIMIT
        and min(src["disk"]["before"], src["disk"]["after"]) > 5 * 2**30
    )


def test_legal_evidence_and_privacy():
    assert not re.search(
        r"not for sale|owner|grantee|mailing|customer|cust_nm|cse_name|[\w.]+@[\w.]+",
        json.dumps([records, cards]),
        re.I,
    )
    for d in records.values():
        t = d["title_history"]
        assert not t["listed_and_zero_mapped_overlap"]
        assert t["easement_pct"] is None or 0 <= t["easement_pct"] <= 100
        for x in t["lots"]:
            assert x["legal"]["divisions"] and all(a["section"] for a in x["legal"]["divisions"])
            assert x["patents"]["reservations"] == "unknown"
            assert x["patents"]["status"] == ("checked" if title.glo.candidates(x) else "not_checked")
            assert x["deeds"]["status"] == "not_available_public" and x["deeds"]["url"].startswith(
                "https://"
            )
            assert x["exchange_history"] == "unknown"
            assert all(l["url"] and l["checked_on"] for l in x["section_searches"])
            assert all(r["recording_year"] == "unknown" for r in x["easements"]["records"])


def test_listing_match_replays_from_usa_shard():
    key = "NV-WASHOE-12601060--13001009"
    matches = records[key]["listing_match"]["matches"]
    source = next(
        x
        for x in title.read(title.DATA / "sources.json")["listing_inputs"]
        if x["file"].startswith("docs/shards/")
    )
    path = title.ROOT / source["file"]
    if not path.exists():
        pytest.skip("The dated USA shard has rotated")
    rows = {v["u"]: v for v in title.read(path)}
    geom = sh.geometry.shape(title.deck(index[key]["source"])[key]["geometry"])
    center = geom.centroid
    project = title.Transformer.from_crs(
        4326, f"+proj=aeqd +lat_0={center.y} +lon_0={center.x} +datum=WGS84 +units=m", always_xy=True
    ).transform
    footprint = title.transform(project, geom)
    for hit in matches:
        row = rows[hit["url"]]
        point = sh.Point(project(row["lon"], row["lat"]))
        assert hit["distance_m"] == pytest.approx(point.distance(footprint))
        assert hit["price_usd"] == float(row["usd"])
        assert hit["acres"] == (float(row["ac"]) or None)


def test_sweet_grass_keeps_lot_ids_with_their_geometries():
    raw = title.read(title.ROOT / "docs/snowrecon_us/sweetgrass/sweetgrass.json")
    shapes = {r["parcel"]: r["geometry"] for r in raw["lots"].values()}
    row = title.deck(index["MT-4794AFC2C63919B1"]["source"])["MT-4794AFC2C63919B1"]
    with patch.object(
        title,
        "read",
        side_effect=lambda path: (
            {"MT-4794AFC2C63919B1": index["MT-4794AFC2C63919B1"]} if path.name == "sites.json" else raw
        ),
    ):
        (site,) = title.inventory()
    assert site["id"] == row["snowrecon_id"]
    assert dict(zip(site["lots"], site["parts"])) == {k: shapes[k] for k in site["lots"]}


def test_every_non_cash_product_and_lot_reaches_the_card_and_tables():
    table = (title.DATA / "sites.md").read_text()
    readme = (title.DATA / "README.md").read_text()
    count = 0
    for key, doc in records.items():
        lots = doc["title_history"]["lots"]
        lines = title.federal_lines(lots)
        count += bool(lines)
        for lot in lots:
            for layer in lot["section_searches"]:
                products = {
                    r["product"]
                    for r in layer["records"]
                    if r.get("overlaps_lot") and r["product"] != "CASH ENTRY"
                }
                for product in products:
                    m = layer["overlap_by_product"][product]
                    assert 0 < m["overlap_m2"] <= m["lot_m2"]
                    assert m["percent"] == pytest.approx(100 * m["overlap_m2"] / m["lot_m2"])
                    source = "Acquisitions" if layer["url"] == title.MLRS else "Historic Sales"
                    line = next(s for s in lines if title.PRODUCTS[product] in s and source in s)
                    assert lot["lot"] in line and f"{m['overlap_m2']:,.2f} m²" in line
                    assert line in cards[key] and line in table and line in readme
    assert count == 19
    wash = cards["NV-WASHOE-12601060--13001009"]
    assert any("71 cases" in s and s.count(">99.99%") == 2 for s in wash)
    assert any("69 cases" in s and "Lake Tahoe Basin" in s for s in wash)
    assert any("2 cases" in s and "Toiyabe" in s for s in wash)
