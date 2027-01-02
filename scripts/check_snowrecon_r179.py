"""Reconcile scheduling evidence against the Run 168 source, without a restore."""

import json, math, re, shutil, sys, tempfile
from pathlib import Path
import shapely as sh
from pyproj import Geod
from check_snowrecon_privacy import check_dossiers, check_r179
from snowrecon_dossiers import navigation, OUT
from snowrecon_r172 import DOC, data, inp
from snowrecon_stale import changes
import snowrecon_r179_terrain as terrain


def validate(d):
    assert d["restore"] == d["census"] == "not run: gate closed"
    assert (
        d["downloads"]
        == d["searches"]
        == d["verdicts"]
        == d["scope"]["intersection"]
        == 0
    )
    original = data("r168")
    assert d["liveHa"] == original["totalHa"] == 6347.2748093493965
    assert (
        d["control"]["file"] == "01404-4334-2026.zip"
        and d["control"]["size"] == 2201222
    )
    expected = {
        (r["file"][:5], c): (s, ha)
        for r in original["rows"]
        for c, (s, ha) in r["cells"].items()
        if (s or 0) >= 159.41 and ha > 0
    }
    rows = d["rows"]
    assert len(rows) == len(expected) == 132
    assert {(r["code"], r["mesh"]) for r in rows} == set(expected)
    assert len(d["cells"]) == 117 and set(d["cells"]) == {c for _, c in expected}
    assert len(d["pins"]) == 2228 and all(
        re.fullmatch("[a-f0-9]{64}", v) for v in d["pins"].values()
    )
    assert set(d["pins"]) == {k for v in d["cells"].values() for k in v["keys"]}
    anchors = data("sapporo_verified")["lifts"]
    geo = Geod(ellps="WGS84")
    for mesh, v in d["cells"].items():
        center = sh.box(*terrain.bounds(mesh)).centroid
        km, name = min(
            (geo.inv(center.x, center.y, *anchors[k]["point"])[2] / 1000, k)
            for k in ("niseko", "rusutsu", "furano")
        )
        assert (
            name == v["nearest"]
            and math.isclose(km, v["km"])
            and v["band"] == int(km // 10)
        )
        assert (
            v["source"] == "DEM1A"
            and v["layer"] == "dem1a_png"
            and 0 < v["valid"] <= v["total"]
        )
        lift, run = v["lift"], v["descent"]
        assert math.isclose(lift["top"][2] - lift["base"][2], lift["gain"])
        length = math.dist(
            *(terrain.PROJECT.transform(*lift[k][:2]) for k in ("top", "base"))
        )
        assert math.isclose(length, lift["length"]) and 300 <= length <= 1200
        assert (
            math.isclose(math.degrees(math.atan(lift["gain"] / length)), lift["angle"])
            and 8 <= lift["angle"] <= 27
        )
        assert lift["met"] == (lift["gain"] >= 80)
        if not lift["met"]:
            assert lift["gain"] <= lift["componentRange"] == 63.08 < 80
        assert math.isclose(run["high"][2] - run["low"][2], run["drop"])
        assert run["met"] == (run["drop"] >= 145)
    for r in rows:
        code, c = r["code"], r["mesh"]
        assert code.startswith("01") and r["id"] == f"R179-{code}-{c}"
        assert (r["snow"], r["ha"]) == expected[code, c]
        assert sh.geometry.shape(r["geometry"]).covers(sh.Point(*r["point"]))
        v = d["cells"][c]
        assert r["both"] == (v["lift"]["met"] and v["descent"]["met"])
        assert r["weighted"] == (r["ha"] / (1 + v["band"]) if r["both"] else 0)
    rank = d["rank"]
    assert rank[0]["code"] == "01397" and rank[0]["both"] == 130.88918684061107
    assert rank == sorted(
        rank,
        key=lambda x: (
            x["code"] != "01397",
            -x["weighted"],
            -x["both"],
            -x["ha"],
            x["code"],
        ),
    )
    assert len(rank) == 7 and {t["code"] for t in rank} == {k for k, _ in expected}
    assert {x["code"] for x in d["excluded"]} == {
        r["file"][:5] for r in original["rows"] if not r["liveHa"]
    }
    for t in rank:
        r = next(x for x in original["rows"] if x["file"] == t["file"])
        assert (
            t["code"] == t["file"][:5]
            and t["town"] == r["town"]
            and t["sha256"] == r["sha256"]
        )
        part = [x for x in rows if x["code"] == t["code"]]
        assert t["ha"] == r["liveHa"] and math.isclose(
            t["ha"], math.fsum(x["ha"] for x in part)
        )
        assert math.isclose(t["both"], math.fsum(x["ha"] for x in part if x["both"]))
        assert t["weighted"] == math.fsum(x["weighted"] for x in part)
    assert math.fsum(t["both"] for t in rank) == d["bothHa"] == 6017.167447837226


def check():
    d = data("r179")
    validate(d)
    assert data("r174_census")["total"] == 1371845
    hold = data("r178")["rows"][0]
    assert hold["actual"] == 138.27057606746695 and hold["margin"] == 21.13942393253305
    assert changes(inp.R179) == []
    check_r179()
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(OUT / "r179.json", tmp)
        check_dossiers(Path(tmp))
    entries = json.loads((OUT / "r179.json").read_bytes())
    targets = json.loads((OUT / "targets.json").read_bytes())["targets"]
    assert [x["plot"] for x in entries] == [r["id"] for r in d["rows"]]
    assert all(targets[x["plot"]] == "r179" for x in entries)
    assert json.loads((OUT / "reports.json").read_bytes())["r179"] == "r179"
    page = DOC / "snowrecon_r179.html"
    assert page.read_text() == navigation(page, page.read_text())


def replay(d):
    terrain.guard()
    terrain.compile_solver()
    terrain.paths = terrain.index()
    for i, (code, v) in enumerate(d["cells"].items()):
        if i % 15 == 0:
            terrain.guard()
        h, pins = terrain.grid(code, 17)
        assert pins == {k: d["pins"][k] for k in v["keys"]}
        assert terrain.solve(code, 17, h) == (v["lift"], v["descent"])
        del h


if __name__ == "__main__":
    check()
    if "--terrain" in sys.argv:
        replay(data("r179"))
    print("Run 179 areas, evidence, controls, navigation and privacy OK")
