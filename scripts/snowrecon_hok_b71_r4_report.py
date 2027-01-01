"""Survey evidence on exact cover geometries. No registry data."""

from snowrecon_hok_b71_r4_measure import *
import snowrecon_terrain as terrain
import snowrecon_routes as routes
import snowrecon_otaru_r143 as a4
from snowrecon_r144 import resorts
from snowrecon_yubari_ring import getting_there


def verdict(t, road):
    if t["status"] != "road pending":
        return t["status"]
    if not road["exact"]:
        return "road unresolved"
    if road["m"] <= 1000:
        return t["gate"]
    return "road review" if t["gate"] == "pass" else "return and road"


def reviewed():
    roads = read(T / "roads4")["data"]
    out = []
    for p in sorted(T.glob("native4-*")):
        r = read(T / ("verify4-" + p.name[8:]))
        lines = read(T / ("fit4-" + r["block"]))["lines"]
        trials = read(p)
        for t in trials:
            road = roads.get(str(t["base"]["point"]))
            t.update(road=road, status=verdict(t, road))
        best = min(
            trials,
            key=lambda t: (
                [
                    "pass",
                    "discretion",
                    "road review",
                    "road unresolved",
                    "return and road",
                    "snow",
                    "return",
                    "unresolved (void on route)",
                ].index(t["status"]),
                t["road"]["m"] if t["road"] else math.inf,
                -t["median"],
                t["index"],
            ),
        )
        out.append(
            dict(
                r,
                status=best["status"],
                native=trials,
                trial=best,
                lift=lines[best["index"]],
                road=best["road"],
            )
        )
    return sorted(
        out,
        key=lambda x: (
            x["status"] != "pass",
            len(x["group"]),
            x["area"],
            x["road"]["m"] if x["road"] else math.inf,
        ),
    )


def route(grid, tf, p, q):
    ends = [tuple(reversed(tuple(map(int, (~tf) * xy)))) for xy in local(sh.LineString([p, q])).coords]

    def coords(i, j):
        return list(geo(sh.Point(tf * (j + 0.5, i + 0.5))).coords[0])

    return routes.measure(grid, *ends, 3, 25, coords) or dict(feasible=None)


def available(g):
    keys = tilekeys(g)
    ok = [k for k in keys if locate(k).exists()]
    return source(g, ok), len(keys) - len(ok)


def hazards(g, x):
    p = x["trial"]["base"]["point"]
    q = x["trial"]["reference"][0]
    raw = source(g, x["keys"])
    stats = []
    masks = []
    for step in (2, 3, 4, 5):
        for off in m.lidar.OFFSETS:
            z, tf, inside = r3.masked(g, *raw[:2], step, off)
            slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, step))))
            steep = inside & (slope > 35)
            longest, mask = terrain.steep_runs(z, steep, step)
            stats.append(
                dict(
                    longest=longest,
                    share=int(steep.sum()) / int(inside.sum()),
                    unknown=int((inside & ~np.isfinite(slope)).sum()),
                )
            )
            if mask.any():
                masks.append((mask, tf))
    z, tf, inside = r3.masked(g, *raw[:2], 3)
    z[~inside] = np.nan
    cat = route(z, tf, p, q)
    lines = {
        "lift": local(sh.LineString(x["lift"]["line"])),
        "return": local(sh.LineString(x["trial"]["reference"])),
        "base": local(sh.Point(p)),
    }
    if cat["feasible"]:
        lines["cat"] = local(sh.LineString(cat["path"]))
    contacts = {
        k: any(
            bool((rasterize([line], out_shape=mask.shape, transform=tf, all_touched=True) & mask).any())
            for mask, tf in masks
        )
        for k, line in lines.items()
    }
    road = x["road"]["point"]
    approach = geo(local(sh.LineString([road, p])).buffer(500).envelope)
    src, n = available(approach)
    grid, dst, _ = r3.masked(approach, *src[:2], 3)
    access = route(grid, dst, road, p)
    access.update(uncached=n)
    for radius in [500, 1000, 1600, 2200]:
        window = geo(sh.union_all(list(lines.values())).buffer(radius).envelope)
        src, n = available(window)
        grid, dst, _ = r3.masked(window, *src[:2], 3)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(grid, 3))))
        dest, rev = a4.flow(grid)
        segments = {}
        for k, line in lines.items():
            target = rasterize([line], out_shape=grid.shape, transform=dst, all_touched=True).astype(
                bool
            )
            metrics, cells, path = a4.upstream(target, grid, slope, dest, rev)
            y, xx = np.unravel_index(path, grid.shape) if path else (np.array([]), np.array([]))
            segments[k] = dict(
                metrics, path=sh.get_coordinates(geo(sh.points(*(dst * (xx + 0.5, y + 0.5))))).tolist()
            )
        if not any(v["edge"] for v in segments.values()):
            break
    return dict(
        stats=stats,
        contacts=contacts,
        cat=cat,
        access=access,
        uncached=n,
        radius=radius,
        segments=segments,
    )


def terrain4():
    init4()
    arr = load("eligible")
    for x in reviewed():
        if x["status"] not in ("pass", "road review", "road unresolved", "discretion"):
            continue
        f = T / ("terrain4-" + x["id"])
        if f.exists():
            continue
        print(x["id"][:8], flush=True)
        h.pins2.clear()
        result = hazards(sh.union_all(arr[x["group"]]), x)
        print(result["contacts"], result["cat"]["feasible"], result["access"]["feasible"], flush=True)
        dump(f, dict(result, pins=h.pins2))


def land4():
    import osmium

    d = init4()
    arr = load("eligible")
    items = reviewed()
    sites = {x["id"]: sh.union_all(arr[x["group"]]) for x in items}
    out = {x["id"]: dict(contacts={}, warnings={}, mapped={}) for x in items}
    mask = sh.union_all(list(sites.values())).buffer(0.001)
    sh.prepare(mask)
    development = []
    for w in (
        osmium.FileProcessor(prior.OSM)
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
        .with_filter(osmium.filter.KeyFilter("landuse", "club", "tourism", "leisure"))
    ):
        if len(w.nodes) < 2 or not (139 < w.nodes[0].lon < 144 and 42 < w.nodes[0].lat < 44):
            continue
        if (
            w.tags.get("landuse") not in ("residential", "commercial")
            and w.tags.get("tourism") != "resort"
            and not w.tags.get("club")
            and w.tags.get("leisure") != "resort"
        ):
            continue
        g = sh.LineString([(n.lon, n.lat) for n in w.nodes])
        if w.is_closed() and len(w.nodes) > 3:
            g = sh.Polygon(g).buffer(0)
        if mask.intersects(g):
            development.append(g)
    for k in WARN + ["building", "resort", "winter", "piste", "lift", "development"]:
        tree = index(k) if k != "development" else sh.STRtree(development)
        for key, g in sites.items():
            ix = tree.query(g, predicate="intersects")
            cut = sh.union_all(sh.intersection(tree.geometries[ix], g))
            if k in WARN:
                out[key]["warnings"][k] = local(cut).area
            else:
                out[key]["mapped"][k] = dict(
                    count=len(ix), area=local(cut).area, length=local(cut).length
                )
    for code in d["towns"]:
        gs, ids, flags, _ = town_data(code)
        if not len(gs):
            continue
        tree = sh.STRtree(gs)
        for x in items:
            key = x["id"]
            g = sites[key]
            site = local(g)
            members = {d["ids"][j] for j in x["group"]}
            for j in tree.query(g.buffer(0.0001)):
                if ids[j] in members:
                    continue
                a = local(gs[j])
                gap = site.distance(a)
                if gap <= 5:
                    out[key]["contacts"][ids[j]] = dict(
                        code=code,
                        gap=gap,
                        area=a.area,
                        shared=a.boundary.intersection(site.boundary).length,
                        overlap=a.intersection(site).area,
                        strip=a.buffer(-2.5).is_empty,
                        screen=REASONS[flags[j]],
                    )
    folder = Path.home() / ".cache/snowrecon/story/access"
    access = old.report.prior.access
    access.sources(folder)
    table = access.build(
        folder, [("p1-wholesite", [[k, None, None, sh.geometry.mapping(g)] for k, g in sites.items()])]
    )
    ski = resorts()
    for x in items:
        key = x["id"]
        site = sites[key]
        q = local(site)
        near = sorted((q.distance(local(g)), name) for name, g in ski)
        info = out[key]
        info.update(
            resorts=[v for v in near if v[0] <= 15000],
            travel=getting_there(site, table, key),
            lots=[d["ids"][j] for j in x["group"]],
            members=[sh.geometry.mapping(arr[j]) for j in x["group"]],
            town=" / ".join(sorted({d["towns"][d["labels"][j]]["town"] for j in x["group"]})),
        )
        print(key[:8], len(info["contacts"]), info["mapped"], flush=True)
    dump(T / "land4", out)


def margins4():
    d = init4()
    zone = circle()
    edges = []
    for code in d["towns"]:
        gs, ids, flags, ix = town_data(code)
        for j in ix:
            edges.append(
                dict(
                    code=code,
                    id=ids[j],
                    status=REASONS[flags[j]],
                    area=local(gs[j]).area,
                    outside=local(gs[j].difference(zone)).area,
                )
            )
    dump(T / "edges4", edges)
    blocks = load("blocks")
    warnings = {i: {} for i in prefix(d)}
    for k in WARN:
        tree = index(k)
        for i, record in warnings.items():
            g = blocks[int(i)]
            ix = tree.query(g, predicate="intersects")
            record[k] = local(sh.union_all(sh.intersection(tree.geometries[ix], g))).area
        print(k, flush=True)
    dump(T / "warnings4", warnings)


def build():
    d = init4()
    snow_setup(d)
    rows = {}
    blocks = load("blocks")
    land = read(T / "land4")
    covers = reviewed()
    pins = read(T / "roads4")["pins"]
    for x in covers:
        k = x["id"]
        x.update(land[k])
        assert not any(y["count"] for y in x["mapped"].values())
        x["priorFootprint"] = k in Path(OUT).read_text()
        if x["status"] == "road review":
            terrain_info = read(T / ("terrain4-" + k))
            pins.update(terrain_info.pop("pins"))
            x["terrain"] = terrain_info
    winners = [x for x in covers if x["status"] == "road review"]
    primary = winners[0]
    second = next(x for x in winners if x["block"] != primary["block"])
    nearest = min(winners, key=lambda x: x["road"]["m"])
    cards = []
    arr = load("eligible")
    for x in (primary, second, nearest):
        i = x["block"]
        t = x["trial"]
        b = reference(sh.union_all(arr[x["group"]]), x["keys"])(t["base"]["point"])
        assert b["drop"] == t["drops"][4]
        row = d["rows"][i]
        cards.append(
            dict(
                id=x["id"],
                reference=b,
                block=sh.geometry.mapping(blocks[int(i)]),
                bound=list(geo(sh.LineString([p[:2] for p in row["path"]])).coords),
                view=row["view"],
                drop=row["drop"],
                km=row["km"],
            )
        )
    for i in prefix(d):
        row = d["rows"][i]
        assert acquire(row["keys"], False)
        fit = read(T / ("fit4-" + i))
        r = rows[i] = dict(fit=fit)
        if "reason" in fit and "limit" not in fit:
            fit["limit"] = dict(cross=8, pitch=30, land=300 if fit.get("constraint") else 10)[
                fit["reason"]
            ]
        assert not fit.get("capped")
        if "pending" in fit:
            r["status"] = "unresolved"
        elif "reason" in fit:
            r["status"] = fit["reason"]
        else:
            tr = r["trials"] = read(T / ("vote4-" + i))
            for t in tr:
                line = fit["lines"][t["indices"][0]]
                snow = t["base"] = snow4(line["line"][0], line["base_m"])
                t["label"] = old.label(snow)
            if tr[0]["status"] == "return":
                r["status"] = "return" if fit["coverage"] == 1 else "partial DEM1A · return unresolved"
            else:
                opt = r["options"] = read(T / ("covers4-" + i))
                if any(x["block"] == i for x in winners):
                    r["status"] = "road review"
                elif any(t["base"]["live"] == "pass" for t in opt):
                    r["status"] = "no cover ≤5 lots"
                else:
                    r["status"] = "snow"
    # Partial cache-only exploratory lift fits beyond the ordered native budget are not verdicts.
    extra = {}
    for i in d["queue"][len(rows) :]:
        p = T / ("fit4-" + i)
        if p.exists():
            assert acquire(d["rows"][i]["keys"], False)
            extra[i] = read(p)
    dem = {
        k
        for i in d["queue"]
        for k in d["rows"][i].get("keys", [])
        if locate(k).parent == cache4 and locate(k).exists()
    }
    assert acquire(dem, False)
    pins.update(h.pins2)
    for k, digest in pins.items():
        assert m.digest(locate(k)) == digest
    newroad = [k for k in pins if k.startswith("16/") and locate(k).parent == cache4]
    assert len(newroad) == len(list(cache4.glob("16-*"))) <= 300
    assert len(dem) == len(list(cache4.glob("dem1a*"))) == 3000
    print(
        len(rows),
        len(extra),
        len(pins),
        len(newroad),
        collections.Counter(x["status"] for x in rows.values()),
    )
    ledger = dict(
        rows=rows,
        edges=read(T / "edges4"),
        warnings=read(T / "warnings4"),
        cacheOnlyFits=extra,
        deferred=d["queue"][len(rows) :],
        newDEM=sorted(dem),
        newRoad=sorted(newroad),
        pins=dict(sorted(pins.items())),
        replay=read(T / "direct4"),
    )
    dump(LEDGER4, m.inp.stamped(LEDGER4, ledger))
    out = dict(
        cards=cards,
        covers=covers,
        stages=collections.Counter(x["status"] for x in rows.values()),
        loss=d["loss30m"],
        deferred=len(ledger["deferred"]),
        extra=len(extra),
        newRoad=len(newroad),
        misses={i: rows[i]["trials"][0] for i in ledger["replay"]["returns"]},
    )
    dump(OUT4, m.inp.stamped(OUT4, out))


LEDGER4 = OUT4.replace(".json", "_ledger.json")
if __name__ == "__main__":
    import sys

    stages = [
        fetch,
        fits,
        votes4,
        covers4,
        replay_covers,
        native4,
        replay4,
        terrain4,
        land4,
        margins4,
        build,
    ]
    if sys.argv[1] == "exploratory":
        fits(extra=True)
    elif sys.argv[1] == "roads":
        roads4(True)
    else:
        {f.__name__: f for f in stages}[sys.argv[1]]()
