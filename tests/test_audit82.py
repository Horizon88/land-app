"""Offline checks of the frozen comparison, private ledgers and regional screen."""

import sys, json, gzip
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_audit82 as a
    from check_snowrecon_story import safe
audit, blocks, region = [
    a.read(a.DOC / (i + ".json")) for i in ("audit", "blocks", "regional")
]


def test_inventory():
    assert sorted(i for x in audit.values() for i in x["ranks"]) == list(range(1, 561))
    assert sum(len(x.get("comparisons", [])) for x in audit.values()) == 132
    assert sum("alternative_to" in x for x in audit.values()) == 10
    assert sum("shadow" in x for x in audit.values()) == 40
    for k, x in audit.items():
        assert set(x["cells"]) == set("R1 R2 R6 R4 S4 R5 M1".split())
        assert all(
            s.startswith(("done • ", "gap • ")) and "/" in s
            for s in x["cells"].values()
        )
        assert len(x["travel"]) == 7
        if x["scope"] == "B" and k != "MT-U08":
            assert x["fit"]["status"] == a.gate.floor_status(x["fit"])
        if x.get("floor_change_m"):
            assert x["fit"]["floor_m"] != x["earlier_floor_m"]
        if x.get("best"):
            assert x["best_lidar"]["lots"] in audit
    assert sum(bool(x.get("floor_change_m")) for x in audit.values()) > 1500
    assert audit["MT-U08"]["lots"] == []


def test_exclusions():
    for st, county, lot, expected in [
        ("OR", "", "", "UsaA"),
        ("WY", "", "", "UsaA"),
        ("MT", "Ravalli", "", "UsaC"),
        ("ID", "", "", "UsaC"),
        ("AK", "", "", "UsaC"),
        ("UT", "", "16-014-0002", "UsaD"),
        ("NV", "", "8340014", "UsaD"),
        ("MT", "Madison", "25033211101010000", "B"),
    ]:
        assert a.scope(
            dict(state=st, county=county, names=[], lots=[lot], ranks=[])
        ).startswith(expected)
    assert sum(x["scope"].startswith("#592") for x in audit.values()) == 2


def test_native_and_land():
    assert (
        region["module"]
        == a.idaho.blob(a.gate.__file__)
        == "639e9d5b48280e4d83a252400cbc9f5b9386950d"
    )
    for d, total in [(blocks, 114), (region, 13)]:
        assert sum("measurement" in x for x in d["layouts"].values()) == total
        for x in d["layouts"].values():
            assert 1 <= len(x["lots"]) <= 3 and not x["promote"] and not x["claim"]
            assert x["decision"] != "pass" and len(x["travel_km"]) == 7
            assert {d["ledger"][i]["block"] for i in x["objects"]} == {x["block"]}
            if "measurement" not in x:
                continue
            assert x["boundary_ok"] and x["land"] != a.gate.EXCLUDED
            assert x["fit"]["status"] == "qualified"
            assert all(a.a.m.permitted(d["ledger"][i]["sources"]) for i in x["objects"])
            m = x["measurement"]
            assert m["missing"] == 0 and x["exposure"] is not None
            assert x["under_150_m"] == 150 - m["return_m"]
            assert a.gate.us.evaluate(a.raw_inputs(m))["gates"] == m["gates"]
            assert all(
                t["valid"] and not t["different"] and t["resolution_m"] == 1
                for t in d["grids"][x["grid"]]["tests"]
            )
    for i in ["MT-11", "MT-12"]:
        v = blocks["roots"][i]
        assert (
            len(set(v["blocks"])) > 1 and audit[a.key(v["lots"])]["grouping"] == "mixed"
        )
    assert sorted(x["missing"] for x in region["missing_grids"].values()) == [
        496108,
        1343195,
    ]


def test_regional_benchmark():
    b = region["benchmark"]
    assert b["group"] == "Crazy" and b["status"] == "already cited #567"
    assert set(b["lots"]) == set(a.edge.ob.SWEET_IDS[:3])
    assert (b["floor_m"], b["return_m"], b["vertical_m"]) == (
        2236.420707153126,
        482.558837890625,
        804.4054647218741,
    )
    assert b["decision"] == "steep terrain review"
    assert {
        x["lot"] for x in b["controls"][-3:] if x["land"] == a.gate.EXCLUDED
    } == set(a.idaho.YC)
    flags = [x["land"] == a.gate.EXCLUDED for x in region["layouts"].values()]
    assert flags == sorted(flags) and sum(flags) == 4
    flags = [v.get("land") == a.gate.EXCLUDED for v in audit.values()]
    assert flags == sorted(flags) and sum(flags) == 5
    assert all(v["exclusion"] for v in list(audit.values())[-5:])
    assert all(x["status"] == "floor_near_miss" for x in region["near"].values())
    assert len(region["near"]) == 59
    with gzip.open(a.OUT / "paths.jsonl.gz") as f:
        paths = [json.loads(line) for line in f]
    assert (
        len(paths) == sum(x.get("kept", 0) for x in region["groups"].values()) == 8078
    )
    assert all(
        a.gate.shortlist(x["drop_m"], a.r.CAL["corridor"]["calibration"])["keep"]
        for x in paths
    )
    assert (
        region["prior"] + region["screened"] + region["pending"] + region["excluded"]
        == region["total"]
    )
    assert not set(a.read(a.us("gate74/coverage.json"))["windows"]).intersection(
        a.read(a.OUT / "windows.json")
    )


def test_privacy_budget_claims():
    for d in (region, blocks, audit, a.read(a.OUT / "windows.json")):
        safe(d)
    for run in region["runs"].values():
        assert run["minimum_free"] >= 5 * 2**30 and 0 < run["bytes"] <= 2**31
    lots = [i for k in a.read(a.us("lidar_claims.json")) for i in k.split("+")]
    assert len(lots) == len(set(lots))
