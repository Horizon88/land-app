import sys
from collections import Counter
import numpy as np

sys.path.insert(0, "scripts")
import snowrecon_stops110 as lane
from check_snowrecon_story import safe


def test_selection():
    for r in (120, 150):
        assert lane.near(dict(return_m=r))
    for field in ("vertical_m", "relief_m"):
        for v in (130, 170):
            assert lane.near({field: v})
        assert not lane.near({field: 129.78273260180595})
    m = dict(return_m=151, road_m=2500, gates={"road": {"pass": False}})
    assert lane.near(m) and not lane.near(dict(m, road_m=2500.001))
    m["gates"]["capacity"] = {"pass": False}
    assert not lane.near(m)
    rows = lane.population()
    assert rows == lane.read(lane.D / "population.json")
    assert len({(r["pr"], r["id"]) for r in rows}) == len(rows)
    assert Counter(r["region"] for r in rows if r["measured"]) == {
        "WY": 62,
        "NV": 13,
        "EOR": 6,
        "OR Cascades": 15,
    }
    assert Counter(r["reason"] for r in rows if r["measured"]) == {
        "replay": 9,
        "ownership_unverified": 13,
        "floor_near_miss": 20,
        lane.RESORT: 2,
        "outside bands": 52,
    }
    assert [r["reason"] == lane.RESORT for r in rows] == sorted(
        r["reason"] == lane.RESORT for r in rows
    )
    assert {r["id"] for r in rows if r["reason"] == "replay"} == {
        lane.FIRST,
        *lane.targets(),
        *lane.extra(),
    }


def test_same_grid():
    cards = lane.read(lane.DOC / "summary.json")["cards"]
    assert len(cards) == 9
    assert sum(c["stops"]["endpoints"] for c in cards) == 186545
    assert {r["id"] for r in cards} == {
        r["id"] for r in lane.population() if r["reason"] == "replay"
    }
    for c in cards:
        r = lane.read(lane.D / (c["id"] + ".json"))
        a, b = r["historical"], r["kept"]
        for key in ("fit", "sha256", "grid"):
            assert a[key] == b[key]
        assert a["fit"]["n"] >= 6 and a["fit"]["r2"] >= 0.4
        assert all(x["native"] == x["verified"] for x in r["proofs"])
        assert (
            c["return_m"]
            == a["stops"]["longest"]["drop_m"]
            <= b["stops"]["longest"]["drop_m"]
            < 145
        )
        assert b["stops"] == c["stops"] and not c["stops"]["qualifying"]
        assert c["stops"]["private_access"] == "unresolved"
        assert c["stops"]["inside"]["road_m"] <= 1000
        assert len(c["getting_there_km"]) == 7
        assert len(r["subsets"]) == 2 ** len(c["lots"]) - 2
        for sub in r["subsets"]:
            assert sub["return_upper_bound_m"] == (
                b["stops"]["longest"]["drop_m"] if sub["connected"] else None
            )


def test_controls():
    d = lane.read(lane.D / "controls.json")
    assert d["pin"] == lane.PIN
    assert d["MT96"]["within"] == 23
    assert (
        d["MT96"]["best"]["drop_m"] == 157.9189453125
        and d["MT96"]["best"]["road_m"] == 784.0867941459047
    )
    assert d["SweetGrass"]["longest"]["drop_m"] == 482.558837890625
    assert d["SweetGrass"]["vertical_m"] == 804.4054647218741
    method = lane.engine()
    best, _ = method["highest"](
        np.array([200, 180, 160, 50]), np.array([1, 2, 0]), np.array([3, 3, 2])
    )
    assert best[3] == 0
    assert method["gate"](150, 1000) and not method["gate"](150, 1000.01)


def test_public_and_meter():
    for p in [*lane.D.glob("*.json"), lane.DOC / "summary.json"]:
        safe(lane.read(p))
        assert not any(
            s in p.read_text().lower()
            for s in ("mailaddres", "ownername", "mailcity", "grantee", "@", "wkb_hex")
        )
    d = lane.read(lane.D / "disk.json")
    assert 0 < d["bytes"] <= 2**30 and d["minimum_free_bytes"] >= 6 * 2**30
