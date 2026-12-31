import gzip
import json
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    import snowrecon_west79 as w
    from check_snowrecon_story import safe


def load(name):
    return w.read(w.DOC / (name + ".json"))


rows = load("report")["layouts"]
ring = load("neighbours")
measured = {k: v for k, v in rows.items() if "lidar" in v}


def test_controls():
    d = load("calibration")
    first, last = d["ranking"]
    assert set(first["lots"]) == {
        "40111708101010000",
        "40111705101010000",
        "40111707101010000",
    }
    assert last["land"] == w.gate.EXCLUDED
    l = d["lidar"]
    assert l["inputs"]["return_15_25_m"] == 482.558837890625
    assert l["inputs"]["vert_above_floor_m"] == 804.4054647218741
    assert (
        w.gate.decision(
            l["inputs"],
            d["corridor"]["fit"],
            lots=l["parts"],
            native_verified=True,
            cat_clear=l["hits"]["cat"] == 0,
            descent_clear=l["hits"]["return_line"] == 0,
            land=first["land"],
            discretion_with_steep_review=True,
        )
        == first["result"]
        == "steep terrain review"
    )


def test_scope_and_privacy():
    for p in w.DOC.glob("*.json"):
        safe(w.read(p))
    with gzip.open(w.DOC / "archive.json.gz") as f:
        pool = json.load(f)
    safe(pool)
    assert len(pool) == 43962
    assert {v["id"] for v in pool if v["status"] == "candidate"} == set(
        load("MT")["routes"]
    )
    assert load("report")["partial"]
    for st, count, n in [("MT", 1658, 234), ("WY", 527, 68)]:
        data = load(st)
        assert len(data["routes"]) == count
        assert sum("presort" in v for v in data["records"].values()) == n
        assert all(
            i in ring for i, v in data["records"].items() if v.get("status") == "ring"
        )
    assert len(ring) == 108 and sum(v["anchor"] for v in ring.values()) == 72
    assert all(v["neighbours"][i]["reason"] == "anchor" for i, v in ring.items())


def test_connected_layouts():
    assert len(rows) == 161
    for v in rows.values():
        ids = v["objects"]
        assert 1 <= len(ids) <= 3 and sorted(ring[i]["pid"] for i in ids) == v["lots"]
        assert any(ring[i]["anchor"] for i in ids)
        assert len(v["getting_there_km"]) == 7
        seen = {ids[0]}
        for _ in ids:
            seen.update(
                {
                    j
                    for i in seen
                    for j in ids
                    if ring[i]["neighbours"].get(j, {}).get("reason") == "same block"
                }
            )
        assert seen == set(ids)
    assert set(load("handoff")) == set(measured)
    assert len(measured) == 29 and len({v["grid"] for v in measured.values()}) == 10
    for v in measured.values():
        l = v["lidar"]
        assert l["missing"] == 0 and l["fit"]["floor_m"] == v["fit"]["floor_m"]
        assert any(t["high"] for t in v["corners"].values())
        layers = [ring[i]["sources"] for i in v["objects"]]
        assert all(w.a.m.permitted(layer) for layer in layers)
        assert v["outcome"] == w.adjudicate(v, v["land"], layers)
    assert Counter(v["outcome"] for v in measured.values()) == {
        "fail": 4,
        "floor_near_miss": 25,
    }
    assert max(v["lidar"]["margin_m"] for v in measured.values()) == -4.98779296875
    assert (
        max(v["lidar"]["return_m"] for v in measured.values() if v["outcome"] == "fail")
        == 125.76123046875
    )


def test_operating_and_budget():
    last = list(rows.values())[-1]
    assert last["lots"] == ["54285206201020000"] and last["outcome"] == w.gate.EXCLUDED
    assert last["rule10"][0]["intersection_m2"] == 7205.674837021686
    assert ring["336759"]["rule10"]["high_value"]
    assert ring["336759"]["rule10"]["land"] != w.gate.EXCLUDED
    r = load("run")
    assert len(r["references"]) == 8
    assert min(r["free_bytes"]) >= 5 * 2**30 and r["meter"] <= 2**31
    for g in r["grids"].values():
        assert g["missing"] == 0 and g["identity"]
        assert all(
            v["resolution_m"] == 1 and v["different"] == 0 for v in g["identity"]
        )
