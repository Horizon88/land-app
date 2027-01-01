from pathlib import Path
from unittest.mock import patch
import subprocess, sys
from collections import Counter

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_site87 as s
    from check_snowrecon_story import safe


def get(name):
    return s.read(s.OUT / (name + ".json"))


def test_review():
    d = get("sites")
    a, b = [d["layouts"][k] for k in s.reviews]
    assert a["same_as_base"] and not b["same_as_base"]
    ledger = d["ledger"]
    assert (
        s.classification([ledger[i]["block"] for i in [s.base, "49111613101010000"]])
        == "multi_owner_assemblage"
    )
    for k, row in s.reviews.items():
        x = d["layouts"][k]
        assert x["classification"] == "same_owner_alternative" and x["count"] == 1
        assert len(x["travel"]) == 7 and len(x["lots"]) == 3 and not x["promote"]
        assert x["cat_clear"] and x["descent_clear"] and x["boundary_ok"]
        assert x["rule10"] == "Sweet Grass alternative, rule 10 pending (Edmund)"
        assert x["fit"] == row["fit"] and x["exposure"] == row["exposure"]
        assert set(x["neighbours"]) == set(row["objects"])
        for i in row["objects"]:
            assert s.v.a.m.permitted(s.grass["ledger"][i]["sources"])
    assert (
        a["same_return_line_as_east"]
        and a["return_m"] == d["layouts"]["base-east"]["return_m"]
    )
    assert ledger["40111717101010000"]["authorized_m2"] == 4.360813210080927
    assert a["lease_share"] > 0 and a["boundary_ok"] and b["lease_share"] == 0
    lot = ledger["40111720401010000"]
    assert (
        lot["flags"]["built"]
        and lot["flags"]["high_value"]
        and lot["federal_mineral_share"] == 0.4998476922115091
    )
    assert (
        set(get("sources")["checks"])
        == set(a["lots"] + b["lots"]) - s.close["title"]["glo"].keys()
    )
    assert all(not any(x["within250_m"].values()) for x in get("sources")["sales"])


def test_gaps():
    d = get("gaps")
    assert (
        d["http"] == 404
        and len(d["windows"]) == 12
        and not any("n50w111" in i for i in d["products"])
    )
    assert Counter(
        x["missing"] for x in d["grids"].values() if x["decision"] == "pending_lidar"
    ) == {1343195: 1, 496108: 1, 3243830: 7, 335722: 1}
    r = get("recovery")
    assert r["shortfall_m"] == 10.793984603138597 and not r["promote"]
    assert (
        len(r["additions"]) == 9
        and sum(x["restored"] for x in r["additions"].values()) == 5
    )
    for row in r["additions"].values():
        assert row["grouping"] == "same_owner_alternative" and len(row["lots"]) == 5
        assert row["windows"] == r["parent"]["labels"]
        assert all(not v or v["max_depth_m"] <= 5 for v in row["boundary"].values())
        if row["fit"]["status"] != "qualified":
            assert row["vertical_m"] is None and not row["restored"]


def test_east():
    rows = get("east")["windows"]
    prior = s.read(s.v.DATA84 / "bounds.json")["windows"]
    assert set(rows) == set(prior) and len(rows) == 1072
    for k, r in rows.items():
        if "fit" not in r:
            assert r["reason"] == "no valid core sample"
            continue
        f = r["fit"]
        x, y = s.v.edge.xy(f["lon"], f["lat"])
        assert tuple(map(int, k.split("_"))) == (x // 12000, y // 12000)
        assert r["bound"] == prior[k] and f["n"] == len(f["stations"])
        assert r["reason"].startswith("floor_triage") == (f["n"] < 5)
        assert prior[k]["max_terrain_m"] + 1 < prior[k]["min_node_floor_m"] + 150


def test_read_only():
    for path in s.OUT.glob("*.json"):
        safe(s.read(path))
    for run in get("runs").values():
        assert run["minimum_free"] >= 5 * 2**30 and run["reserved"] <= 2**31
    assert s.v.idaho.blob(s.gate.__file__) == "639e9d5b48280e4d83a252400cbc9f5b9386950d"
    # The report now links back to Plot Swipe. Its original evidence and
    # every other frozen file must still match the baseline byte for byte.
    import re
    page = "docs/snowrecon_us/review84/index.html"
    original = subprocess.check_output(["git", "show", "ef10e5af:" + page])
    assert re.sub(rb"<!-- dossier -->.*?<!-- /dossier -->\n", b"", Path(page).read_bytes(), flags=re.S) == original
    # Pin #697 navigation as well as checking the underlying report above.
    assert Path(page).read_bytes() == subprocess.check_output(
        ["git", "show", "0cd42ba69:" + page]
    )
    # #720 is an export only. Against the pinned JSON the 52 ring positions
    # agree at 8 decimals. Max shift 0.641193 mm, union symmetric difference
    # 2.5797224836453294 m² (EPSG:32612). Keep JSON as the control input.
    export = "docs/snowrecon_us/sweetgrass/sweetgrass.kml"
    assert Path(export).read_bytes() == subprocess.check_output(
        ["git", "show", "488aa5852:" + export]
    )
    assert not subprocess.check_output(
        [
            "git",
            "diff",
            "--name-only",
            "ef10e5af",
            "--",
            "docs/snowrecon_us/sweetgrass",
            "data/snowrecon_us_sweetgrass_rule10",
            "data/snowrecon_us_lidar_claims.json",
            "scripts/snowrecon_us_gates.py",
            "docs/snowrecon_us/review84",
            ":(exclude)" + page,
            ":(exclude)" + export,
        ]
    )
