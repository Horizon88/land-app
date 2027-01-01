import sys
from pathlib import Path
from copy import deepcopy
from collections import Counter

sys.path.insert(0, "scripts")
from snowrecon_warners96 import OUT, DOC, read, accepted, pending, gate
from check_snowrecon_story import safe


def test_complete_holds():
    rows = read(OUT / "layouts.json")
    assert list(rows) == [r["id"] for r in read(DOC / "summary.json")["layouts"]]
    assert set(rows) == set(pending) and len(rows) == 22
    assert ["tiles" in r["usgs"] for r in rows.values()] == [False] * 6 + [True] * 16
    for batch in (list(rows.values())[:6], list(rows.values())[6:]):
        ranks = [r["rank_m"] for r in batch]
        assert ranks == sorted(ranks, reverse=True)
    groups = read(OUT / "groups.json")
    controls = read(OUT / "controls.json")["projects"]
    for k, r in rows.items():
        assert r["status"] == "pending_lidar_final" and not {"score", "measurement", "tier"} & set(r)
        assert r["fit"] == pending[k]["fit"] and r["fit"]["n"] >= 6 and r["fit"]["r2"] >= 0.4
        assert all(s["ghcn"].startswith("USS") for s in r["fit"]["stations"])
        assert len(r["getting_there_km"]) == 7 and len(r["layers"]) == len(r["members"]) <= 5
        assert all(max(l["depth_m"], l["width_m"]) <= 5 for lot in r["layers"] for l in lot.values())
        if len(r["lots"]) > 1:
            assert groups[k]["common_record"] and groups[k]["full_tuple_match"]
        assert r["rule10"] != "clear" and r["operating_gap_m"] > 5
        assert r["project"] in r["catalog"] and r["controls_pass"] == accepted(controls[r["project"]])
        assert r["dogami"]["required"] > 0 and (r["dogami"]["missing"] or not r["controls_pass"])
        if "tiles" in r["usgs"]:
            assert r["usgs"]["required"] == r["usgs"]["missing"] == r["dogami"]["required"]
            assert all(t["native"] == t["verified"] for t in r["usgs"]["tiles"])
        else:
            assert r["usgs"]["products"] == 0
    assert sum("tiles" in r["usgs"] for r in rows.values()) == 16
    assert Counter(r["dogami"]["missing"] for r in rows.values()) == {0: 19, 3505: 1, 7113: 2}


def test_controls():
    projects = read(OUT / "controls.json")["projects"]
    assert len(projects) == 4 and sum(map(len, projects.values())) == 24
    (one,) = [v for v in projects.values() if accepted(v)]
    pairs = [x for x in one if "comparison" in x]
    assert len(pairs) == 2 and not accepted([pairs[0]] * 2)
    bad = deepcopy(pairs)
    bad[0]["comparison"]["dogami"]["return_m"] += 1
    assert not accepted(bad)


def test_stop_and_exclusions():
    d = read(DOC / "summary.json")
    assert len(d["citations"]) == 9
    assert sorted(x["rank"] for x in d["citations"].values() if "rank" in x) == [
        197,
        243,
        287,
        289,
        311,
        320,
        344,
        406,
    ]
    assert all(r.get("n", 0) < 5 and len(r["getting_there_km"]) == 7 for r in d["citations"].values())
    assert (
        d["excluded"][-1]["id"] == "41029-401E000000200" and d["excluded"][-1]["status"] == gate.EXCLUDED
    )
    assert read(OUT / "operating.json")["areas"]["Warner Canyon Ski Area"]["status"] == "operating"
    assert set(d["coverage"]) == {"06035", "06049"}
    for r in d["coverage"].values():
        assert (
            len(r["sha256"]) == 64
            and abs(r["private_m2"] + r["uncovered_m2"] + r["excluded_m2"] - r["county_m2"]) < 2
        )
    windows = read(OUT / "windows.json")
    assert len(windows) == 202
    for r in windows.values():
        assert r["center_n"] <= r["upper_n"] == len(set(r["possible"])) < 5
        assert all(x.startswith("USS") for x in r["possible"])


def test_scoped_privacy_disk():
    for file in [*OUT.glob("*.json"), DOC / "summary.json"]:
        safe(read(file))
        assert not any(
            x in file.read_text().lower()
            for x in ["mailing_ad", "owner_name", "mail_address", "grantee", "@"]
        )
    disk = read(OUT / "disk.json")
    assert sum(x["bytes"] for x in disk.values()) <= 2**31
    assert min(x["minimum_before"] for x in disk.values()) >= 6 * 2**30
