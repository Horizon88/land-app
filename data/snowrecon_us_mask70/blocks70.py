from surface70 import *
from snowrecon_owner_blocks import groups
from snowrecon_rank_mt55 import width


def blocks(s):
    rows = read(W / (s + "-screen.json"))
    by = {r["parcel"]: r for r in rows}
    seeds = {k for k, r in by.items() if r["reason"] == "candidate"}
    code = 32611 if s == "NV" else 3338
    xy = project(4326, code)
    lots = {
        list(a.values())[0]: g
        for n in sorted({r["range"] for r in rows})
        for a, g in records(n)
    }
    tree = sh.STRtree(list(lots.values()))
    keys = list(lots)
    graph = {}
    allowed = {k for k, r in by.items() if r["reason"] in ("candidate", "no contact")}
    for k in sorted(allowed):
        g = lots[k]
        near = {keys[i] for i in tree.query(g, predicate="intersects")} - {k}
        graph[k] = {v for v in near & allowed if g.intersection(lots[v]).length > 0}
        if k in seeds:
            by[k]["neighbours"] = sorted(near)
    reachable = set().union(*groups(graph, seeds))
    public = sh.STRtree([g for _, g in land(s)])
    if s == "AK":
        unknown = sh.STRtree(
            [g for a, g in records("sma") if a["ADMIN_AGENCY_CODE"] == "UND"]
        )
    else:
        sma = []
        for k in sorted(seeds):
            clip = sh.union_all([lots[i] for i in reachable]).envelope.buffer(0.001)
            sma.extend(
                (m, transform(xy, sh.geometry.shape(h).intersection(clip)))
                for m, h in read(W / ("sma-" + k))
            )
        private = sh.union_all([p for m, p in sma if m == "PVT"])
        other = sh.union_all([p for m, p in sma if m != "PVT"])
    usable = {}
    for k in sorted(reachable):
        g = lots[k]
        p = transform(xy, g)
        r = by[k]
        if k not in seeds:
            r.update(
                neighbours=sorted(
                    {keys[i] for i in tree.query(g, predicate="intersects")} - {k}
                ),
                owner="not_available",
                basis="ownership_unverified",
            )
            if s == "AK" and len(unknown.query(g, predicate="intersects")):
                r.update(addition="SMA undetermined")
                continue
        c = cut(public, p if s == "AK" else transform(project(4326, 5070), g))
        if s == "NV":
            c = transform(project(5070, code), c)
        if c.area:
            o = overlap(p, c)
            r["clip_depth_m"] = o["max_depth_m"]
            r["clip_width_m"] = width(c)
            if o["status"] != "strip" or r["clip_width_m"] > 5:
                r.update(addition="public overlap")
                continue
        if s == "NV":
            v = p.intersection(other)
            if v.area:
                o = overlap(p, v)
                r.update(sma_width_m=width(v), sma_depth_m=o["max_depth_m"])
                if o["status"] != "strip" or width(v) > 5:
                    r.update(addition="SMA overlap")
                    continue
            if p.difference(private.union(other)).area > 0.01:
                r.update(addition="SMA coverage gap")
                continue
            c = c.union(v)
        usable[k] = p.difference(c)
        if k not in seeds:
            r["addition"] = "tested"
    assert seeds <= usable.keys()
    net = {k: graph[k] & usable.keys() for k in usable}
    options = sorted(groups(net, seeds), key=lambda x: (len(x), x))
    print(s, len(options), len(usable), flush=True)
    save(D / (s + "-final.json"), rows)
    save(
        W / (s + "-blocks"),
        dict(
            options=options, lots={k: sh.geometry.mapping(p) for k, p in usable.items()}
        ),
    )
    jobs = {t for g in usable.values() for t in tiles(code, g)}
    print(
        s,
        len(jobs),
        [t for t in sorted(jobs) if not (W / ("%s-%s-%s.tif" % t)).exists()],
        flush=True,
    )


if __name__ == "__main__":
    blocks("NV")
    blocks("AK")


def fill():
    jobs = set()
    for s, code in [("NV", 32611), ("AK", 3338)]:
        for p in read(W / (s + "-blocks"))["lots"].values():
            jobs.update(tiles(code, sh.geometry.shape(p)))
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(download, sorted(jobs)))
