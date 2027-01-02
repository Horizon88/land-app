"""Whole-lot adjacency and unadjusted exposure on cached, unfilled terrain."""

from snowrecon_b71_r27_reduce import *
import snowrecon_b71_r10_land as land


def neighbours(roots):
    with patch.object(land, "T", D24):
        raw = land.whole(K)
    hashes = land.ids(raw)
    lookup = {h: i for i, h in enumerate(hashes)}
    tree = sh.STRtree(raw)
    prior = lane(22)["context"]
    out = {}
    for h in sorted(roots):
        i = lookup[h]
        near = tree.query(v.geo(v.local(raw[i]).buffer(5)), predicate="intersects")
        out[h] = dict(
            evidence=prior["plots"][h],
            adjoining={
                hashes[j]: dict(
                    gapM=v.local(raw[i]).distance(v.local(raw[j])),
                    eligible=hashes[j] in lots24(K),
                    context=prior["plots"].get(hashes[j]),
                )
                for j in sorted(near)
                if i != j
            },
        )
    missing = sorted(
        {h for row in out.values() for h, d in row["adjoining"].items() if not d["context"]}
    )
    if missing:
        from snowrecon_b71_r22_site import C, north15, context18, measure_lots

        gs = raw[[lookup[h] for h in missing]]
        assert hashfile(C / "chubu/local") == prior["local"]
        ways = pickle.loads((C / "chubu/local").read_bytes())
        context18(
            [dict(id=h, members=[mapping(g)]) for h, g in zip(missing, gs)],
            ways,
            north15.previous.nearby(sh.union_all(gs)),
            D,
        )
        extra = read(D / "context")
        for h, (info, _) in zip(missing, measure_lots(K, gs)):
            extra[h]["land"] = info
            for row in out.values():
                if h in row["adjoining"]:
                    row["adjoining"][h]["context"] = extra[h]
    return dict(plots=out, parcelCache=hashfile(D24 / ("whole" + K)), osm=prior["local"])


def exposure(row):
    a = risk.a
    p = shape24(K, row["group"])
    window = v.geo(p.buffer(500).envelope)
    keys = v.tilekeys(window)
    use = [u for u in keys if locate20(u).is_file() and locate20(u).stat().st_size]
    z, tf, _ = v.r3.masked(window, *v.source(window, use)[:2], 3)
    inside = a.rasterize([p], out_shape=z.shape, transform=tf).astype(bool)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
    steep = inside & (slope > 35)
    longest, sus = a.terrain.steep_runs(z, steep, 3)
    dest, rev = a.a4.flow(z)
    paths = {"return": row["trial"]["reference"], "lift": row["lift"]["line"]}
    if row["cat"].get("feasible"):
        paths["cat"] = [paths["lift"][1], *row["cat"]["path"], paths["return"][0]]
    segments = {}
    for k, pts in paths.items():
        line = v.local(sh.LineString(pts))
        with patch.object(a, "cover", risk.raw_only):
            d = a.exposure(line, z, tf, slope, dest, rev)
        d["open"] = d["trees"] = None
        hit = a.rasterize([line], out_shape=z.shape, transform=tf, all_touched=True).astype(bool)
        d.update(sustainedCells=int((hit & sus).sum()), profile=a.profile(line, z, tf))
        segments[k] = d
    return dict(
        stepM=3,
        radiusM=500,
        share=float(steep.sum() / inside.sum()),
        unknown=int((inside & ~np.isfinite(slope)).sum()),
        longest=longest,
        segments=segments,
        missing=sorted(set(keys) - set(use)),
        pins={u: hashfile(locate20(u)) for u in use},
    )


def context(sites):
    roots = {h for x in sites.values() for h in x["group"]}
    cache = D / "adjacent-full"
    if not cache.exists() or set(read(cache)["plots"]) != roots:
        write(cache, neighbours(roots))
    data = read(cache)
    for key, x in sites.items():
        evidence = [data["plots"][h]["evidence"] for h in x["group"]]
        x["buildingHits"] = sum(t["buildings"][0] for t in evidence)
        x["inside"] = any(t["inside"] for t in evidence)
        if x["inside"]:
            x["status"] = "not a lead: resort or club land"
        if "cat" in x:
            f = D / ("hazard" + x["token"])
            if not f.exists():
                write(f, exposure(x))
            x["exposure"] = read(f)
    return data
