"""Run 97 prefilter, live gate boundary and publication checks."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_furano_roads as run
from check_snowrecon_furano_roads import public


def report():
    return json.loads((run.ROOT / run.REPORT).read_bytes())


def test_union():
    assert run.road_gate(2000, None, {}) == "osm"
    assert run.road_gate(2000.0001, None, {}) is None
    for category in ("国道", "都道府県道", "市町村道"):
        tags = dict(rdCtg=category, state="通常部")
        assert run.road_gate(None, 2000, tags) == "gsi"
        assert run.road_gate(2001, 2000.0001, tags) is None
        assert run.road_gate(2001, 2000, dict(tags, lfSpanTo="expired")) is None
        assert run.road_gate(None, 100, dict(tags, state="closed")) is None
    for category in ("その他", "市区町村道等"):
        assert run.road_gate(2001, 100, dict(rdCtg=category, state="通常部")) is None


def test_shared_modules_unmodified():
    paths = [
        Path(module.__file__).resolve().relative_to(run.ROOT)
        for module in (
            run.b,
            run.bst,
            run.c,
            run.grid,
            run.old,
            run.resume,
            run.inputs,
            run.b.lidar,
        )
    ]
    assert run.grid.terrain_screen.__module__ == "snowrecon_opportunity"
    assert run.bst.evaluate.__module__ == "snowrecon_bst"
    if (run.ROOT / ".git").exists():
        subprocess.run(
            [
                "git",
                "diff",
                "--exit-code",
                "HEAD",
                "--",
                *paths,
                run.inputs.POLICY,
                run.inputs.GRID,
            ],
            cwd=run.ROOT,
            check=True,
        )


def test_census():
    data = report()
    rows = run.scope()
    for k, r in data["cells"].items():
        assert rows[k]["screen"] == "road"
        assert r["v1"] == rows[k]["v1"]
        assert r["admitted"] == (r["v1"] == "pass" and r["road"] == "gsi")
        assert r["absent"] <= r["tiles"]
    for group, d in data["groups"].items():
        for town, t in d["towns"].items():
            assert t["v1"] == t["admitted"] + t["beyond"] + t["unknown"]
            assert t["v1"] == sum(
                r["town"] == town and r["v1"] == "pass" for r in data["cells"].values()
            )
        if d["backup"]:
            assert group == "furano-core"
            assert set(d["queue"]) == {
                k
                for k, r in rows.items()
                if r["screen"] == "parcel_unknown"
                and r["v1"] == "pass"
                and r["town"] in run.GROUPS[group]
            }


def test_budget_and_coverage():
    for group, d in report()["groups"].items():
        slots, tiles = run.CAPS[group]
        assert d["slots"] <= slots and d["tiles"] <= tiles
        budget = run.c.Budget(tiles=tiles, components=slots)
        assert budget.reserve(set(range(tiles)), slots)
        assert not budget.reserve({tiles}, 0)
        assert not budget.reserve(set())
        for row in d["trials"]:
            if row["gate"] == "coverage":
                assert row["certificate"] in (
                    "ineligible",
                    "indeterminate",
                    "certified fail",
                )


def test_dedup():
    used, hashes = run.claimed()
    assert used and hashes
    for s in report()["sites"]:
        refs = run.bst.parcel_keys(s["town"], s["map"]["parcels"])
        assert refs.isdisjoint(used)
        used.update(refs)
        assert hashes.isdisjoint(s["audit"]["hashes"])
        hashes.update(s["audit"]["hashes"])


def test_discretion_boundaries():
    def review(median, p25):
        return run.resume.exception(
            dict(relief_1a=150, return_msr=dict(median=median, p25=p25))
        )

    assert review(145, 135)[1]["shortfall_m"] == "5"
    assert not review(144.999999, 135)
    assert not review(149, 134)


def test_public_fields():
    data = report()
    public(data)
    for key in ("owner", "policy", "mesh_src"):
        with pytest.raises(ValueError):
            public({"results": [{key: None}]})
    assert (run.ROOT / run.PACKET).read_text() == run.packet(data["sites"])


def test_reviewed_fields():
    from check_snowrecon_privacy import check_furano_roads, furano_fields

    check_furano_roads()
    data = run.inputs.cached_payload(run.REPORT)
    box = next(iter(data["cells"].values()))["box"]
    box["properties"] = {}
    with pytest.raises(ValueError, match="geometry"):
        furano_fields(data)
    del box["properties"]
    box["type"] = "LineString"
    with pytest.raises(ValueError, match="geometry"):
        furano_fields(data)
