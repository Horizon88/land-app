"""Survey windows are not lots. Keep road reviews and evidence gaps separate."""

from snowrecon_b71_r6_native import *

OUT = "docs/snowrecon_b71_r6.json"
LEDGER = OUT.replace(".json", "_ledger.json")


def context():
    import snowrecon_access as access

    root = Path.home() / ".cache/snowrecon/story/access"
    access.sources(root)
    air = [(p, v) for c, p, v in access.airports(root) if c == "JP"]
    towns = [(p, v) for c, p, v in access.towns(root) if c == "JP"]
    pools = {}
    for k, group in [
        ("strip", air),
        ("public", [(p, v) for p, v in air if v[2] == "public"]),
        ("airline", [(p, v) for p, v in air if v[5]]),
        ("major", [(p, v) for p, v in air if v[6]]),
        ("centre", towns),
        ("50k", [(p, v) for p, v in towns if v[1] >= 50000]),
        ("100k", [(p, v) for p, v in towns if v[1] >= 100000]),
    ]:
        pools[k] = group, access.nearest(group)
    ops = read(T / "ops")
    result = {}
    for x in census["seeds"]:
        point = x["point"]
        travel = {}
        for k, (group, find) in pools.items():
            km, i = find(point, 1)[0]
            travel[k] = [group[i][1][0 if k in ("centre", "50k", "100k") else 1], km]
        geom = sh.union_all(
            [sh.force_2d(sh.geometry.shape(v["geometry"])) for v in [x] + x["runs"] + x["lifts"]]
        )
        crs = s.core.local_crs(geom)
        site = s.core.to_metres(geom, crs)
        win = s.core.from_metres(site.buffer(50), crs)
        close = []
        for a in ops:
            g = sh.geometry.shape(a["geometry"])
            if g.distance(geom) > 0.3:
                continue
            dist = s.core.to_metres(g, crs).distance(site)
            if dist <= 15000:
                close.append(
                    dict(
                        id=a["id"],
                        name=a["name"],
                        m=dist,
                        geometry=sh.geometry.mapping(g.simplify(0.0001)),
                    )
                )
        result[x["id"]] = dict(
            travel=travel, window=sh.geometry.mapping(win), near=sorted(close, key=lambda a: a["m"])
        )
    write(T / "context", result)


def seeds(prefix="final"):
    ctx = read(T / "context")
    rows = read(T / "hits")
    layers = {k: v for p in T.glob(prefix + "0?") for k, v in read(p).items()}
    meshes = read(s.ROOT / "cells.json")
    for x in census["seeds"]:
        i = x["id"]
        q = ctx[i]
        q["outcome"] = x["outcome"]
        if x["classification"] == "operating or reopened" or any(
            a["m"] == 0 and sh.geometry.shape(a["geometry"]).area for a in q["near"]
        ):
            q["outcome"] = "not a lead: resort or club land"
        if i not in rows:
            continue
        row = rows[i]
        k = row["code"]
        q.update(window=row["window"], lots={})
        pool = []
        stops = defaultdict(float)
        for j, v0 in row["rows"].items():
            v0.update(layers[j])
            q["lots"][j] = v0
            if v0["member"]:
                if v0["stop"]:
                    stops[v0["stop"]] += v0["area"] / 10000
                else:
                    pool.append(sh.geometry.shape(v0["geometry"]))
        q.update(blockedHa=stops, eligible=len(pool))
        if q["outcome"] != "queued":
            continue
        if not pool:
            q.update(
                outcome="no eligible cover",
                reason=(
                    "No mapped whole lot"
                    if not row["rows"]
                    else "All lots stopped or previously examined"
                ),
            )
            continue
        site = sh.union_all(pool)
        if k.startswith("01"):
            raise ValueError("Hokkaido native review needed")
        cells = {
            j: meshes[k].get(j, [None])[0]
            for j in s.g.c.cell_codes(site)
            if s.climate.mesh_cell(j).intersects(site)
        }
        maximum = max((v for v in cells.values() if v is not None), default=None)
        q["snow"] = cells
        f = s.FITS[0]["floor_v2"]
        limit = f["threshold"] + f["se"]
        if maximum is not None and maximum < limit and None not in cells.values():
            q.update(
                outcome="fail",
                reason="All possible bases below G02-22 v2",
                limit=limit,
                actual=maximum,
                margin=limit - maximum,
                unit="cm",
            )
        elif k == "05207":
            pilot = replay(pool)
            assert pilot["fit"] == read(T / "pilot")["fit"]
            assert len(pool) == 7 and pilot["fit"]["reason"] == "cross"
            fit = pilot["fit"]
            q.update(
                outcome="fail",
                reason="Lift cross-slope",
                limit=8,
                actual=fit["attempt"]["cross_deg"],
                margin=fit["margin"],
                unit="°",
                native=pilot,
            )
        else:
            raise ValueError((k, maximum))
    print(Counter(q["outcome"] for q in ctx.values()))
    return ctx


def cards(prefix="final"):
    ctx = seeds(prefix)
    out = []
    for x in census["seeds"]:
        q = ctx[x["id"]]
        item = dict(x, **q)
        item["id"] = "B71-R6-" + x["id"][:12]
        item["osm"] = x["id"]
        if "lots" in q:
            pool = sh.union_all(
                [
                    sh.geometry.shape(v["geometry"])
                    for v in q["lots"].values()
                    if v["member"] and not v["stop"]
                ]
            )
            land = s.core.to_metres(pool, 32654)
            for layer, buffer in [("lifts", 10), ("runs", 0)]:
                for line in item[layer]:
                    path = s.core.to_metres(sh.force_2d(sh.geometry.shape(line["geometry"])), 32654)
                    line["outsideM"] = path.difference(land.buffer(-buffer)).length
                    line["hold"] = q.get("reason", q["outcome"])
        out.append(item)
    return sorted(out, key=lambda x: x["outcome"].startswith("not a lead"))


def build():
    import snowrecon_inputs as inp
    import snowrecon_b71_r6_scope as sc

    data = cards()
    c = read(inp.HOK_B71_R4_CENSUS)
    held = sc.check152(c, json.loads(sc.frozen("scripts/snowrecon_r152_scope.json"))) | set(
        json.loads(sc.frozen("docs/snowrecon_r151_census.json"))["lots"]
    )
    assert digest("".join(sorted(held)).encode()) == read(SCOPE)["reserved"]
    allkeys = {k for x in data for k in x.get("lots", {})}
    assert not held.intersection(allkeys)
    pins = read(T / "geoPins")
    for name in ["hok", "north"]:
        pins[name] = read(T / name)["pin"]
    for name, value in sweep["sha256"].items():
        if name.startswith(("A12", "A13")) or name.endswith(".gis"):
            pins[name] = value
    prior = read("docs/snowrecon_hok_b71_census.json")["sources"]
    pins.update({k: v for k, v in prior.items() if k.startswith(("A09", "A12", "A13", "A29", "A45"))})
    pins["travel"] = read("scripts/snowrecon_access_sources.json")
    budget = dict(
        seed=len(next(x["native"] for x in data if "native" in x)["pins"]),
        beforeHandoff=1740,
        control=20,
    )
    assert sum(budget.values()) == 1771
    write(
        OUT,
        inp.stamped(
            OUT,
            dict(
                cards=data,
                landSources=pins,
                reserved=len(held),
                surveyHashes=len(allkeys),
                budget=budget,
                newDEM=sum(budget.values()),
                roads=0,
            ),
        ),
    )


if __name__ == "__main__":
    build()
