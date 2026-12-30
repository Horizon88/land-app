"""Offline replay checks. The live builder also checks every output against every raw name."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_dd_mt as dd

INDEX = dd.read(dd.OUT / "index.json")
CARDS = dd.read(dd.DISPLAY)
SITES = dd.sites()
ROWS = [dd.read(dd.OUT / (r["key"] + ".json")) for r in SITES]


def test_complete_prioritized_and_read_only():
    assert len(ROWS) == 17
    assert list(CARDS) == [r["key"] for r in SITES] == [i["id"] for i in INDEX["rows"]]
    assert sum(d["shadow_only"] for d in ROWS) == 5
    assert sum(d["steep_review"] for d in ROWS) == 1
    assert INDEX["scratch_bytes"] < 300 * 2**20
    assert min(INDEX["free_before"], INDEX["free_after"]) > 5 * 2**30
    for r, d, i in zip(SITES, ROWS, INDEX["rows"]):
        assert d["id"] == r["key"] and d["parcels"] == r["ids"]
        assert (
            d["shadow_only"] == (r["rule"] == "R2") == i["shadow_only"] == CARDS[d["id"]]["shadow_only"]
        )
        assert d["steep_review"] == r.get("steep_review", False)
        assert CARDS[d["id"]]["lines"] == dd.display(d)
        assert len(dd.display(d)) == 6
        for k in dd.ITEMS:
            v = d[k]
            assert v["checked_on"] == INDEX["checked_on"]
            assert v["status"] == i["items"][k]
            if v["status"] == "not_checked":
                assert v["reason"]
            else:
                assert v["status"] == "checked"
                for src in v.get("sources", [v]):
                    assert src["url"] and src["query"]
        assert d["land_exchange_or_deed_limits"]["deed_restrictions"] == dd.RESTRICTIONS
        assert d["sale_status"]["result"] == "no_listing_found"

    def visit(v):
        if isinstance(v, dict):
            assert not set(v) & {
                "tier",
                "score",
                "passed",
                "gate",
                "gates",
                "owner",
                "address",
                "mailing",
                "situs",
            }
            for x in v.values():
                visit(x)
        elif isinstance(v, list):
            for x in v:
                visit(x)

    visit([INDEX, CARDS, ROWS])


def test_privacy():
    payload = [INDEX, CARDS, *ROWS]
    dd.privacy(payload, set())
    with pytest.raises(ValueError, match="registry string"):
        dd.privacy(payload, {"MoNTanA"})
    for r in ROWS:
        o = r["owner_type"]
        assert o["result"] in {
            "individual",
            "family_trust_or_estate",
            "company_or_llc",
            "timber_or_resource_company",
            "ranch_entity",
            "nonprofit_or_land_trust",
            "government",
            "tribal_or_native_corporation",
            "unknown",
        }
        assert 1 <= o["owners_count"] <= len(r["parcels"])
        assert [p["parcel"] for p in o["lots"]] == r["parcels"]
        assert all(set(p) == {"parcel", "PropType", "acres"} for p in o["lots"])


def test_routes_and_intersections():
    prior = {tuple(r["parcels"]): r for r in dd.read(dd.W3)["rows"]}
    for r in ROWS:
        w = r["winter_access"]
        assert w["result"] in ("unknown", "partly_plowed", "plowed", "seasonal_closure")
        if w["result"] == "partly_plowed":
            assert w["nearest_published_plowed_m"] == pytest.approx(
                w["path"]["boundary_gap_m"]
                + sum(s["length_m"] for s in w["path"]["segments"] if s["source"] is None)
            )
        if tuple(r["parcels"]) in prior:
            v = prior[tuple(r["parcels"])]
            assert w["path"]["segments"] == v["paths"][v["selected"]]["segments"]
        layers = r["easements"]["layers"]
        for name, src in layers.items():
            assert src["url"] == dd.LAYERS[name] + "/query" and src["query"]
            if src["status"] == "not_checked":
                assert src["reason"]
            else:
                assert all(x["area_m2"] >= 0 for x in src["features"])
        if "40111708101010000" in r["parcels"]:
            assert not layers["state"]["features"] and not layers["mlr"]["features"]
            assert layers["pad_4_1"]["features"][0]["kind"] == "HCAE"
            assert "historic or cultural" in dd.display(r)[2]


def test_live_no_registry_strings():
    import os
    if os.getenv("DD_MT_LIVE") != "1":
        pytest.skip("set DD_MT_LIVE=1 to repeat the live DNRC prepublication check")
    classes, raw = dd.ownership(SITES)
    if len(classes) != len(SITES) or not raw:
        pytest.fail("Cadastral class check unavailable")
    dd.privacy([INDEX, CARDS, *ROWS], raw)
