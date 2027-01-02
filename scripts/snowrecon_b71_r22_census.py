"""Bounded cached windows. Reuse #668 projected remnants and original lot hashes."""

from snowrecon_b71_r21_land import *
from snowrecon_b71_r15_geometry import ledger15, pieces, W
import gzip, re

D22 = T / "lane22"
P22 = "docs/snowrecon_b71_r22"


def window(k):
    ps = pieces(k)
    keys = zone_keys(sh.box(*sh.total_bounds(list(ps.values()))))
    road = {u: hashfile(locate20(u)) for u in keys if locate20(u).is_file()}
    lines = [line for key in road for line, _ in n.road.features(key, 32654)]
    dist = {}
    if lines:
        tree = sh.STRtree(lines)
        ix = np.array(list(ps))
        gs = np.array(list(ps.values()))
        d = sh.distance(gs, tree.geometries[tree.nearest(gs)])
        dist = {str(ix[i]): d[i] for i in np.where(d <= 1000)[0]}
    return dict(road=road, missing=sorted(set(keys) - set(road)), dist=dist)


def groups(links):
    layer = {(i,) for i in links}
    for _ in range(5):
        yield from sorted(layer)
        layer = {tuple(sorted((*g, a))) for g in layer for i in g for a in links[i] if a not in g}


def prior_shapes(wanted):
    found = {}
    paths = sorted(
        {
            p
            for pattern in [
                "snowrecon*honshu*",
                "snowrecon_b71_r*",
                "snowrecon_r1*",
                "snowrecon*sugawa*",
            ]
            for p in Path("docs").glob(pattern)
            if p.name.endswith((".json", ".json.gz", ".geojson")) and "b71_r22" not in p.name
        }
    )
    for p in paths:
        with (gzip.open if p.suffix == ".gz" else open)(p, "rb") as f:
            tail = b""
            for b in iter(lambda: f.read(2**20), b""):
                buf = tail + b
                for h in set(re.findall(rb"[a-f0-9]{64}", buf)) & wanted:
                    found.setdefault(h.decode(), p.name)
                tail = buf[-63:]
    return found


def membership(towns, hits):
    c = read("docs/snowrecon_b71_r21.json")["corridor"]
    lots = list(c["land"])
    old = {tuple(sorted(lots[i] for i in g[0])) for g in c["groups"]}
    for k, t in towns.items():
        for group, h in t["sets"]:
            if tuple(sorted(t["lots"][str(i)]["hash"] for i in group)) in old:
                hits.setdefault(h, "snowrecon_b71_r21.json")


def build():
    setup20()
    towns = {}
    candidates = {}
    for k in ["20486", "21203", "03201", "15226", "06322", "15225", "02321"]:
        g = ledger15(k)
        ps = pieces(k)
        cache = D22 / k
        a = read(cache) if cache.exists() else window(k)
        dist = a.pop("dist")
        a.update(
            touching=len(dist),
            ledger=hashfile(Path("docs/snowrecon_b71_r12_" + k + ".json.gz")),
            cache=hashfile(W / ("parts" + k)),
            lots={},
            edges={},
            sets=[],
        )
        towns[k] = a
        if not dist:
            continue
        ids0 = list(ps)
        tree = sh.STRtree(list(ps.values()))

        def adj(i):
            for j in tree.query(ps[i], predicate="intersects"):
                b = ids0[j]
                if b != i:
                    cut = sh.intersection(ps[i], ps[b], grid_size=1e-6)
                    if cut.length and cut.buffer(-2.5).is_empty:
                        yield b

        picked = set()
        for i in sorted(map(int, dist), key=lambda i: (-ps[i].area, dist[str(i)], i)):
            if i in picked or not 20000 <= ps[i].area <= 180000:
                continue
            keys = v.tilekeys(v.geo(ps[i]))
            if not any(locate20(u).is_file() and locate20(u).stat().st_size for u in keys):
                continue
            local = {i}
            while len(local) < 14:
                opts = {j for x in local for j in adj(x)} - local - picked
                if not opts:
                    break
                local.add(min(opts, key=lambda j: (dist.get(str(j), math.inf), -ps[j].area, j)))
            if len(local) < 3:
                continue
            picked.update(local)
            if len(picked) >= 28:
                break
        links = {i: sorted(set(adj(i)) & picked) for i in sorted(picked)}
        a["edges"] = links
        for i in links:
            a["lots"][str(i)] = dict(
                hash=g["members"][str(i)],
                road=dist.get(str(i)),
                outside=sorted(set(adj(i)) - picked),
                wkb=sha(ps[i].wkb),
            )
        for group in groups(links):
            if not any(str(i) in dist for i in group):
                continue
            p = sh.union_all([ps[i] for i in group], grid_size=1e-6)
            h = v.m.few.c.digest(v.geo(p))
            a["sets"].append([group, h])
            candidates.setdefault(h, sha(sh.union_all([ps[i] for i in group]).wkb))
        print(k, len(picked), len(a["sets"]), flush=True)
    old = prior_shapes({x.encode() for x in (*candidates, *candidates.values())})
    hits = {h: old.get(h, old.get(j)) for h, j in candidates.items() if h in old or j in old}
    membership(towns, hits)
    print("distinct", len(candidates), "old", len(hits), flush=True)
    assert len(candidates) - len(hits) <= 60000
    write(Path(P22 + "_census.json"), dict(towns=towns, prior=hits))


if __name__ == "__main__":
    build()
