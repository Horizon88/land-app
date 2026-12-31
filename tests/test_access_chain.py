"""Check the ordered, class-only overlays independently of terrain and rights."""

import json
import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_access_chain as ac


def read(key):
    data = ac.c.read(ac.OUT / (key + ".json"))
    assert set(data) == {"access_chain"}
    return data["access_chain"]


def test_mapped_road_and_case_are_not_public_rights():
    assert (
        ac.classify([("road", "mapped"), ("SMA", "private")], True)["rights"]
        == "no_record_found"
    )
    assert ac.rights(["mapped grant"]) == "not_queryable"
    assert ac.rights([], False) == "not_queryable"
    assert ac.classify([("SMA", "private")], True)["land"] == "unknown"
    with pytest.raises(ValueError):
        ac.label("MT", {"PARCELID": "unexpected text"})


def test_chains_scope_and_privacy():
    cards = ac.c.read(ac.OUT / "cards.json")
    assert len(cards) == 14 and set(cards) == set(ac.BASE)
    assert len(ac.BLOCKS) == 4
    assert {v["id"] for rows in cards.values() for v in rows} == set(ac.BASE) | set(
        ac.BLOCKS
    )
    assert (
        set(ac.BASE)
        <= ac.c.read(ac.c.ROOT / "docs/snowrecon_access.json")["plots"].keys()
    )
    src = ac.c.read(ac.OUT / "sources.json")
    assert len(src["county"]) == 10
    assert src["MVUM"]["attempts"] == 3
    for k in [*ac.BASE, *ac.BLOCKS]:
        d = read(k)
        assert d["route"] in ac.routes()
        assert "MT-4794AFC2C63919B1" not in (k, d["route"])
        w, path, _lines, county = ac.context(d["route"])
        assert d["total_m"] == pytest.approx(
            path["length_m"] + (path.get("boundary_gap_m") or 0), rel=0.01
        )
        assert sum(x["length_m"] for x in d["crossings"]) == pytest.approx(
            w["total_m"], abs=0.01
        )
        assert w["status"] == "unknown"
        assert {
            "MLRS",
            "PAD",
            "SMA",
            ("MT" if ac.c.COUNTIES[county] == "MT" else county),
        } <= d["sources"].keys()
        for name, receipt in d["sources"].items():
            assert receipt["status"] == "checked"
            if name in ac.MAPS:
                assert receipt["fields"] == ac.MAPS[name][1]
        external = set()
        metres = gap = 0
        for v in d["crossings"]:
            assert set(v) == {
                "counties",
                "parcels",
                "land",
                "sources",
                "records",
                "rights",
                "reason",
                "length_m",
                "on_site",
                "tried",
            }
            assert v["length_m"] > 0 and v["counties"]
            assert v["land"] in {
                "private",
                "BLM",
                "USFS",
                "state",
                "state trust",
                "unknown",
            }
            assert v["rights"] in {"not_queryable", "no_record_found"}
            assert "MLRS" in v["tried"] and set(v["tried"]) <= src.keys()
            assert v["sources"] or v["reason"]
            assert not v["records"] or v["rights"] == "not_queryable"
            for ref in v["records"]:
                assert re.fullmatch(r"MLRS:[A-Z]{4}\d+|IDL(?:line|poly):\d+", ref)
            for n in v["counties"]:
                assert n != "Sweet Grass"
                body = (ac.c.DRAFT / src["county"][n]["draft"]).read_text()
                assert (
                    body.startswith("# DRAFT ONLY — unsent")
                    and body.count("Requester __________") == 1
                )
                assert k in body.split("### Crossing review")[1]
            if not v["on_site"]:
                if v["land"] == "private":
                    external.update(v["parcels"])
                    metres += v["length_m"]
                if v["land"] == "unknown":
                    gap += v["length_m"]
        assert d["private_crossing_count"] == len(external) > 0
        assert d["private_m"] == pytest.approx(metres)
        assert d["unknown_m"] == pytest.approx(gap)
        assert d["access_class"] == ("unknown" if gap else "private_crossings")
        assert not re.search(
            r"ownername|holdername|grantee|claimant|mailing|situs|@|assessmentcode|parties",
            json.dumps(d),
            re.IGNORECASE,
        )


def test_broadwater_pair_uses_its_own_approach():
    d = read("BW-B64E0BEE082D5CC7")
    assert d["route"] == "MB-43169520101010000-43169521302010000"
    assert d["private_crossing_count"] == 6
    assert d["private_m"] == pytest.approx(6830.883511308174)
    assert d["private_m"] < read("MT-24AF4791F228FF97")["private_m"]
