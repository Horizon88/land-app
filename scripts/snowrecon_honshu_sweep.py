"""Northern Tohoku whole-lot sweep. Reject changed caches before measuring."""

from collections import Counter, defaultdict
from pathlib import Path
from functools import lru_cache
import json
import hashlib
import os
import time
import shutil
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import requests
from PIL import Image
import numpy as np
import shapely as sh
import snowrecon_honshu_rules as rules
from snowrecon_honshu_rules import c, belt, ledger, inputs, read
import snowrecon_honshu_gassan as g
from snowrecon_honshu_corridors import climate, core, lidar
from snowrecon_honshu_closed import write

CODES = "03214 03301 03303 03302 03216 03201 03366 03213 03483 05215 05213 05327 05207 05464 05210 02201 02204 02210 02202 02343 02206 02321 02323 06322 06365 06203 06362 06367 06212 06401 06201".split()
ROOT = Path(os.environ.get("TOHOKU_SWEEP", c.CACHE.parent / "tohoku-sweep"))
D = c.OLD / "gassan/inputs"
K = Path("/tmp/kr3")
DIRS = [
    D,
    rules.P1,
    c.CACHE,
    c.OLD,
    Path("/tmp/p2b"),
    Path("/tmp/hbnew"),
    Path("/tmp/hr2/source"),
    Path("/tmp/hon62"),
    K,
]
G = read(g.PINS)["sha256"]
PRIOR = read("scripts/snowrecon_kokuyu2025_sources.json")
CLOSED = read(c.PINS)
PINS = {}
KNOWN = {
    **read("scripts/snowrecon_honshu_swarm_b_sources.json")["sha256"],
    **PRIOR["prior"],
    **CLOSED["sha256"],
    **{n: v["sha256"] for n, v in rules.PINS.items() if "sha256" in v},
}
for m in read("scripts/snowrecon_honshu_corridors_b_sources.json").values():
    if isinstance(m, dict):
        KNOWN.update({k: v for k, v in m.items() if isinstance(v, str) and len(v) == 64})


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(2**20), b""):
            h.update(chunk)
    return h.hexdigest()


def link(path, name, expected):
    h = sha(path)
    if expected != h:
        raise ValueError((path, expected, h))
    target = ROOT / name
    if not target.exists():
        target.symlink_to(path.resolve())
    if target.resolve() != path.resolve() and sha(target) != h:
        raise ValueError(name)
    PINS[name] = h


def prepare():
    ROOT.mkdir(exist_ok=True, parents=True)
    g.D = ROOT
    g.configure()
    belt.CODES = CODES
    belt.OFFLINE_PINS = set()
    g.c.DIR = ROOT
    climate.CACHE = ROOT
    for p in ["02", "03", "05", "06"]:
        for name in [f"{k}-15_{p}_GML.zip" for k in ["A10", "A11", "A12", "A13", "A15"]] + [
            f"N03-20260101_{p}_GML.zip",
            "W01-14.zip",
            "W09-05.zip",
        ]:
            if name in PINS:
                continue
            expected = KNOWN[name]
            path = next(
                (d / name for d in DIRS if (d / name).is_file() and sha(d / name) == expected), None
            )
            if not path:
                raise ValueError(name)
            link(path, name, expected)
        link(K / (p + ".zip"), p + ".zip", PRIOR["archives"][p + ".zip"]["sha256"])
        link(K / (p + ".gis"), p + ".gis", G.get("inputs/" + p + ".gis", sha(K / (p + ".gis"))))
    link(D / "tohoku.roads", "tohoku.roads", G["inputs/tohoku.roads"])


def inventory():
    pins = c.archives()
    report = {}
    for code in CODES:
        v = pins.get(code)
        if not v:
            report[code] = dict(status="not_pinned")
            continue
        name = Path(v["url"]).name
        source = next((d / name for d in DIRS if (d / name).is_file()), None)
        row = report[code] = dict(archive=name, sha256=v["sha256"], status="pinned_cache_missing")
        if not source:
            continue
        link(source, name, v["sha256"])
        key = code + ".jsonl"
        pin = (
            PRIOR["prior"].get(key)
            or PRIOR["prior"].get(code + ".lots")
            or CLOSED["moj"].get(code, {}).get("lots_sha256")
        )
        if not pin:
            dest = ROOT / (code + ".lots")
            if not dest.exists():
                prepare_lots(code)
            PINS[dest.name] = sha(dest)
            row.update(status="pinned", lots_sha256=PINS[dest.name])
            continue
        path = next(
            (
                d / n
                for d in DIRS
                for n in (key, code + ".lots")
                if (d / n).is_file() and sha(d / n) == pin
            ),
            None,
        )
        if not path:
            raise ValueError("Missing lot derivative " + code)
        link(path, code + ".lots", pin)
        row.update(status="pinned", lots_sha256=pin)
    return report


def depths(cells, edition):
    hashes = {}
    for tile in sorted(set(k[:4] for k in cells)):
        n = f"{edition}_{tile}-jgd_GML.zip"
        h = KNOWN.get(n)
        if not h:
            raise ValueError(n)
        if n not in PINS:
            link(next(d / n for d in DIRS if (d / n).is_file()), n, h)
        hashes[tile] = h
    climate.CACHE = ROOT
    return climate.load_mesh(set(cells), hashes, source=edition)


def guard():
    if shutil.disk_usage(ROOT).free < 5 * 1024**3 + 200 * 1024**2:
        raise RuntimeError("disk guard")


def prepare_lots(code):
    arc = next(ROOT.glob(code + "-*-2026.zip"))
    dest = ROOT / (code + ".lots")
    with dest.with_suffix(".part").open("w") as f:
        for i, (geom, p) in enumerate(
            belt.batch.whole_lots(
                belt.batch.scan.parcels.archive_polygons(arc.read_bytes(), labels=True)
            )
        ):
            if not i % 1024:
                guard()
            print(json.dumps([{k: p[k] for k in ("所在", "地番")}, geom.wkb_hex]), file=f)
    dest.with_suffix(".part").replace(dest)
    return sha(dest)


def cells():
    allcells = {}
    for code in CODES:
        names, polys = belt.borders(code[:2])
        boundary = polys[code]
        sh.prepare(boundary)
        allcells[code] = sorted(
            k for k in g.c.cell_codes(boundary) if boundary.intersects(climate.mesh_cell(k))
        )
    codes = set().union(*allcells.values())
    snow = {e: depths(codes, e) for e in ["G02-22", "G02-12"]}
    res = {code: {k: [snow[e].get(k) for e in snow] for k in ids} for code, ids in allcells.items()}
    print(
        "snow cells",
        [(k, len(v), sum((x[0] or 0) >= 161.3 for x in v.values())) for k, v in res.items()],
        flush=True,
    )
    write(ROOT / "cells.json", res)
    return res


def configure():
    g.D = ROOT
    g.configure()
    belt.CODES = CODES
    belt.OFFLINE_PINS = set()
    g.c.DIR = ROOT
    climate.CACHE = ROOT


@lru_cache(None)
def road_tree():
    from itertools import islice

    lines = []
    with (ROOT / "tohoku.roads").open() as f:
        while chunk := list(islice(f, 10000)):
            lines.extend(
                sh.from_geojson(['{"type":"LineString","coordinates":' + s + "}" for s in chunk])
            )
    return sh.STRtree(core.to_metres(np.asarray(lines), 32654))


@lru_cache(5)
def layer(pref, k):
    return sh.STRtree(list(belt.shape_files(pref, k)))


def overlap(geom, index):
    ids = index.query(geom, predicate="intersects")
    if not len(ids):
        return sh.Polygon()
    return sh.union_all(sh.intersection(index.geometries[ids], geom))


DEM = {}


def tile(key):
    name = g.c.tile_name(key)
    dest = ROOT / name
    if not dest.exists():
        original = next(
            (
                d / name
                for d in [
                    D,
                    c.CACHE,
                    rules.P1,
                    c.OLD,
                    Path("/tmp/hr2/source"),
                    c.CACHE.parent / "honshu-retry",
                ]
                if (d / name).is_file()
            ),
            None,
        )
        if original:
            dest.symlink_to(original.resolve())
        else:
            if not FETCH:
                raise ValueError("cache miss " + name)
            guard()
            z, x, y = key
            url = lidar.dem.GSI.format(layer=g.c.LAYERS[z], x=x, y=y, z=z)
            for attempt in range(4):
                try:
                    response = requests.get(url, timeout=25)
                    if response.status_code == 404:
                        data = b""
                    else:
                        response.raise_for_status()
                        data = response.content
                        with Image.open(BytesIO(data)) as im:
                            im.verify()
                    dest.write_bytes(data)
                    break
                except (OSError, requests.RequestException):
                    if attempt == 3:
                        raise
                    time.sleep(2**attempt)
    DEM[name] = sha(dest)
    belt.OFFLINE_PINS.add(name)


FETCH = False


def acquire(keys):
    missing = [k for k in sorted(set(keys)) if g.c.tile_name(k) not in DEM]
    if missing:
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(tile, missing))


def keys(poly, z):
    return [(z, x, y) for x, y in belt.tiles(poly, z)]


@lru_cache(96)
def surface(key):
    z, x, y = key
    name = g.c.tile_name(key)
    if name not in DEM:
        tile(key)
    offsets = (np.arange(256) + 0.5) / 256
    return (*g.c.xy(x + offsets, y + offsets, z), g.c.load_tile(key))


def span(poly, z):
    lo = hi = None
    count = missing = 0
    sh.prepare(poly)
    for key in keys(poly, z):
        xx, yy, zs = surface(key)
        a, b, d, e = poly.bounds
        ix = np.flatnonzero((xx >= a) & (xx <= d))
        iy = np.flatnonzero((yy >= b) & (yy <= e))
        if not len(ix) or not len(iy):
            continue
        mask = sh.contains_xy(poly, xx[ix][None, :], yy[iy][:, None])
        vals = zs[np.ix_(iy, ix)][mask]
        count += len(vals)
        valid = vals[np.isfinite(vals)]
        missing += len(vals) - len(valid)
        if valid.size:
            mn, mx = float(valid.min()), float(valid.max())
            lo = mn if lo is None else min(lo, mn)
            hi = mx if hi is None else max(hi, mx)
    return dict(
        low=lo, high=hi, span_m=hi - lo if hi is not None else None, missing=missing, pixels=count
    )


def cell_checks(code, records):
    roads = road_tree()
    national = layer(code[:2], "08")
    shapes = {}
    out = {}
    for k, (s22, s12) in records.items():
        row = out[k] = dict(snow22=s22, snow12=s12)
        if s22 is None or s22 < 161.3:
            row["stop"] = "snow_unknown" if s22 is None else "snow"
            continue
        geom = climate.mesh_cell(k)
        m = core.to_metres(geom, 32654)
        distance = float(m.distance(roads.geometries[roads.nearest(m)]))
        row["road_m"] = distance
        if distance > 1000:
            row["stop"] = "road"
            continue
        if overlap(geom, national).covers(geom):
            row["stop"] = "national"
            continue
        shapes[k] = core.from_metres(m.buffer(300), 32654)
    acquire([key for geom in shapes.values() for key in keys(geom, 15)])
    for k, geom in shapes.items():
        screen = span(geom, 15)
        row = out[k]
        row["dem5a"] = screen
        row["stop"] = (
            "qualified"
            if (screen["span_m"] or 0) >= 145
            else "dem_gap" if screen["missing"] or not screen["pixels"] else "relief"
        )
    return out


SKI = {
    "lifts.geojson": "64de9acd7b46d3d484b28287d8634ff4a33114138926eb472d3694f34d50112f",
    "runs.geojson": "f9bc020ef387ee0c7312c2ee465ab9e088bad823dd61c46133c78ebd6498e377",
}


def ski():
    parts = list(rules.ski_index().geometries)
    extent = sh.box(
        *sh.total_bounds(
            [v for pref in ["02", "03", "05", "06"] for v in belt.borders(pref)[1].values()]
        )
    ).buffer(0.01)
    for name, h in SKI.items():
        p = c.CACHE.parent / "honshu-retry" / name
        if sha(p) != h:
            raise ValueError(name)
        with p.open("rb") as f:
            next(f)
            for line in f:
                if line.strip() == b",":
                    continue
                if line.strip() == b"]}":
                    break
                feat = json.loads(line.rstrip(b",\r\n"))
                if not feat["geometry"]:
                    continue
                geom = sh.force_2d(sh.geometry.shape(feat["geometry"]))
                if not extent.intersects(geom):
                    continue
                m = core.to_metres(sh.make_valid(geom), 32654)
                parts.append(m.buffer(30) if sh.get_dimensions(m) < 2 else m)
            else:
                raise ValueError(name)
    write(ROOT / "ski.json", [v.wkb_hex for v in parts])
    print(len(parts))


@lru_cache(1)
def resorts():
    return sh.STRtree(sh.from_wkb(read(ROOT / "ski.json")))


@lru_cache(1)
def land(pref):
    return belt.land_layers(pref)


def penetration(m, hit):
    if not hit.area:
        return 0.0
    lo, hi = 0.0, max(np.ptp(np.array(m.bounds).reshape(2, 2), axis=0))
    if not m.buffer(-5).intersects(hit):
        hi = 5.0
    else:
        lo = 5.0
    while hi - lo > 1e-6:
        mid = (lo + hi) / 2
        if m.buffer(-mid).intersects(hit):
            lo = mid
        else:
            hi = mid
    return float(hi)


class Town:
    def __init__(self, code):
        self.code = code
        self.pref = code[:2]
        self.labels, self.tree = g.c.lots(code)
        self.gs = self.tree.geometries
        self.info = {}
        self.edges = {}
        self.heights = {}
        self.cells = {
            k: climate.mesh_cell(k)
            for k, v in read(ROOT / (code + ".cells")).items()
            if v["stop"] == "qualified"
        }
        self.hits = defaultdict(list)
        for a, i in zip(*self.tree.query(list(self.cells.values()), predicate="intersects")):
            self.hits[int(i)].append(int(a))

    def lot(self, i):
        if i in self.info:
            return self.info[i]
        p = self.gs[i]
        m = core.to_metres(p, 32654)
        d = self.info[i] = dict(area=m.area)
        if not self.labels[i]["地番"] or not m.area:
            d.update(role="unnumbered")
            return d
        pref = self.pref
        d["resort"] = rules.share(m, resorts())
        if rules.resort_land(d["resort"]):
            d.update(role="resort_land")
            return d
        d["park"] = core.to_metres(overlap(p, layer(pref, "06")), 32654).area
        if d["park"]:
            d.update(role="A12")
            return d
        d["land"] = belt.batch.status(p, land(pref))
        if d["land"] not in ("none", "notice"):
            d.update(role="land")
            return d
        nat = core.to_metres(overlap(p, layer(pref, "08")), 32654)
        d.update(a13_m2=nat.area, a13_depth=penetration(m, nat))
        modern = g.national(pref, p, True)
        d.update(
            gis_m2=modern["overlap_m2"],
            gis_depth=modern["depth_upper_m"],
            contract=modern["contract_10m"],
        )
        d["protected"] = core.to_metres(overlap(p, layer(pref, "10")), 32654).area
        d["role"] = rules.national(d["a13_depth"], d["gis_depth"], d["contract"], 0) or (
            "ski_through" if d["protected"] else "base"
        )
        return d

    def usable(self, i):
        p = self.gs[i]
        d = self.lot(i)
        if d["gis_m2"]:
            u = core.to_metres(p, 6678)
            areas = g.forest(self.pref)[0]
            p = core.from_metres(
                u.difference(
                    sh.union_all(areas.geometries[areas.query(u, predicate="dwithin", distance=11)])
                ),
                6678,
            )
        if d["a13_m2"]:
            p = p.difference(overlap(p, layer(self.pref, "08")))
        return p

    def adj(self, i):
        if i not in self.edges:
            p = self.gs[i]
            ids = self.tree.query(p, predicate="intersects")
            ids = ids[ids != i]
            lengths = sh.length(
                core.to_metres(sh.intersection(p.boundary, sh.boundary(self.gs[ids])), 32654)
            )
            self.edges[i] = {int(j): float(x) for j, x in zip(ids, lengths)}
        return {j for j, x in self.edges[i].items() if x >= 10}

    def height(self, i):
        if i not in self.heights:
            p = self.gs[i]
            a = span(p, 15)
            b = span(p, 14) if a["missing"] or not a["pixels"] else None
            self.heights[i] = (a, b)
        return self.heights[i]

    def extent(self, ids):
        values = [r for i in ids for r in self.height(i) if r and r["low"] is not None]
        if values:
            return max(r["high"] for r in values) - min(r["low"] for r in values)

    def prescreen(self, i):
        group = {i} | self.adj(i)
        width = self.extent(group)
        gap = any(
            b is not None and (b["missing"] or not b["pixels"]) for a, b in map(self.height, group)
        )
        return dict(
            span_m=width,
            provisional=any(self.height(j)[1] for j in group),
            stop="relief_prescreen" if not gap and width is not None and width < 145 else "grow",
        )


def grow(t, i):
    # Keep all one-lot seeds, then up to sixteen distinct connected sets per depth.
    ring = t.adj(i)
    origin = core.to_metres(t.gs[i], 32654)
    second = {k for j in ring for k in t.adj(j)} - ring - {i}
    distance = {k: origin.distance(core.to_metres(t.gs[k], 32654)) for k in second}
    ok = {
        k
        for k in ring | second
        if distance.get(k, 0) <= 300 and t.lot(k)["role"] in ("base", "ski_through")
    }
    beam = [(i,)]
    selected = list(beam)
    counts = []
    for n in range(4):
        options = {
            tuple(sorted((*a, j)))
            for a in beam
            for k in a
            if k in ring or k == i
            for j in t.adj(k) & ok
            if j not in a
        }
        beam = sorted(options, key=lambda a: (-(t.extent(a) or 0), a))[:16]
        counts.append([len(options), len(beam)])
        selected.extend(beam)
        if not beam:
            break
    return selected, counts, distance


def roots(t):
    # All intersecting labels are whole numbered public-coordinate lots from the pinned parser.
    eligible = {}
    stops = Counter()
    ids = sorted(t.hits)
    sizes = sh.area(core.to_metres(t.gs[ids], 32654)) if ids else []
    for i, size in zip(ids, sizes):
        if size < 1000:
            stops["under_size"] += 1
            continue
        role = t.lot(i)["role"]
        if role != "base":
            stops[role] += 1
            continue
        eligible[i] = None
    print(t.code, "eligible", len(eligible), stops, flush=True)
    lots = set(eligible)
    for i in eligible:
        lots.update(t.adj(i))
    acquire([key for i in lots for key in keys(t.gs[i], 15)])
    for i in eligible:
        eligible[i] = t.prescreen(i)
    print(t.code, "screen", Counter(r["stop"] for r in eligible.values()), flush=True)
    return eligible


def save(t, eligible):
    guard()
    write(
        ROOT / (t.code + ".roots"),
        dict(info=t.info, edges=t.edges, heights=t.heights, eligible=eligible),
    )
    write(ROOT / (t.code + ".pins"), DEM)


def restore(code):
    t = Town(code)
    d = read(ROOT / (code + ".roots"))
    for n in ["info", "heights", "eligible"]:
        setattr(t, n, {int(i): v for i, v in d[n].items()})
    t.edges = {int(i): {int(j): v for j, v in adj.items()} for i, adj in d["edges"].items()}
    return t


@lru_cache(1)
def station():
    from scipy.spatial import cKDTree

    with np.load(ROOT / "station.npz") as a:
        return cKDTree(np.column_stack([0.77 * a["x"], a["y"]])), a["distance"]


def order_roots(t):
    snow = [v["snow22"] for v in read(ROOT / (t.code + ".cells")).values() if v["stop"] == "qualified"]
    if t.pref == "03":
        tree, dist = station()
        for i, r in t.eligible.items():
            p = t.gs[i].representative_point()
            delta, k = tree.query([0.77 * p.x, p.y])
            r["morioka_node_m"] = float(dist[k]) if np.isfinite(dist[k]) else None
    return sorted(
        t.eligible,
        key=lambda i: (
            t.eligible[i].get("morioka_node_m") or np.inf,
            -max(snow[k] for k in t.hits[i]),
            i,
        ),
    )


def beams(t):
    attempts = {}
    groups = {}
    for order, i in enumerate(order_roots(t)):
        r = t.eligible[i]
        r["order"] = order
        if r["stop"] != "grow":
            continue
        options, counts, distance = grow(t, i)
        links = []
        for a in options:
            if a not in groups:
                groups[a] = len(groups)
            links.append(groups[a])
        attempts[i] = [links, counts, sorted(distance.items())]
    guard()
    print(t.code, len(groups), len(attempts), flush=True)
    write(
        ROOT / (t.code + ".growth"),
        dict(
            info=t.info,
            heights=t.heights,
            edges=t.edges,
            eligible=t.eligible,
            attempts=attempts,
            groups=list(groups),
        ),
    )
    write(ROOT / (t.code + ".extra"), DEM)


@lru_cache(1)
def raw_snow():
    return {k: v for code, table in read(ROOT / "cells.json").items() for k, v in table.items()}


def snow(k):
    pair = raw_snow().get(k)
    if not pair:
        pair = [depths({k}, e).get(k) for e in ("G02-22", "G02-12")]
    d = {"cell": k}
    for field, value, fit in zip(["snow_g02_22", "snow_g02_12"], pair, FITS):
        d.update(
            {
                field + "_cm": value,
                field + "_v1": climate.verdict(value, fit["mesh_cm_star"], fit["mesh_se_cm"]),
                field
                + "_v2": climate.verdict(value, fit["floor_v2"]["threshold"], fit["floor_v2"]["se"]),
            }
        )
    return d


FITS = [read("data/snowrecon_snowline.json")[k]["Tohoku"] for k in ("regions_g02_22", "regions")]


def context(row, use, base, z, dst, mask, masks):
    import snowrecon_tsukioka as ts
    from scipy.ndimage import label

    crs = core.local_crs(use)
    m = core.to_metres(use, crs)
    safe = mask & ~masks["steep"]
    ends = ts.extrema(z, mask)
    path = ts.route(z, safe, dst, ends, m) if all(safe[p] for p in ends) else None
    ret = masks["return"]
    labels, _ = label(ret & safe)
    a, b = ts.extrema(z, ret)
    descent = bool(labels[a] and labels[a] == labels[b])
    row.update(
        cat_terrain_only=ts.efficiency(path, z, dst),
        return_avoids=descent,
        tbar=ts.tbar(core.to_metres(base, crs), z, dst),
    )
    return rules.steep(row["steep_m"], path is not None, descent)


def low_stop(base, p):
    return None if base.covers(p) else "low_outside_base"


def measure(t, ids, poly):
    if not 1 <= len(ids) <= 5:
        raise ValueError("lot count")
    base = sh.union_all([t.usable(i) for i in ids if t.info[i]["role"] == "base"])
    r = dict(first_stop="provisional_dem")
    source = mosaic(lidar.tile_bounds(poly, 17))
    if source[2] != 1:
        return r
    z, dst, mask = lidar.resample(poly, *source[:2], 3)
    if not mask.any() or not np.isfinite(z[mask]).all():
        return r
    y, x = np.unravel_index(np.where(mask, z, np.inf).argmin(), z.shape)
    p = core.from_metres(sh.Point(dst * (x + 0.5, y + 0.5)), core.local_crs(poly))
    relief = float(np.ptp(z[mask]))
    r.update(low=list(p.coords[0]), relief_m=relief, **snow(climate.mesh_code(p.y, p.x)))
    m = core.to_metres(p, 32654)
    tree = road_tree()
    r["road_m"] = m.distance(tree.geometries[tree.nearest(m)])
    if low_stop(base, p):
        return dict(r, first_stop="low_outside_base")
    if relief < 145:
        return dict(r, first_stop="relief", shortfall_m=150 - relief)
    if r["road_m"] > 1000:
        return dict(r, first_stop="road")
    if r["snow_g02_22_v2"] != "pass":
        return dict(
            r,
            first_stop="snow_fail_g02_22" if r["snow_g02_22_v2"] == "fail" else "snow_unverified_g02_22",
        )
    metrics, masks = g.c.terrain.diagnose(z, mask, 3, "DEM1A")
    if not metrics:
        return r
    band = z[masks["return"]]
    r["return_m"] = float(np.ptp(band)) if band.size else 0.0
    weak = weak_quartile(poly, source, r["return_m"])
    if weak:
        return dict(r, first_stop="return_bound", grid_m=weak, p25_upper_m=max(weak))
    stats = belt.robust(poly, source, 3)
    if not stats:
        return r
    r.update(
        median_m=stats["median_m"],
        p25_m=stats["p25_m"],
        steep_m=max(metrics["steep_max_run_m"], stats["max_steep_m"]),
    )
    tier, r["misses"] = rules.vertical(relief, r["median_m"], r["p25_m"])
    if tier == "fail":
        return dict(r, first_stop="return")
    warning = context(r, poly, base, z, dst, mask, masks)
    if warning == "steep":
        return dict(r, first_stop="steep")
    return dict(r, first_stop="registry", tier=tier, warning=warning)


def screen_options(t, groups, deadline):
    results = []
    used = set()
    stopped = False
    geom = lru_cache(None)(t.usable)
    coverage = lru_cache(None)(lambda i: span(geom(i), 17))
    for n, a in enumerate(groups):
        if n % 500 == 0:
            print(t.code, n, len(used), Counter(v["first_stop"] for v in results), flush=True)
        if stopped or time.monotonic() > deadline:
            results.append(dict(first_stop="deferred_budget"))
            continue
        width = t.extent(a)
        if (
            width is not None
            and width < 145
            and all(not b or b["pixels"] and not b["missing"] for _, b in map(t.height, a))
        ):
            results.append(dict(first_stop="relief_prescreen", span_m=width))
            continue
        poly = sh.union_all([geom(i) for i in a])
        tiles = set(keys(poly, 17))
        if len(used | tiles) > 4000:
            stopped = True
            results.append(dict(first_stop="deferred_budget"))
            continue
        used.update(tiles)
        acquire(tiles)
        if any(coverage(i)["missing"] for i in a) or not any(coverage(i)["pixels"] for i in a):
            result = dict(first_stop="provisional_dem")
        else:
            result = measure(t, a, poly)
        if result["first_stop"] == "provisional_dem":
            result["tile_ids"] = [f"{z}/{x}/{y}" for z, x, y in sorted(tiles)]
        if result.get("tier"):
            print(t.code, a, result, flush=True)
        results.append(result)
    return results, sorted(used)


def run_measure(code, seconds=2400):
    deadline = time.monotonic() + seconds
    t = Town(code)
    data = read(ROOT / (code + ".growth"))
    for n in ("info", "heights"):
        setattr(t, n, {int(i): v for i, v in data[n].items()})
    results, used = screen_options(t, data["groups"], deadline)
    print(code, len(used), Counter(v["first_stop"] for v in results), flush=True)
    guard()
    write(ROOT / (code + ".results"), dict(tiles=used, rows=results))
    write(ROOT / (code + ".measurepins"), {g.c.tile_name(k): DEM[g.c.tile_name(k)] for k in used})


@lru_cache(2)
def mosaic(bounds):
    # Same pixel origin as lidar.surface. Coverage is tested on the trimmed lots first.
    import math

    left, top, right, bottom = bounds
    size = 2 * math.pi * 6378137
    pixel = size / 2**25
    raw = np.block(
        [[surface((17, x, y))[2] for x in range(left, right + 1)] for y in range(top, bottom + 1)]
    )
    return (
        raw,
        lidar.from_origin(size * (left / 2**17 - 0.5), size * (0.5 - top / 2**17), pixel, pixel),
        1,
    )


def weak_quartile(poly, source, span3):
    # Five of sixteen below 135 prove p25 <135, even with the full discretion margin.
    from scipy import ndimage

    weak = []
    for step, offset in [(3, (0, 0))] + [(5, o) for o in lidar.OFFSETS[:4]]:
        if step == 3:
            v = span3
        else:
            grid, _, inside = lidar.resample(poly, *source[:2], step, offset)
            slope = np.degrees(np.arctan(np.hypot(*np.gradient(grid, step))))
            if not inside.any() or not np.isfinite(slope[inside]).all():
                return None
            groups, n = ndimage.label(inside & (slope >= 15) & (slope < 25))
            idx = np.arange(1, n + 1)
            v = (
                float(np.max(ndimage.maximum(grid, groups, idx) - ndimage.minimum(grid, groups, idx)))
                if n
                else 0.0
            )
        if v >= 135:
            return None
        weak.append(v)
    return weak


OUT = "docs/snowrecon_honshu_sweep.json"
PACKET = OUT.replace(".json", "_packet.csv")
SOURCES = "scripts/snowrecon_honshu_sweep_sources.json"
EDGE = "docs/snowrecon_honshu_edge.json"
ASSEMBLY = ["key", "lots", "first_stop", "evidence"]
LOT = [
    "index",
    "role",
    "area_m2",
    "resort_fraction",
    "park_m2",
    "land",
    "a13_m2",
    "a13_depth_m",
    "gis_m2",
    "gis_depth_m",
    "contract_10m",
    "protected_m2",
]
ROOT_FIELDS = [
    "index",
    "order",
    "morioka_node_m",
    "span_m",
    "provisional",
    "stop",
    "links",
    "generated_kept",
    "ring2_distance_m",
]
ROW_FIELDS = [
    "low",
    "cell",
    "road_m",
    "relief_m",
    "return_m",
    "median_m",
    "p25_m",
    "steep_m",
    "misses",
    "span_m",
    "tiles",
    "grid_m",
    "p25_upper_m",
    "shortfall_m",
]


@lru_cache(1)
def prior():
    known = set(read(inputs.KOKUYU_2025)["lots"])
    for filename in [
        inputs.HONSHU_LEDGER,
        "docs/snowrecon_honshu_mojgaps.json",
        inputs.HONSHU_CORRIDORS_B,
    ]:
        source = read(filename)
        for r in source["rows"] + source.get("alternatives", []):
            known.update(ledger.fingerprint(r["code"], [p]) for p in r.get("parcels", []))
    return known


def guards():
    history = read(inputs.HONSHU_LEDGER)
    checks = {}
    for prefix, cm, stop, ret in [
        ("3d1b87c4", 89, "return", 144),
        ("e33d4452", 151, "snow_fail_g02_22", 158),
    ]:
        (r,) = [r for r in history["rows"] + history["alternatives"] if r["key"].startswith(prefix)]
        k = climate.mesh_code(*r["low"][::-1])
        records = read(ROOT / (r["code"] + ".cells"))
        area = sh.union_all([ledger.geometry(p) for p in r["parcels"]])
        if any(
            climate.mesh_cell(cid).intersects(area)
            for cid, v in records.items()
            if v["stop"] == "qualified"
        ):
            raise ValueError("Re-measure qualifying control " + prefix)
        if (records[k]["snow22"], r["first_stop"], r["return_m"]) != (cm, stop, ret):
            raise ValueError(prefix)
        checks[r["key"]] = dict(
            cell=k, snow_g02_22_cm=cm, cell_stop=records[k]["stop"], prior_return_m=ret, prior_stop=stop
        )
    return checks


def regression(rows):
    card = read(EDGE)["card"]
    (r,) = [r for r in rows if r["key"] == card["key"]]
    for k, expected in dict(
        relief_m=281.250395591783,
        return_m=165.6226249382113,
        median_m=151.20971710564777,
        p25_m=145.4875212716246,
        snow_g02_22_cm=251,
        depth_m=2.1149620322425555,
        tier="pass",
    ).items():
        if r[k] != expected:
            raise ValueError((k, r[k], expected))


def control():
    """Measure the positive control only after locating it in the unspecialized beam."""
    card = read(EDGE)["card"]
    code = card["code"]
    t = restore(code)
    beam = read(ROOT / (code + ".growth"))
    (ids,) = [
        a for a in beam["groups"] if ledger.fingerprint(code, [t.labels[i] for i in a]) == card["key"]
    ]
    (base,) = [i for i in ids if beam["info"][str(i)]["role"] == "base"]
    if t.eligible[base]["stop"] != "grow" or tuple(ids) not in grow(t, base)[0]:
        raise ValueError("Control not recovered by neighbour growth")
    poly = sh.union_all([t.usable(i) for i in ids])
    acquire(keys(poly, 17))
    if any(span(t.usable(i), 17)["missing"] for i in ids):
        raise ValueError("Incomplete control")
    row = measure(t, ids, poly)
    regression([dict(row, key=card["key"], depth_m=max(t.lot(i)["gis_depth"] for i in ids))])
    write(ROOT / "control.json", dict(key=card["key"], indices=ids, row=row))
    write(ROOT / "control.extra", DEM)


def town_data(code, source):
    cells = read(ROOT / (code + ".cells"))
    qualified = {k: v for k, v in cells.items() if v["stop"] == "qualified"}
    for k, row in cells.items():
        row.update(snow(k))
        for key in ("cell", "snow22", "snow12"):
            row.pop(key)
        if k in qualified:
            row.update(searched_before=None, searched_now=False)
    out = dict(
        code=code,
        status=source["status"],
        cells=cells,
        roots=[],
        lots=[],
        under_size=[],
        edges=[],
        assemblies=[],
        tile_sets=[],
        budget_stop=None,
        rows=[],
    )
    funnel = out["funnel"] = dict(
        cells=Counter(r["stop"] for r in cells.values()),
        qualified=len(qualified),
        before=0,
        now=0,
        intersecting=0,
        root_filter={},
        eligible=0,
        prescreen={},
        links=0,
        unique=0,
        stops={},
        tiers={},
    )
    if not qualified or source["status"] != "pinned":
        return out
    t = Town(code)
    d = read(ROOT / (code + ".growth"))
    results = read(ROOT / (code + ".results"))
    if len(results["tiles"]) > 4000 or len(results["rows"]) != len(d["groups"]):
        raise ValueError(code)
    import snowrecon_honshu_resume as continuation

    if code in continuation.QUEUE:
        for n, _, result in continuation.replay(code):
            if results["rows"][n]["first_stop"] != "deferred_budget":
                raise ValueError("Resume attempted to replace an existing measurement")
            results["rows"][n] = result
    info = {int(i): v for i, v in d["info"].items()}
    root_filter = Counter()
    indices = sorted(t.hits)
    areas = sh.area(core.to_metres(t.gs[indices], 32654)) if indices else []
    for i, size in zip(indices, areas):
        role = "under_size" if size < 1000 else info[i]["role"]
        root_filter[role] += 1
        if size < 1000:
            out["under_size"].append([i, float(size)])
    by_cell = defaultdict(list)
    for i, indices in t.hits.items():
        for index in indices:
            by_cell[index].append(i)
    for index, (k, cell) in enumerate(qualified.items()):
        hit = by_cell[index]
        cell.update(
            searched_before=any(ledger.fingerprint(code, [t.labels[i]]) in prior() for i in hit),
            searched_now=True,
            lots=len(hit),
            deferred_roots=[],
        )
    funnel.update(
        before=sum(v["searched_before"] for v in qualified.values()),
        now=len(qualified),
        intersecting=len(t.hits),
        root_filter=dict(root_filter),
        eligible=len(d["eligible"]),
    )
    for i, x in sorted(info.items()):
        out["lots"].append(
            [i]
            + [
                x.get(k)
                for k in (
                    "role",
                    "area",
                    "resort",
                    "park",
                    "land",
                    "a13_m2",
                    "a13_depth",
                    "gis_m2",
                    "gis_depth",
                    "contract",
                    "protected",
                )
            ]
        )
    for i, adj in d["edges"].items():
        for j, length in adj.items():
            if i < j or j not in d["edges"]:
                out["edges"].append([int(i), int(j), length])
    statuses = Counter()
    for i, r in sorted(d["eligible"].items(), key=lambda item: item[1]["order"]):
        links, counts, dists = d["attempts"].get(i, ([], [], []))
        status = r["stop"]
        if any(results["rows"][n]["first_stop"] == "deferred_budget" for n in links):
            status = "deferred_budget"
            for j in t.hits[int(i)]:
                qualified[list(qualified)[j]]["deferred_roots"].append(int(i))
        statuses[status] += 1
        out["roots"].append(
            [
                int(i),
                r["order"],
                r.get("morioka_node_m"),
                r["span_m"],
                r["provisional"],
                status,
                links,
                counts,
                dists,
            ]
        )
        funnel["links"] += len(links)
    tiles = {}
    seen = set()
    control_run = read(ROOT / "control.json") if code == read(EDGE)["card"]["code"] else None
    for ids, r in zip(d["groups"], results["rows"]):
        parcels = [t.labels[i] for i in ids]
        key = ledger.fingerprint(code, parcels)
        if control_run and key == control_run["key"]:
            if ids != control_run["indices"] or r != control_run["row"]:
                raise ValueError("Control disagrees with production measurement")
        if key in seen:
            raise ValueError(("Duplicate assembly", key, ids))
        seen.add(key)
        if r["first_stop"] == "deferred_budget" and not out["budget_stop"]:
            used = set(map(tuple, results["tiles"]))
            t.info = info
            poly = sh.union_all([t.usable(i) for i in ids])
            needed = set(keys(poly, 17))
            out["budget_stop"] = dict(
                first_key=key,
                reason="tiles" if len(used | needed) > 4000 else "time",
                requested=len(needed),
                used=len(used),
                additional=len(needed - used),
            )
        if "tile_ids" in r:
            names = tuple(r["tile_ids"])
            r["tiles"] = tiles.setdefault(names, len(tiles))
        extra = [r.get(field) for field in ROW_FIELDS]
        while extra and extra[-1] is None:
            extra.pop()
        out["assemblies"].append([key, ids, r["first_stop"], extra])
        if r.get("tier"):
            row = dict(
                r,
                key=key,
                origin="B71-sweep",
                code=code,
                pref_forest="verify via registry",
                verified=False,
                ownership_grouping="unknown (after registry lookup only)",
                depth_m=max(max(info[i]["a13_depth"], info[i]["gis_depth"]) for i in ids),
                parcels=[
                    dict(p, through=info[i]["role"] == "ski_through") for i, p in zip(ids, parcels)
                ],
            )
            row.update(ledger.record(code, row["parcels"], "B71-sweep"))
            row.update(
                gates=dict(
                    G0=True,
                    G1=True,
                    G2=True,
                    G3=True,
                    G4=r["relief_m"] >= 150,
                    G5=r["steep_m"] < 100,
                    G6=r["median_m"] >= 150 and r["p25_m"] >= 140,
                    G7=True,
                    G8=True,
                )
            )
            out["rows"].append(row)
    out["tile_sets"] = list(tiles)
    funnel.update(
        prescreen=dict(statuses),
        unique=len(seen),
        stops=Counter(r["first_stop"] for r in results["rows"]),
        tiers=Counter(r["tier"] for r in out["rows"]),
        dem1a=len(results["tiles"]),
    )
    return out


def select(rows, footprints=None):
    # Keep existing representatives even when new variants touch their boundaries.
    components = []
    edge = read(EDGE)["card"]["key"]
    for row in rows:
        lots = {ledger.identity(row["code"], p) for p in row["parcels"]}
        matches = [
            c
            for c in components
            if c[0] & lots
            or (
                footprints is not None
                and any(footprints[row["key"]].intersects(footprints[r["key"]]) for r in c[1])
            )
        ]
        group = [row]
        for c0 in matches:
            lots.update(c0[0])
            group.extend(c0[1])
            components.remove(c0)
        components.append((lots, group))
    for _, group in components:
        best = min(
            group,
            key=lambda r: (
                r["key"] != edge,
                len(r["parcels"]),
                r["tier"] != "pass",
                -r["median_m"],
                r["key"],
            ),
        )
        for r in group:
            r["selected"] = best["key"]
        best["site"] = "HON-EDGE-01" if best["key"] == edge else "HON-SW-" + best["key"][:8]


def packet(rows):
    """One representative per inclusion-minimal base set in each connected site."""
    import io, csv

    f = io.StringIO()
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["site", "assembly", "role", "code", "所在", "地番", "check"])
    sites = {r["key"]: r["site"] for r in rows if r["site"]}
    chosen = defaultdict(list)

    def base(r):
        return frozenset(ledger.identity(r["code"], p) for p in r["parcels"] if not p["through"])

    for r in sorted(rows, key=lambda r: (len(base(r)), not r["site"], len(r["parcels"]), r["key"])):
        lots = base(r)
        site = sites[r["selected"]]
        if any(s <= lots for s in chosen[site]):
            continue
        chosen[site].append(lots)
        for code, district, number in sorted(lots):
            w.writerow(
                [
                    site,
                    r["key"],
                    "selected" if r["site"] else "alternative",
                    code,
                    district,
                    number,
                    "甲区 classification / 乙区 地上権・分収 / 県有林",
                ]
            )
    return f.getvalue()


def manifest():
    pins = read(ROOT / "sources.json")
    pins.update(read(ROOT / "demcells.json"))
    for suffix in ("pins", "extra", "measurepins"):
        for p in ROOT.glob("*." + suffix):
            pins.update(read(p))
    for name in ["control.json", "ski.json", "station.npz", "tohoku.pbf", "cells.json", "towns.json"]:
        pins[name] = sha(ROOT / name)
    for p in ROOT.glob("*.cells"):
        pins[p.name] = sha(p)
    for p in ROOT.glob("*.growth"):
        for path in (p, p.with_suffix(".results")):
            pins[path.name] = sha(path)
    return dict(moj=read(ROOT / "towns.json"), ski=SKI, areas=c.order.PIN, sha256=pins)


def verify(sources):
    if sources["ski"] != SKI or sources["areas"] != c.order.PIN or sha(c.order.CACHE) != c.order.PIN:
        raise ValueError("ski source")
    archives = c.archives()
    for code, v in sources["moj"].items():
        if archives.get(code, {}).get("sha256") != v.get("sha256"):
            raise ValueError(code)
        if v["status"] == "pinned" and sources["sha256"][v["archive"]] != v["sha256"]:
            raise ValueError(code)
    for name, h in sources["sha256"].items():
        if sha(ROOT / name) != h:
            raise ValueError("cache changed " + name)
    for name, h in sources["ski"].items():
        if sha(c.CACHE.parent / "honshu-retry" / name) != h:
            raise ValueError(name)


def publish():
    configure()
    sources = read(SOURCES)
    verify(sources)
    towns = {}
    rows = []
    for code in CODES:
        report = town_data(code, sources["moj"][code])
        rows.extend(report.pop("rows"))
        towns[code] = report
        print(code, report["funnel"], flush=True)
    regression(rows)
    footprints = {}
    for code in sorted({r["code"] for r in rows}):
        labels, tree = g.c.lots(code)
        for key, ids, stop, _ in towns[code]["assemblies"]:
            if stop == "registry":
                footprints[key] = sh.union_all(tree.geometries[ids])
        del labels, tree
    select(rows, footprints)
    data = dict(
        columns=dict(lots=LOT, roots=ROOT_FIELDS, assemblies=ASSEMBLY, evidence=ROW_FIELDS),
        towns=towns,
        rows=rows,
        controls=guards(),
        origin="B71-sweep",
    )
    import snowrecon_honshu_resume as continuation

    continuation.enrich(data)
    from snowrecon_honshu_amx import apply_nishi
    apply_nishi(data)
    check(data)
    guard()
    (inputs.ROOT / PACKET).write_text(packet(rows))
    write(inputs.ROOT / OUT, inputs.stamped(OUT, data))


def reconcile(condition):
    if not condition:
        raise ValueError("Honshu sweep reconciliation")


def check(data):
    # Pinned file digests in the privacy checker also bind every nested scalar.

    reconcile(
        set(data)
        == {"columns", "towns", "rows", "controls", "origin", "resume", "site", "upgrade", "crossref"}
        and data["origin"] == "B71-sweep"
    )
    import snowrecon_honshu_resume as continuation

    continuation.validate(data)
    reconcile(set(data["towns"]) == set(CODES))
    reconcile(
        data["columns"] == dict(lots=LOT, roots=ROOT_FIELDS, assemblies=ASSEMBLY, evidence=ROW_FIELDS)
    )
    allowed_cell = {
        "road_m",
        "dem5a",
        "stop",
        "snow_g02_12_cm",
        "snow_g02_22_cm",
        "snow_g02_12_v1",
        "snow_g02_12_v2",
        "snow_g02_22_v1",
        "snow_g02_22_v2",
        "searched_before",
        "searched_now",
        "deferred_roots",
        "lots",
    }
    for r in data["controls"].values():
        reconcile(set(r) == {"cell", "snow_g02_22_cm", "cell_stop", "prior_return_m", "prior_stop"})
    positives = set()
    for code, t in data["towns"].items():
        reconcile(
            set(t)
            == {
                "code",
                "status",
                "cells",
                "roots",
                "lots",
                "under_size",
                "edges",
                "assemblies",
                "tile_sets",
                "budget_stop",
                "funnel",
            }
            and code == t["code"]
        )
        for cell in t["cells"].values():
            reconcile(set(cell) <= allowed_cell)
            if "dem5a" in cell:
                reconcile(set(cell["dem5a"]) == {"low", "high", "span_m", "missing", "pixels"})
        reconcile(all(len(a) == len(LOT) for a in t["lots"]))
        reconcile(all(len(a) == len(ROOT_FIELDS) for a in t["roots"]))
        f = t["funnel"]
        reconcile(len(t["under_size"]) == f["root_filter"].get("under_size", 0))
        reconcile(
            set(f) - {"dem1a"}
            == {
                "cells",
                "qualified",
                "before",
                "now",
                "intersecting",
                "root_filter",
                "eligible",
                "prescreen",
                "links",
                "unique",
                "stops",
                "tiers",
            }
        )
        q = [x for x in t["cells"].values() if x["stop"] == "qualified"]
        reconcile(
            Counter(x["stop"] for x in t["cells"].values()) == f["cells"] and len(q) == f["qualified"]
        )
        reconcile(
            sum(bool(x["searched_before"]) for x in q) == f["before"]
            and sum(x["searched_now"] for x in q) == f["now"]
        )
        reconcile(f["now"] == (len(q) if t["status"] == "pinned" else 0))
        reconcile(
            sum(f["root_filter"].values()) == f["intersecting"]
            and f["root_filter"].get("base", 0) == len(t["roots"]) == f["eligible"]
        )
        reconcile(Counter(x[5] for x in t["roots"]) == f["prescreen"])
        reconcile([x[1] for x in t["roots"]] == list(range(f["eligible"])))
        links = [j for root in t["roots"] for j in root[6]]
        reconcile(len(links) == f["links"] and set(links) == set(range(f["unique"])))
        reconcile(
            len(t["assemblies"]) == f["unique"] and Counter(a[2] for a in t["assemblies"]) == f["stops"]
        )
        reconcile(f.get("dem1a", 0) <= 4000)
        reconcile(bool(t["budget_stop"]) == bool(f["stops"].get("deferred_budget")))
        if t["budget_stop"]:
            reconcile(
                set(t["budget_stop"]) == {"first_key", "reason", "requested", "used", "additional"}
            )
        reconcile(Counter(r["tier"] for r in data["rows"] if r["code"] == code) == f["tiers"])
        roles = {v[0]: v[1] for v in t["lots"]}
        for root in t["roots"]:
            reconcile(roles[root[0]] == "base")
            reconcile(all(retained == min(16, total) for total, retained in root[7]))
            reconcile(all(root[0] in t["assemblies"][j][1] for j in root[6]))
            if root[5] == "relief_prescreen":
                reconcile(root[3] < 145)
            reconcile(
                (root[5] == "deferred_budget")
                == any(t["assemblies"][j][2] == "deferred_budget" for j in root[6])
            )
        for key, ids, stop, extra in t["assemblies"]:
            reconcile(1 <= len(set(ids)) == len(ids) <= 5 and len(extra) <= len(ROW_FIELDS))
            reconcile(all(roles[i] in ("base", "ski_through") for i in ids))
            if stop == "registry":
                positives.add(key)
            if stop in ("provisional_dem", "no_dem"):
                reconcile(bool(t["tile_sets"][extra[ROW_FIELDS.index("tiles")]]))
            if stop == "return_bound":
                reconcile(len(extra[11]) == 5 and max(extra[11]) == extra[12] < 135)
    reconcile(positives == {r["key"] for r in data["rows"]})
    regression(data["rows"])
    for r in data["rows"]:
        reconcile(
            set(r)
            == {
                "key",
                "origin",
                "site",
                "lane",
                "registry",
                "first_stop",
                "tier",
                "warning",
                "code",
                "parcels",
                "pref_forest",
                "verified",
                "ownership_grouping",
                "depth_m",
                "gates",
                "selected",
                "low",
                "relief_m",
                "return_m",
                "median_m",
                "p25_m",
                "steep_m",
                "road_m",
                "cell",
                "misses",
                "cat_terrain_only",
                "return_avoids",
                "tbar",
                "snow_g02_12_cm",
                "snow_g02_12_v1",
                "snow_g02_12_v2",
                "snow_g02_22_cm",
                "snow_g02_22_v1",
                "snow_g02_22_v2",
            }
        )
        reconcile(all(set(p) == {"所在", "地番", "through"} for p in r["parcels"]))
        reconcile(ledger.fingerprint(r["code"], r["parcels"]) == r["key"] and r["origin"] == "B71-sweep")
        reconcile(r["gates"]["G2"] and r["road_m"] <= 1000 and r["first_stop"] == "registry")
        reconcile(
            r["tier"] == rules.vertical(r["relief_m"], r["median_m"], r["p25_m"])[0]
            and r["tier"] in ("pass", "discretion")
        )
        reconcile(
            r["snow_g02_22_v2"] == "pass"
            and not r["verified"]
            and r["pref_forest"] == "verify via registry"
            and r["depth_m"] <= 5
        )
        reconcile(
            r["registry"] == {"status": "hold"}
            and rules.steep(r["steep_m"], bool(r["cat_terrain_only"]), r["return_avoids"]) != "steep"
        )


def public_check():
    data = inputs.cached_payload(OUT)
    check(data)
    reconcile(packet(data["rows"]) == (inputs.ROOT / PACKET).read_text())


def main():
    import argparse

    global FETCH
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage",
        choices=[
            "resume",
            "upgrade",
            "consolidate",
            "crossref",
            "prepare",
            "cells",
            "roots",
            "grow",
            "control",
            "measure",
            "pin",
            "publish",
            "check",
        ],
    )
    parser.add_argument("codes", nargs="*")
    parser.add_argument("--town", choices=["03366"])
    parser.add_argument("--fetch-gsi", action="store_true")
    args = parser.parse_args()
    if args.town:
        if args.stage != "resume":
            parser.error("--town applies only to resume")
        import snowrecon_honshu_amx as amx
        if args.fetch_gsi:
            amx.fetch()
            amx.nishiwaga()
            amx.nishi_manifest()
        amx.update_sweep()
        return
    FETCH = args.fetch_gsi
    configure()
    if args.stage in ("resume", "upgrade", "consolidate", "crossref"):
        import snowrecon_honshu_resume as continuation

        if args.stage == "resume":
            continuation.resume(fetch=FETCH)
        elif args.stage == "upgrade":
            continuation.upgrade()
            continuation.backfill(fetch=FETCH)
            continuation.recheck()
        elif args.stage == "consolidate":
            continuation.s.configure()
            write(continuation.CACHE / "survey.json", continuation.survey(fetch=FETCH))
            continuation.pin()
        else:
            publish()
    elif args.stage == "prepare":
        prepare()
        cells()
        write(ROOT / "towns.json", inventory())
        write(ROOT / "sources.json", PINS)
        link(c.CACHE / "tohoku.pbf", "tohoku.pbf", ledger.b.SOURCES["sha256"]["tohoku.pbf"])
        ledger.CACHE = ROOT
        guard()
        ledger.station_graph()
        ski()
    elif args.stage == "control":
        control()
    elif args.stage == "pin":
        write(inputs.ROOT / SOURCES, manifest())
    elif args.stage == "publish":
        publish()
    elif args.stage == "check":
        public_check()
    else:
        inventory_data = read(ROOT / "towns.json")
        for code in args.codes or CODES:
            guard()
            started = time.monotonic()
            clock = ROOT / (code + ".seconds")
            spent = read(clock) if clock.exists() else {}
            spent.pop(args.stage, None)
            if args.stage == "cells":
                write(ROOT / (code + ".cells"), cell_checks(code, read(ROOT / "cells.json")[code]))
                write(
                    ROOT / "demcells.json",
                    {
                        **(read(ROOT / "demcells.json") if (ROOT / "demcells.json").exists() else {}),
                        **DEM,
                    },
                )
                spent[args.stage] = time.monotonic() - started
                write(clock, spent)
                continue
            if inventory_data[code]["status"] != "pinned" or not any(
                v["stop"] == "qualified" for v in read(ROOT / (code + ".cells")).values()
            ):
                continue
            if args.stage == "roots":
                t = Town(code)
                save(t, roots(t))
            elif args.stage == "grow":
                beams(restore(code))
            else:
                run_measure(code, max(0, 2700 - sum(spent.values()) - 5))
            spent[args.stage] = time.monotonic() - started
            write(clock, spent)


if __name__ == "__main__":
    main()
