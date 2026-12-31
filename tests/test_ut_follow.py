"""Offline regressions for v20.60 Utah."""

import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_ut_follow as a


def site(k):
    return a.read(a.OUT / (k + ".json"))


def test_unkeyed():
    row = site(a.PLOT)
    assert row["origin"] == a.W57["id"]
    assert row["outcome"] == "no_same_owner_addition_clears"
    assert row["days"] == 2.841977749177906 and row["return_m"] == 398.128662109375
    assert len(row["unkeyed"]) == 2
    for v in row["unkeyed"]:
        assert v["id"] is None and v["block"] is None
        assert [m["id"] for m in v["joins"] if m["equal"]] == [None]
        assert [m["id"] for m in v["assessor"] if m["covers_interior"]] == [None]
        assert (
            v["area_m2"]
            == a.transform(a.mt.edge.xy, a.sh.geometry.shape(v["geometry"])).area
        )


def test_per_source():
    lot = {
        "private": True,
        "tribal": False,
        "cuts": {str(i): {"depth_m": 5, "status": "strip"} for i in range(3)},
    }
    assert a.eligible(lot)
    assert not a.eligible(dict(lot, tribal=True))
    for cut in lot["cuts"].values():
        cut["depth_m"] = 5.000001
        assert not a.eligible(lot)
        cut["depth_m"] = 5
    rich = site(a.RICH["id"])
    assert len(rich["contacts"]) == 7 and not rich["layouts"]
    for v in rich["contacts"].values():
        assert not a.eligible(v) and len(v["cuts"]) == 3
    t = rich["trimmed"]
    assert (
        not t["lead"]
        and not t["claim"]
        and t["assessment"] == "trimmed_footprint (requires survey)"
    )
    assert (
        t["return_m"] == 146.356689453125
        and t["shortfall"]["margin"] == -3.643310546875
    )
    assert t["area_m2"] == a.sh.geometry.shape(t["geometry_5070"]).area
    assert t["cat_hits"] == t["return_hits"] == 0


def test_iron():
    d = site(a.IRON)
    old = a.read(a.c.OUT / (a.IRON + ".json"))
    assert len(d["contacts"]) == 17 and d["layouts"].keys() == old["layouts"].keys()
    assert len(d["layouts"]) == 46
    for key, v in d["layouts"].items():
        assert v["assessment"] == "ownership_unverified"
        assert v["citation"].endswith("#/layouts/" + key)
        assert v["status"] == old["layouts"][key]["status"]
        assert all(a.eligible(d["contacts"][i]) for i in key.split("+"))
        assert list(v["depth_m"].values()) == [0, 0, 0]
    assert "ironcountyut.gov" not in Path(a.__file__).read_text()


def test_order():
    for r, count in zip(a.R, [13, 11, 20, 11, 9]):
        row = site(r["id"])
        assert row["fit"]["n"] == count
        if r["rank"] != 151:
            assert not a.u.qualified(row["fit"]) and "dem" not in row
    with (
        patch.object(a.b, "terrain") as measure,
        patch.object(a, "read", return_value=site(a.R[0]["id"])["fit"]),
        pytest.raises(AssertionError),
    ):
        a.fill151()
    measure.assert_not_called()
    with (
        patch.object(a.b, "prepare") as prepare,
        patch.object(
            a,
            "read",
            side_effect=[
                site(a.R[2]["id"])["fit"],
                {
                    "complete_references": 77,
                    "status": "not a lead: resort or club land",
                },
            ],
        ),
        pytest.raises(AssertionError),
    ):
        a.fill151()
    prepare.assert_not_called()


def test_weber_screen():
    row = site(a.R[2]["id"])
    checks = row["rule10"]
    root = checks["230110005"]
    assert (
        not root["record_match"]
        and not root["full_unit_match"]
        and root["complete_references"] == 77
    )
    assert root["high_value"] and checks["230110010"]["high_value"]
    assert len(row["contacts"]) == 10 and len(row["layouts"]) == 3
    for key, v in row["layouts"].items():
        assert a.b.same_block(key, row["contacts"])
        assert all(
            checks[i]["houses"] == 1 and checks[i]["overlap_m2"] == 0
            for i in key.split("+")
        )
        assert v["assessment"] == "unverified" and not v["claim"] and not v["lead"]
        assert (
            v["cat_hits"] == v["return_hits"] == 0
            and v["exposure"]["source_cell_m"] == 1
        )
        assert not v["missing_cells"] and v["traces"]["return_line"]
        for w in row["dem"][v["windows"][0]]["windows"]:
            assert "/Elevation/1m/" in w["url"]
    assert not a.c.clears(dict(row["layouts"]["230110005"], days=2.99999))


def test_scope_privacy():
    assert set(site("cards")) == {a.PLOT, a.IRON, a.RICH["id"], *[r["id"] for r in a.R]}
    assert not site("handoff")
    for k in site("cards"):
        v = site(k)
        assert not v["lead"] and len(v["travel_km"]) == 7
        for lot in v.get("contacts", {}).values():
            assert lot.get("block") is None or type(lot["block"]) is int
            assert lot.get("kind") in (
                None,
                "company_or_llc",
                "government",
                "ranch_entity",
            )
    for f in a.OUT.glob("*.json"):
        assert not re.search(
            r'"[^"]*(?:address|mailing|owner_name|taxpayer|registry|assessment_code|person|serial_num|account_num)[^"]*"\s*:',
            f.read_text(),
            re.IGNORECASE,
        )
    run = site("run")
    assert 0 < run["reserved_bytes"] <= run["limit"] == 2**31
    assert run["minimum_sample"] >= 5 * 2**30


def test_operating_screen_before_lidar():
    d = site(a.R[2]["id"])
    op = d["operating"]
    assert op["buffer_m"] == 25 and set(op["files"]) == {"ski_areas", "lifts", "runs"}
    assert op["lots"].keys() == d["rule10"].keys()
    assert not any(v["inside"] for v in op["lots"].values())
    op["lots"]["230110005"]["inside"] = True
    with (
        patch.object(a, "read", side_effect=[d["rule10"], op]),
        patch.object(a.b, "terrain") as terrain,
        pytest.raises(AssertionError),
    ):
        a.measure151()
    terrain.assert_not_called()
