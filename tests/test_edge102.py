"""Offline reconciliation for the complete Montana NF strip search."""

import hashlib, json, re, sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
    import snowrecon_strips102 as strips
    from check_snowrecon_story import safe
    import snowrecon_search_gate2 as gate
D = ROOT / "docs/snowrecon_us/edge102"


def read(stem):
    return json.loads((D / (stem + ".json")).read_bytes())


def test_strips():
    sh = strips.sh
    lots = dict(a=sh.box(0, 0, 10, 10), b=sh.box(10, 0, 20, 10))
    cut = strips.cut(lots, [sh.box(0, 0, 20, 1)])
    assert list(cut) == ["a", "b"] and [p.area for p in cut.values()] == [90, 90]
    assert strips.c.contact(*cut.values())["shared_m"] == 9
    assert not strips.c.contact(lots["a"], sh.box(10, 10, 20, 20))["connected"]
    report = read("strips")
    assert report["retained"] == report["private"] + report["empty"] == 84447
    assert report["inventory"] == report["retained"] + report["outside"] == 88054
    assert report["private_sha256"] != report["source_sha256"]
    bench = read("benchmark")
    assert set(bench["lots"]) == set(
        "40111708101010000 40111705101010000 40111707101010000".split()
    )
    peaks = read("peaks")
    assert (
        peaks["40111707101010000"]["cell_gap_m"]
        == bench["cell_gap_m"]
        == 0.9009776540697114
    )
    triage = read("floor_triage")
    assert sum("fit" in v for v in peaks.values()) == triage["corners"] == 11926
    assert (
        sum(v.get("fit", {}).get("n", 0) >= 5 for v in peaks.values())
        == triage["n5"]
        == 7531
    )
    history = read("citations")
    assert (
        set(history["excluded"]) == set(read("../park101/windows"))
        and len(history["excluded"]) == 8
    )
    assert not set(history["excluded"]).intersection(read("layouts"))
    for name in ("corners97/peaks", "sweep100/peaks"):
        assert set(read("../" + name)) <= history["lots"].keys()
    blocks = read("blocks")
    assert len(blocks) == 5976 and [b["product"] for b in blocks] == sorted(
        (b["product"] for b in blocks), reverse=True
    )
    assert [b["id"] for b in read("top")] == [b["id"] for b in blocks[:20]]
    for b in blocks:
        p = peaks[b["corner"]]
        assert p["cell_gap_m"] <= 5 and p["reason"] == "rank" and p["fit"]["n"] >= 5
        assert b["product"] == b["area_m2"] * (p["high_m"] - p["fit"]["provisional_m"])


def test_park():
    p = read("../sweep100/park")
    assert p["layouts"][p["pair"]]["return_m"] == 147.8497314453125
    w = read("../park101/winter")
    assert (w["verified_m"], w["total_m"]) == (316.2665050629637, 8638.964296462387)
    assert len(read("minutes")) == 107
    assert {
        z["CSE_NR"]
        for layer in read("sections").values()
        for hits in layer["sections"].values()
        for z in hits
    } == {"MTMT105461198", "MTMT105624958"}


def test_layouts():
    rows = read("layouts")
    boundary = read("boundary")
    assert set(boundary) == set(read("land")) and len(boundary) == 123
    assert len(read("neighbours")) == 20
    assert (
        len({frozenset(x["lots"]) for x in rows.values()})
        == len(rows)
        == read("summary")["layouts"]
    )
    for group in [list(rows.values()) + read("summary")["controls"], read("top")]:
        flags = [x["land"] == gate.EXCLUDED for x in group]
        assert flags == sorted(flags)
    for block in read("top"):
        if "rank" not in block:
            continue
        root = block["corner"]
        links = read("neighbours")[root]
        graph = {
            i: {j for j, v in d.items() if v["reason"] == "same group"}
            for i, d in links.items()
        }
        assert all(
            links[i][j]["connected"]
            and links[i][j]["gap_m"] == 0
            and links[i][j]["depth_m"] <= 5
            and (links[i][j]["shared_m"] or links[i][j]["overlap_m2"])
            for i in graph
            for j in graph[i]
        )
        expected = {
            frozenset(v)
            for v in gate.same_owner(graph, dict.fromkeys(graph, 1), [root])
            if len(v) <= 3
        }
        assert expected == {
            frozenset(x["lots"]) for x in rows.values() if x["block"] == block["id"]
        }
    assert len(rows) == 176 and sum("screen" in x for x in rows.values()) == 174
    assert all(
        set(x["sources"]) == {"pad", "sma", "state", "tribal"}
        for x in boundary.values()
    )
    native = rows["56439508101010000+56439517101010000"]
    assert (
        native["reason"] == "fail"
        and native["measurement"]["return_m"] == 120.3916015625
    )
    assert (
        native["measurement"]["cat_clear"]
        and native["measurement"]["return_line_clear"]
    )
    assert native["under_150_m"] == 29.6083984375
    assert read("summary")["controls"][0]["land"] == gate.EXCLUDED
    for x in rows.values():
        assert (
            len(x["travel_km"]) == 7
            and not x["claim"]
            and not x["promote"]
            and x["reason"] not in ("queued", "pass")
        )
        if "screen" in x:
            assert x["screen"]["source_sha256"] == x["source_sha256"]
        if "grid" not in x:
            continue
        assert (
            x["fit"]["status"] == "qualified"
            and x["road_m"] <= 1000
            and x["land"] != gate.EXCLUDED
        )
        assert all(
            max(v["width_m"], v["depth_m"]) <= 5
            for i in x["lots"]
            for v in boundary[i]["sources"].values()
        )
        best = x["screen"]["best"]
        assert (
            best["upper_m"] >= 50
            and best["above_m"] == best["high_m"] - x["fit"]["floor_m"] >= 150
        )
        if "measurement" in x:
            assert not x["native"]["missing"] and all(
                v["different"] == 0 and v["resolution_m"] == 1 for v in x["identity"]
            )
            assert x["under_150_m"] == 150 - x["measurement"]["return_m"]


def test_privacy_and_budget():
    for p in [*D.glob("*.*"), D.parent / "discretion-mt/park-49052034401010000.md"]:
        body = p.read_text()
        safe(json.loads(body) if p.suffix == ".json" else body)
        assert not re.search(
            r'"(Owner\w*|grantee|holder_name|address|mailing|street|zip)"\s*:',
            body,
            re.I,
        )
    logs = [read(p.stem) for p in D.glob("*-requests.json")]
    tiles = read("terrain")
    assert len(tiles) == 33
    for t in tiles.values():
        assert t["disk"]["removed"] and t["min_free"] >= 6 * 2**30
        if t["log"]:
            logs.append(t["log"])
        else:
            assert t["cached"] and t["reserved"] == 0
    for log in logs:
        assert (
            sum(x.get("bytes", 0) for x in log["requests"])
            <= log["reserved"]
            <= log["limit"]
            == 2**30
        )
        assert all(
            x["free_bytes"] >= 6 * 2**30
            and (
                x["method"] == "GET"
                or (x["method"] == "POST" and x["url"].endswith("/query"))
            )
            for x in log["requests"]
        )
    for stage in ["park", "field", "sma", "strip"]:
        disk = read(stage + "-disk")
        assert disk["removed"] and min(disk["before"], disk["after"]) >= 6 * 2**30


def test_pinned_modules():
    # Byte identities at 0105f964 and a8a61903.
    for script, digest in {
        "snowrecon_search_gate2.py": "4a43c524c78620d51cc8414bf0ec661dbf03be91efbd8b054ed8cd4e394cf658",
        "snowrecon_search_gate2_private.py": "318accac26f632eb42f3c1928bb7ccc1052cf07f532cc4dc10588281077d7f81",
    }.items():
        assert (
            hashlib.sha256((ROOT / "scripts" / script).read_bytes()).hexdigest()
            == digest
        )


def test_permitted_slivers():
    with patch.object(sys, "path", [str(ROOT / "scripts"), *sys.path]):
        from snowrecon_field102 import permitted_footprint
    sh = strips.sh
    p, q = sh.box(0, 0, 20, 100), sh.box(20, 0, 40, 100)
    for key in ("state", "tribal", "pad", "sma"):
        band = {key: sh.box(15, 0, 25, 100)}
        left, measure = permitted_footprint(p, band)
        right, _ = permitted_footprint(q, band)
        assert left.equals(p) and right.equals(q)
        assert strips.c.contact(left, right)["shared_m"] == 100
        assert 4.99999 < measure[key]["width_m"] <= 5
        left, _ = permitted_footprint(p, {key: sh.box(14.99, 0, 25, 100)})
        assert not strips.c.contact(left, right)["connected"]
    replay = read("replay")
    before = read("before")
    rows = read("layouts")
    assert replay.keys() == {k for k, x in before.items() if x["old_max_m"] <= 5}
    assert len(replay) == 68
    sample = "18040903101010000+18040904101010000"
    assert replay[sample]["before"][sample]["gap_m"] == 0.9983578886047287
    assert rows[sample]["clipped_contacts"][sample]["shared_m"] == 1520.2748136541863
    assert len(before) == 85
    assert all(
        rows[k]["reason"] == "boundary review" for k in before if k not in replay
    )
    for k, x in replay.items():
        assert x["result"] == rows[k]["reason"]
        assert x["screen"]["source_sha256"] == rows[k]["source_sha256"]
        assert x["max_width_m"] == max(
            w for lot in x["width_m"].values() for w in lot.values()
        )
