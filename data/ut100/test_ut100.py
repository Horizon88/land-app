import json, sys
from pathlib import Path
from itertools import combinations
from copy import deepcopy
import shapely as sh
import numpy as np
from affine import Affine

D = Path(__file__).parent
sys.path[:0] = [str(D), "scripts"]
from paths100 import sweep
from tables100 import roads, gaps
from check_snowrecon_story import safe
import snowrecon_search_gate2 as gate


def load(p):
    return json.loads((D / p).read_text())


d = load("review.json")
old = load("../ut97/review.json")


def test_interior_base():
    # A descent may stop at an intermediate node. No bottom floor requirement.
    z = np.array([[2400.0, 2240.0, 2200.0]])
    t = Affine(10, 0, 0, 0, -10, 0)
    edges = (
        np.array([0, 1]),
        np.array([1, 2]),
        np.array([440.0, 110.0]),
        np.array([-20.0, -20.0]),
    )
    path, a = sweep(edges, z, z * 0 + 20, 2350, t, sh.STRtree([sh.Point(-985, -5)]))
    assert (
        path == [0, 1]
        and a["selected"]["road_m"] == 1000
        and a["longest"]["road_m"] == 1010
    )


def test_members():
    expected = set()
    for n in (1, 2, 3):
        for parts in combinations(sorted(d["lots"]), n):
            if n > 1 and not all(
                any(
                    q["connected"]
                    and q["shared_m"] > 0
                    and "UT|Summit|" + q["parcel"] in parts
                    for q in d["lots"][j]["neighbours"]
                )
                for j in parts
            ):
                continue
            expected.add(tuple(parts))
    assert len(expected) == 43 and expected == {
        tuple(r["parts"]) for r in d["options"].values()
    }
    assert d["lots"] == old["lots"] and len(d["chosen"]) == 42
    assert all(v["same"] and v["complete"] for v in old["rule10"]["lots"].values())
    assert d["excluded"] == old["excluded"]
    assert (D / "roads.md").read_text() == roads(d)


def assess(v, x):
    return gate.decision(
        x,
        v["fit"],
        native_verified=True,
        lots=[
            {
                j: {n: b.get(n, 0) for n in ("width_m", "depth_m")}
                for j, b in d["lots"][i]["boundaries"].items()
            }
            for i in v["parts"]
        ],
        cat_clear=v["lidar"]["safe"]["cat"],
        descent_clear=v["lidar"]["safe"]["return"],
        land=v["land"],
    )


def test_roads():
    for k in d["chosen"]:
        v = d["options"][k]
        assert (
            v["status"] == "held (rule 10)"
            and not v["candidate"]
            and v["land"] == "unresolved"
        )
        l = v["lidar"]
        x = l["inputs"]
        assert assess(v, x) == v["terrain"] and v["terrain"] != "pass"
        assert not l["grid"]["missing"] and all(
            w["identical"] and "0.5m" not in w["url"] for w in l["grid"]["windows"]
        )
        if k in old["chosen"]:
            assert l["grid"] == old["options"][k]["lidar"]["grid"]
        assert len(v["travel"]) == 7
        assert x["road_m"] == v["audit"]["selected"]["road_m"]
        if v["audit"]["reachable"]:
            assert (
                x["road_m"] <= 1000
                and x["return_15_25_m"] >= 150
                and v["terrain"] == "steep terrain review"
            )
            assert assess(v, dict(x, road_m=1000.00001)) == "fail"
        if x["road_m"] > 1000:
            assert v["terrain"] == "fail"
    pair = d["options"]["UT|Summit|CD-728+CD-729"]
    assert pair["lidar"]["inputs"]["return_15_25_m"] == 162.698974609375
    assert pair["audit"]["reachable"] == 106
    assert d["options"]["UT|Summit|CD-729"]["audit"]["reachable"] == 0


def test_closures():
    assert sum(v["remaining"] for v in d["retry"]["areas"].values()) == 24
    a = load("cache.json")
    assert (
        sum(
            q["requested"]
            for v in a["runs"].values()
            for q in v.values()
            if isinstance(q, dict) and "requested" in q
        )
        == 20
    )
    e = load("east.json")
    assert not e["since_657"] and e["status"] == "pending_lidar_final"
    assert (D / "gaps.md").read_text() == gaps(old)
    assert sum(0 < v["remaining_m2"] < 100 for v in old["nv"]["windows"]) == 53


def test_limits():
    assert not d["claims"] and not d["candidates"]
    for stage in ["review", "cache", "east"]:
        safe(load(stage + ".json"))
        a = load(stage + "-disk.json")
        assert a["acquired_bytes"] <= 2**30 and min(map(int, a["before"])) >= 6 * 2**20
        assert len(a["root"]) == len(a["df"]) == len(a["before"]) == a["checks"]
