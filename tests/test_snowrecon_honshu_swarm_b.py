from pathlib import Path
import re
import sys
from unittest.mock import patch

import pytest
import shapely as sh

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import check_snowrecon_privacy as privacy
    import snowrecon_honshu_swarm_b as scan
    from snowrecon_inputs import cached_payload


def test_area_exclusion():
    lot = sh.box(0, 0, 1, 1)
    assert not scan.hits(lot, sh.STRtree([sh.box(1, 0, 2, 1)]))
    assert scan.hits(lot, sh.STRtree([sh.box(0.9999999, 0, 2, 1)]))


def test_two_lanes():
    a, b = sh.box(0, 0, 1, 1), sh.box(1, 0, 2, 1)
    pair = [(20, [({}, a), ({}, b)])]
    for national, protection, expected in [
        ([], [], "strict"),
        ([], [a], "ski-through"),
        ([], [a, b], None),
        ([a], [b], None),
    ]:
        with patch.object(scan, "load_kind", side_effect=[national, protection]), patch.object(
            scan.batch.permits, "features", return_value=[]
        ):
            rows = scan.classify("03214", pair, scan.Counter())
        assert [row[0] for row in rows] == ([expected] if expected else [])
        if expected == "ski-through":
            assert rows[0][2][0][1].equals(b)


def test_honshu_bundle():
    data = cached_payload(scan.HONSHU_PAIRS)
    assert set(data) == {"towns", "rows", "extensions"}
    assert data["towns"].keys() == scan.TOWNS.keys()
    assert set(scan.TOWNS) <= scan.MANIFEST.keys()
    for c, town in data["towns"].items():
        assert town["name"] == scan.TOWNS[c]
        assert all(type(v) is int and v >= 0 for k, v in town.items() if k != "name")
        assert sum(town.get(k, 0) for k in ("national", "farm", "no_base", "strict", "ski-through")) == min(
            town.get("pairs", 0), 80
        )
        for lane in ("strict", "ski-through"):
            assert sum(r["code"] == c and r["lane"] == lane for r in data["rows"]) == town.get(
                lane + "_sample", 0
            )
    for row in data["rows"] + data["extensions"]:
        if "parcels" not in row:
            assert set(row) == {"所在", "地番", "first"} and row["first"] in ("national", "farm", "no_base")
            continue
        assert row["registry"] == "hold" and row["shared_m"] >= 10
        lots = []
        for p in row["parcels"]:
            assert set(p) <= set("所在 地番 geometry ha hoan_pct kokuyu_pct private_plan_pct".split())
            assert re.fullmatch(r"[0-9０-９]+(?:[-－の][0-9０-９]+)*", p["地番"])
            assert set(p["geometry"]) == {"type", "coordinates"}
            g = sh.geometry.shape(p["geometry"])
            assert g.is_valid and g.geom_type == "Polygon"
            lots.append(g)
        union = sh.union_all(lots)
        assert union.geom_type == "Polygon"
        assert lots[0].touches(lots[1])
        if row.get("low"):
            point = sh.Point(row["low"])
            assert union.contains(point)
            if row["lane"] == "ski-through":
                assert row["low_on_base"] == lots[0].contains(point)
        if row["first"] == "registry hold":
            assert row["floor"] == "pass" and row["return_15_25_m"] >= 150
            assert row["parcels"][0]["hoan_pct"] == 0
            assert all(p["kokuyu_pct"] == 0 for p in row["parcels"])


def test_hachimantai_seed_uses_parcel_identity():
    rows = cached_payload(scan.HONSHU_PAIRS)["rows"]
    (seed,) = [row for row in rows if scan.hachimantai_seed(row)]
    assert scan.hachimantai_seed(dict(seed, return_15_25_m=151, parcels=seed["parcels"][::-1]))
    other = dict(seed["parcels"][0], 地番="99-9")
    assert not scan.hachimantai_seed(dict(seed, parcels=[other, seed["parcels"][1]]))


@pytest.mark.parametrize("extension", [True, False])
@pytest.mark.parametrize("change,reason", [({"extra": 1}, "fields"), ({"地番": "invalid"}, "MOJ number")])
def test_privacy_rejects_unreviewed_parcel_fields(extension, change, reason):
    data = cached_payload(scan.HONSHU_PAIRS)
    if extension:
        lot = next(row for row in data["extensions"] if "parcels" not in row)
    else:
        lot = data["rows"][0]["parcels"][0]
    lot.update(change)
    with patch("snowrecon_inputs.cached_payload", return_value=data), pytest.raises(ValueError, match=reason):
        privacy.check_honshu_pairs()
