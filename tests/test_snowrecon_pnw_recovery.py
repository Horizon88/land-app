import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import check_pnw_recovery as checker
    import snowrecon_pnw_recovery as p
    from check_snowrecon_privacy import check_us_metrics

FIELDS = {
    "Douglas": "TAXID,MTLACREAGE,PROPCLASS",
    "Union": "MapTaxlot,ORTaxlot",
    "Grant": "MapTaxlot",
    "Wallowa": "OBJECTID,Taxlot",
    "Baker": "MapTaxlot",
    "Harney": "MapTaxlot",
    "Deschutes": "TAXLOT",
    "Klamath": "MAPTAXLOT_",
    "Lake": "MapTaxlot",
    "Hood River": "MAPTAXLOT",
    "Wasco": "MapTaxlot",
    "Jefferson": "MapTaxlot",
    "Lane": "maptaxlot",
    "Linn": "PIN",
    "Marion": "TAXLOT",
    "Clackamas": "OBJECTID,TLNO",
    "WA": "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD",
    "Umatilla": "map_tax",
    "Jackson": "MAPTAXLOT",
    "Josephine": "TAXLOT",
    "Multnomah": "ORTAXLOT",
}


@pytest.mark.parametrize("source", FIELDS)
def test_source(source):
    assert set(p.SOURCES) == set(FIELDS)
    assert p.SOURCES[source][1] == FIELDS[source]


def test_recover():
    box = p.sh.box
    a, b = box(0, 0, 1, 1), box(1, 0, 2, 1)
    parts = {a.wkb: (0, a)}

    def union(*shapes):
        return p.consolidate(parts, [s.__geo_interface__ for s in shapes])

    g, n = union(a, b, a.reverse())
    assert n == 1 and g.equals(box(0, 0, 2, 1))
    assert union(b) is None and union(a, box(0.5, 0, 2, 1)) is None
    assert len(union(a, box(3, 0, 4, 1))[0].geoms) == 2


def test_unchanged():
    import hashlib

    for slug, digest in {
        "pnw-sweep": "765307585f4069fe79a2d9179b0a91b6c24daa9332082b3f0aaa1f847472118b",
        "east-or": "ef060c86975c4b5b0e3c4699379b28eb91ff93fd7fd8af0b3685522fd631d7e6",
        "wa-west": "84159427917394f2d19939413bad6a8c52ac448deeecb2412b2660deed03d113",
        "south-cascades": "3c0704ce733fa7753b54975ca9210fb145ae4c17437df99800686220c91ee913",
        "central-cascades": "4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945",
        "warners-east-cascades": "4ea12968f53a862065b577591c1537ed1d32959b1c6e9065c4f785a18352f775",
    }.items():
        rows = p.read(p.OUT.parent / slug / "index.json")["rows"]
        assert (
            hashlib.sha256(
                json.dumps(
                    [(r["snowrecon_id"], r["tier"], r["passed"]) for r in rows]
                ).encode()
            ).hexdigest()
            == digest
        )


def test_audit():
    checker.check(p.OUT, check_us_metrics)
    sources = p.read(p.OUT / "audit.json")["sources"]
    for pr, n, expected in [
        ("219", 120, {r["cell"] for r in p.active()}),
        ("225", 7, set(p.D)),
    ]:
        source = sources[pr]
        assert source["resolved"] == source["ambiguous"] == n
        assert {v["cell"] for v in source["cells"]} == expected
        assert (
            sum(v["received"] for v in source["parity"])
            == {"219": 2322, "225": 335}[pr]
        )
    close = p.read(p.CLOSE)
    assert len(close["cells"]) == 87
    assert close["diagnostic"] and all(v["diagnostic"] for v in close["cells"])
    assert [r["parcel"] for r in close["r2_additions"]] == ["10S43E02300"]
    assert sum(v["crest_r0"] for v in close["cells"]) == 0
