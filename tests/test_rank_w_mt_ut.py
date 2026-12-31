import json
import re
import sys
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_rank_w_mt_ut as r


def sites():
    return {k: r.read(r.OUT / (k + ".json")) for k in r.scope}


def test_scope_and_meter():
    records = sites()
    assert {v["rank"]: k for k, v in records.items()} == {
        11: "MT-O64",
        13: "MT-O79",
        14: "UT-WEBER-230440009--230440010",
        19: "MT-O70",
        22: "UT-IRON-D-0316-0319-0000",
    }
    assert (
        records.keys()
        == r.read(r.OUT / "cards.json").keys()
        == r.read(r.OUT / "handoff.json").keys()
    )
    b = r.read(r.OUT / "budget.json")
    assert min(b["start_free_kib"], b["end_free_kib"]) >= 5 * 2**20
    assert 0 < b["reserved_bytes"] + b["county_query_allowance"] <= b["limit"] == 2**31
    for k, v in records.items():
        assert v["before"].keys() == {
            "contacts",
            "layouts",
            "parent_1m",
            "best_1m",
            "exposure",
            "margins",
        }
        assert len(v["travel_km"]) == 7
        assert v["outcome"] == "pending"
        if v["best"]:
            assert v["layouts"][v["best"]]["assessment"] == "unverified"
        assert v["id"] == k
        assert all(i in v["lots"] or x["contacts"] for i, x in v["contacts"].items())
        assert not any(i in v for i in ("tier", "score_change", "verdict"))
        for x in v["contacts"].values():
            assert x["block"] in (None, k)
            assert x["class"] in ("private", "public or unverified")
            for c in x["contacts"].values():
                if c["type"] == "corner":
                    assert not c["connected"] and c["shared_m"] == 0
            if x.get("overlap"):
                assert (x["overlap"]["max_depth_m"] <= 5) == (
                    x["overlap"]["status"] == "strip"
                )
        for key, x in v["layouts"].items():
            assert len(key.split("+")) <= 5
            if x["status"] == "measured":
                assert x["missing_cells"] == 0
                assert x["gates"]["intermediate"]["value"] == x["return_m"]
                if x["return_m"] > 0:
                    assert x["exposure"]["flow"] == "D8"
                if x["steep_review"]:
                    assert x["cat_hits"] == x["return_hits"] == 0


def test_no_remeasurement():
    claims = r.read(r.n.CLAIMS)
    for k, v in sites().items():
        if not k.startswith("UT-"):
            continue
        assert v["claim"] == claims[v["parent"]]
        assert v["previous_layouts"] == r.prior(k)
        assert all("50cm" in name for name in v["ugrc_excluded"])
        for key, x in v["layouts"].items():
            if key in claims or key in v["previous_layouts"]:
                assert x["status"] == "prior" and "return_m" not in x
        for w in v["dem"]["windows"]:
            if not w["cog"] and "window" in w:
                assert w["native"] == w["encoded"]
    weber = sites()["UT-WEBER-230440009--230440010"]
    assert sum(v["status"] == "prior" for v in weber["layouts"].values()) == 6
    assert all(
        x["county_contacts"].keys() == x["contacts"].keys()
        for x in weber["contacts"].values()
    )


def test_montana_evidence():
    records = sites()
    assert (
        records["MT-O64"]["terrain_by_lot"]["04219918301010000"]["band_missing"] == 396
    )
    assert records["MT-O79"]["terrain_by_lot"]["04209328101020000"]["missing"] == 46439
    assert (
        records["MT-O70"]["contacts"]["04232405101010000"]["reason"]
        == "boundary_review"
    )
    for k in r.MT:
        assert records[k]["fit"]["floor_m"] is None
        assert all(
            v["status"] != "measured" or v["assessment"] == "fail"
            for v in records[k]["layouts"].values()
        )


def test_edges_and_retention():
    box = r.sh.box
    p = box(0, 0, 100, 100)
    assert not r.contact(p, box(100, 100, 120, 120))["connected"]
    for depth in (4.99, 5.01):
        c = r.contact(p, box(100 - depth, 0, 200, 100))
        assert abs(c["depth_m"] - depth) < 1e-5 and c["connected"] == (depth < 5)
    parent = {
        "status": "measured",
        "assessment": "pass",
        "cat_hits": 0,
        "return_hits": 0,
        "road_link": {"connected": True},
        "return_m": 160,
    }
    high = {"a": {"high": True, "band_missing": 0}}
    assert (
        r.best(
            {
                "a": parent,
                "a+b": dict(parent, assessment="steep terrain review", return_m=190),
            },
            ["a"],
            high,
        )
        == "a"
    )


def test_private_fields():
    def visit(x):
        if isinstance(x, dict):
            for key, value in x.items():
                assert not re.search(
                    "owner|address|mailing|registry|person|assessment_code|taxpayer",
                    key,
                    re.IGNORECASE,
                )
                visit(value)
        elif isinstance(x, list):
            for item in x:
                visit(item)

    for f in r.OUT.glob("*.json"):
        visit(json.loads(f.read_text()))


def test_iron_is_handoff_only():
    k = "UT-IRON-D-0316-0319-0000"
    site = sites()[k]
    assert site["best"] == site["parent"] + "+D-0342-0000-0000+D-0342-0001-0000"
    best = site["layouts"][site["best"]]
    assert best["return_m"] == 159.043212890625
    assert best["cat_hits"] == best["return_hits"] == 0
    assert best["assessment"] == "unverified"
    h = r.read(r.OUT / "handoff.json")[k]
    assert not h["lead"] and len(h["added_to_best"]) == 2
    for i in h["added_to_best"]:
        assert site["contacts"][i]["lir"]["same_geometry"]
        assert site["contacts"][i]["ugrc"]["records"] == 3
    pair = site["layouts"][site["parent"] + "+D-0342-0000-0000"]
    assert pair["terrain_assessment"] == "discretion"
    assert pair["shortfall"]["margin"] == -0.826904296875


def test_weber_whole_ids_and_no_forest_claim():
    row = sites()["UT-WEBER-230440009--230440010"]
    assert row["best"] == "230440009+230440010+230440012"
    assert row["forest_layout"] is None
    assert row["contacts"]["230440012"]["ugrc"]["symmetric_difference_m2"] > 0
    assert all(v["lir"]["same_geometry"] for v in row["contacts"].values())
    assert row["layouts"][row["best"]]["return_m"] == 406.765869140625
    assert all(v["missing"] == 0 for v in row["terrain_by_lot"].values())
    assert row["contacts"]["230440007"]["reason"] == "boundary review"
