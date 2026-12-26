"""Offline geometry, GSI mesh controls, visibility and publication checks."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest
from pyproj import Geod
from shapely.geometry import Polygon, box

from scripts.check_snowrecon_privacy import check_japan

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT/"scripts"), *sys.path]):
    from snowrecon_forest import datum_transform, gate
    from snowrecon_resorts import anchor, clearance


LOT = box(0, 0, 200, 200)
EMPTY = Polygon()
OUTSIDE = box(200, 0, 800, 200)


def test_doyu_inside_and_near_boundary():
    row = gate(LOT, EMPTY, EMPTY, box(50, 50, 150, 150))
    assert row["base_clear"] is False and row["doyu_pct"] == 25
    assert row["doyu_touch"]
    row = gate(LOT, EMPTY, EMPTY, box(210, 0, 400, 200))
    assert row["base_clear"] == row["skithru"] == "unverified"


def test_private_only_outside():
    row = gate(LOT, EMPTY, OUTSIDE, EMPTY)
    assert row["base_clear"] is True and row["skithru"] is True
    assert row["skithru_edge_m"] == 200 and row["skithru_ha"] == 10
    assert gate(LOT, OUTSIDE, OUTSIDE, EMPTY)["skithru"] is False
    assert gate(LOT, EMPTY, LOT, EMPTY)["base_clear"] is False


def test_unknown_doyu_protection():
    row = gate(LOT, EMPTY, LOT)
    assert row["base_clear"] is False and row["block_basis"] == "hoan"
    assert row["skithru"] == "unverified"


def test_unknown_doyu_national():
    row = gate(LOT, LOT, OUTSIDE)
    assert row["base_clear"] is False and row["block_basis"] == "kokuyu"
    assert row["skithru"] == "unverified"


def test_protection_inside_datum_tolerance():
    row = gate(LOT, EMPTY, LOT, box(210, 0, 400, 200))
    assert row["base_clear"] is False and row["block_basis"] == "hoan"
    assert row["skithru"] == "unverified" and row["doyu_touch"]


def test_frozen_card_precision_and_combined_basis():
    a13 = dict(kokuyu_pct=4, hoan_pct=5)
    assert gate(LOT, EMPTY, EMPTY, a13=a13)["block_basis"] == "kokuyu+hoan"
    sliver = box(199.99, 0, 210, 200)
    rounded = dict(kokuyu_pct=0, hoan_pct=0)
    assert gate(LOT, EMPTY, sliver, a13=rounded)["base_clear"] == "unverified"
    assert gate(LOT, EMPTY, sliver, EMPTY, a13=rounded)["block_basis"] == "hoan"


def test_unknown_doyu_no_overlap():
    row = gate(LOT, EMPTY, OUTSIDE)
    assert "block_basis" not in row
    assert row["base_clear"] == row["skithru"] == "unverified"
    assert row["doyu_pct"] is row["skithru_edge_m"] is None


# GSI TKY2JGD.par v2.1.1 meshes 64414200, 64424200 and 64444200.
@pytest.mark.parametrize("zone,x,y,lon,db,dl", [
    (30171, 81523.272073, -110593.925753, 141.25, 8.81755, -13.22965),
    (30172, 0, -111079.141930, 142.25, 8.93503, -13.53991),
    (30173, 0, -111079.141930, 144.25, 9.17857, -14.17389),
])
def test_gsi_control(zone, x, y, lon, db, dl):
    tr, method = datum_transform(zone)
    error = Geod(ellps="WGS84").inv(*tr.transform(x, y), lon+dl/3600, 43+db/3600)[2]
    assert error <= (2 if method == "TKY2JGD" else 15)


def test_ridge():
    start, target = (0, 0, 100), (0.01, 0, 100)
    assert clearance(start, target, lambda x,y: 110 if .004 < x < .006 else 90) < 0
    assert clearance(start, target, lambda x,y: 90) > 0
    assert clearance(start, target, lambda x,y: None) is None


def test_changed_anchor():
    with pytest.raises(SystemExit) as error:
        anchor([dict(type="way", id=598421263, tags={"landuse": "forest"})], "way", 598421263)
    assert error.value.code


@pytest.mark.parametrize("field,value", [("doyu_src", "1999900/2021"), ("林小班", 1),
                                         ("owner", "text"), ("doyu_pct", "地番"),
                                         ("doyu_muni", "arbitrary"), ("doyu_basis", "arbitrary")])
def test_private_fields(field, value):
    forest, resorts = (json.loads((ROOT/f"data/snowrecon_{k}.json").read_bytes())
                       for k in ("forest", "resorts"))
    forest["RN-01"][field] = value
    with pytest.raises(ValueError):
        check_japan(forest, resorts)


def test_yotei_search_uses_rim_and_excludes_distant_peak():
    import numpy as np
    from shapely.geometry import Point
    import snowrecon_resorts as resorts

    node = Point(0, 0)
    geod = Geod(ellps="WGS84")

    def synthetic_tile(z, x, y):
        values = np.full((256, 256), 100.0)
        for distance, height in [(400, 200), (1100, 300)]:
            lon, lat, _ = geod.fwd(node.x, node.y, 45, distance)
            tx, ty = resorts.tile_xy(lat, lon, z)
            if (int(tx), int(ty)) == (x, y):
                values[int(ty*256) % 256, int(tx*256) % 256] = height
        return values

    with patch.object(resorts, "tile", synthetic_tile):
        lon, lat, height = resorts.yotei_peak(node, set())
        assert height == 200
        assert geod.inv(node.x, node.y, lon, lat)[2] == pytest.approx(400, abs=5)
    with patch.object(resorts, "tile", return_value=None):
        assert resorts.yotei_peak(node, set()) is None


def test_honshu_uses_own_forest_status_without_resort():
    from scripts.snowrecon_merge import add_japan_evidence

    cards = json.loads((ROOT/"data/snowrecon_decks.json").read_bytes())["cards"]
    rows = [r for r in cards if r["deck"] == "honshu"]
    assert rows
    original = [dict(r) for r in rows]
    add_japan_evidence(rows)
    for row, source in zip(rows, original):
        assert row.pop("jp_bonus") == dict(base_clear=source["jp_base"],
                                           skithru=source["jp_skithru"], resort_view=None)
        assert row == source
    rows[0]["jp_base"] = True
    with pytest.raises(SystemExit, match="Honshu forest status mismatch"):
        add_japan_evidence(rows)


@pytest.mark.parametrize("field,value", [("doyu_pct", 0), ("owner", "text"),
                                         ("hoan_pct", True), ("base_clear", True),
                                         ("skithru", "private"), ("resort", None)])
def test_honshu_rejects_extra_evidence_and_invalid_status(field, value):
    forest, resorts = (json.loads((ROOT/f"data/snowrecon_{k}.json").read_bytes())
                       for k in ("forest", "resorts"))
    check_japan(forest, resorts)
    if field == "resort":
        resorts["HON-001"] = value
    else:
        forest["HON-001"][field] = value
    with pytest.raises(ValueError):
        check_japan(forest, resorts)


def test_municipality_screen():
    from snowrecon_japan import contained_town
    from snowrecon_forest import screened_gate
    town = ("後志", "留寿都村")
    boundary = box(-100, -100, 300, 300)
    assert contained_town(LOT, [(town, boundary)]) == town
    row = screened_gate(LOT, EMPTY, OUTSIDE, town)
    assert row["base_clear"] is True and row["skithru"] is True
    assert row["doyu_basis"] == "municipality-absent" and row["doyu_pct"] == 0
    assert screened_gate(LOT, EMPTY, LOT, town)["base_clear"] is False
    assert screened_gate(LOT, LOT, EMPTY, town)["base_clear"] is False
    for edge in (100, 249, 250):
        crossing = contained_town(LOT, [(town, box(-100, -100, edge, 300)),
                                        (("後志", "共和町"), box(edge, -100, 400, 300))])
        assert crossing is None
        assert screened_gate(LOT, EMPTY, EMPTY, crossing)["base_clear"] == "unverified"
    assert contained_town(LOT, []) is None


def test_polygon_precedence_and_code_table_conflict():
    from snowrecon_forest import screened_gate
    for town in (("後志", "ニセコ町"), ("胆振", "苫小牧市"), ("石狩", "千歳市")):
        assert screened_gate(LOT, EMPTY, EMPTY, town)["base_clear"] == "unverified"
        row = screened_gate(LOT, EMPTY, EMPTY, town, box(50, 50, 150, 150), "1991200/2021", "helmert")
        assert row["doyu_basis"] == "polygon" and row["base_clear"] is False
    with pytest.raises(ValueError, match="contradicts"):
        screened_gate(LOT, EMPTY, EMPTY, ("後志", "留寿都村"), LOT)


def test_table_one():
    from collections import Counter
    import hashlib
    import re
    from snowrecon_japan import CACHE, TABLE
    rows = Counter((m["name"], m["code"]) for d in TABLE["districts"].values()
                   for m in d["municipalities"])
    assert len(rows) == sum(rows.values()) == 76
    pdf = CACHE/"codes.pdf"
    if not pdf.exists():
        pytest.skip("cache 森林資源コード表 as A13_DIR/codes.pdf for source check")
    import pypdf
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == TABLE["sha256"]
    page = pypdf.PdfReader(pdf).pages[0].extract_text().split("１　管理区")[1]
    assert rows == Counter(re.findall(r"([^ ()\n]+[市町村])\)? \(?(\d\d)", page))
