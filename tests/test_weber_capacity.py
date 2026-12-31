"""Offline checks for the eight read-only capacity follow-ups."""

import re
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_weber_capacity as c


def row(k):
    return c.read(c.OUT / (k + ".json"))


def test_weber():
    a = row(c.PLOT)
    assert set(a["blocks"]) == {"1", "3"}
    assert a["contacts"]["230440007"]["pad"]["depth_m"] == 19.445588694412244
    assert a["fit"]["floor_m"] == 2171.818154525809
    assert a["layouts"]["230440009"]["return_m"] == 398.128662109375
    assert a["layouts"]["230440012"]["return_m"] == 147.1689453125
    assert not c.b.same_block("230440009+230440010", a["contacts"])
    for s in [a, row(c.W57["id"])]:
        assert s["outcome"] == "no_same_owner_addition_clears"
        for key, v in s["layouts"].items():
            assert c.b.same_block(key, s["contacts"]) and len(key.split("+")) <= 5
            assert v["status"] in ("disconnected", "measured")
            if v["status"] == "measured":
                assert not c.clears(v) and v["days"] < 3
                assert v["return_m"] == v["gates"]["intermediate"]["value"]
                assert v["cat_hits"] == v["return_hits"] == 0
    assert row("handoff") == {}


def test_steep_and_capacity():
    root = row(c.PLOT)["layouts"]["230440009"]
    sample = dict(
        root,
        gates={**root["gates"], "capacity": {"pass": True}, "steep": {"pass": False}},
        road_link={"connected": True},
    )
    assert not c.clears(dict(sample, days=2.99999))
    assert c.clears(dict(sample, days=3))
    assert not c.clears(dict(sample, days=3, return_clear=False))
    assert root["return_m"] > 150


def test_geometry_only(tmp_path, monkeypatch):
    site = row(c.IRON)
    assert site["outcome"] == "ownership_unverified"
    pair = "D-0316-0319-0000+D-0342-0000-0000"
    assert site["layouts"][pair]["return_m"] == 149.173095703125
    assert len(site["layouts"]) == 46
    for pid in set(site["contacts"]) - set(pair.split("+")):
        assert c.n.key(pair.split("+") + [pid]) in site["layouts"]
    assert all(
        v["assessment"] == "ownership_unverified" for v in site["layouts"].values()
    )
    assert "ironcountyut.gov" not in Path(c.__file__).read_text()
    monkeypatch.setattr(c.u, "W", tmp_path)
    with patch.object(c.mt, "metered") as http:
        http.return_value.raise_for_status.side_effect = RuntimeError("403")
        with pytest.raises(RuntimeError, match="403"):
            c.u.get("https://example.invalid")
        http.assert_called_once()


def test_sources():
    for k in [c.PLOT, c.IRON, c.W57["id"]]:
        s = row(k)
        for key, v in s["layouts"].items():
            if "citation" in v:
                path, ref = v["citation"].split("#/layouts/")
                assert key == ref
                old = c.read(c.OUT.parent / path)["layouts"][ref]
                assert old["status"] == "measured"
                for f in ["return_m", "days", "road_m", "cat_hits", "return_hits"]:
                    assert old[f] == v[f]
        for w in s.get("dem", {}).get("windows", []):
            assert "/Elevation/1m/" in w["url"]
            if not w["cog"]:
                assert w["native"] == w["encoded"]
    assert row(c.RICH["id"])["outcome"] == "boundary_verify"
    assert [v["depth_m"] for v in row(c.RICH["id"])["sources"].values()] == [
        10.429196118372674,
        11.394103745815606,
        9.464334756643296,
    ]
    p = c.sh.box(0, 0, 100, 100)
    for width in [4.999, 5, 5.001]:
        assert (c.u.stats(p, c.sh.box(0, 0, width, 100))["status"] == "strip") == (
            width <= 5
        )


def test_floor_first():
    for r, count in zip(c.R, [2, 12, 13, 6]):
        d = row(r["id"])
        assert d["fit"]["n"] == count and not c.u.qualified(d["fit"])
        assert "dem" not in d and d["outcome"] == "no_r0_floor"
        with (
            patch.object(c.b, "read", return_value=d["fit"]),
            patch.object(c.u, "tiles") as mosaic,
            pytest.raises(AssertionError),
        ):
            c.b.terrain(r)
        mosaic.assert_not_called()


def test_scoped_privacy_and_meter():
    run = c.read(c.OUT / "run.json")
    assert (
        0 < run["reserved_bytes"] <= run["limit"] == 2**31
        and run["minimum_sample"] >= 5 * 2**30
    )
    cards = c.read(c.OUT / "cards.json")
    assert set(cards) == {r["id"] for r in c.R + c.u.UT + [c.W57, c.RICH]}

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

    for file in c.OUT.glob("*.json"):
        visit(c.read(file))
    for k in cards:
        v = row(k)
        assert not v["lead"] and len(v["travel_km"]) == 7
        for lot in v.get("contacts", {}).values():
            assert lot["block"] is None or type(lot["block"]) is int
            assert lot["kind"] in {
                "company_or_llc",
                "government",
                "timber_or_resource_company",
                "unverified",
                "unknown",
                "family_trust_or_estate",
                "ranch_entity",
            }


def test_affiliation_and_iron_limits():
    s = row(c.W57["id"])
    assert all(v["same_unit"] for v in s["control"].values())
    assert s["contacts"]["230120211"]["block"] != s["contacts"]["231280034"]["block"]
    assert all(
        v["rule10"] == "not a lead: resort or club land" for v in s["layouts"].values()
    )
    iron = row(c.IRON)
    assert iron["layouts"][iron["best_pair"]]["return_m"] == 149.181396484375
    assert iron["layouts"][iron["best_return"]]["return_m"] == 159.043212890625
    assert sum(v["status"] == "measured" for v in iron["layouts"].values()) == 20
