"""Frozen Hokkaido lots and former-ski reservations."""

from snowrecon_r156_discretion import *
import snowrecon_r156 as land
from snowrecon_r145 import groups
from scipy.spatial.distance import pdist
from collections import Counter

prior156 = read(inp.R156)
scope157 = read("scripts/snowrecon_r157_scope.json")
pool = {**gs, **load("geom01205")}
c4 = read(T / "r4_census")


def union(members):
    return sh.union_all([pool[i] for i in members])


def subsets(i):
    members = set(c4["groups"][int(i)])
    e = {j: set() for j in members}
    for a, b in c4["edges"]:
        if a in members and b in members:
            e[a].add(b)
            e[b].add(a)
    return {
        few.c.digest(union(lots)): lots
        for lots in (sorted(c4["ids"][j] for j in v) for v in groups(e))
    }


def reserves():
    hulls = windows()
    return sh.STRtree(
        [
            *hulls.geometries,
            *(local(sh.Point(x["point"])) for x in read(T / "seeds")["seeds"]),
        ]
    )


def freeze():
    tree = reserves()
    all_lots = set(i for v in scope157["growth"].values() for i in v)
    out = {}
    for i, v in scope157["blocks"].items():
        g = local(union(v))
        town = gs if i == "8003" else load("geom01205")
        arr = local(np.array(list(town.values())))
        contacts = sorted(
            set(
                np.array(list(town))[
                    sh.STRtree(arr).query(g, predicate="dwithin", distance=5)
                ]
            )
            - set(v)
        )
        all_lots.update(v + contacts)
        sets = subsets(i)
        print(i, len(contacts), Counter(map(len, sets.values())))
        out[i] = dict(contacts=contacts, sets=sets)
    gaps = {
        k: local(pool[k]).distance(tree.geometries[tree.nearest(local(pool[k]))])
        for k in all_lots
    }
    print("min", min(gaps.values()), len(all_lots))
    assert min(gaps.values()) > 3000
    dump(
        "scripts/snowrecon_r157_subsets.json",
        dict(blocks=out, reserve=gaps, intersection=[]),
    )


def validate():
    m.lidar.load = m.load
    out = m.replay_controls()
    d = read(inp.CRB_STATION)
    parts = m.free.prev.parts_of(d)
    biei = next(x for j, x in m.free.targets(d) if x["shape"].startswith("b611f24a"))
    out["biei"] = m.free.prev.diagnose(
        m.free.geometry(biei, parts), m.free.prev.point(biei), biei["surface"]
    )
    o = read(inp.OTARU_R142)
    row = o["rows"][0]
    out["otaruLift"] = row["lift"]
    date = next(x for x in d["rows"] if x["shape"].startswith("142aa46bd546"))
    for k, g, length, gain in [
        ("date", m.free.geometry(date, parts), 322.8203834952186, 136.30673982238034),
        (
            "otaruLift",
            sh.union_all(
                [belt.shape(o["parcels"][i]["geometry"]) for i in row["lots"]]
            ),
            340.58772731852804,
            140.18571173047624,
        ),
        ("biei", m.free.geometry(biei, parts), 491.0025284127241, 150.5350269591135),
    ]:
        x = out[k]
        assert (x["length_m"], x["gain_m"]) == (length, gain)
        p = profile(
            local(g),
            sampler(g, m.lidar.surface(g)),
            sh.get_coordinates(local(sh.LineString(x["line"]))),
        )
        print(k, p.get("first"), p.get("gain"), flush=True)
        assert (
            p["first"] is None
            and abs(p["gain"] - gain) < 1e-6
            and abs(p["length"] - length) < 1e-6
        )
        x["fixedDelta"] = [p["length"] - length, p["gain"] - gain]
    for i, v in scope157["blocks"].items():
        x = native.fit_block(union(v), baseline["results"]["H" + i]["keys"])
        print(i, x, flush=True)
        assert x["margin"] == {"8003": 8.450908233540588, "1518": 18.030728306888733}[i]
        out[i] = x
    dump(T / "valid", out)


if __name__ == "__main__":
    freeze()
    validate()
