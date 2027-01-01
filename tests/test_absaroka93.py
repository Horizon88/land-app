"""Offline acceptance checks for the site recovery and the private shortlist."""

import gzip, json, sys, subprocess
from collections import Counter
from pathlib import Path

sys.path.insert(0, "scripts")
from snowrecon_absaroka93 import OUT, DOC, A, read, gate, sp, p, prev, GROUPS
from check_snowrecon_story import safe


def test_pins():
    for module, sha in ((gate, "0105f964"), (sp, "a8a61903")):
        f = Path(module.__file__)
        assert f.read_bytes() == subprocess.check_output(["git", "show", sha + ":scripts/" + f.name])


def test_absaroka_and_carbon():
    d = read(OUT / "recovery.json")
    assert (
        d["carbon"]
        == read(prev.DOC / "summary.json")["carbon"]
        == read(p.DOC / "summary.json")["carbon"]
    )
    assert d["carbon"]["manual"] == "recorded instrument"
    assert d["addition_status"] == "ownership_unverified"
    assert len(d["neighbors"]) == 2 and all(
        not n["same"] and not n["record_present"] for n in d["neighbors"]
    )
    assert set(d["layouts"]) == {A}
    for k, r in d["layouts"].items():
        m = r["measurement"]
        assert m["fit"]["floor_m"] == r["fit"]["floor_m"]
        assert not m["missing"] and all(t["native"] == t["verified"] for t in r["tiles"])
        assert m["gates"]["transport"]["pass"] == bool(m["routes"]["cat"]["line"])
        assert m["gates"]["capacity"]["pass"] == (m["days"] >= 3)
    assert d["layouts"][A] == read(p.OUT / "WY-terrain.json")[A]
    assert m["return_m"] == 196.306396484375 and m["vertical_m"] == 366.3297989674961
    assert 3 - m["days"] == 0.7379763813512632
    assert not m["routes"]["cat"]["clear"] and m["routes"]["return"]["clear"]


def test_transport_and_capacity_independent():
    fit = read(OUT / "recovery.json")["layouts"][A]["fit"]
    for cat, days, status in [(False, 3, "fail"), (True, 2.999999, "near"), (True, 3, "pass")]:
        row = dict(
            drop=200,
            steep_sustained=False,
            road_m=0,
            return_15_25_m=160,
            transport=cat,
            vert_above_floor_m=180,
            ski_ac_above_floor=170,
            models={gate.us.CFG["active"]: dict(days_without_refill=days)},
        )
        assert (
            gate.decision(
                row,
                fit,
                native_verified=True,
                lots=[dict(pad=dict(width_m=0, depth_m=0))] * 2,
                cat_clear=cat,
                descent_clear=True,
                land="clear",
            )
            == status
        )


def test_coverage():
    d = read(OUT / "coverage.json")
    assert set(d) == {k for keys in GROUPS.values() for k in keys}
    for x in d.values():
        assert len(x["sha256"]) == 64 and "tribal" in x["layers"]
        assert abs(x["county_m2"] - x["private_m2"] - x["excluded_m2"] - x["uncovered_m2"]) < 2
    windows = read(OUT / "windows.json")
    assert len(windows) == 552
    assert all(x["cells"] == 1440000 for x in windows.values())
    seen = set()
    counts = Counter()
    selected = set()
    for r in map(json.loads, gzip.open(OUT / "paths.jsonl.gz")):
        safe(r)
        assert r["upper_m"] >= 50 and r["high_m"] >= r["node"][2] + 150
        point = tuple(r["terminal"])
        if point in seen:
            assert r["reason"].startswith("same endpoint")
            continue
        seen.add(point)
        counts[r["region"]] += 1
        assert counts[r["region"]] == r["order"]
        if r["order"] <= 40:
            selected.add(r["id"])
    assert selected == {k for r in read(OUT / "parcels.json").values() for k in r["contacts"]}
    for g, x in read(OUT / "ranges.json").items():
        assert x["count"] == counts[g] and x["checked"] == min(40, counts[g])


def test_prior_and_privacy():
    refs = read(OUT / "citations.json")
    assert "WEC-41017-1710000000101-1710000000103" in {r["id"] for r in refs["warners-east-cascades"]}
    for name, rows in refs.items():
        assert len(rows) == len(read(DOC.parent / name / "index.json")["rows"])
    for file in [*OUT.glob("*.json"), DOC / "summary.json"]:
        safe(read(file))
    for r in read(OUT / "disk.json").values():
        assert r["bytes"] <= 2**31 and r["minimum_before"] >= 6 * 2**30


def test_layouts():
    raw = read(OUT / "parcels.json")
    rows = read(OUT / "layouts.json")
    assert sum("measurement" in r for r in rows.values()) <= 15
    excluded = False
    for k, r in rows.items():
        if r["rule10"] == gate.EXCLUDED:
            excluded = True
        if excluded:
            assert r["status"] == gate.EXCLUDED
        members = [raw[m[:5]]["info"][m[6:]] for m in r["members"]]
        assert 1 <= len(members) <= 5 and len(r["getting_there_km"]) == 7
        if len(members) > 1:
            assert len({a["block"] for a in members}) == 1 and members[0]["block"]
        if "measurement" in r:
            assert not r["prior"] and not excluded and r["fit"]["status"] == "qualified"
            assert all(
                max(l["width_m"], l["depth_m"]) <= 5 for sources in r["layers"] for l in sources.values()
            )
            assert all(t["native"] == t["verified"] for t in r["tiles"])


def test_coverage_holds_and_controls():
    controls = read(OUT / "controls.json")
    assert controls == read(OUT.parent / "snowrecon_us_or3_wa/sources.json")["controls"]
    assert len({r["id"] for r in controls}) == 2
    assert all(
        r["accepted"] and r["same_steep"] and max(map(abs, r["delta"].values())) <= 0.5 for r in controls
    )
    report = read(DOC / "summary.json")
    rows = read(OUT / "layouts.json")
    assert {r["id"] for r in report["native"]} == {k for k, r in rows.items() if "decision" in r}
    assert {r["id"] for r in report["pending"]} == {
        k for k, r in rows.items() if r["status"].startswith("pending_lidar")
    }
    assert {r["id"] for r in report["excluded"]} >= {"41029-401E000000200"}
    assert all(x["status"] == gate.EXCLUDED for x in report["excluded"])
    for k, r in rows.items():
        if "decision" not in r:
            continue
        assert not r["measurement"]["missing"]
        if "usgs" in r:
            assert r["usgs"]["missing"] and r["dogami"]["missing"] == 0
            assert all(len(digest) == 64 for digest in r["dogami"]["exports"].values())
        assert len(r["getting_there_km"]) == 7
        if r["rule10"] != "clear":
            assert r["status"] != "pass"
