import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_benewah_dd as b

sites = b.f.read(b.OUT)["sites"]


def test_scope_and_access():
    assert set(sites) == {b.BEN, *b.BOUNDARY} and len(sites) == 3
    for key, s in sites.items():
        card = b.f.BEN if key == b.BEN else b.BOUNDARY[key]
        assert card["tier"] == ("discretion" if key == b.BEN else "steep_review")
        assert card["dd_lines"][-len(s["resolve"]) :] == s["resolve"] == b.lines(key, s)
        assert set(s["getting_there"]) == {
            "strip",
            "public",
            "airline",
            "major",
            "town",
            "50k",
            "100k",
        }
        assert s["sale"]["value"] == "no_listing_found"
        assert (
            s["land_swap"]["value"]
            == s["deed_limits"]["value"]
            == s["winter"]["status"]
            == "unknown"
        )
        assert s["nced"]["overlap_m2"] == s["easement"]["easement_pct"] == 0
        assert s["owner_type"]["value"] in b.f.dd.TYPES
    assert sites[b.BEN]["getting_there"]["airline"]["km"] == 88.5


def test_plow_is_not_reporting():
    for key, s in sites.items():
        w = s["winter"]
        if key == b.BEN:
            assert w["county"] is None and w["reporting"]["segment"]["Route"] == "SH-3"
        else:
            road = w["county"]
            assert road["policy"] == b.COUNTY
            assert road["segment"]["snow_plow"] in ("3", "6")
            assert road["distance_m"] == pytest.approx(
                16349.8344 if len(b.BOUNDARY[key]["lots"]) == 2 else 11290.7753
            )
            assert " IS NOT NULL" not in road["query"]["where"]
        for route in filter(None, (w["county"], w["reporting"])):
            assert b.sh.Point(b.utm(*route["from_lonlat"])).distance(
                b.sh.Point(b.utm(*route["to_lonlat"]))
            ) == pytest.approx(route["distance_m"])
            assert set(route["segment"]) == set(route["query"]["outFields"].split(","))


def test_public_fields_and_right_of_way():
    for key, s in sites.items():
        assert s["owner_type"] == b.f.read(b.f.OUT)["diligence"][key]["owner_type"]
        for rec in s["acquisitions"]["records"]:
            assert set(rec) == {
                "OBJECTID",
                "BLM_PROD",
                "CSE_DISP",
                "lots",
                "overlap_m2",
                "per_lot_m2",
            }
    hits = sites[b.BEN]["acquisitions"]["records"]
    assert len(hits) == 2
    road = next(r for r in hits if r["BLM_PROD"] == "RIGHT-OF-WAY ROAD RECIPROCAL")
    assert road["CSE_DISP"] == "Authorized"
    assert road["lots"] == ["RP46N01E044800", "RP46N01E051800"]
    assert "Public use unknown" in sites[b.BEN]["resolve"][1]

    for rec in hits:
        assert set(rec["per_lot_m2"]) == set(sites[b.BEN]["owner_type"]["query"])
        assert sum(rec["per_lot_m2"].values()) == pytest.approx(
            rec["overlap_m2"], abs=1e-5
        )
    assert road["OBJECTID"] == 52895
    assert road["per_lot_m2"]["RP46N01E044800"] == pytest.approx(1001657.72, abs=0.01)
    sliver = road["per_lot_m2"]["RP46N01E051800"]
    assert sliver == pytest.approx(0.007163175, abs=1e-8)
    assert f"boundary sliver only ({sliver} m²)" in sites[b.BEN]["resolve"][1]
