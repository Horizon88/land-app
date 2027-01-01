"""Check recovery, clipped mesh areas and frozen survey controls offline."""

import math
import json
import snowrecon_inputs as inp
from snowrecon_r168_recover import targets, read
from snowrecon_stale import changes


def verify(d):
    assert d["status"] == "unresolved"
    assert all(
        d[k] == 0
        for k in (
            "recovered",
            "archiveRequests",
            "newDEM",
            "newRoad",
            "measured",
            "passes",
            "discretion",
        )
    )
    assert d["lane18"]["intersection"] == 0 and d["lane18"]["honshu"] == 131859
    assert (
        d["lane18"]["sha256"]
        == "e25cf8441528009fceeedbaf8bb7d68415602b8b535ccb5d7d7853526e2d64e2"
    )
    assert d["source"]["floorCm"] == 159.41 and d["source"]["limitM"] == 1000
    assert d["source"]["mesh"] == "G02-12"
    assert (
        d["source"]["n03"]
        == "075eaa5ddd53689a4d2efb647fb85a8aed44d9a364d574402cb9208470254dc9"
    )
    assert sum(x.get("denied", 0) for x in d["scopes"].values()) == 468
    assert sum(x["directories"] for x in d["scopes"].values()) == 1463565
    assert all(set(x) <= {"directories", "denied"} for x in d["scopes"].values())
    pins = targets()
    rows = d["rows"]
    assert len(rows) == len(pins) == 10 and set(pins) == {x["file"] for x in rows}
    assert rows[0]["id"] == "R168-01397" and rows[0]["liveHa"] == 130.88918684061107
    assert sum(x["hits"]["broken"] for x in rows) == 54
    assert sum(x["hits"].get("mismatch", 0) for x in rows) == 1
    parent = read("docs/snowrecon_r167_census.json")
    assert d["source"]["roads"] == len(parent["roadPins"]) == 1715
    for x in rows:
        name = x["file"]
        assert name.startswith("01") and x["id"] == "R168-" + name[:5]
        assert x["status"] == "unavailable locally"
        assert all(x[k] == v for k, v in pins[name].items())
        assert not set(x).intersection(
            ("lot_count", "lots", "members", "base", "score", "path")
        )
        hits = x["hits"]
        assert hits["named"] == hits["broken"] + hits.get(
            "mismatch", 0
        ) and not hits.get("exact")
        assert set(x["tileKeys"]) <= parent["roadPins"].keys()
        assert 0 <= x["liveHa"] <= x["corridorHa"] <= x["zoneHa"]
        vals = x["cells"].values()
        assert all(len(k) == 8 and k.isdigit() for k in x["cells"])
        assert all(v > 0 for h, v in vals)
        assert math.isclose(sum(v for h, v in vals), x["corridorHa"], abs_tol=0.0001)
        assert math.isclose(
            sum(v for h, v in vals if h is not None and h >= 159.41),
            x["liveHa"],
            abs_tol=1e-9,
        )
        assert sum(v for h, v in vals if h is None) == x["unknownHa"]
        assert bool(x["live"]) == bool(x["liveHa"])
    assert sum(x["liveHa"] for x in rows) == d["totalHa"]
    assert "not fetched: G空間 not authorised in this lane" == d["reason"]
    assert "2026-12-31" in d["earlier"]
    assert not any(
        k in json.dumps(d)
        for k in ("/Users/", "/private/", "/tmp/", ".cache/", "file://")
    )
    prior = read(inp.R167)["frontier"][0]["crb"]
    assert (prior["median"], prior["p25"]) == (55.71096128072058, 55.62005618388119)
    controls = read(inp.R166)
    assert controls["controls"]["otaru"][0] == 179.4794851945877
    cfg = next(x for x in controls["roads"] if x.get("config") == "3555227")
    assert (cfg["median"], cfg["road"]) == (157.12919550697364, 2155.870057157733)
    assert (
        next(x for x in controls["roads"] if x["id"].startswith("6721e09"))["road"]
        == 1992.5262592543108
    )


if __name__ == "__main__":
    from check_snowrecon_privacy import check_r168

    verify(read(inp.R168))
    check_r168()
    assert not changes(inp.R168)
    print(
        "Run 168 · ten targets, live cell areas, controls, scoped privacy and freshness OK"
    )
