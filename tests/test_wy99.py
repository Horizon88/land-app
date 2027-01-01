"""Wyoming endpoint backup, offline acceptance."""

import gzip, json, sys, subprocess
from collections import Counter
from pathlib import Path

sys.path.insert(0, "scripts")
from snowrecon_wy99 import read, DOC, OUT, gate, sp, p, sh
from check_snowrecon_story import safe


def test_control_and_sources():
    for mod, pin in [(gate, "0105f964"), (sp, "a8a61903")]:
        f = Path(mod.__file__)
        assert f.read_bytes() == subprocess.check_output(["git", "show", pin + ":scripts/" + f.name])
    control = read(OUT / "benchmark.json")
    assert set(control) == {"40111708101010000", "40111705101010000", "40111707101010000"}
    west = control["40111707101010000"]
    assert west["nf_m"] == 0.9009776540697114 < 5 < west["center_m"]
    assert sh.geometry.shape(west["cell"]).covers(sh.Point(west["point"]))
    endpoints = read(OUT / "endpoints.json")
    assert len(endpoints) == 271
    assert set(endpoints) == {r["id"] for r in map(json.loads, gzip.open(p.OUT / "WY-paths.jsonl.gz"))}
    hits = [e["lots"] for row in endpoints.values() for e in row.values()]
    assert len(hits) == 542 and all(len(h) == 1 for h in hits)
    rows = read(OUT / "corners.json")
    assert set(rows) == {h[0]["lot"] for h in hits if h[0]["nf_gap_m"] <= 5}
    assert len(rows) == 42 and sum(r.get("reason") == "ownership_unverified" for r in rows.values()) == 6


def test_blocks():
    d = read(DOC / "summary.json")
    blocks = d["blocks"]
    assert len(blocks) == 13
    assert [r["priority"] for r in blocks[:6]] == sorted(
        [r["priority"] for r in blocks[:6]], reverse=True
    )
    assert [r["fit"]["n"] for r in blocks[6:]] == [5] * 6 + [4]
    for r in blocks:
        assert max(r["nf_m"], r["sma_nf_m"]) <= 5
        f = r["fit"]
        if f["n"] < 6:
            assert f["floor_m"] is None and r["priority"] is None
        else:
            assert r["priority"] == r["area_m2"] * (r["elevation_m"] - f["floor_m"])
        assert (r["layouts"] == 0) == (f["n"] < 5)
        assert len(r["getting_there_km"]) == 7
    checks = read(OUT / "checks.json")
    assert len(checks["areas"]) == 9 and set(checks["areas"].values()) == {"operating"}
    assert set(checks["lots"]) == set(checks["affiliation"]["comparisons"])
    assert all(x["rule10"] != "clear" for x in checks["lots"].values())
    assert list(d)[-1] == "excluded" and len(d["excluded"]) == 18
    assert all(x["status"] == gate.EXCLUDED and len(x["getting_there_km"]) == 7 for x in d["excluded"])


def test_connected_holds():
    rows = read(OUT / "layouts.json")
    rings = read(OUT / "rings.json")
    assert Counter(len(x["lots"]) for x in rows.values()) == {1: 12, 2: 14, 3: 43, 4: 93, 5: 139}
    for k, x in rows.items():
        root = x["root"]
        ring = rings[root]
        seen = {root}
        for _ in range(4):
            seen.update(
                {
                    e["lot"]
                    for i in seen
                    for e in ring["contacts"][i]
                    if e["lot"] in x["lots"] and e["edge_m"] > 0 and e["same"]
                }
            )
        assert seen == set(x["lots"]) and root in x["lots"]
        large = any(
            max(v["width_m"], v["depth_m"]) > 5
            for i in seen
            for v in ring["checks"][i]["layers"].values()
        )
        assert large == ("boundary review" in x["holds"])
        assert x["triage_only"] and x["holds"] and not {"tier", "score", "measurement"} & set(x)
        assert len(x["getting_there_km"]) == 7 and x["road_m"] >= 0
        assert x["fit"]["n"] >= 6 or "floor_near_miss" in x["holds"]
        assert x["s3"] <= x["s2p"]
    assert rows["41171510003300"]["holds"] == ["floor_near_miss"]
    assert rows["15780910001300"]["holds"] == ["S3 upper test"]
    assert sum("boundary review" in x["holds"] for x in rows.values()) == 299
    for k, paths in map(json.loads, gzip.open(OUT / "paths.jsonl.gz")):
        assert len(paths) == rows[k]["s2p"]
        assert sum(y["upper"]["keep"] for y in paths) == rows[k]["s3"]
        for y in paths:
            u = y["upper"]
            assert u["keep"] == (
                u["upper_m"] >= 50 and (u["above_floor_m"] is None or u["above_floor_m"] >= 150)
            )
            assert set(y) == {"drop_m", "upper", "rank_m", "line"}


def test_privacy_disk():
    for f in [*OUT.glob("*.json"), DOC / "summary.json"]:
        safe(read(f))
        assert not any(
            x in f.read_text().lower() for x in ["ownername", "mailaddres", "mailcity", "grantee", "@"]
        )
    disk = read(OUT / "disk.json")
    assert sum(r["bytes"] for r in disk["log"].values()) <= 2**30
    assert min(r["minimum_before"] for r in disk["log"].values()) >= 6 * 2**30
    assert all(x["deleted"] for x in disk["cleanup"].values())


def test_complete_summary():
    d = read(DOC / "summary.json")
    assert d["counts"] == dict(layouts=301, s2p=42, s3=15, boundary=299, near=262, lidar=0)
    assert len(read(OUT / "unions.json")) == 23
    rows = read(OUT / "layouts.json")
    assert sum(r["s2p"] for r in rows.values()) == 25818
    assert sum(r["s3"] for r in rows.values()) == 650
    assert set(read(OUT / "disk.json")["cleanup"]) >= {"native_grid", "layout_grid"}
    assert all("unresolved" not in x for x in read(OUT / "checks.json")["affiliation"]["areas"])
