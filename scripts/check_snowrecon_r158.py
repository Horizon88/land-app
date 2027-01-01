"""Regenerate every packet field and count from local evidence."""

from snowrecon_r158 import build, read, inp, STATUS
from snowrecon_stale import changes
from check_snowrecon_privacy import check_r158
from collections import Counter


def verify(d):
    rows = d["rows"]
    assert len(rows) == len(set(d["order"])) == 227 and set(d["order"]) == set(rows)
    assert Counter(x["town"] for x in rows.values()) == {
        "赤井川村": 216,
        "留寿都村": 10,
        "壮瞥町": 1,
    }
    assert all(
        x["status"] == STATUS
        and x["road"] > 1000
        and x["median"] >= 150
        and x["p25"] >= 135
        and x["votes"] >= 12
        and len(x["travel"]) == 7
        and x["count"] <= 5
        for x in rows.values()
    )
    assert [(x["configurations"], x["sites"]) for x in d["atlas"]] == [
        (0, 0),
        (1, 1),
        (225, 2),
        (0, 0),
        (0, 0),
        (None, None),
        (7, 2),
        (None, None),
        (None, None),
    ]
    for m, y in zip([1500, 2000, 2500], d["atlas"]):
        assert y["ids"] == [k for k in d["order"] if rows[k]["road"] <= m]
        assert y["confirmed"] == len(y["ids"]) and y["unconfirmed"] == 0
    assert [(v["previousMatched"], v["previousUnmatched"]) for v in d["atlas"][:3]] == [
        (0, 0),
        (1, 1),
        (30, 195),
    ]
    stations = read(inp.R147)
    for x in rows.values():
        assert x["point"] == x["liftBase"]
        if "excludedStation" in x:
            case = stations["cases"][x["config"]]
            site = stations["stations"][case["station"]]
            assert site["point"] == x["point"] == case["line"]["line"][0]
            assert x["road"] == site["road"]["m"] and x["median"] == case["median"]
    assert (
        next(x for x in rows.values() if x.get("config") == "3553623")["road"]
        == 2094.3204566011527
    )
    ak = next(x for x in rows.values() if str(x.get("config")) == "3555227")
    assert (ak["median"], ak["p25"], ak["road"]) == (
        157.12919550697364,
        157.03203377856948,
        2155.870057157733,
    )
    controls = read(inp.R157)
    c = controls["controls"]
    assert c["hb"] == 120.2129897380309 and c["otaru"] == 179.4794851945877
    assert (c["date"]["length_m"], c["date"]["gain_m"]) == (
        322.8203834952186,
        136.30673982238034,
    )
    x = next(v["fine"] for k, v in controls["rows"].items() if k.startswith("54cf1ab6"))
    assert (x["gain"], x["clearance"], x["cross"]) == (
        83.73184810582035,
        0,
        30.41331598650385,
    )
    assert not any(
        y["screen"].get("inside")
        for y in rows.values()
        if isinstance(y["screen"], dict)
    )
    assert {k: v for k, v in d.items() if k != "_inputs"} == build()


def replay_roads():
    import snowrecon_r147_roads as rd
    import shapely as sh
    from unittest.mock import patch

    pins = read(inp.R147)["roads"]
    checked = set()
    with patch.object(rd.m, "rdcl_file", rd.file):
        for x in read(inp.R158)["rows"].values():
            if "config" not in x:
                continue
            pt = x["liftBase"]
            keys = tuple(rd.road_keys(pt, 2700))
            for k in set(keys) - checked:
                assert rd.digest(rd.file(k)) == pins[k]
                checked.add(k)
            _, tree = rd.public_index(keys)
            q = rd.core.to_metres(sh.Point(pt), 32654)
            assert tree.geometries[tree.nearest(q)].distance(q) == x["road"] < 2690


if __name__ == "__main__":
    import sys

    if "--roads" in sys.argv:
        replay_roads()
    verify(read(inp.R158))
    assert not changes(inp.R158)
    check_r158()
    print("Run 158 · all 227 configurations and nine scenarios verified")
