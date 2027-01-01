"""Nishikawa follow-up. Bound missing exposure instead of inferring forest cover."""

from snowrecon_b71_r12_region import *
import pickle

a4 = previous.hazard


def subset(k, rows, roads):
    return minimal(
        [
            q
            for q in rows
            if q["k"] == k and q["shape"] in roads and verdict(roads[q["shape"]][0]) == "pass"
        ]
    )


def routes(k, picks, roads):
    group = [record(q, roads[q["shape"]][0]) for q in picks]
    sub = T / k
    sub.mkdir(exist_ok=True)
    if not (sub / "network").exists():
        (sub / "network").symlink_to(T / ("network" + k))
    local = pickle.loads((T / ("local" + k)).read_bytes())
    with patch.object(v, "T", sub), patch.object(v, "load", lambda _: local), patch.object(
        v, "resorts", lambda: previous.nearby(sh.union_all([site(q) for q in picks]))
    ):
        v.resort(group)
        rule = read(sub / "rule10")
        write(sub / "short", group)
        v.routes5()
    for x in read(sub / "routed"):
        x["rule10"] = rule[x["id"]]
        for route in x["route"].values():
            for seg in route.get("segments", []):
                seg["source"] = "Tohoku OSM"
        write(T / ("route" + x["id"]), x)


def exposure(x):
    g = v.shape5(x)
    src = v.source(g, x["keys"])
    stats = []
    for step in (2, 3, 4, 5):
        for off in v.m.lidar.OFFSETS:
            z, tf, inside = v.r3.masked(g, *src[:2], step, off)
            slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, step))))
            steep = inside & (slope > 35)
            longest, _ = a4.terrain.steep_runs(z, steep, step)
            stats.append(
                dict(
                    longest=longest,
                    share=int(steep.sum()) / int(inside.sum()),
                    missing=int((inside & ~np.isfinite(slope)).sum()),
                )
            )
    z, tf, inside = v.r3.masked(g, *src[:2], 3)
    z[~inside] = np.nan
    cat = a4.route(z, tf, *x["lift"]["line"])
    paths = v.paths5(x)
    if cat["feasible"]:
        paths["cat"] = v.local(sh.LineString(cat["path"]))
        cat["outside"] = paths["cat"].difference(v.local(g)).length
    radius = 500
    window = v.box5(x, radius)
    keys = v.tilekeys(window)
    cached = [key for key in keys if tilepath(key).exists() and tilepath(key).stat().st_size]
    raw = v.source(window, cached)
    z, tf, _ = v.r3.masked(window, *raw[:2], 3)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
    dest, rev = a4.a4.flow(z)
    _, sustained = a4.terrain.steep_runs(z, slope > 35, 3)
    segments = {}
    for name, line in paths.items():
        hit = a4.rasterize([line], out_shape=z.shape, transform=tf, all_touched=True).astype(bool)
        d, _, _ = a4.a4.upstream(hit, z, slope, dest, rev)
        segments[name] = dict(
            raw=dict(releaseM2=d["release_m2"], maxSlope=d["max_slope"]),
            edge=d["edge"],
            void=d["void_contact"],
            missing=int((hit & ~np.isfinite(z)).sum()),
            sustained=int((sustained & hit).sum()),
            catchment=d["catchment_m2"],
        )
    return dict(
        cat=cat,
        stats=stats,
        radius=radius,
        segments=segments,
        pins={key: hashfile(tilepath(key)) for key in cached},
        missingKeys=sorted(set(keys) - set(cached)),
    )


def inspect_group(k, picks, roads):
    configure()
    if any(not (T / ("route" + q["shape"])).exists() for q in picks):
        routes(k, picks, roads)
    for q in picks:
        h = q["shape"]
        target = T / ("dossier" + h)
        if target.exists():
            continue
        x = read(T / ("route" + h))
        print(h, x["rule10"]["inside"], x["route"]["gate"].get("metres"), flush=True)
        hazard = exposure(x)
        print("cat", hazard["cat"]["feasible"], "missing", len(hazard["missingKeys"]), flush=True)
        # Lane 10 assumed a trio. Exclude the full pair from its proper subsets.
        from types import SimpleNamespace

        proper = SimpleNamespace(
            combinations=lambda group, n: combinations(group, n) if n < len(group) else ()
        )
        with patch.object(previous, "itertools", proper), patch.object(
            previous, "read", lambda p: read(T / ("numbers" + k) if p == T / "numbers" else p)
        ):
            previous.neighbourhood(q, x, hazard["cat"])
        x.update(
            hazard=hazard, land=read(T / "neighbours"), zones=zones(site(q), k), group=q["group"], k=k
        )
        write(target, x)


def screen(k, qs):
    # Check every qualifying footprint, including redundant expansions.
    local = pickle.loads((T / ("local" + k)).read_bytes())
    m = lots(k)
    bounds = sh.box(*sh.total_bounds(m))
    group = [dict(id=q["shape"], members=list(map(mapping, m[q["group"]]))) for q in qs]
    with patch.object(v, "load", lambda _: local), patch.object(
        v, "resorts", lambda: previous.nearby(bounds)
    ):
        v.resort(group, dest="screen" + k)
    return read(T / ("screen" + k))


def audit(rows, ledger):
    from snowrecon_b71_r12_edges import overlaps

    configure()
    k = "06322"
    roads = read(T / "proofs")
    results = ledger["results"]
    good = [
        q for h, q in rows.items() if q["k"] == k and "point" in results[h] and "median" in results[h]
    ]
    edges = overlaps(k, good)
    mapped = screen(k, good)
    for q in good:
        h = q["shape"]
        t = results[h]
        t["boundary"] = edges[h]
        t["mapped"] = {a: b for a, b in mapped[h].items() if a != "nearestGeometry"}
        if mapped[h]["inside"] or mapped[h]["buildings"][0]:
            t.update(verdict="not a lead", reason="resort or club land or mapped development")
        elif any(not a["accepted"] for a in edges[h].values()):
            t.update(verdict="unresolved (boundary)", reason="combined overlap exceeds 5 m")
    picks = minimal([q for q in good if results[q["shape"]]["verdict"] == "pass"])

    # Prefer a compact, road-close footprint, then compare adjoining variants.
    def rank(q):
        t = results[q["shape"]]
        return len(q["group"]), t["road"], -t["median"], q["shape"]

    picks.sort(key=rank)
    chosen = picks[:3]
    inspect_group(k, chosen, roads)
    ledger["north"] = [q["shape"] for q in chosen]
    for t in ledger["towns"].values():
        t["outcomes"] = collections.Counter()
    for t in results.values():
        if t["also"] or t["source"] in ("room", "unresolved"):
            ledger["towns"][t["k"]]["outcomes"][t["verdict"]] += 1
    return ledger


if __name__ == "__main__":
    rows, _ = combined()
    write(T / "audited", audit(rows, read(T / "ledger12")))
