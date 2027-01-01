"""Public parcel edges in southern and eastern Idaho. Names stay in memory."""

import hashlib
import inspect
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache
from unittest.mock import patch

import numpy as np
import snowrecon_king101 as k
from snowrecon_field102 import permitted_footprint as shared_footprint
from snowrecon_king101 import W, e, g, m, previous, read, save, scan, sh, transform, u

D = k.D.parent / "se103"
GROUPS = {
    "Caribou Targhee": "Caribou Bannock Bonneville Bingham Franklin Bear_Lake Fremont Teton Madison Clark",
    "Sawtooth Curlew": "Cassia Twin_Falls Oneida Power",
    "Salmon Challis": "Custer Butte",
}
GROUPS = {a: [v.replace("_", " ") for v in b.split()] for a, b in GROUPS.items()}
COUNTIES = [v for group in GROUPS.values() for v in group]
ROOT = read(D.parent / "id95/sources.json")["counties"]["Franklin"]["url"].rsplit(
    "/", 1
)[0]


def setup():
    D.mkdir(exist_ok=True)
    W.mkdir(exist_ok=True)
    if W != e.W or not W.is_absolute() or not W.name.startswith("usaC103"):
        raise ValueError("Use a dedicated absolute usaC103 scratch directory")
    u.GROUPS = GROUPS
    previous.D = g.D = D


def sources():
    layers = e.get(ROOT)["layers"]
    state = m.source("Gem")[0]
    out = {}
    for county in ["Gem", *COUNTIES]:
        url = next(
            (
                ROOT + "/" + str(v["id"])
                for v in layers
                if v["name"].replace("_", " ") == county + " County Parcels"
            ),
            state,
        )
        where = f"County='{county}'" if url == state else "1=1"
        n = e.get(url + "/query", where=where, returnCountOnly="true")["count"]
        out[county] = {"url": url, "where": where, "count": n}
        print(county, n, flush=True)
    results = e.get(
        "https://www.arcgis.com/sharing/rest/search",
        q='title:"Gem County" AND parcel AND type:"Feature Service"',
        num=100,
    )
    save(
        D / "gem.json",
        {
            "checked": date.today().isoformat(),
            "state": out.pop("Gem"),
            "catalog": [
                v["title"]
                for v in results["results"]
                if "Gem County" in v["title"].replace("_", " ")
            ],
            "agency": m.u.IDL,
            "county_catalog": ROOT,
        },
    )
    save(D / "sources.json", out)


def acquire():
    jobs = []
    for c, v in read(D / "sources.json").items():
        if c in NORTH or not v["count"]:
            continue
        folder = W / c
        folder.mkdir(exist_ok=True)
        for i in range(0, v["count"], 2000):
            jobs.append((folder, i, v))

    def one(job):
        folder, i, v = job
        dest = folder / str(i)
        if dest.exists():
            return
        try:
            features = e.get(
                v["url"] + "/query",
                where="1=1",
                resultOffset=i,
                resultRecordCount=2000,
                orderByFields="OBJECTID",
                outFields="OBJECTID,Parcel_ID",
                outSR=5070,
                geometryPrecision=2,
                returnZ="false",
                returnM="false",
                f="geojson",
            )["features"]
            assert len(features) == min(2000, v["count"] - i)
            rows = []
            for x in features:
                props = x["properties"]
                key = str(props["Parcel_ID"] or "").strip()
                if not re.fullmatch(r"(?=.*\d{3})[A-Za-z0-9. -]{3,45}", key):
                    key = None
                rows.append((props["OBJECTID"], key, x["geometry"]))
            save(dest, rows)
        except (AssertionError, KeyError, OSError, ValueError) as exc:
            print(folder.name, i, type(exc).__name__, flush=True)

    with e.ThreadPoolExecutor(6) as pool:
        list(pool.map(one, jobs))
    print("pages", len(jobs), (W / "bytes").read_text(), flush=True)


def land():
    env = sh.union_all([p.envelope for _, p in u.counties().values()]).envelope.buffer(
        0.01
    )
    for name, url, where in [
        ("idl", m.u.IDL, "MGMT_AGNCY='PRIVATE'"),
        ("sma", u.c.park.SMA, "ADMIN_AGENCY_CODE NOT IN ('PVT','UND','UNK')"),
    ]:
        k.get_shapes(name, url, where, env, "OBJECTID")


def gem():
    path = D / "gem.json"
    record = read(path)
    assert not record["state"]["count"] and record["catalog"] == [
        "Gem_County_Parcels_Secured"
    ]
    # Frozen denial from the county page. Do not retry a restricted host.
    record.update(
        status="no_open_parcel_geometry",
        county="https://www.gemcounty.org/departments_offices/assessor/index.php",
        http=403,
        access_checked="2027-01-01",
        secure_requests=0,
        reason="IDL surface management has no individual parcel boundaries. County access denied. No open layer in the public catalog. Statewide query returned zero records.",
    )
    save(path, record)


@lru_cache(None)
def layers():
    file = scan.edge.mt.CACHE / "payette/PADUS4_0_State_ID_GDB.zip"
    meta, _, geo, cols = scan.edge.pyogrio.raw.read(
        f"/vsizip/{file}/PADUS4_0_StateID.gdb",
        layer="PADUS4_0Fee_State_ID",
        columns=["Mang_Name", "Unit_Nm", "Own_Type"],
    )
    assert scan.pyproj.CRS(meta["crs"]).to_epsg() == 5070
    f = dict(zip(meta["fields"], cols))
    mgr, unit, own = f["Mang_Name"], f["Unit_Nm"], f["Own_Type"]
    wanted = [
        "Caribou National Forest",
        "Targhee National Forest",
        "Sawtooth National Forest",
        "Curlew National Grassland",
        "Challis National Forest",
        "Salmon National Forest",
    ]
    nf = sh.from_wkb(geo[(mgr == "USFS") & np.isin(unit, wanted)])
    parts = []
    for p in nf:
        for ring in sh.get_parts(p.boundary):
            coords = sh.get_coordinates(ring)
            parts.extend(
                sh.LineString(coords[i : i + 32]) for i in range(0, len(coords) - 1, 31)
            )
    assert parts
    trees = {
        "forest": sh.STRtree(parts),
        "pad": sh.STRtree(u.valid(sh.from_wkb(geo[own != "PVT"]))),
    }
    for name in ("idl", "sma", "tribal"):
        items = (
            k.blocks.base(False)[name].geometries
            if name == "tribal"
            else u.source(W / name)
        )
        trees[name] = sh.STRtree(
            u.valid(sh.transform(items, lambda a: np.column_stack(scan.edge.xy(*a.T))))
        )
    return trees


def raw(c):
    rows = sorted(x for p in (W / c).glob("[0-9]*") for x in read(p))
    assert (
        len(rows) == len({x[0] for x in rows}) == read(D / "sources.json")[c]["count"]
    )
    p = sh.from_geojson([json.dumps(x[2]) if x[2] else None for x in rows])
    bad = ~sh.is_valid(p)
    p[bad] = sh.make_valid(p[bad])
    return rows, p


def prior():
    out = defaultdict(list)
    for file in sorted((D.parent / "id95").glob("*/contacts.json")):
        for c, x in read(file).items():
            for i in x["flags"]:
                out[c, i].append(str(file.relative_to(g.ROOT)))
    return out


@lru_cache(1200)
def masktile(name, i, j):
    return u.mask(
        layers()[name],
        sh.box(i * 10000 - 1, j * 10000 - 1, (i + 1) * 10000 + 1, (j + 1) * 10000 + 1),
    )


def mask(name, bounds):
    x, y, X, Y = np.floor(np.array(bounds.bounds) / 10000).astype(int)
    if x == X and y == Y:
        return masktile(name, x, y)
    return u.mask(layers()[name], bounds)


def permitted_footprint(lot, public, *, detailed=True):
    """#668 c5c1d9d3. Test each mask against the same unmodified lot."""

    if detailed:
        return shared_footprint(lot, public)
    # Strip inventory only. Test the two buffer thresholds without
    # running binary searches on every county feature.
    result = lot
    for layer in public.values():
        cut = lot.intersection(layer)
        if cut.area and (
            lot.buffer(-5, quad_segs=128).intersection(cut).area > 0
            or not cut.buffer(-2.5, quad_segs=128).is_empty
        ):
            result = e.fs.polygon(result.difference(layer))
    return result, {}


def public_layers(lot, bounds):
    return {
        "idl": lot.difference(mask("idl", bounds)),
        **{n: mask(n, bounds) for n in ("pad", "sma", "tribal")},
    }


def strips():
    trees = layers()
    old = prior()
    res = {}
    for c in COUNTIES:
        if c in NORTH or not read(D / "sources.json")[c]["count"]:
            res[c] = {"status": "no_open_parcel_geometry"}
            continue
        path = W / (c + ".strip")
        if not path.exists() or not read(path)["within_km"]:
            rows, geos = raw(c)
            idx = np.unique(
                trees["forest"].query(geos, predicate="dwithin", distance=1000)[0]
            )
            selected = []
            counts = Counter()
            full = hashlib.sha256()
            for j in idx:
                oid, lot, _ = rows[j]
                a = e.fs.polygon(geos[j])
                if not a.area:
                    counts["no polygon"] += 1
                    continue
                near = trees["forest"]
                gap = a.distance(near.geometries[near.nearest(a)])
                bounds = a.envelope.buffer(0.1).envelope
                land = mask("idl", bounds)
                if not land.area:
                    counts["outside IDL private"] += 1
                    continue
                p, _ = permitted_footprint(a, public_layers(a, bounds), detailed=False)
                if not p.area:
                    counts["no private remainder"] += 1
                    continue
                dist = p.distance(near.geometries[near.nearest(p)])
                digest = scan.private.source_hash(p)
                full.update(f"{oid}/{digest}".encode())
                status = (
                    "prior"
                    if old[c, lot]
                    else "edge"
                    if dist <= 5
                    else "strip only"
                    if dist <= 1000
                    else "clipped beyond strip"
                )
                counts[status] += 1
                selected.append(
                    {
                        "oid": oid,
                        "lot": lot,
                        "area_m2": p.area,
                        "raw_gap_m": gap,
                        "gap_m": dist,
                        "sha256": digest,
                        "previous": old[c, lot],
                        "status": status,
                        "shape": p.wkb_hex,
                    }
                )
            save(
                path,
                {
                    "counts": counts,
                    "features": len(rows),
                    "null_geometry": int(sh.is_missing(geos).sum()),
                    "within_km": len(idx),
                    "sha256": full.hexdigest(),
                    "rows": selected,
                },
            )
        rec = read(path)
        print(c, rec["counts"], flush=True)
        for x in rec["rows"]:
            x.pop("shape")
        res[c] = rec
        save(D / "strips.json", res)
    save(D / "strips.json", res)


def headers():
    with patch.object(k, "D", D):
        k.ranges(
            "Seed",
            [
                (i + 0.5, j + 0.5, i + 0.501, j + 0.501)
                for i in range(-116, -110)
                for j in range(42, 45)
            ],
        )


NORTH = {
    "Boundary",
    "Bonner",
    "Benewah",
    "Shoshone",
    "Clearwater",
    "Latah",
    "Idaho",
    "Nez Perce",
    "Adams",
    "Washington",
    "Lemhi",
    "Custer",
    "Butte",
    "Clark",
    "Elmore",
    "Camas",
    "Blaine",
}


def allowed(c):
    return c in COUNTIES and c not in NORTH and c not in ("Bingham", "Cassia")


def edges():
    for c in COUNTIES:
        if allowed(c) and (W / (c + ".strip")).exists():
            for v in read(W / (c + ".strip"))["rows"]:
                if v["status"] == "edge":
                    yield c, v


def choose():
    import math
    from contextlib import ExitStack

    with ExitStack() as stack:
        datasets = {}

        def blocks(bounds):
            x, y, X, Y = bounds
            result = set()
            for i in range(math.floor(x), math.ceil(X)):
                for j in range(math.floor(y), math.ceil(Y)):
                    tile = f"n{j + 1}w{-i}"
                    path = scan.dem(tile)
                    if not path:
                        return None
                    if path.parent != W:
                        continue
                    if tile not in datasets:
                        datasets[tile] = stack.enter_context(scan.rio.open(path))
                    src = datasets[tile]
                    win = src.window(*bounds)
                    h, w = src.block_shapes[0]
                    for row in range(
                        max(0, math.floor(win.row_off / h)),
                        min(
                            math.ceil(src.height / h),
                            math.ceil((win.row_off + win.height) / h),
                        ),
                    ):
                        for col in range(
                            max(0, math.floor(win.col_off / w)),
                            min(
                                math.ceil(src.width / w),
                                math.ceil((win.col_off + win.width) / w),
                            ),
                        ):
                            size = int(
                                src.get_tag_item(f"BLOCK_SIZE_{col}_{row}", "TIFF", 1)
                            )
                            result.add((tile, row, col, size))
            return result

        todo = defaultdict(list)
        for c, v in edges():
            p = sh.from_wkb(v["shape"])
            box = transform(scan.edge.ll, p.envelope.buffer(50)).bounds
            needed = blocks(box)
            if needed is not None:
                todo[c].append((v["area_m2"], v["oid"], box, needed))
        selected = defaultdict(list)
        used = set()
        boxes = []
        budget = 535000000
        for rows in todo.values():
            rows.sort(reverse=True)
        for n in range(max(map(len, todo.values()))):
            for c, rows in todo.items():
                if n >= len(rows):
                    continue
                _area, oid, box, needed = rows[n]
                extra = sum(x[-1] for x in needed - used)
                if extra > budget or extra > 8500000:
                    continue
                budget -= extra
                selected[c].append(oid)
                used.update(needed)
                boxes.append(box)
        save(W / "selected", selected)
        save(W / "boxes", boxes)
        print("selected", len(boxes), budget, flush=True)


def download():
    with patch.object(k, "D", D):
        k.ranges("Corners", read(W / "boxes"))


def extra():
    chosen = read(W / "selected")
    boxes = []
    for c, x in edges():
        if x["oid"] not in chosen[c]:
            boxes.append(
                transform(
                    scan.edge.ll, sh.from_wkb(x["shape"]).envelope.buffer(100)
                ).bounds
            )
    if boxes:
        with patch.object(k, "D", D):
            k.ranges("Extra", boxes)


def mosaic():
    paths = sorted(W.glob("n4?w1??.tif")) + [
        scan.dem(x) for x in ["n45w112", "n44w111"]
    ]
    polygons = []
    for path in paths:
        with scan.rio.open(path) as ds:
            polygons.append(sh.box(*ds.bounds))
    return paths, sh.STRtree(polygons)


def highest(p):
    from rasterio.features import geometry_mask

    geo = transform(scan.edge.ll, p)
    z, t = e.fs.elevation(p)
    inside = geometry_mask([geo], z.shape, t, invert=True)
    if not inside.any():
        return {"status": "no_pixel"}
    if not np.isfinite(z[inside]).all():
        return {"status": "missing terrain"}
    hi = float(z[inside].max())
    y, x = np.where(inside & (z == hi))
    nf = layers()["forest"]

    def nearest(cell):
        return cell.distance(nf.geometries[nf.nearest(cell)])

    candidates = []
    for i, j in zip(x, y):
        pt = sh.Point(scan.edge.xy(*(t * (i + 0.5, j + 0.5))))
        cell = transform(scan.edge.xy, sh.box(*(t * (i, j + 1)), *(t * (i + 1, j))))
        candidates.append((nearest(cell), nearest(pt), int(i), int(j)))
    gap, center, i, j = min(candidates)
    row = {
        "cell_gap_m": gap,
        "center_gap_m": center,
        "high_m": hi,
        "ties": len(y),
        "status": "highest cell beyond 5 m",
    }
    if gap <= 5:
        f = k.r.f.fit(sh.Point(t * (i + 0.5, j + 0.5)))
        row.update(fit=f, status="floor_triage" if f["n"] < 5 else "record check")
    return row


def peaks():
    rows = {}
    with patch.object(e.fs, "mosaics", return_value=mosaic()):
        for c, v in edges():
            key = c + "-" + str(v["oid"])
            try:
                x = highest(sh.from_wkb(v["shape"]))
            except scan.rio.errors.RasterioIOError:
                x = {"status": "missing terrain"}
            rows[key] = dict(
                county=c, oid=v["oid"], lot=v["lot"], area_m2=v["area_m2"], **x
            )
            if len(rows) % 500 == 0:
                print(
                    len(rows), Counter(x["status"] for x in rows.values()), flush=True
                )
    save(D / "peaks.json", rows)
    print(Counter(x["status"] for x in rows.values()), flush=True)


def operating():
    m.W = W
    if not (W / "shapes").exists():
        m.footprints()
    previous.resorts()


def clean_token(raw):
    t = scan.edge.ob.normalize(raw or "")
    return (
        t
        if t
        and t
        not in (
            "UNKNOWN",
            "PRIVATE",
            "WITHHELD",
            "REDACTED",
            "UNAVAILABLE",
            "N A",
            "NONE",
        )
        else None
    )


def compare(c, peaks, clubs):
    out = W / (c + ".groups")
    if out.exists():
        return
    url = read(D / "sources.json")[c]["url"]
    rows, geos = raw(c)
    byid = {x[0]: j for j, x in enumerate(rows)}
    keys = Counter(x[1] for x in rows)
    tree = sh.STRtree(geos)
    queue = set().union(
        *(read(D.parent / d / "queue.json")["cuts"] for d in ("id74", "id76"))
    )
    skip = prior()

    def key(i):
        return c + "-" + str(rows[i][0])

    roots = {
        byid[x["oid"]]
        for x in peaks.values()
        if x["county"] == c and x["status"] == "record check"
    }
    if not roots:
        return
    tokens = {}
    flags = {}
    links = {}

    def fetch(indices):
        pending = sorted(indices - tokens.keys())

        def batch(ids):
            data = e.get(
                url + "/query",
                objectIds=",".join(str(rows[i][0]) for i in ids),
                outFields="OBJECTID,Parcel_ID,Owner",
                returnGeometry="false",
            )
            assert len(data["features"]) == len(ids)
            for x in data["features"]:
                v = x["attributes"]
                i = byid[v["OBJECTID"]]
                lot = rows[i][1]
                if lot:
                    assert str(v["Parcel_ID"]).strip() == lot
                t = clean_token(v["Owner"])
                public = bool(t and m.adapter.PUBLIC.search(t))
                reason = (
                    "unkeyed"
                    if not lot
                    else "duplicate key"
                    if keys[lot] != 1
                    else "earlier ledger"
                    if (c, lot) in skip or lot in queue
                    else "public record"
                    if public
                    else "no comparable record"
                    if not t
                    else None
                )
                tokens[i] = None if reason else t
                flags[i] = {
                    "lot": lot,
                    "recorded_class": g.classify(t) if t else "unknown",
                    "public": public if t else None,
                    "hold": reason,
                    "high_value": None,
                    "improved": None,
                }

        with e.ThreadPoolExecutor(4) as pool:
            list(
                pool.map(
                    batch, [pending[j : j + 125] for j in range(0, len(pending), 125)]
                )
            )

    active = set(roots)
    graph = defaultdict(set)
    for depth in range(5):
        new = active - links.keys()
        if not new:
            break
        nearby = {
            i: [
                int(j)
                for j in tree.query(geos[i], predicate="dwithin", distance=5)
                if j != i
            ]
            for i in new
        }
        fetch(new | {j for ids in nearby.values() for j in ids})
        for i, ids in nearby.items():
            links[i] = []
            for j in sorted(ids):
                a, b = e.fs.polygon(geos[i]), e.fs.polygon(geos[j])
                shared = (
                    a.boundary.intersection(b.boundary).length
                    if a.area and b.area
                    else 0.0
                )
                same = g.same(tokens[i], tokens[j]) if tokens[i] and tokens[j] else None
                links[i].append(
                    {
                        "feature": key(j),
                        "lot": rows[j][1],
                        "gap_m": geos[i].distance(geos[j]),
                        "shared_m": shared,
                        "overlap_m2": a.intersection(b).area,
                        "same_record": same,
                    }
                )
                if shared > 0 and same and depth < 4:
                    graph[i].add(j)
                    graph[j].add(i)
                    active.add(j)
    records = {}
    for i in sorted(active):
        p = transform(scan.edge.ll, geos[i])
        records[key(i)] = dict(
            **flags[i],
            contacts=links[i],
            **previous.check(p, tokens[i], clubs),
            neighbors=sorted(key(j) for j in graph[i]),
        )
    save(out, records)
    print(c, len(roots), len(active), len(tokens), flush=True)


def groups():
    k.r.setup()
    setup()
    k.r.b.n.LIMIT = 2**30
    clubs = g.exempt("id")
    peaks = read(D / "peaks.json")
    for c in COUNTIES:
        if allowed(c):
            compare(c, peaks, clubs)
    records = {key: v for p in sorted(W.glob("*.groups")) for key, v in read(p).items()}
    save(D / "neighbors.json", records)


def ranking():
    checks = read(D / "neighbors.json")
    peaks = read(D / "peaks.json")
    graph = {i: set(v["neighbors"]) for i, v in checks.items()}
    group = {}
    for i in graph:
        if i in group:
            continue
        todo = [i]
        while todo:
            node = todo.pop()
            if node in group:
                continue
            group[node] = i
            todo.extend(graph[node])
    strip = {
        c + "-" + str(x["oid"]): x
        for c in COUNTIES
        if allowed(c)
        for x in read(W / (c + ".strip"))["rows"]
    }
    table = []
    for i, x in peaks.items():
        if x["status"] != "record check":
            continue
        rec = checks[i]
        row = {
            "root": i,
            "block": group[i],
            "land": rec["land"],
            "status": rec["hold"] or x["fit"]["status"],
        }
        table.append(row)
        if rec["land"] == e.EXCLUDED:
            row["status"] = e.EXCLUDED
            continue
        if row["status"] != "qualified":
            continue
        above = x["high_m"] - x["fit"]["floor_m"]
        opts = []
        for opt in e.options(i, graph):
            if len(opt) > 3:
                break
            if all(j in strip and checks[j]["land"] != e.EXCLUDED for j in opt):
                opts.append(opt)
        best = max(opts, key=lambda ids: sum(strip[j]["area_m2"] for j in ids))
        area = sum(strip[j]["area_m2"] for j in best)
        row.update(
            above_m=above,
            area_m2=area,
            lots=best,
            product=above * area,
            status="below provisional floor" if above <= 0 else "ranking remainder",
        )
    table.sort(
        key=lambda x: (x["land"] == e.EXCLUDED, -x.get("product", -1e20), x["root"])
    )
    selected = set()
    options = {}
    for row in table:
        if (
            row["status"] != "ranking remainder"
            or row["block"] in selected
            or len(selected) >= 16
        ):
            continue
        selected.add(row["block"])
        row.update(rank=len(selected), status="selected")
        for ids in e.options(row["root"], graph):
            if len(ids) > 3:
                break
            options["+".join(ids)] = {"rank": len(selected), "ids": ids}
    save(D / "blocks.json", table)
    save(W / "options", options)
    print(len(selected), len(options), Counter(x["status"] for x in table), flush=True)


def bounds():

    records = read(D / "neighbors.json")
    options = read(W / "options")
    ids = {i for x in options.values() for i in x["ids"]}
    cuts = {}
    for c in sorted({i.rsplit("-", 1)[0] for i in ids}):
        rows, geos = raw(c)
        for (oid, lot, _), a in zip(rows, geos):
            key = c + "-" + str(oid)
            if key not in ids:
                continue
            a = e.fs.polygon(a)
            bounds = a.envelope.buffer(0.2).envelope
            assert lot == records[key]["lot"]
            p, metrics = permitted_footprint(a, public_layers(a, bounds))
            cuts[key] = {
                "layers": metrics,
                "raw": a.wkb_hex,
                "shape": e.fs.polygon(p).wkb_hex,
            }
        print(c, len(cuts), flush=True)
    save(W / "cuts", cuts)
    save(D / "overlaps.json", {i: v["layers"] for i, v in cuts.items()})
    boxes = [
        transform(scan.edge.ll, sh.from_wkb(v["raw"]).envelope.buffer(1100)).bounds
        for v in cuts.values()
    ]
    with patch.object(k, "D", D):
        k.ranges("Blocks", boxes)


def layouts():
    checks = read(D / "neighbors.json")
    options = read(W / "options")
    cuts = read(W / "cuts")
    rows = {}
    geos = {}
    roads = {}
    available = mosaic()
    n = k.r.b.n
    for key, x in options.items():
        ids = x["ids"]
        lots = [checks[i]["lot"] for i in ids]
        p = e.fs.polygon(sh.union_all([sh.from_wkb(cuts[i]["shape"]) for i in ids]))
        if not p.area:
            rows[key] = dict(**x, lots=lots, status="no private remainder")
            continue
        geo = transform(scan.edge.ll, p)
        geos[key] = sh.geometry.mapping(geo)
        f = k.r.f.fit(geo)
        land = (
            e.EXCLUDED
            if any(checks[i]["land"] == e.EXCLUDED for i in ids)
            else "operating land review"
            if any(checks[i]["land"] == "operating land review" for i in ids)
            else "unresolved"
        )
        edge = max(
            max(t["depth_m"], t["width_m"])
            for i in ids
            for t in cuts[i]["layers"].values()
        )
        parts = len(sh.get_parts(p))
        c = ids[0].rsplit("-", 1)[0]
        if c not in roads:
            code = u.counties()[c][0]
            path = n.w.CACHE / f"tl_2025_{code}_roads.zip"
            if not path.exists():
                e.guard()
                import requests

                url = f"https://www2.census.gov/geo/tiger/TIGER2025/ROADS/{path.name}"
                res = requests.get(url, timeout=40)
                meter = W / "bytes"
                meter.write_text(str(int(meter.read_text()) + len(res.content)))
                if res.ok:
                    path = W / path.name
                    path.write_bytes(res.content)
            if path.exists():
                with u.fiona.open(
                    "zip://" + str(path), include_fields=["MTFCC"]
                ) as src:
                    roads[c] = sh.STRtree(
                        [
                            transform(scan.edge.xy, sh.geometry.shape(r.geometry))
                            for r in src
                            if r.properties["MTFCC"] in ("S1100", "S1200", "S1400")
                        ]
                    )
            else:
                roads[c] = None
        tree = roads[c]
        road = p.distance(tree.geometries[tree.nearest(p)]) if tree else None
        with patch.object(e, "mosaics", return_value=available):
            t = e.traversal(p, f)
        status = (
            land
            if land == e.EXCLUDED
            else "boundary review"
            if edge > 5
            else "fragmented footprint"
            if parts != 1
            else f["status"]
            if f["status"] != "qualified"
            else "incomplete DEM"
            if t["missing"]
            else "coarse return below threshold"
            if (t["best_m"] or 0) < scan.MIN
            else "upper shortfall"
            if not any(v["keep"] for v in t["upper"])
            else "pending_lidar"
        )
        rows[key] = dict(
            **x,
            lots=lots,
            area_m2=p.area,
            parts=parts,
            edge_max_m=edge,
            land=land,
            road_m=road,
            fit=f,
            terrain=t,
            status=status,
        )
        print(x["rank"], t["best_m"], status, flush=True)
    travel = g.prev.travel({i: sh.geometry.shape(p) for i, p in geos.items()})
    for key, v in travel.items():
        rows[key]["travel"] = v
    save(W / "allgeo", geos)
    save(W / "coarse", rows)
    print(Counter(x["status"] for x in rows.values()), flush=True)


def transfers():
    return {
        p.stem: sum(b - a + 1 for _, a, b, _ in read(p))
        for p in D.glob("*-ranges.json")
    }


def native():
    k.r.setup()
    setup()
    k.r.b.n.LIMIT = 2**30 - sum(transfers().values())
    rows = read(W / "coarse")
    geos = read(W / "allgeo")
    bins = defaultdict(list)
    for key, x in rows.items():
        if x["status"] == "pending_lidar":
            x["reason"] = "Ten-layout limit after prioritizing distinct blocks"
            bins[x["rank"]].append(key)
    candidates = []
    for rank, keys in bins.items():
        for i, key in enumerate(
            sorted(
                keys,
                key=lambda i: (-rows[i]["terrain"]["best_m"], len(rows[i]["ids"]), i),
            )
        ):
            candidates.append((i, rank, key))
    selected = {}
    grids = defaultdict(list)
    for _, rank, key in sorted(candidates)[:10]:
        row = rows[key]
        row.pop("reason")
        label = row["grid"] = f"se103-{rank}"
        geo = e.fs.polygon(sh.make_valid(sh.geometry.shape(geos[key])))
        assert k.r.f.fit(geo)["floor_m"] == row["fit"]["floor_m"]
        selected[key] = sh.geometry.mapping(geo)
        grids[label].append(geo)
        print(label, key, flush=True)
    save(W / "plans", rows)
    save(W / "footprints", selected)
    save(
        W / "jobs",
        {j: k.r.b.n.row(j, sh.union_all(v, grid_size=1e-11)) for j, v in grids.items()},
    )
    for j, job in read(W / "jobs").items():
        if (W / (j + ".json")).exists():
            continue
        a = k.r.c.a.e.a
        _, poly, inv = a.route.project(job)
        bounds = transform(inv, poly.buffer(500).envelope).bounds
        data = e.get(
            a.route.TNM,
            bbox=",".join(map(str, bounds)),
            datasets="Digital Elevation Model (DEM) 1 meter",
            max=100,
            outputFormat="JSON",
        )
        assert data["total"] == len(data["items"])
        save(W / (j + ".json"), sorted({v["downloadURL"] for v in data["items"]}))
    previous.native()


if __name__ == "__mp_main__":
    k.r.c.a.e.guard = k.r.guard
    k.r.c.a.e.WORK = W


def scope():
    strips = read(D / "strips.json")
    for c in list(strips):
        if c in NORTH:
            strips[c] = {"status": "excluded north Idaho v21.02"}
        elif c == "Bingham":
            assert strips[c]["null_geometry"] > 0
            strips[c] = {
                "status": "incomplete geometry",
                "null_geometry": strips[c]["null_geometry"],
            }
        elif c == "Cassia":
            earlier = read(D.parent / "id98/cassia.json")["windows"]
            assert all(x["fit"]["n"] < 5 for x in earlier.values())
            strips[c] = {
                "status": "floor_triage",
                "windows": len(earlier),
                "source": "../id98/cassia.json",
                "geometry": "no_open_parcel_geometry",
            }
        else:
            strips[c].pop("rows", None)
    save(D / "strips.json", strips)
    save(
        D / "closure.json",
        {
            "King": {
                "tax_contact_only": 253,
                "incomplete": 40,
                "status": "manual, recorder bulk restriction",
            },
            "Owyhee": "none cleared S3",
            "Front": {
                "measured_blocks": 2,
                "return_m": 97.007080078125,
                "shortfall_m": 52.992919921875,
                "pending_lidar": 805,
            },
            "EOR": "558 filled, no qualifying combination",
            "Lewis": "pending_lidar_final",
            "Pierce": "pending_lidar_final",
            "prior": [
                "../king101/README.md",
                "../id98/README.md",
                "../id95/README.md",
                "../recovery93/README.md",
                "../id74/queue.json",
                "../id76/queue.json",
            ],
        },
    )


def report():
    rows = read(W / "plans")
    overlap = read(D / "overlaps.json")
    grids = {}
    for key, x in rows.items():
        t = x["terrain"]
        if t["best_m"] is not None:
            t["shortfall_m"] = 150 - t["best_m"]
        if "grid" not in x:
            continue
        label = x["grid"]
        identity = W / (label + ".identity")
        checks = read(identity) if identity.exists() else []
        grids[label] = {
            "products": read(W / (label + ".json")),
            "info": read(W / (label + ".info")),
            "identity": checks,
        }
        result = x["native"] = read(W / (key + ".result"))
        if result["missing"]:
            x["reason"] = "USGS 1 m cells missing"
            continue
        assert checks and all(
            v["resolution_m"] == 1 and not v["different"] for v in checks
        )
        assert result["fit"]["floor_m"] == x["fit"]["floor_m"]
        result["shortfall_m"] = 150 - result["return_m"]
        x["status"] = scan.gate.decision(
            k.r.f.inputs(result),
            x["fit"],
            native_verified=True,
            lots=[overlap[i] for i in x["ids"]],
            cat_clear=result["routes"]["cat"]["clear"],
            descent_clear=result["routes"]["return"]["clear"],
            land=x["land"],
        )
        assert x["status"] != "pass"
    rows = dict(
        sorted(
            rows.items(),
            key=lambda item: (
                item[1]["land"] == e.EXCLUDED,
                "native" not in item[1],
                item[1]["status"] != "pending_lidar",
                -(item[1]["terrain"]["best_m"] or 0),
                item[0],
            ),
        )
    )
    save(D / "layouts.json", rows)
    save(D / "grids.json", grids)
    print(Counter(x["status"] for x in rows.values()))
    summary = {
        "footprint": hashlib.sha256(
            inspect.getsource(shared_footprint).encode()
        ).hexdigest(),
        "checked": date.today().isoformat(),
        "calibration": json.loads((W / "cal.log").read_text().splitlines()[-1]),
        "pins": read(W / "pins"),
        "gate": k.r.c.SHA,
        "private": scan.PIN,
        "transfers": transfers(),
        "outcomes": Counter(x["status"] for x in rows.values()),
    }
    summary["transfers"]["other"] = int((W / "bytes").read_text())
    summary["disk"] = [int(v) for v in (W / "disk").read_text().splitlines()]
    assert (
        sum(summary["transfers"].values()) < 2**30 and min(summary["disk"]) >= 6 * 2**30
    )
    summary["cleanup"] = read(W / "cleanup")
    save(D / "summary.json", summary)


def comparison():
    import subprocess

    before = json.loads(
        subprocess.check_output(
            [
                "git",
                "show",
                "e86dee337550accf8dd89fe8a35091ec77a7c978:docs/snowrecon_us/se103/layouts.json",
            ]
        )
    )
    rows = read(D / "layouts.json")
    cuts = read(W / "cuts")

    def snapshot(x):
        return {
            "rank": x["rank"],
            "status": x["status"],
            "area_m2": x["area_m2"],
            "parts": x["parts"],
            "floor_m": x["fit"]["floor_m"],
            "coarse_m": x["terrain"]["best_m"],
            "return_m": x.get("native", {}).get("return_m"),
        }

    assert before.keys() <= rows.keys()
    diff = {}
    for key, row in rows.items():
        raw = sh.union_all([sh.from_wkb(cuts[i]["raw"]) for i in row["ids"]])
        pieces = list(sh.get_parts(raw))
        if row["edge_max_m"] <= 5:
            assert row["area_m2"] == raw.area and row["parts"] == len(pieces)
        diff[key] = {
            "old": snapshot(before[key]) if key in before else None,
            "new": snapshot(row),
            "original_parts_m2": sorted(g.area for g in pieces),
            "original_shared_m": pieces[0]
            .boundary.intersection(pieces[1].boundary)
            .length
            if len(pieces) == 2
            else None,
            "sources": {i: cuts[i]["layers"] for i in row["ids"]},
        }
    save(D / "comparison.json", diff)


def cleanup():
    import shutil

    assert (
        W.name.startswith("usaC103")
        and (W / "coarse").exists()
        and (W / "cal.log").is_file()
    )
    size = 0
    for pattern in [
        *COUNTIES,
        "*.strip",
        "*.groups",
        "n4?w1??.tif",
        "cal",
        "idl",
        "sma",
        "shapes",
        "boxes",
        "options",
        "selected",
    ]:
        for p in W.glob(pattern):
            if p.is_dir():
                size += sum(
                    q.stat().st_blocks * 512 for q in p.rglob("*") if q.is_file()
                )
                shutil.rmtree(p)
            else:
                size += p.stat().st_blocks * 512
                p.unlink()
    save(W / "cleanup", {"removed_bytes": size, "free": e.guard()})


if __name__ == "__main__":
    setup()
    for name in sys.argv[1:]:
        steps = [
            sources,
            gem,
            acquire,
            land,
            strips,
            headers,
            choose,
            download,
            extra,
            operating,
            peaks,
            groups,
            ranking,
            bounds,
            layouts,
            native,
            scope,
            cleanup,
            report,
            comparison,
        ]
        next(step for step in steps if step.__name__ == name)()
