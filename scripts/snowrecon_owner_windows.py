"""Reopen Montana search windows, without a per-lot terrain or road filter."""

import gzip
import json
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import fiona
import numpy as np
import rasterio as rio
import shapely as sh
import snowrecon_bitterroot as br
import snowrecon_clearwater_mt as sweep
import snowrecon_owner_blocks as ob
import snowrecon_wave2 as wave
from pyproj import Transformer
from rasterio.features import rasterize
from shapely.ops import transform
from snowrecon_owner_blocks import co, load, mt, us

WORK = Path("/tmp/ownC30/wide")
DOC = ob.ROOT / "docs/snowrecon_us"


def windows():
    out = {}

    def add(k, b, floor):
        if floor is not None:
            out[k] = {"bounds": list(b), "floor_m": floor}

    for k, c in mt.WINDOWS.items():
        add("swmt/" + k, mt.bounds(*c), load(mt.OUT / (k + ".json"))["fit"]["floor_m"])
    for k, v in load(DOC / "colorado/montana-report.json")["windows"].items():
        add("central/" + k, v["bounds"], v["fit"]["floor_m"])
    for deck in ("swan-bigbelt", "bigbelt-seam", "garnet"):
        for k, v in load(DOC / deck / "fits.json").items():
            if k != "reference":
                add(
                    deck + "/" + k,
                    v.get("bounds") or sh.Polygon(v["ring"]).bounds,
                    v["floor_m"],
                )
    for deck in ("clearwater/mt-fits", "mtid-gaps/fits"):
        for v in load(DOC / (deck + ".json"))["rows"]:
            if v["inside"]:
                add(deck + "/" + str(v["cell"]), sweep.bounds(v), v["floor_m"])
    for k, (state, _, b) in wave.ZONES.items():
        if state == "MT" and k in load(DOC / "wave2/plots.json")["zones"]:
            c = sh.box(*b).centroid
            add("wave2/" + k, b, us.floor(c.y, c.x)["floor_m"])
    return out


WHERE = "PropType IN ('Vacant Land','Improved Property')"


def objects(b):
    return (
        ob.fetch(
            co.DNRC,
            {
                "geometry": ",".join(map(str, b)),
                "geometryType": "esriGeometryEnvelope",
                "inSR": 4326,
                "where": WHERE,
                "f": "json",
                "returnIdsOnly": "true",
            },
        )["objectIds"]
        or []
    )


def inventory():
    ob.guard()
    WORK.mkdir(exist_ok=True)
    d = windows()
    print(len(d), flush=True)
    with ThreadPoolExecutor(5) as pool:
        for v, ids in zip(
            d.values(), pool.map(objects, [v["bounds"] for v in d.values()])
        ):
            v["ids"] = ids
    print(
        sum(len(v["ids"]) for v in d.values()),
        len(set().union(*(v["ids"] for v in d.values()))),
        flush=True,
    )
    (WORK / "queries").write_text(json.dumps(d))


def page(ids):
    features = ob.fetch(
        co.DNRC,
        {
            "objectIds": ",".join(map(str, ids)),
            "outSR": 4326,
            "f": "geojson",
            "outFields": ",".join(ob.DNRC_FIELDS),
            "geometryPrecision": 9,
        },
    )["features"]
    if len(features) != len(ids):
        if len(ids) == 1:
            raise RuntimeError("incomplete DNRC")
        mid = len(ids) // 2
        return page(ids[:mid]) + page(ids[mid:])
    result = []
    for f in features:
        a = f["properties"]
        if set(a) != set(ob.DNRC_FIELDS):
            raise RuntimeError("unexpected attributes")
        k = a["PARCELID"]
        p = sh.geometry.shape(f["geometry"]) if f["geometry"] else None
        result.append(
            (
                k if re.fullmatch(r"\d{17}", k or "") else None,
                p,
                ob.normalize(a["OwnerName"]),
            )
        )
    return result


def blocks():
    d = load(WORK / "queries")
    bbox = sh.union_all([sh.box(*v["bounds"]) for v in d.values()])
    with fiona.open("zip://" + str(mt.CACHE / "tl_2025_us_aiannh.zip")) as src:
        tribes = sh.STRtree(
            [
                sh.geometry.shape(f.geometry)
                for f in src.filter(bbox=bbox.buffer(1).bounds)
            ]
        )
    ids = sorted(set().union(*(v["ids"] for v in d.values())))
    reasons = Counter()
    rejected = {}
    seen = set()
    lots = {}
    names = {}
    queried = set()

    def ingest(batch):
        todo = sorted(set(batch) - queried)
        queried.update(todo)
        for i, rows in enumerate(
            pool.map(page, [todo[j : j + 400] for j in range(0, len(todo), 400)])
        ):
            if i % 25 == 0:
                ob.guard()
                print(i * 400, len(todo), len(lots), flush=True)
            for k, p, n in rows:
                if k is None:
                    reasons["invalid ID"] += 1
                    continue
                why = None
                if k in seen:
                    why = "duplicate"
                    lots.pop(k, None)
                    names.pop(k, None)
                elif (
                    p is None
                    or p.is_empty
                    or not p.is_valid
                    or p.geom_type != "Polygon"
                ):
                    why = "geometry"
                elif not n:
                    why = "unknown"
                elif len(tribes.query(p, predicate="intersects")):
                    why = "tribal"
                seen.add(k)
                if why:
                    reasons[why] += 1
                    rejected[k] = why
                else:
                    lots[k] = p
                    names[k] = n

    with ThreadPoolExecutor(6) as pool:
        ingest(ids)
        roots = set(lots)
        sh.prepare(bbox)
        border = {k for k, p in lots.items() if not bbox.contains(p.buffer(0.000001))}
        checked = set()
        if not border:
            graph = ob.edges(lots)
            included = roots
        while border:
            # Batch the boundary queries spatially. Do not impose a distance or area cap.
            groups = defaultdict(list)
            for k in border:
                p = lots[k]
                groups[round(p.centroid.x * 20), round(p.centroid.y * 20)].append(p)
            print("frontier", len(border), len(groups), flush=True)
            bounds = [
                sh.box(*sh.total_bounds(v)).buffer(0.0001).bounds
                for v in groups.values()
            ]
            ingest(set().union(*pool.map(objects, bounds)))
            checked.update(border)
            graph = ob.edges(lots)
            included = set(roots) & lots.keys()
            stack = list(included)
            while stack:
                k = stack.pop()
                for other in graph[k] - included:
                    if names[k] == names[other]:
                        included.add(other)
                        stack.append(other)
            border = included - roots - checked
        blocks = []
        done = set()
        for k in sorted(included):
            if k not in done:
                group = ob.component(k, graph, names)
                done.update(group)
                if len(group) > 1:
                    blocks.append(sorted(group))
        names.clear()
        with gzip.open(WORK / "lots.gz", "wt") as out:
            json.dump(
                {
                    "blocks": blocks,
                    "removed": rejected,
                    "counts": reasons,
                    "roots": sorted(roots & lots.keys()),
                    "lots": {
                        k: p.wkb_hex
                        for k, p in lots.items()
                        if k in done or graph[k] & done
                    },
                },
                out,
            )
        print(len(roots), len(included), len(blocks), reasons, flush=True)


def additional():
    import snowrecon_panhandle as ph

    d = {}
    for k, (state, _, b) in ph.ZONES.items():
        if state == "MT":
            c = sh.box(*b).centroid
            floor = us.floor(c.y, c.x)["floor_m"]
            if floor is not None:
                d["panhandle/" + k] = {"bounds": b, "floor_m": floor}
    d["bitterroot"] = {
        "bounds": list(map(float, br.BOX.split(","))),
        "floor_m": load(DOC / "../bitterroot/index.json")["floor"],
    }
    for v in d.values():
        v["ids"] = objects(v["bounds"])
    WORK.mkdir(exist_ok=True)
    (WORK / "queries").write_text(json.dumps(d))
    blocks()


def inputs():
    return (
        load(WORK / "queries")
        | load(WORK / "other/queries")
        | load(WORK / "silver/queries")
    )


def demfile(k):
    name = f"USGS_13_{k}.tif"
    f = mt.CACHE / "dem" / name
    return f if f.exists() else WORK / name


def dem():
    import subprocess

    for k in sorted({k for v in inputs().values() for k in mt.tiles(v["bounds"])}):
        ob.guard()
        if ob.shutil.disk_usage(WORK).free < 6 * 2**30:
            raise RuntimeError("disk guard")
        path = demfile(k)
        if not path.exists():
            print(k, flush=True)
            part = path.with_suffix(".part")
            subprocess.run(
                [
                    "curl",
                    "-fsSL",
                    "--retry",
                    "2",
                    mt.AWS + k + "/" + path.name,
                    "-o",
                    part,
                ],
                check=True,
            )
            with ob.rio.open(part) as ds:
                assert ds.width > 10000
            part.rename(path)


def joined():
    blocks = []
    lots = {}
    roots = set()
    removed = {}
    for path in (WORK / "lots.gz", WORK / "other/lots.gz", WORK / "silver/lots.gz"):
        with gzip.open(path, "rt") as src:
            d = json.load(src)
        lots.update(d["lots"])
        roots.update(d["roots"])
        blocks.extend(d["blocks"])
        removed.update(d["removed"])
    ordered = sorted(lots)
    p = sh.from_wkb([lots[k] for k in ordered])
    return ordered, p, roots, sorted({tuple(b) for b in blocks}), removed


def heights():
    ob.guard()
    ids, p, *_ = joined()
    tree = sh.STRtree(p)
    out = np.zeros((len(ids), 5), float)
    out[:, 0] = np.inf
    out[:, 1] = -np.inf
    windows = inputs()
    zones = [sh.box(*x["bounds"]) for x in windows.values()]
    ztree = sh.STRtree(zones)
    floor = np.full(len(p), np.inf)
    a, b = ztree.query(p, predicate="intersects")
    np.minimum.at(floor, a, np.array([x["floor_m"] for x in windows.values()])[b])
    beyond = np.flatnonzero(np.isinf(floor))
    floor[beyond] = np.array([x["floor_m"] for x in windows.values()])[
        ztree.nearest(p[beyond])
    ]
    for k in sorted({k for v in windows.values() for k in mt.tiles(v["bounds"])}):
        ob.guard()
        if not demfile(k).exists():
            raise FileNotFoundError(demfile(k))
        print(k, flush=True)
        y, x = int(k[1:3]), -int(k[4:])
        with rio.open(demfile(k)) as ds:
            for i in range(6):
                for j in range(6):
                    bounds = (
                        x + i / 6,
                        y - 1 + j / 6,
                        x + (i + 1) / 6,
                        y - 1 + (j + 1) / 6,
                    )
                    hit = tree.query(sh.box(*bounds), predicate="intersects")
                    if not len(hit):
                        continue
                    win = ds.window(*bounds).round_offsets().round_lengths()
                    arr = ds.read(1, window=win, masked=True).filled(np.nan)
                    t = ds.window_transform(win)
                    lab = rasterize(
                        zip(p[hit], range(1, len(hit) + 1)),
                        out_shape=arr.shape,
                        transform=t,
                        dtype="int32",
                    )
                    dy, dx = np.gradient(
                        arr,
                        111132 * abs(t.e),
                        111320 * t.a * np.cos(np.deg2rad(bounds[1])),
                    )
                    slope = np.degrees(np.arctan(np.hypot(dx, dy)))
                    m = (lab > 0) & np.isfinite(slope)
                    if not m.any():
                        continue
                    idx = hit[lab[m] - 1]
                    z = arr[m]
                    a = slope[m]
                    np.minimum.at(out[:, 0], idx, z)
                    np.maximum.at(out[:, 1], idx, z)
                    above = z >= floor[idx]
                    np.add.at(out[:, 2], idx, (a >= 25) & (a < 35) & above)
                    np.add.at(out[:, 3], idx, (a >= 15) & (a < 25) & above)
                    np.add.at(out[:, 4], idx, (a >= 35) & above)
    np.savez(WORK / "order.npz", stats=out, floor=floor, ids=np.array(ids))


def roadfiles():
    region = sh.union_all([sh.box(*v["bounds"]) for v in inputs().values()]).buffer(
        0.28
    )
    files = []
    with fiona.open("zip://" + str(mt.CACHE / "tl_2025_us_county.zip")) as src:
        for f in src.filter(bbox=region.bounds):
            if f.properties["STATEFP"] != "30" or not region.intersects(
                sh.geometry.shape(f.geometry)
            ):
                continue
            name = "tl_2025_" + f.properties["GEOID"] + "_roads.zip"
            file = next(
                (p / name for p in (mt.CACHE, co.CACHE, WORK) if (p / name).exists()),
                WORK / name,
            )
            if not file.exists():
                ob.guard()
                print(name, flush=True)
                mt.fetch((file, sweep.swan.TIGER + "ROADS/" + name))
            files.append(file)
    return files


def project_xy(xy):
    return np.column_stack(mt.project(xy[:, 0], xy[:, 1]))


def access():
    ids, p, _roots, _blocks, _removed = joined()
    q = sh.transform(p, project_xy)
    b = sh.STRtree(q)
    dist = np.full(len(ids), np.inf)
    for file in roadfiles():
        ob.guard()
        with fiona.open("zip://" + str(file)) as src:
            nearby = sh.box(*src.bounds).buffer(0.06)
            which = sh.STRtree(p).query(nearby)
            if not len(which):
                continue
            lines = sh.transform(
                [
                    sh.geometry.shape(f.geometry)
                    for f in src
                    if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
                ],
                project_xy,
            )
            if not len(lines):
                continue
            tree = sh.STRtree(lines)
            ix = tree.nearest(q[which])
            dist[which] = np.minimum(dist[which], sh.distance(q[which], lines[ix]))
    print("roads", len(ids), np.sum(dist <= us.CFG["road_limit_m"]), flush=True)
    np.save(WORK / "dist.npy", dist)
    _public, forest = sweep.fee()
    hits = forest.query(q, predicate="dwithin", distance=10)[0]
    np.save(WORK / "forest.npy", np.isin(np.arange(len(ids)), hits))
    i, j = b.query(q, predicate="touches")
    take = i < j
    a = i[take]
    c = j[take]
    shared = sh.length(sh.intersection(q[a], q[c]))
    np.savez(
        WORK / "edges.npz", a=a[shared > 0], b=c[shared > 0], length=shared[shared > 0]
    )
    print("edges", np.sum(shared > 0), flush=True)


def audit_pairs(ids, p, roots, blocks):
    idx = {k: i for i, k in enumerate(ids)}
    n = len(ids)
    membership = np.full(n, -1)
    for i, block in enumerate(blocks):
        pos = [idx[k] for k in block]
        if (membership[pos] >= 0).any():
            raise ValueError("inconsistent comparison")
        membership[pos] = i
    with np.load(WORK / "edges.npz") as data:
        a, b, length = data["a"], data["b"], data["length"]
    area = sh.area(sh.transform(p, project_xy))
    same = (membership[a] >= 0) & (membership[a] == membership[b])
    over = (area[a] + area[b] > 2e6) & (length >= 20)
    centroid = sh.centroid(p)
    tree = sh.STRtree(p)
    counts = {}
    accepted = np.zeros(len(a), bool)
    seen = accepted.copy()
    for k, v in inputs().items():
        box = sh.box(*v["bounds"])
        sel = tree.query(box, predicate="intersects")
        inside = np.zeros(n, bool)
        inside[sel] = True
        pairs = inside[a] | inside[b]
        c = np.zeros(n, bool)
        c[sel] = sh.contains(box, centroid[sel])
        edge = pairs & ~(c[a] & c[b])
        accepted |= pairs & ~edge
        seen |= pairs
        counts[k] = {
            "bounds": v["bounds"],
            "floor_m": v["floor_m"],
            "records": len(v["ids"]),
            "usable_geometry": len(sel),
            "pairs": int(pairs.sum()),
            "matching": int((pairs & same).sum()),
            "cap": int((pairs & over).sum()),
            "matching_cap": int((pairs & over & same).sum()),
            "edge": int(edge.sum()),
            "matching_edge": int((edge & same).sum()),
        }

    def summary(m):
        return {
            "pairs": int(m.sum()),
            "cap": int((m & over).sum()),
            "edge": int((m & ~accepted).sum()),
            "either": int((m & (over | ~accepted)).sum()),
        }

    return (
        {
            "windows": counts,
            "matching": summary(seen & same),
            "mixed": summary(seen & ~same),
            "extended_lots": len(set().union(*blocks) - roots),
        },
        membership,
        a,
        b,
    )


def order():
    ids, p, roots, blocks, removed = joined()
    report, member, a, b = audit_pairs(ids, p, roots, blocks)
    print(report["matching"], report["mixed"], len(blocks), len(roots), flush=True)
    report["root_lots"] = len(roots)
    report["block_sizes"] = dict(Counter(map(len, blocks)))
    report["removed"] = dict(Counter(removed.values()))
    report["batch_counts"] = []
    for name in ("", "other", "silver"):
        with gzip.open(WORK / name / "lots.gz", "rt") as stream:
            batch = json.load(stream)
            report["batch_counts"].append(
                {
                    "records": len(
                        set().union(
                            *(v["ids"] for v in load(WORK / name / "queries").values())
                        )
                    ),
                    "removed": batch["counts"],
                }
            )
    with np.load(WORK / "order.npz") as data:
        stats, floor = data["stats"], data["floor"]
        assert list(data["ids"]) == ids
    road = np.load(WORK / "dist.npy")
    forest = np.load(WORK / "forest.npy")
    covered = np.isfinite(stats[:, 0])
    adjacency = defaultdict(set)
    for x, y in zip(a.tolist(), b.tolist()):
        adjacency[x].add(y)
        adjacency[y].add(x)
    top = {}
    counted = Counter()
    selection = defaultdict(Counter)

    def consider(g):
        q = list(g)
        same = len(q) == 1 or (
            member[q[0]] >= 0 and all(member[j] == member[q[0]] for j in q)
        )
        category = "single" if len(q) == 1 else "matching" if same else "mixed"
        counted[category] += 1
        if not all(covered[j] for j in q):
            selection[category]["grid incomplete"] += 1
            return
        low = min(stats[j, 0] for j in q)
        high = max(stats[j, 1] for j in q)
        limit = min(floor[j] for j in q)
        v = high - max(low, limit)
        distance = min(road[j] for j in q)
        run = sum(stats[j, 2] for j in q)
        ret = sum(stats[j, 3] for j in q)
        exposure = sum(stats[j, 4] for j in q)
        if (
            v < us.screening_relief_m()
            or distance > us.CFG["road_limit_m"]
            or not run
            or not ret
        ):
            reason = (
                "vertical"
                if v < us.screening_relief_m()
                else "road"
                if distance > us.CFG["road_limit_m"]
                else "upper slope"
                if not run
                else "return slope"
            )
            selection[category][reason] += 1
            return
        selection[category]["ordered"] += 1
        forest_edge = any(forest[j] for j in q)
        key = (
            len(q) > 3,
            not forest_edge,
            -v,
            -min(run, ret),
            len(q),
            exposure,
            tuple(q),
        )
        # Limit redundant alternatives around the same high lot in each category.
        high_id = max(q, key=lambda j: stats[j, 1])
        ix = category, high_id
        if ix not in top or key < top[ix][0]:
            top[ix] = (
                key,
                {
                    "parcels": [ids[j] for j in q],
                    "category": category,
                    "vertical_10m": v,
                    "road_10m": distance,
                    "forest": forest_edge,
                },
            )

    for i, k in enumerate(ids):
        if k in roots or member[i] >= 0:
            consider((i,))
    for i, j in zip(a.tolist(), b.tolist()):
        if ids[i] in roots or ids[j] in roots or member[i] >= 0 or member[j] >= 0:
            consider((i, j))
    ix = {k: i for i, k in enumerate(ids)}
    for block in blocks:
        if len(block) < 3:
            continue
        S = {ix[k] for k in block}
        # A connected layout cannot exceed the extrema of its entire component.
        if (
            max(stats[i, 1] for i in S) - min(floor[i] for i in S)
            < us.screening_relief_m()
        ):
            continue
        graph = {i: adjacency[i] & S for i in S}
        minimum = min(floor[i] for i in S) + us.screening_relief_m()
        high = {i for i in S if stats[i, 1] >= minimum}
        for g in ob.groups(graph, roots=high):
            if len(g) > 2:
                consider(g)
    report["ordered"] = selection
    report["evaluated"] = counted
    report["eligible_geometry"] = len(ids)
    ranking = [r for _, r in sorted(top.values())]
    print(counted, selection, len(ranking), flush=True)
    (WORK / "audit").write_text(json.dumps(report))
    (WORK / "ranking").write_text(json.dumps(ranking))


@contextmanager
def coordinates(epsg):
    with (
        patch.object(
            mt, "project", Transformer.from_crs(4326, epsg, always_xy=True).transform
        ),
        patch.object(
            mt, "inverse", Transformer.from_crs(epsg, 4326, always_xy=True).transform
        ),
    ):
        yield


def details():
    d = load(WORK / "ranking")
    ranked = []
    seen = set()
    prior = {tuple(sorted(v["parcels"])) for v in load(ob.OUT)["layouts"]}
    for kind, n in [("matching", 24), ("mixed", 8), ("single", 8)]:
        for v in d:
            if not n:
                break
            if (
                v["category"] != kind
                or set(v["parcels"]) & seen
                or tuple(v["parcels"]) in prior
                or set(v["parcels"]) <= set(ob.SWEET_IDS)
            ):
                continue
            seen.update(v["parcels"])
            ranked.append(v)
            n -= 1
    ids, p, *_ = joined()
    raw = {k: g for k, g in zip(ids, p) if k in seen}

    # Use the same conservative overlap decision as the first search, for both layers.
    def layer(i, v):
        loc = WORK / f"candidate-{i:03d}"
        if loc.exists():
            return
        ob.guard()
        parcels = v["parcels"]
        lots = {k: transform(mt.project, raw[k]) for k in parcels}
        ext = sh.box(*sh.total_bounds([raw[k] for k in parcels])).buffer(0.002).bounds
        summary = {}
        strips = []
        cut = lots.copy()
        for key, url in [("pad", mt.west.PAD), ("state", ob.LAYERS["state_public"])]:
            where = "Own_Type <> 'PVT' OR Own_Type IS NULL" if key == "pad" else "1=1"
            oid = ob.requests.get(url, params={"f": "json"}, timeout=45).json()[
                "objectIdField"
            ]
            shapes = [
                sh.make_valid(ob.projected(f))
                for f in ob.features(url, ext, where, (oid,))
                if f["geometry"]
            ]
            for k, g in lots.items():
                overlap = sh.union_all(
                    [g.intersection(x) for x in shapes if x.intersects(g)]
                )
                a = ob.overlap(g, overlap)
                if a:
                    strips.append(dict(parcel=k, layer=key, **a))
                    cut[k] = sh.make_valid(cut[k].difference(overlap))
        merged = sh.union_all([sh.set_precision(g, 0.000001) for g in cut.values()])
        summary = dict(
            v,
            strips=strips,
            same_owner=v["category"] != "mixed",
            snowrecon_id=f"OB-{i:03d}",
            rule="R0",
        )
        if (
            any(x["status"] != "strip" for x in strips)
            or merged.geom_type != "Polygon"
            or merged.is_empty
        ):
            summary["tier"] = "boundary review"
        else:
            g = transform(mt.inverse, merged)
            c = g.centroid
            summary.update(
                lat=c.y,
                lon=c.x,
                m2=merged.area,
                geometry=sh.geometry.mapping(g),
                parcel_shapes=[
                    sh.geometry.mapping(transform(mt.inverse, cut[k])) for k in parcels
                ],
            )
        loc.write_text(json.dumps(summary))

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(layer, range(len(ranked)), ranked))
    (WORK / "sites.safe").write_text(
        json.dumps(
            {
                "lots": {
                    k: sh.geometry.mapping(transform(mt.project, g))
                    for k, g in raw.items()
                }
            }
        )
    )
    with patch.object(ob, "WORK", WORK), ThreadPoolExecutor(4) as pool:
        list(
            pool.map(
                ob.context,
                [
                    "state_easement",
                    "land_trust",
                    "exchange_federal",
                    "exchange_nonfederal",
                ],
            )
        )
    rr = [load(WORK / f"candidate-{i:03d}") for i in range(len(ranked))]
    for v in rr:
        if v.get("tier"):
            continue
        v["floor_m"] = us.floor(v["lat"], v["lon"])["floor_m"]
        if v["floor_m"] is None:
            v["tier"] = "unverified"
            v["reason"] = "unverified R0 floor"
    (WORK / "sites").write_text(json.dumps(rr))


def lidar():
    for epsg in [32612, 32611]:
        batch = [
            v
            for v in load(WORK / "sites")
            if not v.get("tier") and ob.audit.route.project(v)[0] == epsg
        ]
        with coordinates(epsg):
            ob.acquire_lidar(batch, WORK / str(epsg))


def verify():
    with fiona.open("zip://" + str(mt.CACHE / "tl_2025_us_county.zip")) as src:
        counties = [
            (f.properties["NAME"], sh.geometry.shape(f.geometry))
            for f in src
            if f.properties["STATEFP"] == "30"
        ]
    contexts = {
        k: load(WORK / (k + ".context"))
        for k in (
            "state_easement",
            "land_trust",
            "exchange_federal",
            "exchange_nonfederal",
        )
    }
    files = roadfiles()
    for v in load(WORK / "sites"):
        file = WORK / (v["snowrecon_id"] + ".measurement")
        if file.exists():
            continue
        ob.guard()
        if not v.get("tier"):
            epsg, p, _ = ob.audit.route.project(v)
            root = WORK / str(epsg)
            job = next(
                j["snowrecon_id"]
                for j in load(root / "windows.json")
                if v["snowrecon_id"] in j["keys"]
            )
            meta = load(root / (job + ".source"))
            v["window"] = job
            if meta.get("reason"):
                v.update(tier="unverified", reason=meta["reason"])
            else:
                with coordinates(epsg), np.load(root / (job + ".npz")) as data:
                    box = sh.geometry.shape(v["geometry"]).buffer(0.10).bounds
                    lines = []
                    for f in files:
                        with fiona.open("zip://" + str(f)) as src:
                            if sh.box(*src.bounds).intersects(sh.box(*box)):
                                lines.extend(
                                    ob.projected(x)
                                    for x in src.filter(bbox=box)
                                    if x.properties["MTFCC"]
                                    in ("S1100", "S1200", "S1400")
                                )
                    if not lines:
                        raise RuntimeError("missing roads")
                    v["road_m"] = ob.road(p, sh.STRtree(lines))
                    v.update(ob.checked(v, p, data["z"], ob.Affine(*data["t"])))
        if "geometry" in v:
            v["area"] = (
                next(
                    name
                    for name, q in counties
                    if q.covers(sh.Point(v["lon"], v["lat"]))
                )
                + ", MT"
            )
            totals = {
                k: sum(values[i] for i in v["parcels"])
                for k, values in contexts.items()
            }
            v.update(
                state_easement_m2=totals["state_easement"],
                land_trust_m2=totals["land_trust"],
                exchange_m2=totals["exchange_federal"] + totals["exchange_nonfederal"],
                sweet_restriction=ob.SWEET_IDS[0] in v["parcels"],
            )
        print(
            v["snowrecon_id"],
            v["tier"],
            v.get("reason"),
            v.get("vertical_m"),
            v.get("return_m"),
            flush=True,
        )
        file.write_text(json.dumps(v, allow_nan=False))


def inholdings():
    # Several historic plot-level fits are verified even where a box centre is weak.
    b = mt.west.ZONES["MT"]
    floors = [
        r["calibration"]["floor_m"]
        for r in load(DOC / "../snowrecon_inholdings.json")["rows"]
        if r.get("area", "").endswith(", MT")
        and r["calibration"]["floor_m"] is not None
    ]
    d = {"inholdings": {"bounds": b, "floor_m": min(floors), "ids": objects(b)}}
    WORK.mkdir(exist_ok=True)
    (WORK / "queries").write_text(json.dumps(d))
    blocks()


OUT = ob.ROOT / "data/snowrecon_owner_windows.json"
LEDGER = OUT.with_suffix(".tsv.gz")
DECK = DOC / "owner-windows/layouts.json"


def ledger(rows):
    ids, _, roots, blocks, removed = joined()
    membership = {k: i for i, g in enumerate(blocks, 1) for k in g}
    with np.load(WORK / "order.npz") as data:
        stats, floor = data["stats"], data["floor"]
        assert list(data["ids"]) == ids
    road = np.load(WORK / "dist.npy")
    included = set(ids)
    stages = {k: r["tier"] for r in rows for k in r["parcels"]}
    counts = Counter()
    with gzip.GzipFile(filename=str(LEDGER), mode="wb", mtime=0) as stream:
        stream.write(
            b"parcel\tcomponent\trole\tstage\tfloor_m\tlow_m\thigh_m\troad_m\tupper_cells\treturn_cells\texposure_cells\n"
        )
        for i, k in enumerate(ids):
            role = (
                "window"
                if k in roots
                else "extension"
                if k in membership
                else "neighbor"
            )
            label = stages.get(
                k, "ordering only" if np.isfinite(stats[i, 0]) else "grid incomplete"
            )
            counts[label] += 1
            nums = [floor[i], *stats[i, :2], road[i], *stats[i, 2:]]
            stream.write(
                (
                    "\t".join(
                        [k, str(membership.get(k, 0)), role, label]
                        + [str(v) if np.isfinite(v) else "" for v in nums]
                    )
                    + "\n"
                ).encode()
            )
        for k, reason in sorted(removed.items()):
            if k not in membership and k not in roots and k not in included:
                counts[reason] += 1
                stream.write((k + "\t0\tquery\t" + reason + "\t" * 7 + "\n").encode())
    return dict(counts)


def resorts(cards):
    """Spatial warning only. The cached OSM controls do not establish legal status."""
    controls = load(Path.home() / ".cache/snowrecon/us-controls/montana.json")
    hits = {}
    for v in load(ob.DECK)["rows"] + cards:
        p = ob.projected(v)
        for feature in controls:
            g = ob.projected(feature)
            if not p.intersects(g):
                continue
            overlap = p.intersection(g).area
            if overlap:
                way = int(feature["osm"].split("/")[1])
                hits.setdefault(v["snowrecon_id"], []).append(
                    {"way": way, "area_m2": overlap, "pct": 100 * overlap / p.area}
                )
    DECK.with_name("ski-areas.json").write_text(json.dumps(hits, indent=2) + "\n")


def publish():
    ob.guard()
    items = load(WORK / "sites")
    audit = load(WORK / "audit")
    rows = [load(WORK / (r["snowrecon_id"] + ".measurement")) for r in items]
    # A state public polygon covering nearly all a lot is an exclusion as
    # in the first search. Retain both source measurements for review.
    for row in rows:
        if any(c["layer"] == "state" and c["fraction"] >= 0.95 for c in row["strips"]):
            assert row["tier"] == "boundary review"
            row.update(tier="excluded", reason="public exclusion")
        elif row["tier"] == "boundary review":
            row["reason"] = (
                "boundary review"
                if any(c["status"] == "boundary_review" for c in row["strips"])
                else "split after clipping"
            )
    audit["outcomes"] = ledger(rows)
    audit["reserved_bytes"] = sum(int(p.read_text()) for p in WORK.glob("3261*/bytes"))
    audit["shortlist"] = []
    audit["sources"] = {}
    audit["tiers"] = {
        kind: dict(Counter(r["tier"] for r in rows if r["category"] == kind))
        for kind in ("matching", "mixed", "single")
    }
    cards = []
    original = {tuple(sorted(r["parcels"])): r["id"] for r in ob.seeds()}
    for v in rows:
        record = {
            k: v[k]
            for k in (
                "parcels",
                "category",
                "vertical_10m",
                "road_10m",
                "forest",
                "strips",
                "tier",
                "reason",
                "floor_m",
                "window",
                "road_m",
                "gates",
                "same_owner",
                "vertical_m",
                "return_m",
                "cat_clear",
                "return_clear",
                "steep_max_run_m",
                "pct_35_plus",
                "state_easement_m2",
                "land_trust_m2",
                "exchange_m2",
            )
            if k in v
        }
        audit["shortlist"].append(record)
        if "window" in v:
            key = v["window"]
            audit["sources"][key] = load(
                WORK / str(ob.audit.route.project(v)[0]) / (key + ".source")
            )
        if "gates" not in v:
            continue
        card = {
            k: x
            for k, x in v.items()
            if k
            not in ("parcels", "category", "vertical_10m", "road_10m", "window", "rule")
        }
        card.update(
            snowrecon_id=original.get(
                tuple(v["parcels"]), "MB-" + "-".join(v["parcels"])
            ),
            parcel=" + ".join(v["parcels"]),
        )
        cards.append(card)
    cards.sort(key=ob.rank)
    print(audit["tiers"], len(cards), flush=True)
    DECK.parent.mkdir(exist_ok=True)
    DECK.write_text(
        json.dumps({"rows": cards}, allow_nan=False, separators=(",", ":")) + "\n"
    )
    OUT.write_text(json.dumps(audit, allow_nan=False, indent=2) + "\n")
    resorts(cards)


def run():
    global WORK
    ob.guard()
    base = WORK
    inventory()
    blocks()
    try:
        WORK = base / "other"
        additional()
        WORK = base / "silver"
        inholdings()
    finally:
        WORK = base
    dem()
    access()
    heights()
    order()
    details()
    lidar()
    verify()
    publish()


if __name__ == "__main__":
    run()
