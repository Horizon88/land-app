"""Offline scope, privacy, terrain and ownership regression checks."""

import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_weber_blocks as b


def site(k):
    return b.read(b.OUT / (k + ".json"))


def test_blocks():
    row = site(b.PLOT)
    p = b.sh.box(0, 0, 1, 1)
    plots = {"a": p, "b": b.sh.box(1, 0, 2, 1), "c": b.sh.box(1, 1, 2, 2)}
    records = {"a": {"block": 1}, "b": {"block": 2}, "c": {"block": 1}}
    assert not b.same_block("a+b", records)
    assert set(b.connected(plots, records, ["a"])) == {"a"}
    assert row["comparison"]["label"] == "multi_owner_assemblage (3 blocks)"
    assert not row["comparison"]["same_owner"] and not row["comparison"]["passed"]
    assert row["comparison"]["return_m"] == 406.765869140625
    assert [row["contacts"][i]["block"] for i in b.ROOTS] == [1, 2, 3]
    assert len(row["contacts"]) == 11
    assert row["contacts"]["230440007"]["pad"]["status"] == "boundary_review"
    for key, v in row["layouts"].items():
        assert b.same_block(key, row["contacts"]) and len(key.split("+")) <= 5
        if v["status"] == "measured":
            assert v["assessment"] == "unverified" and v["terrain"] == "fail"
            assert v["cat_hits"] == v["return_hits"] == 0
            assert v["exposure"]["source_cell_m"] == 1 and v["traces"]["return_line"]
    best = [row["layouts"][key] for key in row["best"].values()]
    assert [v["return_m"] for v in best] == [
        398.128662109375,
        122.00830078125,
        147.1689453125,
    ]
    assert best[0]["days"] == 2.841977749177906
    assert (
        best[2]["gates"]["intermediate"]["margin"] == -2.8310546875
        and not best[2]["gates"]["capacity"]["pass"]
    )
    assert (
        b.best(
            {
                "a": dict(best[0], terrain="pass"),
                "a+c": dict(
                    best[0],
                    terrain="steep terrain review",
                    return_m=best[0]["return_m"] + 1,
                ),
            },
            1,
        )
        == "a"
    )


def test_sources_and_floor():
    row = site(b.PLOT)
    prior = b.read(b.prev.OUT / (b.PLOT + ".json"))
    assert row["fit"]["floor_m"] == prior["floor_m"]
    assert [w["url"] for w in row["dem"]["windows"]] == [
        w["url"] for w in prior["dem"]["windows"]
    ]
    for k in [b.PLOT, b.MAIN[0]["id"]]:
        d = site(k)
        assert b.u.qualified(d["fit"])
        for w in d["dem"]["windows"]:
            assert "/Elevation/1m/" in w["url"]
            if not w["cog"]:
                assert w["native"] == w["encoded"]
    with patch.object(b.u, "tiles", side_effect=AssertionError("no mosaic")) as mosaic:
        with (
            patch.object(b, "read", return_value=site(b.MAIN[1]["id"])["fit"]),
            pytest.raises(AssertionError),
        ):
            b.terrain(b.MAIN[1])
        mosaic.assert_not_called()
    iron = site(b.IRON)
    assert iron["same_owner"] == "unverified" and iron["fields"] == [["OWN_TYPE"], []]
    assert not any(v["trust_envelope_records"] for v in iron["lots_by_id"].values())
    assert "ironcountyut.gov" not in Path(b.__file__).read_text()


def test_citations_and_reserves():
    d = {r["rank"]: site(r["id"]) for r in b.R}
    assert set(d) == {57, 71, 73, 76, 79, 82, 83, 87, 90}
    assert len(d[73]["layouts"]) == 15
    old = b.u.old()
    for key, v in d[73]["layouts"].items():
        assert v == old[key]
    assert d[79]["contacts"]["26-24-000-0001"]["pad"]["depth_m"] == 10.429196118372674
    assert d[71]["fit"]["floor_m"] is None
    assert {rank for rank, v in d.items() if v.get("handoff")} == {76, 82}
    for r in b.RES:
        v = d[r["rank"]]
        assert v["fit"]["n"] == 5 and v["rule10"]["status"] == "unresolved"
        assert (
            v["rule10"]["gap_m"] > 5 and not v["rule10"]["measured"] and "dem" not in v
        )
        assert set(v["coordination"]) == set(b.A)


def test_scoped_privacy_and_meter():
    run = b.read(b.OUT / "run.json")
    assert (
        0 < run["reserved_bytes"] <= run["limit"] == 2**31
        and run["minimum_sample"] >= 5 * 2**30
    )
    cards = b.read(b.OUT / "cards.json")
    assert set(cards) == {r["id"] for r in b.R + b.u.UT}

    def visit(v):
        if isinstance(v, dict):
            for k, val in v.items():
                if k != "same_owner":
                    assert not re.search(
                        "owner|address|mailing|taxpayer|registry|assessment_code|person",
                        k,
                        re.IGNORECASE,
                    )
                visit(val)
        if isinstance(v, list):
            for val in v:
                visit(val)

    for file in b.OUT.glob("*.json"):
        visit(b.read(file))
    for k in cards:
        v = site(k)
        assert not v["lead"] and len(v["travel_km"]) == 7
        for c in v.get("contacts", {}).values():
            assert c["block"] is None or type(c["block"]) is int
            assert c["kind"] in {
                "company_or_llc",
                "government",
                "timber_or_resource_company",
                "unverified",
                "unknown",
                "family_trust_or_estate",
            }


def test_rule10_exclusion_follows_lot():
    row = site(b.PLOT)
    status = "not a lead: resort or club land"
    assert row["rule10"] == row["comparison"]["rule10"] == status
    for key, v in row["layouts"].items():
        assert not v["lead"]
        assert (v["rule10"] == status) == ("230440010" in key.split("+"))
    assert b.read(b.OUT / "handoff.json")[b.PLOT]["excluded_blocks"] == ["2"]
