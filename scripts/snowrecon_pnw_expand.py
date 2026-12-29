"""Grow PNW seed components in the source sweep's R0 query masks."""

import hashlib
import itertools
import shutil
from collections import Counter, defaultdict, deque
from unittest.mock import patch

import numpy as np
import shapely as sh
import snowrecon_pnw_assemblies as a
import snowrecon_pnw_recovery as rec
from pyproj import Transformer
from rasterio.features import geometry_mask, geometry_window
from shapely.ops import transform
from snowrecon_pnw_assemblies import OUT, WORK, read, us
from snowrecon_pnw_assemblies import pnw as p
from snowrecon_pnw_sweep import mt, sweep

FIELDS = {"WA": "OBJECTID,COUNTY_NM,ORIG_PARCEL_ID,LANDUSE_CD", "Baker": "MapTaxlot"}


def guard():
    free, size = a.disk()
    if free < 5 * a.GIB:
        raise RuntimeError("Below 5 GiB free")
    return free, size


def jobs():
    return sorted(
        {
            (s["cell"], "WA" if s["snowrecon_id"][4:6] == "53" else s["county"])
            for s in a.seeds()["rows"]
        }
    )


def acquire():
    WORK.mkdir(exist_ok=True)
    print("Preflight", guard(), flush=True)
    for key, source in jobs():
        guard()
        if p.SOURCES[source][1] != FIELDS[source]:
            raise ValueError(source)
        for ext in ("bits", "json"):
            path = p.WORK / f"{key}.{ext}"
            shutil.copyfile(path, WORK / path.name)
        counties = {
            c: pair
            for c, pair in read(p.WORK / f"{key}.counties").items()
            if pair[0] == source
        }
        p.save(WORK / f"{key}.counties", counties)
        with patch.object(p, "WORK", WORK):
            if p.probe(source)["fields"] != FIELDS[source]:
                raise ValueError("fields")
            p.acquire((key, source))
        name = f"{key}-{source}.lots"
        if len(read(WORK / name)) != len(read(p.WORK / name)):
            raise ValueError("source change")
        print(key, source, guard(), flush=True)


MIN_EDGE = 20
CAP = 5


def edge(left, right):
    if not left.touches(right):
        return 0
    return left.boundary.intersection(right.boundary).length


def graph(lots):
    adj = {k: {} for k in lots}
    for i, j in itertools.combinations(lots, 2):
        metres = edge(lots[i], lots[j])
        if metres >= MIN_EDGE:
            adj[i][j] = adj[j][i] = metres
    return adj


def grow(seed, adj, high):
    """Each breadth level contains the unique connected sets of that size."""
    seen = {frozenset([seed])}
    queue = deque([(seed,)])
    while queue:
        group = queue.popleft()
        if len(group) >= CAP:
            continue
        fringe = set().union(*(adj[k] for k in group)) - set(group)
        for k in sorted(fringe, key=lambda x: (-high[x], x)):
            keys = (*group, k)
            ident = frozenset(keys)
            if ident in seen or len({x[1] for x in keys}) != len(keys):
                continue
            seen.add(ident)
            yield keys
            queue.append(keys)


def context(cell, source):
    with patch.object(p, "WORK", WORK):
        records, _, shapes = p.read_data([{"cell": cell}])
    crs = 32610 if source == "WA" else 32611
    raw, statuses = private_parts(records)
    lots = {k: p.to_metres(v, crs) for k, v in raw.items()}
    adj = graph(lots)
    seeds = {}
    for s in a.seeds()["rows"]:
        if s["cell"] != cell:
            continue
        uid = s["snowrecon_id"]
        key = (
            uid[4:9],
            s["parcel"],
            int(uid.split("-")[-1]) if uid.startswith("REC-") else 1,
        )
        original = next(r for r in a.deck(s["deck"]) if r["snowrecon_id"] == uid)
        if abs(lots[key].area - original["m2"]) > 0.01:
            raise ValueError(("changed seed", key))
        seeds[uid] = key
    return seeds, raw, lots, adj, crs, shapes[cell], statuses


def private_parts(records):
    raw = {}
    statuses = Counter()
    for (code, pid), parts in sorted(records.items()):
        if len(parts) != 1:
            statuses["ambiguous"] += 1
            continue
        geom = next(iter(parts.values()))[1]
        status = rec.exclusion(code, geom)
        statuses[status or "private"] += 1
        if status:
            continue
        for i, part in enumerate(sorted(sh.get_parts(geom), key=lambda h: -h.area), 1):
            raw[code, pid, i] = part
    return raw, statuses


def reachable(seeds, adj):
    keys = set(seeds.values())
    for _ in range(CAP - 1):
        keys.update(set().union(*(adj[k] for k in keys)))
    return keys


def samples(ds, g):
    w = geometry_window(ds, [g])
    z = ds.read(1, window=w)
    values = z[geometry_mask([g], z.shape, ds.window_transform(w), invert=True)]
    if not values.size or not np.isfinite(values).all():
        raise ValueError(("terrain", g.bounds))
    return float(values.max()), float(values.min())


def prior_ids():
    prior = defaultdict(set)
    for name in (*a.DECKS, "east-or"):
        for row in a.deck(name):
            if row["passed"]:
                for pid in row["parcel"].split("+"):
                    prior[row["county"], p.canonical(pid)].add(row["snowrecon_id"])
    return prior


def run_cell(cell, source):
    seeds, raw, lots, adj, crs, shapes, stats = context(cell, source)
    keys = reachable(seeds, adj)
    region = sh.box(*sh.total_bounds([raw[k] for k in keys]))
    near = region.buffer(0.01)
    codes = [
        c for c, (_, g) in p.counties().items() if region.buffer(0.025).intersects(g)
    ]
    state = "WA" if source == "WA" else "OR"
    tree, managers = p.public(state)
    ids = tree.query(near)
    fees = sh.make_valid(
        p.to_metres(sh.clip_by_rect(tree.geometries[ids], *near.bounds), crs)
    )
    public = sh.STRtree(fees)
    usfs = sh.STRtree(fees[managers[ids] == "USFS"])
    outlines = [(pid, p.to_metres(g, crs)) for pid, g in shapes if near.intersects(g)]
    prior = prior_ids()
    output = []
    with (
        patch.multiple(
            mt,
            CRS=crs,
            project=Transformer.from_crs(4326, crs, always_xy=True).transform,
            inverse=Transformer.from_crs(crs, 4326, always_xy=True).transform,
        ),
        rec.env(),
        p.terrain(region) as ds,
    ):
        roads = sweep.c.roads(region, codes)
        heights = {k: samples(ds, lots[k])[0] for k in keys}
        groups = {}
        for uid, key in seeds.items():
            for chain in grow(key, adj, heights):
                groups.setdefault(tuple(sorted(chain)), {})[uid] = [k[1] for k in chain]
        print(cell, len(groups), "assemblies", guard(), flush=True)
        for num, (members, chains) in enumerate(groups.items()):
            poly = sh.union_all([lots[k] for k in members])
            if (
                poly.geom_type != "Polygon"
                or not poly.is_valid
                or abs(poly.area - sum(lots[k].area for k in members)) > 0.01
            ):
                raise ValueError(("invalid assembly", members, poly.geom_type))
            county = sorted({p.counties()[c][0] for c, _, _ in members})
            names = ", ".join(county)
            pids = [k[1] for k in members]
            existing = sorted(
                set().union(
                    *(
                        prior[p.counties()[c][0], p.canonical(pid)]
                        for c, pid, _ in members
                    )
                )
            )
            edges = [
                [u[1], v[1], adj[u][v]]
                for u, v in itertools.combinations(members, 2)
                if v in adj[u]
            ]
            top, low = samples(ds, poly)
            road = poly.distance(roads.geometries[roads.nearest(poly)])
            row = sweep.c.belt.measure(
                ds,
                poly,
                pids,
                "cell-" + str(cell),
                names,
                road,
                public,
                usfs,
                top - low,
            )
            ident = (
                "PNA-" + hashlib.sha256(repr(members).encode()).hexdigest()[:16].upper()
            )
            row.update(
                snowrecon_id=ident,
                county=names,
                area=names + ", " + state,
                winter_status="unknown",
                geometry=transform(mt.inverse, poly).__geo_interface__,
                neighbors=sweep.swan.neighbors(outlines, pids, poly),
            )
            info = {
                "id": ident,
                "cell": cell,
                "source": source,
                "members": [
                    {
                        "code": c,
                        "parcel": pid,
                        "component": i,
                        "high_m": heights[c, pid, i],
                    }
                    for c, pid, i in members
                ],
                "chains": chains,
                "edges": edges,
                "m2": poly.area,
                "public_overlap": False,
                "tribal_overlap": False,
                "also_in": existing,
            }
            output.append({"audit": info, "row": row})
            print(
                cell,
                num,
                row["tier"],
                row["binding_gate"],
                row["parcel"],
                existing,
                flush=True,
            )
    p.save(WORK / f"{cell}.result", {"land": stats, "rows": output})
    guard()


def run():
    for key, source in jobs():
        if not (WORK / f"{key}.result").exists():
            run_cell(key, source)


PRODUCT = "docs/snowrecon_us/pnw-assemblies/index.json"


def neighbors(row, source):
    """Context only. A low neighbour outside the high mask cannot enter growth."""
    name = WORK / (row["snowrecon_id"] + ".lines")
    if name.exists():
        return read(name)
    guard()
    geo = sh.geometry.shape(row["geometry"])
    region = geo.buffer(0.01)
    args = {
        "where": "1=1",
        "geometry": ",".join(map(str, region.bounds)),
        "geometryType": "esriGeometryEnvelope",
        "inSR": 4326,
    }
    n = p.request(source, **args, returnCountOnly="true")["count"]
    page = p.request(
        source,
        **args,
        outFields=FIELDS[source],
        outSR=4326,
        geometryPrecision=8,
        returnGeometry="true",
        f="geojson",
    )
    if len(page["features"]) != n or page.get("exceededTransferLimit"):
        raise ValueError(("outline count", n))
    crs = 32610 if source == "WA" else 32611
    context = []
    for feat in page["features"]:
        props = {k: feat["properties"][k] for k in FIELDS[source].split(",")}
        key = p.identify(source, props)
        if not key or not feat["geometry"]:
            continue
        g = sh.geometry.shape(feat["geometry"])
        if g.is_valid and not g.is_empty:
            context.append((key[1], p.to_metres(g, crs)))
    with patch.object(
        mt, "inverse", Transformer.from_crs(crs, 4326, always_xy=True).transform
    ):
        lines = sweep.swan.neighbors(
            context, row["parcel"].split("+"), p.to_metres(geo, crs)
        )
    if not lines["coordinates"]:
        raise ValueError("empty neighbors")
    p.save(name, lines)
    print(name.name, n, len(lines["coordinates"]), flush=True)
    return lines


def batches():
    return [item for k, _ in jobs() for item in read(WORK / f"{k}.result")["rows"]]


def select(items):
    winners = {}
    for v in sorted(
        items,
        key=lambda v: (us.tier_order(v["row"]), -v["row"]["score"], v["audit"]["id"]),
    ):
        r = v["row"]
        if v["audit"]["also_in"] or r["tier"] == "fail":
            continue
        winners.setdefault((r["county"], r["parcel"]), v)
    return list(winners.values())


def summary(items):
    selected = select(items)
    cards = [v["row"] for v in selected]
    tiers = Counter(r["tier"] for r in cards)
    routed = Counter(v["row"]["tier"] for v in items)
    also = {
        v["audit"]["id"]: v["audit"]["also_in"] for v in items if v["audit"]["also_in"]
    }
    sites = sweep.swan.pass_sites(cards)
    return {
        "assemblies": len(items),
        "routed": len(items),
        "prior": len(also),
        "new_ids": len(cards),
        "passes": tiers["pass"],
        "distinct_pass_sites": len(sites),
        "sites": sites,
        "also_in": also,
        "tiers": {k: routed[k] for k in sweep.swan.TIERS},
        "published": {k: tiers[k] for k in sweep.swan.TIERS},
        "binding_gates": Counter(
            v["row"]["binding_gate"] for v in items if v["row"]["binding_gate"]
        ),
    }


def report(items):
    seeds = a.seeds()["rows"]
    windows = {}
    per_seed = {}
    for seed in seeds:
        key = seed["snowrecon_id"]
        matching = [v for v in items if key in v["audit"]["chains"]]
        per_seed[key] = dict(original_binding=seed["binding_gate"], **summary(matching))
    for k, _ in jobs():
        n = sum(s["cell"] == k for s in seeds)
        windows["cell-" + str(k)] = dict(
            seeds=n, **summary([v for v in items if v["audit"]["cell"] == k])
        )
    total = summary(items)
    return dict(
        windows=windows,
        per_seed=per_seed,
        seeds=len(seeds),
        screened=len(seeds),
        totals=dict(
            seeds=len(seeds),
            assemblies=len(items),
            routed=len(items),
            prior=total["prior"],
            new_ids=total["new_ids"],
            **total["tiers"],
        ),
        **total,
    )


def publish():
    from snowrecon_inputs import stamped

    items = batches()
    if len({v["audit"]["id"] for v in items}) != len(items):
        raise ValueError("duplicate assembly")
    needed = {
        (m["code"], m["parcel"], m["component"])
        for v in items
        for m in v["audit"]["members"]
    }
    parts = {}
    for key, source in jobs():
        seeds, raw, _lots, adj, _, _, _ = context(key, source)
        for k in sorted(reachable(seeds, adj) & needed):
            parts[":".join(map(str, k))] = raw[k].__geo_interface__
    cards = []
    for v in select(items):
        r = dict(v["row"])
        info = v["audit"]
        r["neighbors"] = neighbors(r, info["source"])
        r["parcels"] = [
            parts[f"{m['code']}:{m['parcel']}:{m['component']}"]
            for m in info["members"]
        ]
        cards.append(r)
    counts = report(items)
    for v in items:
        for k in ("geometry", "neighbors"):
            v["row"].pop(k)
    audit = {"parts": parts, "rows": items}
    guard()
    p.save(OUT / "assemblies.json", audit)
    p.save(OUT / "report.json", counts)
    p.save(
        OUT / "index.json",
        stamped(
            PRODUCT,
            dict(
                rows=cards,
                **{k: counts[k] for k in ("passes", "distinct_pass_sites", "screened")},
            ),
        ),
    )
    print(counts["totals"], counts["published"], guard(), flush=True)


def main():
    WORK.mkdir(exist_ok=True)
    if any(WORK.iterdir()):
        raise RuntimeError("Use an empty pnw-assemblies scratch directory")
    acquire()
    run()
    publish()


if __name__ == "__main__":
    main()
