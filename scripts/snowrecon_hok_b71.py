"""B71 steep belts. The census is offline and precedes native measurement."""

import math, pickle, sys, collections, os, json
from pathlib import Path
from functools import lru_cache
from unittest.mock import patch
import numpy as np
import shapely as sh
import shapely.ops
import rasterio
from scipy.ndimage import map_coordinates
import snowrecon_hok_b71_exclusions as ex
import snowrecon_r145_measure as m
from snowrecon_candidate_book import PIN

T = Path(os.environ["SNOWRECON_SCRATCH"])
assert T == m.T and T.name != "sr145"
T.mkdir(exist_ok=True, parents=True)
core = m.core
core.transformer = lru_cache(96)(core.transformer)
read, dump = m.read, m.dump
pins = {}
OUT = "docs/snowrecon_hok_b71.json"
CENSUS = "docs/snowrecon_hok_b71_census.json"


@lru_cache(6)
def dsm(i, j):
    k = f"Copernicus_DSM_COG_10_N{j}_00_E{i}_00_DEM"
    p = Path("/tmp/book95") / (k + ".tif")
    assert m.digest(p) == PIN[k]
    pins[k] = PIN[k]
    with rasterio.open(p) as src:
        return src.read(1), src.transform


@lru_cache(128)
def tile(z, x, y):
    name = f"{z}-{x}-{y}.png"
    for p in (m.r.path((z, x, y)), m.opp.scan.resorts.CACHE / name, m.opp.scan.routes.CACHE / name):
        if p.exists() and p.stat().st_size:
            pins[p.name] = m.digest(p)
            return core.read_tile(p, japan=True)


def envelope(g):
    # Optimistic altitude interval and maximum straight line in the inset bounding box.
    local = core.to_metres(g, 32654)
    w, s, e, n = core.from_metres(local.buffer(18), 32654).bounds
    vals = []
    for z in [15, 14]:
        x, y = core.tile_xy(n, w, z)
        u, v = core.tile_xy(s, e, z)
        complete = True
        for i in range(int(x), int(u) + 1):
            for j in range(int(y), int(v) + 1):
                t = tile(z, i, j)
                if t is None:
                    complete = False
                    continue
                a = t[
                    max(0, int((y - j) * 256)) : math.ceil((v - j) * 256),
                    max(0, int((x - i) * 256)) : math.ceil((u - i) * 256),
                ]
                complete &= bool(np.isfinite(a).all())
                if np.isfinite(a).any():
                    vals.extend([float(np.nanmin(a)), float(np.nanmax(a))])
        if complete:
            break
    if not complete:
        for i in range(int(w), int(e) + 1):
            for j in range(int(s), int(n) + 1):
                t, tf = dsm(i, j)
                x, y = ~tf * (w, n)
                u, v = ~tf * (e, s)
                a = t[max(0, int(y)) : math.ceil(v), max(0, int(x)) : math.ceil(u)]
                if a.size:
                    vals.extend([float(a.min()), float(a.max())])
    return [min(vals), max(vals), *local.bounds, "Copernicus" if not complete else f"GSI z{z}"]


def bounds(z):
    lo, hi, x, y, u, v = z[:6]
    length = min(1200, math.hypot(max(0, u - x - 20), max(0, v - y - 20)))
    gain = min(hi - lo, length * math.tan(math.radians(27)))
    return dict(
        relief=hi - lo, length=length, gain=gain, angle=min(27, math.degrees(math.atan2(gain, 300)))
    )


def controls():
    d = read(m.inp.CRB_STATION)
    pp = m.free.prev.parts_of(d)
    results = {}
    for row in d["rows"]:
        if row["shape"].startswith(("f7d3736202f7", "142aa46bd546", "15a79502001b", "b611f24a")):
            g = m.free.geometry(row, pp)
            b = bounds(envelope(g))
            print(row["shape"][:12], b, flush=True)
            assert b["relief"] >= 145 and b["length"] >= 300 and b["gain"] >= 80 and b["angle"] >= 8
            results[row["shape"]] = b
    assert len(results) == 4
    with patch.object(m.lidar, "load", m.belt.load):
        checks = m.replay_controls()
        assert checks == read(m.RESULT)["controls"]
        snow = m.controls()
        assert snow == read(m.CENSUS)["controls"]
        v = next(v for k, v in snow.items() if k.startswith("15a79502001b"))
        assert (v["difference"], v["lapse"]) == (129.4840529407733, 124.05165108821724)
    return dict(bounds=results, native=checks, snow=v)


def towns():
    centres = read(m.CENSUS)["centres"]
    assert centres == m.belt.lifts()
    from pyproj import Transformer

    project = [
        Transformer.from_crs(
            4326, f"+proj=aeqd +lat_0={y} +lon_0={x} +ellps=WGS84", always_xy=True
        ).transform
        for x, y in centres.values()
    ]
    areas = {}
    for (code, name), g in m.municipalities().items():
        nearest = min(
            sh.transform(g, lambda a: np.column_stack(f(*a.T))).distance(sh.Point(0, 0)) for f in project
        )
        if nearest > 40000 and code not in ("01464", "01465"):
            continue
        arc = m.archive(code)
        areas[code] = dict(
            town=name,
            nearest_m=nearest,
            status="verified" if arc else "no archive",
            sha256=arc[1]["sha256"] if arc else None,
        )
    dump(T / "towns", areas)
    print([(c, v["town"], v["status"]) for c, v in sorted(areas.items())], flush=True)


def parse_all():
    for code, x in read(T / "towns").items():
        if x["sha256"] and x["nearest_m"] <= 40000:
            assert m.archive(code)[1]["sha256"] == x["sha256"]
            if __import__("shutil").disk_usage(T).free < 6 * 2**30:
                raise RuntimeError("disk")
            m.parse(code)


def cell(pt):
    lon, lat = pt
    # Bilinear samples on a local, evenly spaced lattice. Use a single
    # complete source per cell to avoid seams between elevation models.
    for z, size in ((15, 240), (14, 120), (0, 32)):
        w, e = lon - 1 / 160, lon + 1 / 160
        s, n = lat - 1 / 240, lat + 1 / 240
        if z:
            x, y = core.tile_xy(n, w, z)
            u, v = core.tile_xy(s, e, z)
            cols = range(int(x), int(u) + 1)
            rows = range(int(y), int(v) + 1)
            blocks = [[tile(z, i, j) for i in cols] for j in rows]
            if any(t is None for row in blocks for t in row):
                continue
            arr = np.block(blocks)
            x, u = (x - int(x)) * 256, (u - int(x)) * 256
            y, v = (y - int(y)) * 256, (v - int(y)) * 256
        else:
            name = f"Copernicus_DSM_COG_10_N{int(lat)}_00_E{int(lon)}_00_DEM"
            if name not in PIN:
                return dict(source=None)
            arr, tf = dsm(int(lon), int(lat))
            x, y = ~tf * (w, n)
            u, v = ~tf * (e, s)
        q = (np.arange(size) + 0.5) / size
        yy, xx = np.meshgrid(y + (v - y) * q - 0.5, x + (u - x) * q - 0.5, indexing="ij")
        sample = map_coordinates(arr, [yy, xx], order=1, mode="nearest")
        if not np.isfinite(sample).all():
            continue
        if sample.max() <= 0:
            return dict(source="sea", lo=0.0, hi=0.0, share=0.0)
        dx, dy = 111320 * math.cos(math.radians(lat)) / 80 / size, 111100 / 120 / size
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(sample, dy, dx))))
        return dict(
            source=f"GSI z{z}" if z else "Copernicus",
            lo=float(sample.min()),
            hi=float(sample.max()),
            share=float(((slope >= 15) & (slope <= 35)).mean()),
        )
    return dict(source=None)


def grid():
    pts = m.grid()
    assert set(pts) == set(read(m.CENSUS)["rows"])
    cache = {}
    cells = {}
    for k, (x, y) in sorted(pts.items()):
        around = []
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                pt = (x + i / 80, y + j / 120)
                key = m.opp.snow.mesh_code(*pt[::-1])
                if key not in cache:
                    cache[key] = cell(pt)
                if cache[key]["source"]:
                    around.append(cache[key])
        r = cells[k] = cache[k]
        if around:
            r["drop"] = max(t["hi"] for t in around) - min(t["lo"] for t in around)
        r["belt"] = r.get("share", 0) >= 0.3 and r.get("drop", 0) >= 150
        if len(cells) % 1000 == 0:
            print(len(cells), sum(x["belt"] for x in cells.values()), flush=True)
    dump(T / "grid", dict(cells=cells, pins=pins))
    print(collections.Counter(r["source"] for r in cells.values()), flush=True)


def shortlist():
    data = read(T / "grid")
    data.update(
        towns=read(T / "towns"), controls=read(T / "controls"), centres=read(m.CENSUS)["centres"]
    )
    frozen = read(ex.PATH)
    assert (
        frozen["lots"] == ex.exclusions()
        and ex.verify146("docs/snowrecon_r146.json") == frozen["run146"]
    )
    keys = [k for k, x in data["cells"].items() if x["belt"]]
    zone = sh.union_all([m.opp.snow.mesh_cell(k) for k in keys])
    sh.prepare(zone)
    refs, used = m.claims()
    s = {}
    data["removed"] = {}
    municipalities = m.municipalities()
    for code, t in sorted(data["towns"].items()):
        g = municipalities[code, t["town"]]
        t["belt_ha"] = core.to_metres(zone.intersection(g), 32654).area / 10000
        if not t["sha256"] or t["nearest_m"] > 40000:
            continue
        assert m.archive(code)[1]["sha256"] == t["sha256"]
        raw = pickle.loads((T / ("whole-" + code)).read_bytes())
        arr = np.array([g for g, p in raw])
        idx = np.where(sh.intersects(zone, arr))[0]
        t.update(whole=len(raw), outside=len(raw) - len(idx))
        a = sh.area(core.to_metres(arr[idx], 32654))
        cover = sh.covers(zone, arr[idx])
        frac = np.ones(len(a))
        tree = sh.STRtree(sh.get_parts(zone))
        for j in np.where(~cover)[0]:
            g = arr[idx[j]]
            frac[j] = (
                sum(
                    sh.area(
                        core.to_metres(sh.intersection(g, tree.geometries.take(tree.query(g))), 32654)
                    )
                )
                / a[j]
            )
        for j, h in enumerate(idx):
            g, p = raw[h]
            i = m.few.c.digest(g)
            assert i not in s and i not in data["removed"]
            if frac[j] < 0.3:
                data["removed"][i] = [code, a[j], frac[j]]
                continue
            why = (
                "frozen"
                if i in frozen["lots"]
                else "claimed" if i in used or m.few.bst.parcel_keys(t["town"], [p]) & refs else None
            )
            s[i] = g, dict(code=code, area=a[j], share=frac[j], stop=why)
        print(code, len(idx), len(s), len(data["removed"]), flush=True)
    (T / "pool").write_bytes(pickle.dumps((data, s)))


def eligible(d):
    return sorted(i for i, v in d["lots"].items() if not v["stop"])


def graph():
    d, s = pickle.loads((T / "screen-fast").read_bytes())
    d["lots"] = {i: v for i, (g, v) in s.items()}
    ids = eligible(d)
    assert not set(ids).intersection(ex.exclusions())
    print("zero shared", len(ids), flush=True)
    ix = {k: j for j, k in enumerate(ids)}
    edges = {j: set() for j in range(len(ids))}
    for code in {d["lots"][k]["code"] for k in ids}:
        for a, b in pickle.loads((T / ("edges-" + code)).read_bytes()):
            if a in ix and b in ix:
                edges[ix[a]].add(ix[b])
                edges[ix[b]].add(ix[a])
    d["edges"] = [sorted(edges[i]) for i in range(len(ids))]
    print("degree", collections.Counter(map(len, d["edges"])), flush=True)
    geoms = np.array([s[i][0] for i in ids])
    local = core.to_metres(geoms, 32654)
    a, b = sh.STRtree(local).query(local, predicate="intersects")
    pairs = np.column_stack((a[a < b], b[a < b]))
    reduction = np.zeros(len(ids))
    d["overlaps"] = []
    for (i, j), area in zip(pairs, sh.area(sh.intersection(local[pairs[:, 0]], local[pairs[:, 1]]))):
        if area > 0:
            reduction[i] += area
            reduction[j] += area
            d["overlaps"].append([int(i), int(j), area])
    print("overlap exceptions", sum(reduction >= sh.area(local)), flush=True)
    for j, g in enumerate(geoms):
        x = d["lots"][ids[j]]
        if j % 10000 == 0:
            print(j, flush=True)
        x["z"] = envelope(g)
        x["dem"] = m.lidar.tile_bounds(g, 17)
        box = local[j].bounds
        w, south, e, n = core.from_metres(
            sh.box(box[0] - 1350, box[1] - 1350, box[2] + 1350, box[3] + 1350), 32654
        ).bounds
        x["rd"] = list(map(int, core.tile_xy(n, w, 16) + core.tile_xy(south, e, 16)))
    d["pins"].update(pins)
    (T / "graph").write_bytes(pickle.dumps((d, geoms)))


def town_graph(code):
    ids = sorted(k for k, (g, x) in pool.items() if x["code"] == code and not x["stop"])
    if not ids:
        return
    shapes = [pool[i][0] for i in ids]
    edges = m.few.b.graph(shapes, strips)
    print(code, len(ids), len(edges), flush=True)
    (T / ("edges-" + code)).write_bytes(pickle.dumps([(ids[i], ids[j]) for i, j in edges]))


def make_edges():
    import multiprocessing

    global pool, strips
    d, pool = pickle.loads((T / "screen-fast").read_bytes())
    strips = sh.STRtree(pickle.loads((T / "osm").read_bytes())["strip"])
    with multiprocessing.get_context("fork").Pool(4) as workers:
        workers.map(town_graph, sorted(d["towns"]), 1)


def screen_fast():
    import snowrecon_otaru_r142 as a

    data, s = pickle.loads((T / "pool").read_bytes())
    data["sources"] = a.pins()
    osm = m.osm_layers()
    for g, x in s.values():
        if not x["stop"] and data["towns"][x["code"]]["town"] in {n for _, n in m.few.b.japan.LISTED}:
            x["stop"] = "道有林 unresolved (municipal hold)"
    pool = [i for i, (g, x) in s.items() if not x["stop"]]
    print("pool", len(pool), flush=True)
    mask = sh.box(*sh.total_bounds([s[i][0] for i in pool])).buffer(0.001)
    A = m.few.b.japan.CACHE
    for k in (
        "resort",
        "winter",
        "piste",
        "building",
        "hoan",
        "kokuyu",
        "A45",
        "private_plan",
        "agriculture",
        "farmland",
        "A09",
        "A29",
    ):
        if k in osm:
            tree = osm[k]
        elif k in ("hoan", "kokuyu", "private_plan"):
            tree = sh.STRtree(
                a.load_kind(A / "A13-15_01_GML.zip", k, mask, simplify=False, windowed=True)
            )
        elif k in ("agriculture", "farmland"):
            tree = sh.STRtree(
                list(
                    a.layer(
                        A / "A12-15_01_GML.zip",
                        mask,
                        "05.shp" if k == "agriculture" else "06.shp",
                    )
                )
            )
        else:
            tree = sh.STRtree(
                list(
                    a.layer(
                        a.D / ("A45shp.zip" if k == "A45" else k + ".zip"),
                        mask,
                        code="SectionofUnit" if k == "A45" else None,
                    )
                )
            )
        sh.prepare(tree.geometries)
        for i in pool:
            g, x = s[i]
            if x["stop"]:
                continue
            hits = tree.query(g)
            hits = hits[sh.intersects(tree.geometries.take(hits), g)]
            if not len(hits):
                continue
            cut = (
                g
                if sh.covers(tree.geometries.take(hits), g).any()
                else sh.union_all([g.intersection(h) for h in tree.geometries.take(hits)])
            )
            metric = core.to_metres(cut, 32654)
            if k == "piste" or metric.area:
                x.setdefault("overlaps", {})[k] = dict(m2=metric.area, length=metric.length)
                if k not in ("private_plan", "farmland", "agriculture", "A09", "A29"):
                    x["stop"] = k
        print(k, sum(not s[i][1]["stop"] for i in pool), flush=True)
        (T / "screen-fast").write_bytes(pickle.dumps((data, s)))


def terms(d, geoms):
    # Inclusion-exclusion on the metric polygons, including multi-way seams.
    local = core.to_metres(geoms, 32654)
    adj = collections.defaultdict(set)
    ids = eligible(d)
    for i, j, v in d["overlaps"]:
        if d["lots"][ids[i]]["code"] == d["lots"][ids[j]]["code"]:
            adj[i].add(j)
            adj[j].add(i)

    def grow(row, poly, options):
        for j in sorted(options):
            cut = poly.intersection(local[j])
            if cut.area > 0:
                yield [row + [j], cut.area * (-1) ** (len(row) + 1)]
                if len(row) < 4:
                    yield from grow(row + [j], cut, {v for v in options & adj[j] if v > j})

    return [term for i in sorted(adj) for term in grow([i], local[i], {j for j in adj[i] if j > i})]


def compile_sets(d, folder, threshold):
    import subprocess

    folder = Path(folder)
    exe = folder / "sets"
    subprocess.run(
        [
            "c++",
            "-std=c++17",
            "-O3",
            str(Path(__file__).with_name("snowrecon_hok_b71_sets.cpp")),
            "-o",
            str(exe),
        ],
        check=True,
    )
    ids = eligible(d)
    with (folder / "stream").open("w") as f:
        print(len(ids), threshold, file=f)
        for k, edge in zip(ids, d["edges"]):
            x = d["lots"][k]
            print(
                x["code"],
                int(x["code"] in d["firstBand"]),
                x["area"],
                *x["z"][:6],
                len(edge),
                *edge,
                file=f,
            )
        for group, v in d["terms"]:
            print(len(group), v, *group, file=f)
    with (folder / "stream").open() as f:
        raw = subprocess.check_output(
            [str(exe), str(folder / "queue"), str(folder / "exceptions")], stdin=f
        )
    counts = {}
    for line in raw.decode().splitlines():
        code, n, s, num = map(int, line.split())
        counts[f'{code:05}/{n}/{["area","length","unresolved","queue"][s]}'] = num
    return counts


def publish():
    d, geoms = pickle.loads((T / "graph").read_bytes())
    d["terms"] = terms(d, geoms)
    ids = eligible(d)
    d["firstBand"] = []
    for code in sorted({d["lots"][k]["code"] for k in ids}):
        box = sh.box(
            *sh.total_bounds(geoms[[j for j, k in enumerate(ids) if d["lots"][k]["code"] == code]])
        )
        if (
            min(
                core.to_metres(box, 32654).distance(core.to_metres(sh.Point(p), 32654))
                for p in d["centres"].values()
            )
            <= 10100
        ):
            d["firstBand"].append(code)
    print(d["firstBand"], len(d["terms"]), flush=True)
    d["counts"] = compile_sets(d, T, 145)
    print(sum(d["counts"].values()), flush=True)
    reconcile(d, alias_sets(d, geoms))
    dump(CENSUS, m.inp.stamped(CENSUS, d))
    first_band(d, geoms, T / "queue")


def alias_sets(d, g):
    import itertools

    adj = collections.defaultdict(set)
    for term, v in d["terms"]:
        if len(term) == 2:
            a, b = term
            adj[a].add(b)
            adj[b].add(a)
    edges = d["edges"]

    def connected(row):
        seen = {row[0]}
        while True:
            new = seen | {a for i in seen for a in edges[i] if a in row}
            if seen == new:
                return len(seen) == len(row)
            seen = new

    def expand(row):
        if row in seen:
            return
        seen.add(row)
        if connected(row):
            yield row
        if len(row) < 5:
            for i in {a for j in row for a in edges[j]} - set(row):
                yield from expand(tuple(sorted((*row, i))))

    seen = set()
    rows = set()
    for i, js in adj.items():
        if not sh.covers(sh.union_all(g[list(js)]), g[i]):
            continue
        for n in range(1, min(len(js), 4) + 1):
            for c in itertools.combinations(js, n):
                if not sh.covers(sh.union_all(g[list(c)]), g[i]):
                    continue
                for row in expand(tuple(sorted((*c, i)))):
                    rows.add(row)
                    sub = tuple(v for v in row if v != i)
                    if connected(sub):
                        rows.add(sub)
    print("check redundant", len(rows), flush=True)
    canonical = {}
    duplicates = {}
    for row in sorted(rows, key=lambda v: (len(v), v)):
        shape = m.r.gid(sh.union_all(g[list(row)]))
        if shape in canonical:
            duplicates[",".join(map(str, row))] = canonical[shape]
        else:
            canonical[shape] = row
    print("duplicates", len(duplicates), flush=True)
    return duplicates


def reconcile(d, aliases):
    ids = eligible(d)
    terms = {tuple(row): v for row, v in d["terms"]}
    import itertools

    for key in aliases:
        row = list(map(int, key.split(",")))
        x = [d["lots"][ids[i]] for i in row]
        area = sum(t["area"] for t in x) - sum(
            terms.get(c, 0) for n in range(2, len(x) + 1) for c in itertools.combinations(row, n)
        )
        z = [f(v) for f, v in zip((min, max, min, min, max, max), zip(*(t["z"] for t in x)))]
        b = bounds(z)
        state = (
            "area"
            if area < 30000
            else "length" if b["length"] < 300 else "unresolved" if b["relief"] < 145 else "queue"
        )
        prefix = x[0]["code"] + "/" + str(len(x)) + "/"
        d["counts"][prefix + state] -= 1
        d["counts"][prefix + "duplicate"] = d["counts"].get(prefix + "duplicate", 0) + 1
    d["aliases"] = aliases


def first_band(d, g, path):
    q = np.memmap(path, dtype="int32", mode="r").reshape(-1, 5)
    c = sh.get_coordinates(sh.centroid(g))
    a = sh.area(g)
    terms = np.vstack([np.column_stack((a, c * a[:, None])), [0, 0, 0]])
    ids = eligible(d)
    z = np.array(
        [d["lots"][i]["z"][:6] for i in ids] + [[np.inf, -np.inf, np.inf, np.inf, -np.inf, -np.inf]]
    )
    geod = m.Geod(ellps="WGS84")
    rows = []
    pairs = {(i, j) for i, j, v in d["overlaps"]}
    left = np.unique([i for i, j in pairs])
    for start in range(0, len(q), 100000):
        a = q[start : start + 100000]
        allterms = terms[a].sum(axis=1)
        pts = allterms[:, 1:] / allterms[:, :1]
        approx = np.min(
            [
                np.hypot((pts[:, 0] - lon) * 81000, (pts[:, 1] - lat) * 110000)
                for lon, lat in d["centres"].values()
            ],
            axis=0,
        )
        near = approx < 10100
        for j in np.where(np.isin(a, left).any(axis=1))[0]:
            r = a[j]
            if any((i, k) in pairs for i in r for k in r if i < k):
                pts[j] = sh.union_all(g[r[r >= 0]]).centroid.coords[0]
                near[j] = True
        a = a[near]
        pts = pts[near]
        if not len(a):
            continue
        dist = np.min(
            [
                geod.inv(*pts.T, np.full(len(a), lon), np.full(len(a), lat))[2]
                for lon, lat in d["centres"].values()
            ],
            axis=0,
        )
        a = a[dist < 10000]
        if not len(a):
            continue
        lo, hi, x, y, u, v = [
            f[a].min(axis=1) if k in (0, 2, 3) else f[a].max(axis=1) for k, f in enumerate(z.T)
        ]
        length = np.minimum(1200, np.hypot(np.maximum(u - x - 20, 0), np.maximum(v - y - 20, 0)))
        slope = np.degrees(np.arctan2(hi - lo, length))
        rows.append(np.column_stack((lo - hi, (slope < 15) | (slope > 25), a)))
    b = np.vstack(rows)
    b = b[np.lexsort((b[:, 1], b[:, 0]))]
    np.save(T / "order", b)
    print(len(b), collections.Counter(b[:2000, 0]).most_common(8), b[:3], flush=True)


if __name__ == "__main__":
    with patch("socket.socket.connect", side_effect=RuntimeError("offline")):
        dump(T / "controls", controls())
        towns()
        parse_all()
        grid()
        shortlist()
        screen_fast()
        make_edges()
        graph()
        publish()
