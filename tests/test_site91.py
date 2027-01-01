"""Offline v20.91 site, screening and non-promotion checks."""

import sys, json, gzip, hashlib
from pathlib import Path
from collections import Counter
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_site91 as s
    import snowrecon_search_gate2_private as sp
    from check_snowrecon_story import safe


def evidence(name):
    return s.read(s.OUT / (name + ".json"))


def test_distinct_and_reference():
    data = evidence("site")
    assert len({tuple(sorted(x["lots"])) for x in data["layouts"].values()}) == 5
    assert data["reference_lot"] == s.reference_lot == "25069429101010000"
    assert data["travel"] == s.parent["rows"][s.reference_lot]["travel"]
    assert len(data["travel"]) == 7
    assert data["max_overlap_m"] == 1.2603076897720245
    assert len(data["identity"]) == 4 and all(
        t["valid"] and not t["different"] and t["resolution_m"] == 1
        for t in data["identity"]
    )
    assert data["external_count"] == 17 and len(data["reach"]) == 9
    assert sum(x["intersects_road_sample"] for x in data["reach"].values()) == 4
    adj = evidence("neighbours")
    assert set(adj) == set(data["layouts"][s.reference_lot]["lots"])
    assert all(x["boundary"]["kind"] for group in adj.values() for x in group.values())
    assert Counter(x["reason"] for x in evidence("subsets").values()) == {
        "fail": 15,
        "disconnected after clipping": 28,
    }
    routes = evidence("routes")
    for i, x in data["layouts"].items():
        assert set(x["lots"]) == set(s.l.prior["parent"]["lots"]) | {i}
        assert x["fit"] == s.parent["rows"][i]["fit"]
        assert x["rule10"] == "unresolved" and x["terrain"] == "steep terrain review"
        assert x["easement"]["easement_label"] == "near_total"
        assert x["exposure"]["area_m2"] == 11606
        m = x["measurements"]
        assert m["vertical_m"] == (
            190.1518161781114 if i == "25059905101010000" else 206.01996404958322
        )
        assert m["steep_max_run_m"] == 150 and m["cat_clear"] and m["return_line_clear"]
        assert (
            routes[i]["return_line"]["polyline"] == s.parent["rows"][i]["return_line"]
        )
        assert (
            routes[i]["return_line"]["vertical_m"] == m["return_m"] == 175.6771240234375
        )
        for line in routes[i].values():
            assert len(line["polyline"]) > 1 and line["max_deg"] < 35
    text = (s.US / "discretion-mt/FSE-19-recovery.md").read_text().lower()
    assert "lead" not in text and "pass" not in text
    safe(text)


def test_control_status():
    data = evidence("screen")
    s.l.require_land_screen(data)
    assert len(data["ledger"]) == 9
    assert all(not x["built"] and not x["high_value"] for x in data["ledger"].values())
    assert not any(x["tuple_match"] for x in evidence("indirect")["checks"].values())
    assert evidence("indirect")["principal"] == "unknown"


def test_coverage():
    d = evidence("union")
    assert d["rows"] == 715908
    h = hashlib.sha256(
        "".join(
            k + " " + v["sha256"] + "\n" for k, v in sorted(d["windows"].items())
        ).encode()
    ).hexdigest()
    assert d["sha256"] == h
    assert len(d["windows"]) == 2787
    assert {k for k, x in d["windows"].items() if x["status"] == "pending"} == set(
        evidence("gaps")["windows"]
    )
    gaps = evidence("gaps")
    assert (
        gaps["refetch"]["status"] == gaps["http"] == 404 and len(gaps["windows"]) == 12
    )
    assert (
        len(gaps["grids"]) == 10
        and len({tuple(sorted(t["lots"])) for t in gaps["grids"].values()}) == 9
    )
    assert all(
        t["missing"] and t["decision"] == "pending_lidar_final"
        for t in gaps["grids"].values()
    )
    # Git blobs at a8a61903 (private traversal) and 0105f964 (gate).
    assert s.l.idaho.blob(sp.__file__) == "377e3a9d835fc5ccb0bbb93c669b74cc834bf949"
    assert s.l.idaho.blob(s.gate.__file__) == "639e9d5b48280e4d83a252400cbc9f5b9386950d"


def test_s2p_traversal():
    d = evidence("regional")
    union = evidence("union")["windows"]
    assert set(d["windows"]) == {
        k for k, x in union.items() if x["status"] == "full scan"
    }
    assert len(d["windows"]) == 1703
    expected = {
        "Crazies": 1029,
        "SW": 765,
        "Front": 186,
        "Castles": 72,
        "west MT": 1847,
        "Absaroka-Beartooth": 14,
        "Ravalli": 106,
        "Other MT": 7,
    }
    assert {k: x["s2p"] for k, x in d["groups"].items()} == expected
    control = d["control"]
    assert control["rank"] == 8 and control["native_m"] == 482.558837890625
    assert set(control["lots"]) == {
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    }
    assert control["terrain"] == "steep terrain review"
    with gzip.open(s.OUT / "paths.jsonl.gz") as f:
        rows = [json.loads(line) for line in f]
    assert len(rows) == 4026
    safe(rows)
    ratio = s.l.v.r.CAL["corridor"]["calibration"]
    for row in rows:
        k = row["id"].split(".")[0]
        assert len(d["windows"][k]["source_sha256"]) == 64
        assert (
            row["drop_m"] * ratio["p90"] >= 150
            and row["rank_m"] == row["drop_m"] * ratio["median"]
        )
        assert row["upper_m"] >= 50 and row["high_m"] >= row["floor_m"] + 150
    picked = {r["id"] for r in rows if r["rank"] <= 40 and r["group"] != "Other MT"}
    checks = evidence("intersections")
    assert len(picked) == 254 and set(checks) == picked
    assert all("parcels" in x for x in checks.values())
    assert control["path"] in picked
    assert (
        len(
            {
                v["pid"]
                for x in checks.values()
                for v in x["parcels"].values()
                if v["reason"] == "candidate"
            }
        )
        == 181
    )


def test_privacy_budget():
    for p in s.OUT.iterdir():
        if p.suffix in {".json", ".geojson"}:
            safe(s.read(p))
        elif p.suffix in {".md", ".html"}:
            safe(p.read_text())
    for name, x in evidence("disk")["runs"].items():
        assert x["minimum_allowed_sample"] >= 6 * 2**30
        assert 0 <= x["meter_bytes"] <= 2**31
        if x["blocked_samples"]:
            assert all(y < 6 * 2**30 for y in x["blocked_samples"])


def test_blocks():
    d = evidence("field")
    assert len(d["roots"]) == 181
    assert len(d["grids"]) <= 15
    assert len(d["layouts"]) == 1053 and len(d["ledger"]) == 549
    assert sum(x["disconnected_after_clipping"] for x in d["layouts"].values()) == 29
    assert len(d["operating"]) == 15 and all(
        x["status"] == "checked" for x in d["operating"]
    )
    assert sum(x["land"] == s.gate.EXCLUDED for x in d["checks"].values()) == 16
    assert (
        sum("measurement" in x or "attempted_grid" in x for x in d["layouts"].values())
        == 15
    )
    assert any(
        set(x["lots"]) == set(evidence("regional")["control"]["lots"])
        and x["decision"].startswith("cited")
        for x in d["layouts"].values()
        if "sweetgrass/sweetgrass.json" in x["decision"]
    )
    for grid in d["grids"].values():
        assert not grid["info"]["missing"]
        assert len(grid["all_windows"]) == sum(
            "missing" in x for x in grid["info"]["windows"]
        )
        assert all(
            x["different"] == 0 and x["resolution_m"] == 1 for x in grid["all_windows"]
        )
        assert (
            sum(x["valid"] > 0 for x in grid["all_windows"]) == len(grid["tests"]) > 0
        )
    attempts = [x for x in d["layouts"].values() if "measurement" in x]
    assert Counter(x["decision"] for x in attempts) == {
        "steep terrain review": 1,
        "discretion_with_steep_review": 1,
        "fail": 12,
    }
    near = next(x for x in attempts if x["decision"] == "discretion_with_steep_review")
    assert near["under_150_m"] == 2.1502685546875 and near["land"] == "unresolved"
    prior = next(x for x in attempts if x["decision"] == "steep terrain review")
    assert (
        prior["comparison_only"]
        and prior["prior_layout"] == "sweetgrass/close.json#base-north-south"
    )
    excluded = False
    for row in d["layouts"].values():
        if row["land"] == s.gate.EXCLUDED:
            excluded = True
        if excluded:
            assert row["decision"] == s.gate.EXCLUDED
        assert not row["claim"] and not row["promote"]
        assert len(row["lots"]) <= 3
        assert len({d["ledger"][i]["block"] for i in row["objects"]}) == 1
        assert len(row["travel_km"]) == 7
        assert set(row["property_flags"]) == set(row["lots"])
        if "measurement" in row:
            assert not row["disconnected_after_clipping"]
            assert row["fit"]["status"] == "qualified" and row["boundary_ok"]
            assert row["land"] != s.gate.EXCLUDED
            assert row["decision"] != "pass"
            assert all(
                s.l.v.a.m.permitted(d["ledger"][i]["sources"]) for i in row["objects"]
            )
            m = row["measurement"]
            if (
                m["steep_max_run_m"] >= 150
                and m["cat_clear"]
                and m["return_line_clear"]
                and all(g["pass"] for k, g in m["gates"].items() if k != "steep")
            ):
                assert row["decision"] == "steep terrain review"
    assert all(x["land"] == s.gate.EXCLUDED for x in d["controls"])


def test_fit_only_is_not_ranked():
    d = evidence("site")
    assert "best" not in d and d["sensitivity"] == s.sensitivity()
    assert sum(v["fit_only"] for v in d["sensitivity"].values()) == 4
    for k, x in d["sensitivity"].items():
        if x["fit_only"]:
            assert (
                x["at_core_floor_m"] == 139.1481540687364 and x["added_height_m"] == 0
            )
        else:
            assert (
                k == "25059905101010000" and x["at_core_floor_m"] == 190.1518161781114
            )
