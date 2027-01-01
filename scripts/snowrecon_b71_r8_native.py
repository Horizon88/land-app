"""Run the frozen native checks with an isolated tile budget."""

from snowrecon_b71_r8_sets import *
import snowrecon_b71_r7_tiles as tiles
import snowrecon_b71_r7_road as road
import snowrecon_b71_r7_measure as native
from scipy.spatial.distance import pdist


@lru_cache(None)
def here(k):
    p = locate(k)
    if not p.exists():
        p = D / p.name
    return p if p.is_file() else ROOT / p.name


def setup():
    tiles.D = ROOT
    # Preserve lane 7 cache selection before redirecting new keys.
    tiles.locate = here
    native.locate = road.locate = here
    road.D = ROOT
    v.h.location = here
    v.h.init()


def prepare():
    ids, g, a = yuzawa()
    keys = v.tilekeys(sh.union_all(g))
    for k in keys:
        locate(k)
    setup()
    tiles.acquire(keys)
    assert all(here(k).exists() for k in keys)
    print(len(keys), flush=True)


if __name__ == "__main__":
    prepare()


def extent(g):
    return max(
        (float(pdist(sh.get_coordinates(p.convex_hull)).max()) for p in polygons(g.buffer(-10))),
        default=0.0,
    )


def ranges(gs):
    full = sh.union_all(gs)
    keys = v.tilekeys(full)
    raw, tf, _ = v.source(full, keys)
    values = []
    for g in gs:
        mask = v.r3.geometry_mask(
            [core.to_metres(core.from_metres(core.to_metres(g, 32654).buffer(18), 32654), 3857)],
            raw.shape,
            tf,
            invert=True,
            all_touched=True,
        )
        a = raw[mask]
        values.append([float(a.min()), float(a.max())] if np.isfinite(a).all() else None)
    return values


def bounds8():
    setup()
    ids, g, adj = yuzawa()
    h = ranges(g)
    coords = [core.to_metres(p, 32654) for p in g]
    queue = []
    audit = []
    for i, row in enumerate(groups(adj)):
        z = [h[j] for j in row]
        span = max(p[1] for p in z) - min(p[0] for p in z) if all(z) else None
        length = extent(sh.union_all([coords[j] for j in row]))
        if length < 300:
            audit.append(["length", length, span])
        elif span is not None and span < 145:
            audit.append(["relief", length, span])
        else:
            queue.append([i, row])
            audit.append(None)
    assert not queue
    print(len(queue), Counter(a[0] for a in audit if a), flush=True)
    write(T / "bounds", dict(audit=audit, queue=queue, heights=h))


def control():
    setup()
    x = next(x for x in seeds() if x["id"] == Y)
    d = next(t for t in read(R7)["rows"] if t["id"] == Y)
    site = shape(d["land"]["geometry"])
    src = v.source(site, v.tilekeys(site))
    t = native.trial(site, src, [d["lift"]], False, 32654)[0]
    assert t["median"] == 166.8848729421398 and t["p25"] == 166.86163867312857
    r = road.nearest(t["base"]["point"])
    assert r["exact"] and r["m"] == 439.0838892584623
    prior = read(L7)
    union = sh.union_all(
        [
            core.to_metres(shape(l["geometry"]), 32654)
            for l in prior["cover"]["lots"].values()
            if l["member"]
        ]
    )
    i = min(prior["cover"]["gaps"], key=lambda q: q["outsideAllM"])["index"]
    best = native.trial(site, src, [prior["trials"][Y][i]["lift"]], False, 32654)[0]
    gap = core.to_metres(sh.LineString(best["reference"]), 32654).difference(union).length
    assert gap == 436.62746193329804
    write(T / "ref", dict(median=t["median"], p25=t["p25"], road=r["m"], gap=gap))


def fetch_hills():
    setup()
    rows = read(T / "hills")["rows"]
    prev = {d["id"]: d for d in read(R7)["rows"]}
    todo = []
    for x in sorted(
        points,
        key=lambda x: (
            prev[x["id"]]["archive"] != "now usable",
            x["band"] if x["pref"] == "01" else 100,
            -(x["vertical"] or rows[x["id"]]["relief"] or 0),
            not (x["view"] or {}).get("clear"),
            x["id"],
        ),
    ):
        g = shape(rows[x["id"]]["window"])
        if extent(core.to_metres(g, core.local_crs(g))) >= 300:
            todo += v.tilekeys(g)
    print(len(set(todo)), flush=True)
    tiles.acquire(todo)


def run_one(x, land):
    g = shape(x["window"])
    if not land["geometry"]:
        return dict(id=x["id"], verdict="no remaining footprint", reason="all land masked")
    left = shape(land["geometry"])
    length = extent(core.to_metres(left, core.local_crs(g)))
    if length < 300:
        return dict(
            id=x["id"],
            verdict="unresolved (hill window limit)",
            reason="10 m inset too short in delineated window",
            actual=length,
            limit=300,
            unit="m",
            margin=300 - length,
            relative=(300 - length) / 300,
        )
    missing = [k for k in v.tilekeys(g) if not here(k).exists()]
    if missing:
        return dict(
            id=x["id"], verdict="unresolved (missing tiles)", reason="missing DEM1A", missing=missing
        )
    return native.measure(x, land)


def runs():
    setup()
    xs = {x["id"]: x for x in points}
    for k, p in read(C8)["rows"].items():
        out = T / k
        if out.exists():
            continue
        print(k, flush=True)
        d = run_one(dict(xs[k], window=p["window"]), p["land"])
        write(out, d)
        print(d["verdict"], d.get("reason"), flush=True)


def subset_result():
    setup()
    ids, gs, adj = yuzawa()
    raw = read(T / "bounds")
    assert not raw["queue"]
    audit = raw["audit"]
    rank = sorted(
        range(len(audit)), key=lambda i: (max((300 - audit[i][1]) / 300, (145 - audit[i][2]) / 145), i)
    )
    rows = list(groups(adj))
    assert len(rows) == len(set(rows)) == len(audit) == 32288
    top = []
    heights = ranges(gs)
    assert heights == raw["heights"]
    for i in rank[:10]:
        subset = rows[i]
        group = [core.to_metres(gs[j], 32654) for j in subset]
        length = extent(sh.union_all(group))
        relief = max(heights[j][1] for j in subset) - min(heights[j][0] for j in subset)
        assert audit[i][1:] == [length, relief]
        top.append(
            dict(
                index=i,
                hashes=[ids[j] for j in subset],
                length=length,
                relief=relief,
                gap=145 - relief,
                geometry=[mapping(gs[j]) for j in subset],
            )
        )
    for i, subset in enumerate(rows):
        audit[i].insert(0, subset)
    write(T / "yuzawa", dict(top=top, heights=heights, audit=audit, ref=read(T / "ref")))
