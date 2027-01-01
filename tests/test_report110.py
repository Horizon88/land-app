"""Offline checks for the MT96 pair and the capped Montana stop sweep."""

import json, math, sys
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
US = ROOT / "docs/snowrecon_us"
D = US / "report-ready/mt96"
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    from check_snowrecon_story import safe
    from snowrecon_population110 import grounds


def load(name):
    return json.loads((D / (name + ".json")).read_bytes())


def test_mapped_road_isnt_a_right():
    loop = load("loop")
    assert (
        loop["best"]["drop_m"] == 157.9189453125
        and loop["best"]["road_m"] == 784.0867941459047
    )
    assert loop["within"] == loop["above_within"] == 23
    assert loop["fit"]["n"] == 7 and loop["fit"]["r2"] >= 0.4
    assert load("status")["capacity"]["days"] >= 3
    chain = load("crossings")
    assert (
        len(chain) == 2
        and chain[0]["start_m"] == 0
        and chain[0]["end_m"] == chain[1]["start_m"]
    )
    assert math.isclose(sum(x["length_m"] for x in chain), loop["best"]["road_m"])
    assert all(x["public_right"] == "no_record_found" and x["sources"] for x in chain)
    grant = load("grants")["MLRS grant"]["crossings"][0]
    assert (
        grant["attributes"]["CSE_DISP"] == "Authorized"
        and grant["length_m"] == 209.32670730201323
    )
    assert load("status")["legal_access"] == "unknown"
    assert (
        sum(
            v["winter"] == "unresolved"
            for p in ("roads", "south")
            for v in load(p)["segments"]
        )
        == 6
    )


def test_report_and_controls():
    for ext in ["md", "html"]:
        text = (D.parent / ("mt96-157." + ext)).read_text()
        assert "lead" not in text.lower()
        assert "terrain gates met (steep review); open:" in text
        assert (
            "avalanche review: unresolved" in text
            and "reportable_with_stated_unknowns" in text
        )
        assert text.count("no_record_found") >= 3
        safe(text)
    assert not load("status")["comparison"]["enabled"]
    assert not json.loads(
        (ROOT / "data/snowrecon_us_deed_comparison.json").read_bytes()
    )["enabled"]
    assert (
        "2.1502685546875 m under"
        in (US / "discretion-mt/park-49052034401010000.md").read_text()
    )
    assert (
        "Hold for title and winter access"
        in (US / "sweetgrass-result/index.md").read_text()
    )
    assert load("benchmark") == dict(
        lots=["40111708101010000", "40111705101010000", "40111707101010000"],
        drop_m=482.558837890625,
        ends=220020,
        source_matches=True,
    )


def test_stop_replay():
    inventory = load("inventory")
    assert len(inventory) == 967
    seen = set()
    for group, path in [
        ("madison", US / "pending89/review.json"),
        ("meagher", ROOT / "data/snowrecon_us_rank_mt65/294.json"),
    ]:
        source = json.loads(path.read_bytes())
        assert load(group + "/grid")["sha256"] == source["grid"]["sha256"]
        assert all(
            not v["different"] and v["resolution_m"] == 1
            for v in load(group + "/identity")
        )
        for k, v in load(group + "/stops").items():
            key = "+".join(sorted(v["lots"]))
            seen.add(key)
            row = source.get("rows", source.get("layouts"))[k]
            assert v["fit"]["floor_m"] == row["fit"]["floor_m"]
            assert (
                v["longest"]["drop_m"]
                >= row.get("measurement", row)["gates"]["intermediate"]["value"]
            )
            assert v["within"] == 0 and v["closest"]["road_m"] > 1000
            assert inventory[key]["status"] == "enumerated"
    assert len(seen) == 15
    assert sum(v["status"].startswith("pending") for v in inventory.values()) == 165
    for v in inventory.values():
        if v["status"].startswith(("pending", "enumerated")):
            assert any(grounds(x) for x in v["measurements"] if not x["hold"])


def test_public_release():
    for path in D.rglob("*.json"):
        safe(json.loads(path.read_bytes()))
    for p in ["requests", "regional/requests"]:
        for v in load(p).values():
            assert all(
                "?" not in x["url"] and x["free_bytes"] >= 6 * 2**30
                for x in v["requests"]
            )
    assert load("disk")["removed"] and load("disk")["metered"] < 2**30
