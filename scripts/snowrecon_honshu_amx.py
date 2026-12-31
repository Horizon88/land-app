"""Honshu 2024 parcel screen and the remaining pinned 2026 Nishiwaga groups.

Use towns, screen, census, buildings, grow, plan, measure, publish in order.
Only screen/census/plan --fetch may acquire missing DEM or AMX input.
Rebuilding the ledger from completed measurement caches is offline by default.
An AMX row has no live ID. Only a new XML replay can enter the 2026 pipeline.
"""

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import argparse, gzip, json, re, time, threading, subprocess
from collections import Counter, defaultdict
import numpy as np
import requests
from PIL import Image
import shapely as sh
import snowrecon_honshu_resume as resume
import snowrecon_honshu_sweep as s

WORK = s.ROOT.parent / "honshu-amx"
DEM = WORK / "dem"
NAME = s.g.c.tile_name


def disk():
    return int(subprocess.check_output(["df", "-k", str(WORK)]).splitlines()[-1].split()[3])


def remaining():
    s.configure()
    town, groups = resume.town("03366")
    geom = lru_cache(None)(town.usable)
    union = {}
    for i in range(11732, len(groups)):
        poly = sh.union_all([geom(j) for j in groups[i]])
        for k in s.keys(poly, 17):
            union.setdefault(k, i)
    if len(union) != 7100:
        raise ValueError("Nishiwaga extent changed")
    return union


def fetch(extra=(), include_nishi=True):
    DEM.mkdir(parents=True, exist_ok=True)
    union = dict.fromkeys(map(tuple, extra), None)
    if include_nishi:
        union.update(remaining())
    if disk() < 6.5 * 2**20:
        raise RuntimeError("deferred_disk: insufficient space before acquisition")
    missing = [k for k in union if not (s.ROOT / NAME(k)).is_file() and not (DEM / NAME(k)).is_file()]
    print("needed", len(missing), flush=True)
    local = threading.local()
    lock = threading.Lock()
    last = [0.0]

    def get(k):
        z, x, y = k
        if not hasattr(local, "client"):
            local.client = requests.Session()
        for attempt in range(3):
            with lock:
                time.sleep(max(0, last[0] + 0.252 - time.monotonic()))
                last[0] = time.monotonic()
            try:
                r = local.client.get(
                    s.lidar.dem.GSI.format(layer=s.g.c.LAYERS[z], z=z, x=x, y=y), timeout=20
                )
                if r.status_code == 404:
                    raw = b""
                else:
                    r.raise_for_status()
                    raw = r.content
                    with Image.open(BytesIO(raw)) as im:
                        im.verify()
                tmp = DEM / (NAME(k) + ".part")
                tmp.write_bytes(raw)
                tmp.replace(DEM / NAME(k))
                return r.status_code
            except (OSError, requests.RequestException) as e:
                print(k, str(e), flush=True)
                time.sleep(2 ** (attempt + 1))
        return 0

    with ThreadPoolExecutor(4) as pool:
        for start in range(0, len(missing), 500):
            free = disk()
            print(start, free, union[missing[start]], flush=True)
            with (WORK / "df.log").open("a") as f:
                print(start, free, union[missing[start]], file=f)
            if free < 5.5 * 2**20:
                raise RuntimeError(("deferred_disk", start, union[missing[start]]))
            batch = missing[start : start + 500]
            outcomes = Counter(pool.map(get, batch))
            print(outcomes, flush=True)
            if outcomes[0]:
                raise RuntimeError(
                    ("incomplete requests", [k for k in batch if not (DEM / NAME(k)).exists()])
                )


AMX = WORK.parent / "amx2024-z14"
URL = s.inputs.PARCEL_SOURCES["amx2024"]["url"]


@lru_cache(100)
def read_range(off, size):
    if size > 16 * 1024**2:
        raise ValueError(size)
    for n in range(3):
        try:
            with requests.get(
                URL,
                headers={"Range": f"bytes={off}-{off+size-1}", "Accept-Encoding": "identity"},
                stream=True,
                timeout=30,
            ) as r:
                if r.status_code != 206 or not r.headers.get("Content-Range", "").startswith(
                    f"bytes {off}-{off+size-1}/"
                ):
                    raise IOError((r.status_code, r.headers.get("Content-Range")))
                data = r.raw.read(size + 1)
                if len(data) != size:
                    raise IOError(len(data))
                return data
        except (OSError, requests.RequestException):
            if n == 2:
                raise
            time.sleep(2**n)


@lru_cache(1)
def reader():
    from pmtiles.reader import Reader

    return Reader(read_range)


ALLOW_RANGES = False


def mvt(x, y):
    AMX.mkdir(parents=True, exist_ok=True)
    path = AMX / f"{x}-{y}.mvt"
    if not path.exists():
        if not ALLOW_RANGES:
            raise FileNotFoundError(path)
        s.guard()
        data = reader().get(14, x, y)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(data or b"")
        tmp.replace(path)
    return path


PREFS = ["03", "05", "02", "06"]


def towns():
    s.configure()
    WORK.mkdir(exist_ok=True, parents=True)
    groups = {}
    for pref in PREFS:
        names, _ = s.belt.borders(pref)
        s.belt.CODES = set(names) - set(s.CODES)
        s.belt.borders.cache_clear()
        _, polys = s.belt.borders(pref)
        assert set(polys) == s.belt.CODES
        for code, poly in sorted(polys.items()):
            sh.prepare(poly)
            groups[code] = dict(
                name=names[code],
                cells=sorted(
                    k for k in s.g.c.cell_codes(poly) if poly.intersects(s.climate.mesh_cell(k))
                ),
            )
        print(pref, len(polys), flush=True)
    s.write(WORK / "towns.json", groups)
    cells = set(k for v in groups.values() for k in v["cells"])
    print(len(groups), len(cells), sorted({k[:4] for k in cells}))


EXTRA = {
    "5841": "e6e1d7b38a6b4009bd236dbec799a33157e049254a90942b9c03eac2c9dbcfe5",
    "5942": "1482c19241e210367370493012820412c1148259bbf297f944cbc9a199304e8e",
}


def snow_table(groups):
    cells = {k for v in groups.values() for k in v["cells"]}
    pins = s.read("scripts/snowrecon_g02_22.json")["sha256"]
    for prefix in sorted({k[:4] for k in cells}):
        n = f"G02-22_{prefix}-jgd_GML.zip"
        s.KNOWN[n] = s.KNOWN.get(n) or pins.get(prefix) or EXTRA[prefix]
    s.DIRS.append(WORK)
    return s.depths(cells, "G02-22")


def candidates():
    s.configure()
    groups = s.read(WORK / "towns.json")
    table = snow_table(groups)
    print("snow", len(table), sum((v or 0) >= 161.3 for v in table.values()), flush=True)
    roads = s.road_tree()
    items = {}
    needed = set()
    for code, row in groups.items():
        pref = code[:2]
        for k in row["cells"]:
            cm = table.get(k)
            if (cm or 0) < 161.3:
                continue
            g = s.climate.mesh_cell(k)
            m = s.core.to_metres(g, 32654)
            r = items.setdefault(code, {})[k] = dict(
                cm=cm, road_m=m.distance(roads.geometries[roads.nearest(m)])
            )
            if r["road_m"] > 1000:
                r["stop"] = "road"
                continue
            nat = s.overlap(g, s.layer(pref, "08"))
            rem = s.core.to_metres(g.difference(nat), 6678)
            if rem.is_empty or s.overlap(rem, s.g.forest(pref)[0]).covers(rem):
                r["stop"] = "national"
                continue
            needed.update(s.keys(s.core.from_metres(m.buffer(300), 32654), 15))
            r["stop"] = "pending"
    print(
        "cells",
        Counter(r["stop"] for d in items.values() for r in d.values()),
        "dem5a",
        len(needed),
        flush=True,
    )
    s.write(WORK / "candidates.json", items)
    s.write(WORK / "snow.json", table)
    missing = [k for k in sorted(needed) if not any((p / NAME(k)).is_file() for p in [s.ROOT, *s.DIRS])]
    print("missing", len(missing), flush=True)
    s.write(WORK / "need5.json", missing)


@lru_cache(None)
def existing(k):
    name = NAME(k)
    return next((d / name for d in [s.ROOT, DEM, *s.DIRS] if (d / name).is_file()), DEM / name)


@lru_cache(128)
def surface(k):
    path = existing(k)
    if not path.is_file():
        raise FileNotFoundError(path)
    name = NAME(k)
    if name not in s.DEM:
        s.DEM[name] = s.sha(path)
    z, x, y = k
    offsets = (np.arange(256) + 0.5) / 256
    if path.stat().st_size:
        with Image.open(path) as im:
            raw = s.lidar.dem.decode_gsi(np.asarray(im.convert("RGB")))
    else:
        raw = np.full((256, 256), np.nan)
    return *s.g.c.xy(x + offsets, y + offsets, z), raw


def offline():
    s.configure()
    s.surface = surface
    if not hasattr(s.core.transformer, "cache_info"):
        s.core.transformer = lru_cache(32)(s.core.transformer)
    s.belt.CODES = set(s.read(WORK / "towns.json")) | set(s.CODES)
    s.belt.borders.cache_clear()


def margin(k):
    return s.core.from_metres(s.core.to_metres(s.climate.mesh_cell(k), 32654).buffer(300), 32654)


def screen():
    offline()
    stats = s.read(WORK / "candidates.json")
    table = s.read(WORK / "snow.json")
    result = s.read(WORK / "towns.json")
    station, dist = s.station()
    ranks = []
    sample = {}
    for code, entry in result.items():
        detail = stats.get(code, {})
        stops = Counter(
            "snow_unknown" if table.get(k) is None else "snow" for k in entry["cells"] if k not in detail
        )
        for k, r in detail.items():
            if r["stop"] == "pending":
                if k not in sample:
                    sample[k] = s.span(margin(k), 15)
                dem = r["dem5a"] = sample[k]
                r["stop"] = (
                    "qualified"
                    if (dem["span_m"] or 0) >= 145
                    else ("dem_gap" if dem["missing"] or not dem["pixels"] else "relief")
                )
                if code.startswith("03") and r["stop"] == "qualified":
                    p = s.climate.mesh_cell(k).centroid
                    m = dist[station.query([0.77 * p.x, p.y])[1]]
                    r["morioka_node_m"] = float(m) if np.isfinite(m) else None
            stops[r["stop"]] += 1
        qualified = [r for r in detail.values() if r["stop"] == "qualified"]
        if qualified:
            ranks.append(
                (
                    PREFS.index(code[:2]),
                    min(r.get("morioka_node_m") or np.inf for r in qualified),
                    -max(r["cm"] for r in qualified),
                    code,
                )
            )
        entry.update(stops=dict(stops), cells=len(entry["cells"]), detail=detail)
    print("qualified", [(r[-1], result[r[-1]]["stops"]["qualified"]) for r in sorted(ranks)], flush=True)
    for i, (*_, code) in enumerate(sorted(ranks)):
        result[code]["rank"] = i
    s.write(WORK / "screen.json", result)
    s.write(WORK / "cells-dem.json", s.DEM)
    return result


def tilekeys(r):
    return {
        (x, y)
        for k, v in r["detail"].items()
        if v["stop"] == "qualified"
        for _, x, y in s.keys(s.climate.mesh_cell(k), 14)
    }


def ranges(snapshot):
    keys = set()
    for code, r in sorted(snapshot.items(), key=lambda a: a[1].get("rank", 999)):
        keys.update(tilekeys(r))
    with ThreadPoolExecutor(3) as pool:
        for i, p in enumerate(pool.map(lambda k: mvt(*k), sorted(keys))):
            if i % 50 == 0:
                print(i, len(keys), p, flush=True)


VINTAGE = "AMX 2024-04-18"


@lru_cache(24)
def features(x, y):
    import mapbox_vector_tile
    from snowrecon_outlines import mvt_shape

    data = mvt(x, y).read_bytes()
    if not data:
        return {}
    if data.startswith(b"\x1f\x8b"):
        data = gzip.decompress(data)
    layer = mapbox_vector_tile.decode(data, default_options={"y_coord_down": True}).get("fude")
    if not layer:
        return {}
    if layer["extent"] != 4096:
        raise ValueError((x, y))
    out = {}
    for f in layer["features"]:
        p = f["properties"]
        label = tuple(p.get(k, "") for k in ("地番区域", "地番", "座標系"))
        g = mvt_shape(f["geometry"], 14, x, y)
        if g is None:
            raise ValueError((x, y, f["id"]))
        if not g.is_valid:
            g = g.buffer(0)
        if g.is_empty:
            raise ValueError((x, y, f["id"]))
        key = (f["id"], *label)
        if key in out:
            g = sh.union_all([g, out[key]])
        out[key] = g
    return out


def numbered(key):
    return key[3].startswith("公共座標") and bool(re.fullmatch(r"\d+(?:[-－の]\d+)*", key[2].strip()))


class Parcels:
    """Use stable fude IDs to reunite buffered fragments before measuring.
    Follow crossings out of each tile core until the lot ends."""

    def __init__(self):
        self.used = set()
        self.parts = defaultdict(dict)
        self.whole = {}

    def load(self, k):
        if k in self.used:
            return
        self.used.add(k)
        for key, g in features(*k).items():
            self.parts[key][k] = g

    def finish(self, key):
        if key in self.whole:
            return self.whole[key]
        checked = set()
        while True:
            fresh = set(self.parts[key]) - checked
            if not fresh:
                break
            for xy in sorted(fresh):
                checked.add(xy)
                x, y = xy
                g = self.parts[key][xy]
                left, top = s.g.c.xy(x, y, 14)
                right, bottom = s.g.c.xy(x + 1, y + 1, 14)
                a, b, c, d = g.bounds
                if a <= left:
                    self.load((x - 1, y))
                if b <= bottom:
                    self.load((x, y + 1))
                if c >= right:
                    self.load((x + 1, y))
                if d >= top:
                    self.load((x, y - 1))
        self.whole[key] = sh.union_all([self.parts[key][xy] for xy in sorted(checked)])
        return self.whole[key]


def control():
    edge = s.read(s.EDGE)["card"]
    store = Parcels()
    results = []
    for lot in edge["lots"]:
        old = sh.geometry.shape(lot["geometry"])
        for _, x, y in s.keys(old, 14):
            store.load((x, y))
        (key,) = [
            key
            for key in store.parts
            if numbered(key)
            and key[2] == lot["地番"]
            and lot["所在"] in key[1]
            and any(g.intersects(old) for g in store.parts[key].values())
        ]
        current = store.finish(key)
        project = lambda g: s.core.to_metres(g, 32654)
        a, b = project(old), project(current)
        results.append(
            dict(
                地番=key[2],
                地番区域=key[1],
                fude=key[0],
                amx_m2=b.area,
                moj2026_m2=a.area,
                delta_m2=b.area - a.area,
                symmetric_difference_m2=a.symmetric_difference(b).area,
            )
        )
    if {v["地番"] for v in results} != {"622-2", "622-1"}:
        raise ValueError("Tsukioka control")
    return results, sorted(store.used)


def inventory(code, row):
    store = Parcels()
    for k in sorted(tilekeys(row)):
        store.load(k)
    cells = {k: s.climate.mesh_cell(k) for k, r in row["detail"].items() if r["stop"] == "qualified"}
    mask = sh.union_all(list(cells.values()))
    sh.prepare(mask)
    initial = [
        key for key, parts in store.parts.items() if any(mask.intersects(g) for g in parts.values())
    ]
    for key in initial:
        store.finish(key)
    counts = {}
    direct = set()
    for k, cell in cells.items():
        found = [
            key
            for key in initial
            if store.whole[key].intersects(cell) and store.whole[key].intersection(cell).area > 0
        ]
        here = [key for key in found if key[1].split("_")[0].endswith(row["name"])]
        numbered_keys = [key for key in here if numbered(key)]
        other = Counter(key[1] for key in here if not numbered(key))
        counts[k] = dict(
            numbered=len(numbered_keys),
            other=len(here) - len(numbered_keys),
            other_by_district=dict(other),
            other_share=(len(here) - len(numbered_keys)) / len(here) if here else None,
            outside_district=len(found) - len(here),
            outside_numbered=sum(numbered(key) for key in found) - len(numbered_keys),
            outside_other_by_district=dict(
                Counter(key[1] for key in found if not numbered(key)) - other
            ),
        )
        direct.update(numbered_keys)
    sizes = {key: s.core.to_metres(store.whole[key], 32654).area for key in direct}
    roots = {k for k, v in sizes.items() if v >= 1000}
    visited = set(direct)
    frontier = roots
    # Each loaded whole lot also loaded all surrounding tile cores that it touches.
    for depth in range(2):
        if not frontier:
            break
        tree = sh.STRtree([store.whole[k] for k in frontier])
        linked = {
            k
            for k, parts in store.parts.items()
            if k not in visited
            and any(len(tree.query(g, predicate="intersects")) for g in parts.values())
        }
        for key in sorted(linked):
            store.finish(key)
        visited.update(linked)
        frontier = linked
    keys = sorted(visited)
    data = dict(
        tiles=sorted(store.used),
        counts=counts,
        rows=[[k, store.whole[k].wkb_hex, sizes.get(k)] for k in keys],
    )
    s.write(WORK / (code + ".inventory"), data)
    print(code, len(cells), len(direct), len(roots), len(visited), len(store.used), flush=True)


def census(snapshot):
    print(control(), flush=True)
    for code, row in sorted(snapshot.items(), key=lambda a: a[1].get("rank", 999)):
        if "rank" in row:
            path = WORK / (code + ".inventory")
            if (
                path.exists()
                and "other_share" in next(iter(s.read(path)["counts"].values()))
                and set(s.read(path)["counts"])
                == {k for k, r in row["detail"].items() if r["stop"] == "qualified"}
            ):
                continue
            inventory(code, row)


class ScreenTown(s.Town):
    def __init__(self, code, inv):
        self.code, self.pref = code, code[:2]
        self.labels = [
            {"所在": key[1], "地番": key[2] if numbered(key) else ""} for key, _, _ in inv["rows"]
        ]
        self.gs = (
            sh.from_wkb([w for _, w, _ in inv["rows"]]) if inv["rows"] else np.empty(0, dtype=object)
        )
        self.tree = sh.STRtree(self.gs)
        self.info, self.edges, self.heights = {}, {}, {}

    def height(self, i):
        # AMX screening uses DEM5A only. Missing samples cannot prove a relief failure.
        if i not in self.heights:
            a = s.span(self.gs[i], 15)
            self.heights[i] = (a, None)
        return self.heights[i]


def need5():
    offline()
    more = set()
    for path in sorted(WORK.glob("*.inventory")):
        inv = s.read(path)
        for key, w, size in inv["rows"]:
            g = sh.from_wkb(w)
            more.update(s.keys(g, 15))
    s.write(WORK / "all5.json", sorted(more))
    pending = [k for k in sorted(more) if not existing(k).exists()]
    s.write(WORK / "extra5.json", pending)
    print(len(more), len(pending), flush=True)


def grow(code):
    inv = s.read(WORK / (code + ".inventory"))
    t = ScreenTown(code, inv)
    roots = {}
    attempts = {}
    for i, (key, w, size) in enumerate(inv["rows"]):
        if size is None:
            continue
        rec = roots[i] = dict(area_m2=size)
        if size < 1000:
            rec["stop"] = "under_size"
            continue
        role = t.lot(i)["role"]
        if role != "base":
            rec["stop"] = role
            continue
        around = {i} | t.adj(i)
        rec["span_m"] = t.extent(around)
        incomplete = any(not v["pixels"] or v["missing"] for j in around for v in t.height(j) if v)
        rec["incomplete_5a"] = incomplete
        if not incomplete and (rec["span_m"] or 0) < 145:
            rec["stop"] = "relief_prescreen"
            continue
        rec["stop"] = "grow"
        sets, counts, distances = s.grow(t, i)
        rec.update(
            beam=counts,
            ring2_m=sorted(distances.items()),
            links=[attempts.setdefault(g, len(attempts)) for g in sets],
        )
    print(code, len(roots), Counter(x["stop"] for x in roots.values()), len(attempts), flush=True)
    data = dict(roots=roots, edges=t.edges, info=t.info, heights=t.heights, assemblies=list(attempts))
    s.write(WORK / (code + ".growth"), data)


def growth():
    offline()
    for code in ordered():
        grow(code)


def coverage(g):
    # Restrict sampling to polygon parts. A multi-part lot's bounding box can span a mountain.
    spans = []
    for part in sh.get_parts(g):
        if part.area:
            rec = s.span(part, 17)
            rec["gaps"] = dict(resume.missing_tiles(part)) if rec["missing"] else {}
            if sum(rec["gaps"].values()) != rec["missing"]:
                raise ValueError("Missing-pixel reconciliation")
            rec["area_m2"] = s.core.to_metres(part, 32654).area
            spans.append(rec)
    return spans


def bounds(spans):
    values = [p for p in spans if p["low"] is not None]
    if not values:
        return None
    return max(p["high"] for p in values) - min(p["low"] for p in values)


def measure(t, ids, geom, heights):
    parts = [r for i in ids for r in heights(i)]
    width = bounds(parts)
    gaps = Counter()
    for p in parts:
        gaps.update(p["gaps"])
    if gaps or width is None:
        row = dict(
            first_stop="no_dem", span_m=width, missing=dict(gaps), pixels=sum(p["pixels"] for p in parts)
        )
        if not gaps:
            row.update(
                reason="no_pixel_centres",
                tiles=sorted(
                    {NAME(k) for i in ids if not geom(i).is_empty for k in s.keys(geom(i), 17)}
                ),
            )
        return row
    poly = sh.union_all([geom(i) for i in ids])
    if poly.geom_type == "MultiPolygon":
        connected = [s.span(g, 17)["span_m"] for g in poly.geoms]
        if max((v or 0 for v in connected), default=0) < 145:
            return dict(
                first_stop="disconnected_relief",
                span_m=width,
                connected_m=connected,
                shortfall_m=150 - max((v or 0 for v in connected), default=0),
            )
    if len(s.keys(poly, 17)) > 1000:
        raise ValueError(("large connected assembly", ids))
    r = s.measure(t, ids, poly)
    r["span_m"] = width
    if r["first_stop"] == "provisional_dem":
        r.update(first_stop="no_dem", reason="grid_or_halo", tiles=[NAME(k) for k in s.keys(poly, 17)])
    if "return_m" in r:
        src = s.mosaic(s.lidar.tile_bounds(poly, 17))
        z, dst, mask = s.lidar.resample(poly, *src[:2], 3)
        _, masks = s.g.c.terrain.diagnose(z, mask, 3, "DEM1A")
        angle = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
        steep = mask & (angle > 35)
        r.update(
            steep_pct=100 * int(steep.sum()) / int(mask.sum()),
            run35_m=s.g.c.terrain.steep_runs(z, steep, 3)[0],
        )
        if masks["return"].any():
            r["above30_m2"], r["above30_run_m"] = resume.exposure(z, mask, masks["return"], angle)
        if r.get("tier"):
            base = sh.union_all([geom(i) for i in ids if t.info[i]["role"] == "base"])
            r.update(
                low_on_base=base.covers(sh.Point(r["low"])), base_m2=s.core.to_metres(base, 32654).area
            )
    return r


def nishiwaga():
    offline()
    t, groups = resume.town("03366")
    geom = lru_cache(None)(t.usable)
    spans = lru_cache(None)(lambda i: coverage(geom(i)))
    lots = {i: spans(i) for i in sorted({i for a in groups[11732:] for i in a})}
    first = geom(groups[11732][0])
    a, b = s.core.to_metres(first, 32654).geoms
    print("first", lots[groups[11732][0]], a.distance(b), flush=True)
    rows = []
    for n in range(11732, len(groups)):
        ids = groups[n]
        r = measure(t, ids, geom, spans)
        rows.append([n, ids, r])
        if n % 100 == 0:
            print(n, Counter(r["first_stop"] for _, _, r in rows), flush=True)
    print(Counter(r["first_stop"] for _, _, r in rows), flush=True)
    s.write(WORK / "nishi-results.json", dict(lots=lots, rows=rows, first_gap_m=a.distance(b)))


def ordered():
    return [
        code
        for code, row in sorted(
            s.read(WORK / "screen.json").items(), key=lambda a: a[1].get("rank", 999)
        )
        if "rank" in row
    ]


def restore(code):
    inv = s.read(WORK / (code + ".inventory"))
    d = s.read(WORK / (code + ".growth"))
    t = ScreenTown(code, inv)
    t.info = {int(i): r for i, r in d["info"].items()}
    t.heights = {int(i): r for i, r in d["heights"].items()}
    return t, d


def plan():
    offline()
    shared = set(remaining())
    prior = set(s.read(s.SOURCES)["sha256"]) | set(s.read(resume.SOURCES)["sha256"])

    def fresh(k):
        return NAME(k) not in prior

    used = set()
    all_keys = set()
    for code in ordered():
        t, d = restore(code)
        geom = lru_cache(None)(t.usable)
        rows = []
        for ids in d["assemblies"]:
            vals = [t.height(i)[0] for i in ids]
            width = bounds(vals)
            if width is not None and width < 145 and all(p["pixels"] and not p["missing"] for p in vals):
                rows.append(dict(first_stop="relief_prescreen", span_m=width, shortfall_m=150 - width))
                continue
            keys = set(s.keys(sh.union_all([geom(i) for i in ids]), 17))
            new = {k for k in keys - shared - used if fresh(k)}
            if len(used) + len(new) > 6000:
                rows.append(dict(first_stop="deferred_budget", additional=len(new), used=len(used)))
                continue
            used.update(new)
            all_keys.update(keys)
            rows.append(None)
        print(code, len(rows), rows.count(None), len(used), flush=True)
        s.write(WORK / (code + ".plan"), rows)
    s.write(WORK / "extra17.json", sorted(used))
    s.write(WORK / "all17.json", sorted(all_keys))


def attempts(code):
    """Only the screen ledger receives these values. There is no card exporter."""
    s.snow = lru_cache(None)(s.snow)
    s.KNOWN.update({f"G02-22_{k}-jgd_GML.zip": h for k, h in EXTRA.items()})
    s.DIRS.append(WORK)
    t, d = restore(code)
    geom = lru_cache(None)(t.usable)
    heights = lru_cache(None)(lambda i: coverage(geom(i)))
    rows = s.read(WORK / (code + ".plan"))
    for n, ids in enumerate(d["assemblies"]):
        if n % 1000 == 0:
            print(code, n, Counter(r["first_stop"] for r in rows[:n]), flush=True)
        if rows[n] is not None:
            continue
        r = measure(t, ids, geom, heights)
        if r.get("tier"):
            r["tier"] = "amx_screen_" + r["tier"]
            r["first_stop"] = "needs_moj2026"
        rows[n] = r
    print(code, Counter(r["first_stop"] for r in rows), flush=True)
    s.write(WORK / (code + ".measured"), rows)


def buildings():
    import osmium

    path = s.ROOT / "tohoku.pbf"
    if s.sha(path) != s.read(s.SOURCES)["sha256"][path.name]:
        raise ValueError(path)
    boxes = []
    for code in ordered():
        inv = s.read(WORK / (code + ".inventory"))
        boxes.extend(sh.from_wkb(w).envelope for _, w, _ in inv["rows"])
    t, groups = resume.town("03366")
    boxes.extend(t.gs[i].envelope for i in {i for group in groups[11732:] for i in group})
    tree = sh.STRtree(boxes)
    fac = osmium.geom.WKBFactory()
    layers = {"building": [], "residential": []}
    stream = (
        osmium.FileProcessor(path)
        .with_locations()
        .with_areas()
        .with_filter(osmium.filter.KeyFilter("building", "landuse"))
    )
    for f in stream:
        if f.tags.get("building") not in (None, "no"):
            kind = "building"
        elif f.tags.get("landuse") == "residential":
            kind = "residential"
        else:
            continue
        if f.is_area():
            geom = sh.make_valid(sh.from_wkb(fac.create_multipolygon(f)))
        elif f.is_node() and kind == "building":
            geom = sh.Point(f.location.lon, f.location.lat)
        else:
            continue
        if len(tree.query(geom, predicate="intersects")):
            layers[kind].append(geom.wkb_hex)
    s.write(WORK / "buildings.json", layers)


@lru_cache(None)
def built_layers():
    return {
        k: sh.STRtree(sh.from_wkb(v) if v else []) for k, v in s.read(WORK / "buildings.json").items()
    }


def built(poly):
    layers = built_layers()
    tree = layers["building"]
    count = sum(
        b.area == 0 or b.intersection(poly).area > 0
        for b in tree.geometries[tree.query(poly, predicate="intersects")]
    )
    residential = (
        s.core.to_metres(s.overlap(poly, layers["residential"]), 32654).area
        if len(layers["residential"].query(poly))
        else 0.0
    )
    return dict(
        buildings=count,
        residential_m2=residential,
        subdivision="mapped residential with buildings" if count and residential else "unknown",
        assessed_value="unknown",
    )


LOG = "scripts/snowrecon_honshu_nishiwaga_tiles.json"
OUT = "docs/snowrecon_honshu_amx.json"
PINS = "scripts/snowrecon_honshu_amx_sources.json"


def apply_nishi(data):
    """Replay the pinned continuation without altering the old beam or its order."""
    log = s.read(LOG)
    result = log["result"]
    town = data["towns"]["03366"]
    summary = data["resume"]["towns"]["03366"]
    if any(row.get("tier") for _, _, row in result["rows"]):
        raise ValueError("New site requires consolidation")
    if [i for i, _, _ in result["rows"]] != list(range(11732, 12520)):
        raise ValueError("indices")
    lookup = {tuple(a): i for i, a in enumerate(town["tile_sets"])}
    for i, ids, row in result["rows"]:
        assembly = town["assemblies"][i]
        if assembly[1] != ids or assembly[2] not in ("deferred_budget", row["first_stop"]):
            raise ValueError(i)
        extra = dict(row)
        if row["first_stop"] == "no_dem":
            names = tuple(sorted(row.get("missing") or row.get("tiles", [])))
            if not names:
                raise ValueError(i)
            if names not in lookup:
                lookup[names] = len(lookup)
                town["tile_sets"].append(list(names))
            extra["tiles"] = lookup[names]
        evidence = [extra.get(k) for k in s.ROW_FIELDS]
        while evidence and evidence[-1] is None:
            evidence.pop()
        assembly[2:] = [row["first_stop"], evidence]
    for root in town["roots"]:
        if root[5] == "deferred_budget":
            root[5] = "grow"
    for cell in town["cells"].values():
        if "deferred_roots" in cell:
            cell["deferred_roots"] = []
    town["budget_stop"] = None
    town["funnel"].update(
        stops=Counter(a[2] for a in town["assemblies"]), prescreen=Counter(a[5] for a in town["roots"])
    )
    summary.update(
        after=0,
        next_index=None,
        stops=log["stops"],
        continuation_tiles=len(log["sha256"]),
        town_tile_count=log["town_tile_count"],
        dem1a_span_m=result["rows"][0][2]["span_m"],
        dem1a=result["lots"][str(result["rows"][0][1][0])],
        part_gap_m=result["first_gap_m"],
    )
    if any(w["deferred"].get("03366") for w in data["crossref"].values()):
        data["crossref"] = resume.crossref(data["towns"])


def verify_prior(hashes):
    for path in [s.SOURCES, resume.SOURCES]:
        for name, digest in s.read(path)["sha256"].items():
            if name in hashes and hashes[name] != digest:
                raise ValueError(("changed shared tile", name))


def nishi_manifest():
    union = remaining()
    data = s.read(LOG)
    prior = data.get("prior", data)
    result = s.read(WORK / "nishi-results.json")
    original = set(map(tuple, s.read(s.ROOT / "03366.results")["tiles"]))
    if len(union.keys() - original) != prior["additional"]:
        raise ValueError("Nishiwaga original tile set changed")
    hashes = {NAME(k): s.sha(existing(k)) for k in union}
    verify_prior(hashes)
    if len(hashes) != prior["total"]:
        raise ValueError("incomplete Nishiwaga manifest")
    stops = Counter(r["first_stop"] for _, _, r in result["rows"])
    df = [list(map(int, line.split()[:2])) for line in (WORK / "df.log").read_text().splitlines()]
    if any("tier" in r for _, _, r in result["rows"]):
        raise ValueError("Retain all tiles for consolidation")
    private = [DEM / name for name in hashes if (DEM / name).is_file()]
    if len(private) != prior["additional"]:
        raise ValueError("unexpected private tile count")
    s.write(
        Path(LOG),
        dict(
            prior=prior,
            town_tile_count=len(original | union.keys()),
            sha256=hashes,
            stops=stops,
            result=result,
            df_kib=df,
            remaining=0,
            cleanup=dict(files=len(private), bytes=sum(p.stat().st_size for p in private)),
        ),
    )


def update_sweep():
    import snowrecon_honshu_cardlots as cards
    import snowrecon_honshu_nishiwaga as actions

    data = s.read(s.OUT)
    data.pop("_inputs")
    apply_nishi(data)
    s.check(data)
    s.write(Path(s.OUT), s.inputs.stamped(s.OUT, data))
    del data
    card = s.read(cards.OUT)
    card.pop("_inputs")
    card["nishiwaga"] = cards.completed(card["nishiwaga"])
    cards.check(card)
    s.write(Path(cards.OUT), s.inputs.stamped(cards.OUT, card))
    packet = actions.build(s.read(actions.OUT)["screen"])
    Path(actions.OUT).write_text(
        json.dumps(s.inputs.stamped(actions.OUT, packet), ensure_ascii=False, sort_keys=True, indent=2)
        + "\n"
    )
    actions.check()


def queue(towns):
    priorities = []
    for code, town in towns.items():
        if "rank" not in town:
            continue
        scores = []
        for i, (_, row) in enumerate(town["assemblies"]):
            if "tier" in row:
                scores.append((0 if row["tier"] == "amx_screen_pass" else 1, -row["median_m"], i))
        if scores:
            best = min(scores)
            priorities.append(
                (
                    best[:2],
                    town["rank"],
                    dict(code=code, needs_moj2026=town["needs_moj2026"], best=best[-1]),
                )
            )
    return [q[2] for q in sorted(priorities)]


@lru_cache(None)
def archive(code):
    source = s.c.archives().get(code)
    return dict(code=code, office=Path(source["url"]).name.split("-")[1] if source else "unknown")


def town_report(code, town):
    inv = s.read(WORK / (code + ".inventory"))
    t, d = restore(code)
    attempts = s.read(WORK / (code + ".measured"))
    if len(d["assemblies"]) != len(attempts):
        raise ValueError(code)
    rows = []
    for i, (key, w, size) in enumerate(inv["rows"]):
        g = t.gs[i]
        area = size if size is not None else s.core.to_metres(g, 32654).area
        label = key[2] if numbered(key) else None
        rows.append([key[0], key[1], label, area, built(g)])
    needed = archive(code)
    deferred = []
    for i, root in d["roots"].items():
        if any(attempts[j]["first_stop"] == "deferred_budget" for j in root.get("links", [])):
            deferred.append(int(i))
    for index, (ids, r) in enumerate(zip(d["assemblies"], attempts)):
        if r["first_stop"] == "no_dem":
            r["triage"] = f"snowrecon_honshu_dem5a.json#/towns/{code}/{index}"
        if "relief_m" in r and 145 <= r["relief_m"] < 150:
            r["relief_shortfall_m"] = 150 - r["relief_m"]
        if r.get("tier") and any(rows[i][-1]["subdivision"] != "unknown" for i in ids):
            # A development flag is a stop for this screen. It cannot prove legal control.
            del r["tier"]
            r["first_stop"] = "mapped_development"
        if r.get("tier"):
            r.update(
                vintage=VINTAGE,
                needs_moj2026=needed,
                lots=[dict(地番区域=rows[i][1], 地番=rows[i][2], area_m2=rows[i][3]) for i in ids],
            )
    for k, counts in inv["counts"].items():
        town["detail"][k]["lots"] = counts
    town.update(
        vintage=VINTAGE,
        needs_moj2026=needed,
        lot_table=rows,
        roots=d["roots"],
        edges=d["edges"],
        lot_checks=d["info"],
        assemblies=list(zip(d["assemblies"], attempts)),
        deferred_budget=sorted(deferred),
        funnel=dict(
            roots=Counter(r["stop"] for r in d["roots"].values()),
            attempts=Counter(r.get("tier", r["first_stop"]) for r in attempts),
        ),
    )
    return inv["tiles"]


def report():
    offline()
    sites, used = control()
    towns = s.read(WORK / "screen.json")
    # Retain the exact snow value (or missing observation) for rejected cells too.
    snow = s.read(WORK / "snow.json")
    for code, record in s.read(WORK / "towns.json").items():
        detail = towns[code]["detail"]
        for k in record["cells"]:
            if k not in detail:
                cm = snow.get(k)
                detail[k] = dict(cm=cm, stop="snow_unknown" if cm is None else "snow")
    tiles = set(used)
    for code in ordered():
        tiles.update(map(tuple, town_report(code, towns[code])))
    data = dict(
        vintage=VINTAGE,
        control=sites,
        towns=towns,
        queue=queue(towns),
        lot_columns=["fude", "地番区域", "地番", "area_m2", "built"],
    )
    return data, tiles


def mesh_pins():
    pins = s.read(s.SOURCES)["sha256"]
    hashes = {
        n: h
        for n, h in pins.items()
        if n.startswith(("N03-", "G02-", "A10-", "A11-", "A12-", "A13-", "A15-", "W01-", "W09-"))
        or n.endswith(".gis")
        or n in ("ski.json", "tohoku.pbf", "tohoku.roads", "station.npz")
    }
    for k in {k[:4] for k in s.read(WORK / "snow.json")}:
        name = f"G02-22_{k}-jgd_GML.zip"
        hashes[name] = (
            EXTRA.get(k) or s.KNOWN.get(name) or s.read("scripts/snowrecon_g02_22.json")["sha256"][k]
        )
        old = name.replace("G02-22", "G02-12")
        if (s.ROOT / old).is_file() and old in s.KNOWN:
            hashes[old] = s.KNOWN[old]
    for name, pin in hashes.items():
        if s.sha(s.ROOT / name) != pin:
            raise ValueError(name)
    return hashes


def stage_hashes():
    names = ["towns.json", "snow.json", "screen.json", "buildings.json", "all5.json", "all17.json"]
    names.extend(
        f"{code}.{stage}" for code in ordered() for stage in ("inventory", "growth", "plan", "measured")
    )
    return {name: s.sha(WORK / name) for name in names}


def source_record(tiles):
    names = s.read(WORK / "cells-dem.json")
    keys = set(map(tuple, s.read(WORK / "all5.json"))) | set(map(tuple, s.read(WORK / "all17.json")))
    names.update({NAME(k): s.sha(existing(k)) for k in keys})
    new = s.read(WORK / "extra17.json")
    if len(new) > 6000 or any(NAME(k) not in names for k in new):
        raise ValueError("DEM1A budget mismatch")
    return dict(
        source=s.inputs.PARCEL_SOURCES["amx2024"],
        pinned=mesh_pins(),
        checkpoints=stage_hashes(),
        dem=names,
        new_dem1a=[NAME(k) for k in new],
        amx={f"14/{x}/{y}": s.sha(mvt(x, y)) for x, y in sorted(tiles)},
        ckan=s.read(WORK / "ckan.json") if (WORK / "ckan.json").exists() else s.read(PINS)["ckan"],
    )


def check(data):
    def require(condition):
        if not condition:
            raise ValueError("AMX screen evidence changed")

    require(
        set(data) == {"vintage", "control", "towns", "queue", "lot_columns"}
        and data["vintage"] == VINTAGE
    )
    require(data["lot_columns"] == ["fude", "地番区域", "地番", "area_m2", "built"])
    require(len(data["control"]) == 2 and {c["地番"] for c in data["control"]} == {"622-2", "622-1"})
    for c in data["control"]:
        require(
            set(c)
            == {
                "地番",
                "地番区域",
                "fude",
                "amx_m2",
                "moj2026_m2",
                "delta_m2",
                "symmetric_difference_m2",
            }
        )
        require(c["delta_m2"] == c["amx_m2"] - c["moj2026_m2"])
    towns = data["towns"]
    require(len(towns) == 102 and not set(towns) & set(s.CODES))
    require(all(set(q) == {"code", "needs_moj2026", "best"} for q in data["queue"]))
    ranks = []
    for code, t in towns.items():
        fields = {"name", "cells", "stops", "detail"}
        require(code[:2] in PREFS and len(code) == 5 and code.isdigit())
        require(
            set(t["stops"])
            <= {"snow", "snow_unknown", "road", "national", "dem_gap", "relief", "qualified"}
        )
        require(t["cells"] == sum(t["stops"].values()))
        require(Counter(v["stop"] for v in t["detail"].values()) == t["stops"])
        for k, v in t["detail"].items():
            require(set(v) <= {"cm", "stop", "road_m", "lots", "dem5a", "morioka_node_m"})
            require(k.isdigit() and len(k) == 8)
            if v["stop"] == "snow":
                require(v["cm"] < 161.3)
            if v["stop"] == "snow_unknown":
                require(v["cm"] is None)
            if "dem5a" in v:
                require(set(v["dem5a"]) == {"low", "high", "span_m", "missing", "pixels"})
            if v["stop"] == "qualified":
                a = v["lots"]
                require(
                    set(a)
                    == {
                        "numbered",
                        "other",
                        "other_by_district",
                        "other_share",
                        "outside_district",
                        "outside_numbered",
                        "outside_other_by_district",
                    }
                )
                n = a["numbered"] + a["other"]
                require(a["other_share"] == (a["other"] / n if n else None))
                require(
                    all(
                        isinstance(x, int) and x > 0
                        for k in ("other_by_district", "outside_other_by_district")
                        for x in a[k].values()
                    )
                )
                require(
                    a["other"] == sum(a["other_by_district"].values())
                    and a["outside_district"]
                    == a["outside_numbered"] + sum(a["outside_other_by_district"].values())
                )
                require(v["dem5a"]["span_m"] >= 145 and v["cm"] >= 161.3 and v["road_m"] <= 1000)
        if not t["stops"].get("qualified"):
            require(set(t) == fields)
            continue
        require(
            set(t)
            == fields
            | {
                "rank",
                "vintage",
                "needs_moj2026",
                "lot_table",
                "roots",
                "edges",
                "lot_checks",
                "assemblies",
                "deferred_budget",
                "funnel",
            }
        )
        ranks.append(t["rank"])
        require(t["vintage"] == VINTAGE and t["needs_moj2026"] == archive(code))
        lots = t["lot_table"]
        for fude, area, number, size, b in lots:
            require(
                set(b) == {"buildings", "residential_m2", "subdivision", "assessed_value"}
                and b["assessed_value"] == "unknown"
            )
            require(size > 0 and (number is None or re.fullmatch(r"\d+(?:[-－の]\d+)*", number.strip())))
        require(set(t["funnel"]) == {"roots", "attempts"})
        for i, lot in t["lot_checks"].items():
            require(
                lot["role"]
                in {
                    "base",
                    "ski_through",
                    "unnumbered",
                    "A12",
                    "resort_land",
                    "land",
                    "contract_10m",
                    "national_depth",
                    "boundary_unknown",
                }
            )
            require(
                i.isdigit()
                and set(lot)
                <= {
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
                }
            )
            require(lot["area"] == lots[int(i)][3])
        for i, edges in t["edges"].items():
            require(
                i.isdigit()
                and all(j.isdigit() and 0 <= int(j) < len(lots) and v >= 0 for j, v in edges.items())
            )
        links = set()
        deferred = []
        for i, r in t["roots"].items():
            require(set(r) <= {"area_m2", "stop", "span_m", "incomplete_5a", "links", "beam", "ring2_m"})
            require(r["area_m2"] == lots[int(i)][3])
            if r["stop"] not in ("under_size", "relief_prescreen", "grow"):
                require(r["stop"] == t["lot_checks"][i]["role"])
            if r["stop"] == "grow":
                require(r["links"] and len(r["beam"]) <= 4)
            if r["stop"] == "relief_prescreen":
                require(not r["incomplete_5a"] and r["span_m"] < 145)
            if r["stop"] == "under_size":
                require(r["area_m2"] < 1000)
            require(all(kept == min(16, total) for total, kept in r.get("beam", [])))
            for n in r.get("links", []):
                require(int(i) in t["assemblies"][n][0])
                links.add(n)
            if any(t["assemblies"][n][1]["first_stop"] == "deferred_budget" for n in r.get("links", [])):
                deferred.append(int(i))
        require(links == set(range(len(t["assemblies"]))) and sorted(deferred) == t["deferred_budget"])
        require(
            t["funnel"]
            == dict(
                roots=Counter(r["stop"] for r in t["roots"].values()),
                attempts=Counter(r.get("tier", r["first_stop"]) for _, r in t["assemblies"]),
            )
        )
        for index, (ids, r) in enumerate(t["assemblies"]):
            require(1 <= len(ids) == len(set(ids)) <= 5 and all(lots[i][2] for i in ids))
            require(
                set(r)
                <= set(s.ROW_FIELDS)
                | {
                    "first_stop",
                    "triage",
                    "additional",
                    "used",
                    "relief_shortfall_m",
                    "connected_m",
                    "reason",
                    "missing",
                    "pixels",
                    "steep_pct",
                    "run35_m",
                    "above30_m2",
                    "above30_run_m",
                    "low_on_base",
                    "base_m2",
                    "tier",
                    "warning",
                    "tbar",
                    "return_avoids",
                    "cat_terrain_only",
                    "vintage",
                    "needs_moj2026",
                    "lots",
                }
                | {f"snow_g02_{e}_{k}" for e in ("12", "22") for k in ("v1", "v2", "cm")}
            )
            require(all(t["lot_checks"][str(i)]["role"] in ("base", "ski_through") for i in ids))
            require(
                all(
                    re.fullmatch(r"17/\d+/\d+", tile) and n > 0
                    for tile, n in r.get("missing", {}).items()
                )
            )
            if "tbar" in r:
                require(
                    set(r["tbar"])
                    <= {
                        "fits",
                        "reason",
                        "max_span_m",
                        "length_m",
                        "gain_m",
                        "mean_deg",
                        "pitch_deg",
                        "cross_deg",
                    }
                )
            if r.get("cat_terrain_only"):
                require(
                    set(r["cat_terrain_only"])
                    == {"km", "vertical_m", "round_trip_m_per_km", "max_deg", "outside_m"}
                )
            if "relief_m" in r and 145 <= r["relief_m"] < 150:
                require(r["relief_shortfall_m"] == 150 - r["relief_m"])
            if "median_m" in r:
                tier, misses = s.rules.vertical(r["relief_m"], r["median_m"], r["p25_m"])
                require(r["misses"] == misses)
                if "tier" in r:
                    require(r["tier"] == "amx_screen_" + tier)
            require(("triage" in r) == (r["first_stop"] == "no_dem"))
            if r["first_stop"] == "no_dem":
                require(r["triage"] == f"snowrecon_honshu_dem5a.json#/towns/{code}/{index}")
                require(bool(r.get("missing") or r.get("tiles")))
            if r["first_stop"] == "deferred_budget":
                require(r["used"] <= 6000 < r["used"] + r["additional"])
            if r["first_stop"] == "return_bound":
                require(len(r["grid_m"]) == 5 and max(r["grid_m"]) == r["p25_upper_m"] < 135)
            require(
                r["first_stop"]
                in {
                    "mapped_development",
                    "needs_moj2026",
                    "deferred_budget",
                    "no_dem",
                    "relief_prescreen",
                    "disconnected_relief",
                    "low_outside_base",
                    "relief",
                    "road",
                    "snow_fail_g02_22",
                    "snow_unverified_g02_22",
                    "return_bound",
                    "return",
                    "steep",
                }
            )
            require(("tier" in r) == (r["first_stop"] == "needs_moj2026"))
            if "tier" in r:
                require(r["tier"] in ("amx_screen_pass", "amx_screen_discretion") and r["low_on_base"])
                require("median_m" in r and r["road_m"] <= 1000 and r["snow_g02_22_v2"] == "pass")
                require(all(not s.rules.resort_land(t["lot_checks"][str(i)]["resort"]) for i in ids))
                require(all(lots[i][-1]["subdivision"] == "unknown" for i in ids))
                require(r["vintage"] == VINTAGE and r["needs_moj2026"] == t["needs_moj2026"])
                require(
                    r["lots"]
                    == [dict(地番区域=lots[i][1], 地番=lots[i][2], area_m2=lots[i][3]) for i in ids]
                )
    require(sorted(ranks) == list(range(len(ranks))))
    require(data["queue"] == queue(towns))


def verify(include_nishi=False):
    """Verify the range cache and terrain against the committed source hashes."""
    offline()
    pins = s.read(PINS)
    if pins["source"] != s.inputs.PARCEL_SOURCES["amx2024"] or pins["pinned"] != mesh_pins():
        raise ValueError("source drift")
    if pins["checkpoints"] != stage_hashes():
        raise ValueError("changed AMX checkpoint")
    for tile, pin in pins["amx"].items():
        z, x, y = map(int, tile.split("/"))
        if z != 14 or s.sha(mvt(x, y)) != pin:
            raise ValueError(tile)
    expected = dict(pins["dem"])
    verify_prior(expected)
    if include_nishi:
        ledger = s.read(LOG)
        if ledger["result"] != s.read(WORK / "nishi-results.json"):
            raise ValueError("Nishiwaga result drift")
        expected.update(ledger["sha256"])
    for name, pin in expected.items():
        key = tuple(map(int, Path(name).stem.split("-")[-3:]))
        if NAME(key) != name or s.sha(existing(key)) != pin:
            raise ValueError(name)
    print("verified", len(pins["amx"]), "AMX", len(expected), "DEM")


def cleanup():
    """Remove only our own newly downloaded Nishiwaga DEM1A files after verification."""
    recorded = s.read(LOG)
    verify(True)
    if any("tier" in row for _, _, row in recorded["result"]["rows"]):
        raise ValueError("retain site")
    private = [DEM / k for k in recorded["sha256"] if (DEM / k).exists()]
    keep = set(s.read(PINS)["dem"])
    if any(
        p.is_symlink() or p.name in keep or p.parent != DEM or not p.name.startswith("dem1a_png-17-")
        for p in private
    ):
        raise ValueError("shared")
    if dict(files=len(private), bytes=sum(p.stat().st_size for p in private)) != recorded["cleanup"]:
        raise ValueError("cleanup scope changed")
    for p in private:
        p.unlink()
    print(recorded["cleanup"], "free KiB", disk())


def publish():
    data, tiles = report()
    check(data)
    pins = source_record(tiles)
    if Path(PINS).exists() and s.read(PINS) != pins:
        raise ValueError("AMX source drift")
    s.write(Path(PINS), pins)
    verify()
    s.write(Path(OUT), s.inputs.stamped(OUT, data))
    print("queue", data["queue"])


def main():
    global ALLOW_RANGES
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage",
        choices=[
            "towns",
            "screen",
            "census",
            "buildings",
            "grow",
            "plan",
            "measure",
            "publish",
            "queue",
            "check",
            "verify",
            "cleanup",
        ],
    )
    parser.add_argument(
        "--fetch", action="store_true", help="permit missing AMX ranges or GSI XYZ tiles"
    )
    parser.add_argument("--town")
    args = parser.parse_args()
    stage = args.stage
    if stage == "towns":
        towns()
        candidates()
    elif stage == "screen":
        if args.fetch:
            fetch(s.read(WORK / "need5.json"), False)
        screen()
    elif stage == "census":
        ALLOW_RANGES = args.fetch
        control()
        snapshot = s.read(WORK / "screen.json")
        ranges(snapshot)
        census(snapshot)
        need5()
        if args.fetch:
            fetch(s.read(WORK / "extra5.json"), False)
    elif stage == "buildings":
        offline()
        buildings()
    elif stage == "grow":
        growth()
    elif stage == "plan":
        plan()
        if args.fetch:
            fetch(s.read(WORK / "extra17.json"), False)
    elif stage == "measure":
        offline()
        for code in ordered():
            if not args.town or args.town == code:
                attempts(code)
    elif stage == "publish":
        publish()
    elif stage == "queue":
        print(queue(s.inputs.cached_payload(OUT)["towns"]))
    elif stage == "check":
        check(s.inputs.cached_payload(OUT))
    elif stage == "verify":
        verify()
    elif stage == "cleanup":
        cleanup()


if __name__ == "__main__":
    main()
