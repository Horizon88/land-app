"""Nevada terrain screen. R2 is diagnostic only and never changes the active grade."""

import os, sys, json, math, shutil, hashlib, re
from pathlib import Path
from collections import Counter, defaultdict
from functools import lru_cache
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import fiona, requests, rasterio
from rasterio.features import geometry_mask
from rasterio.warp import reproject, Resampling
from affine import Affine
import numpy as np
from scipy import ndimage as nd
import shapely as sh
from shapely.ops import transform
import snowrecon_nv_sweep as nv
import snowrecon_nevada as v
import snowrecon_us_gates as us
import snowrecon_bitterroot as br
from snowrecon_id_sweep import configured
import snowrecon_ak_kenai as ak
from rasterio.features import geometry_window
from snowrecon_terrain import diagnose, segment_return
import snowrecon_inholdings as west

from snowrecon_inputs import stamped

ROOT = Path(__file__).resolve().parents[1]
WORK = Path(os.environ.get("NV_SHADOW_WORK", "/private/tmp/nvshadowD"))
OUT = ROOT / "data/snowrecon_us_nv_shadow.json"
META = ROOT / "data/nv_shadow"
BASE = nv.OUT / "fits.json"
REFIT = ROOT / "data/snowrecon_us_awdb_refit.json"
FIELDS = "APN,Acres,County,PIN"
RANGES = ["Toiyabe", "Toquima", "Monitor", "Santa Rosa", "East Humboldt", "Jarbidge"]
LIMIT = 1536 * 1024**2


def read(p):
    return json.loads(p.read_bytes())


def save(p, x):
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(json.dumps(x, allow_nan=False, separators=(",", ":")) + "\n")


def guard(extra=0):
    used = sum(p.stat().st_size for p in WORK.iterdir() if p.is_file())
    free = min(shutil.disk_usage(p).free for p in (WORK, ROOT))
    if used + extra > LIMIT or free - extra < 5 * 2**30:
        raise SystemExit("Disk guard")
    f = WORK / "disk"
    d = read(f) if f.exists() else dict(before=free, peak=0)
    save(f, dict(d, peak=max(d["peak"], used), after=free))
    return used


@lru_cache(None)
def windows():
    return {
        name: sh.union_all([sh.box(*box) for key, (_, box) in v.WINDOWS.items() if key.startswith(name)])
        for name in RANGES
    }


def grid():
    for r in read(BASE)["rows"]:
        box = sh.box(*nv.sweep.bounds(r))
        names = [name for name, p in windows().items() if box.intersection(p).area > 0]
        if names and r["intersects"]:
            yield dict(r, ranges=names)


def refit():
    if not REFIT.exists():
        return {}
    data = read(REFIT)
    if not data["accepted"]:
        return {}
    if data["rule"] != "R0" or data["D_star"] != us.D_STAR or data["radius_km"] != us.CFG["radius_km"]:
        raise ValueError("Refit drift")
    return data


def partition(rows, update):
    after = {r["cell"]: r["after"] for r in update.get("nevada", {}).get("cells", [])}
    return [r for r in rows if (after[r["cell"]] if update else r)["floor_m"] is None]


def selected():
    return partition(grid(), refit())


def fits():
    # R1 only. Interpolate the centres of #162's range windows by latitude.
    # This proxy has no influence on R0 or R2.
    crests = {}
    for name in RANGES:
        pts = sorted(
            [
                [(b[1] + b[3]) / 2, (b[0] + b[2]) / 2]
                for k, (_, b) in v.WINDOWS.items()
                if k.startswith(name)
            ]
        )
        crests[name] = dict(axis=0, line=pts)
    cfg = dict(us.CFG, diagnostics=dict(us.CFG["diagnostics"], crests=crests))
    data = refit()
    extra = {s["id"]: s for s in data.get("stations", []) if s["metric"]}

    def inventory():
        return {
            **us.inventory(),
            **{k: (None, s["elev_m"], (s["lat"], s["lon"])) for k, s in extra.items()},
        }

    def annual(k):
        return extra[k]["metric"] if k in extra else us.annual(k)

    floor = configured(us.floor, inventory=inventory, annual=annual)
    ladder = configured(us.station_ladder, CFG=cfg, inventory=inventory, annual=annual, floor=floor)
    result = []
    for r in selected():
        for name in r["ranges"]:
            d = ladder(r["lat"], r["lon"], "NV", name)
            if d["R0"]["floor_m"] is not None:
                raise ValueError("R0 drift")
            fits = {
                k: dict(
                    n=f["n"],
                    r2=f["r2"],
                    floor_m=f["floor_m"],
                    se_m=f["se_m"],
                    stations=[s["id"] for s in f["stations"]],
                    shadow_only=k != "R0",
                )
                for k, f in d.items()
            }
            result.append(dict(cell=r["cell"], lat=r["lat"], lon=r["lon"], range=name, **fits))
            print(name, r["cell"], fits["R2"]["floor_m"], flush=True)
    save(
        WORK / "fits",
        dict(
            rows=result,
            r1_proxy=crests,
            refit_sha256=us.file_digest(REFIT) if data else None,
            base_sha256=us.file_digest(BASE),
        ),
    )


@lru_cache(None)
def roads():
    polygons = [sh.box(*nv.sweep.bounds(r)).buffer(0.05) for r in selected()]
    with fiona.open("zip://" + str(nv.mt.CACHE / "tl_2025_us_county.zip")) as ds:
        codes = [
            f.properties["GEOID"]
            for f in ds
            if f.properties["STATEFP"] == "32"
            and any(sh.geometry.shape(f.geometry).intersects(p) for p in polygons)
        ]
    lines = []
    info = {}
    for c in codes:
        file = f"tl_2025_{c}_roads.zip"
        path = nv.mt.CACHE / file
        url = nv.swan.TIGER + "ROADS/" + file
        if not path.exists():
            path = WORK / file
            if not path.exists():
                guard(10000000)
                response = requests.get(url, timeout=90)
                response.raise_for_status()
                path.write_bytes(response.content)
        info[file] = us.file_digest(path)
        with fiona.open("zip://" + str(path)) as ds:
            lines.extend(
                transform(br.forward, sh.geometry.shape(f.geometry))
                for f in ds
                if f.properties["MTFCC"] in ("S1100", "S1200", "S1400")
            )
    save(WORK / "roads", info)
    return sh.STRtree(lines)


def layout(r):
    box = transform(br.forward, sh.box(*nv.sweep.bounds(r)))
    x, y, X, Y = box.bounds
    x, y, X, Y = (
        math.floor(x / 10) - 200,
        math.floor(y / 10) - 200,
        math.ceil(X / 10) + 200,
        math.ceil(Y / 10) + 200,
    )
    return (Y - y, X - x), Affine(10, 0, 10 * x, 0, -10, 10 * Y), box


def tiles():
    batches = defaultdict(list)
    for r in selected():
        (h, w), t, _ = layout(r)
        x, y, X, Y = transform(br.inverse, sh.box(*(t * (0, h)), *(t * (w, 0)))).bounds
        for i in range(math.floor(x), math.ceil(X)):
            for j in range(math.floor(y), math.ceil(Y)):
                batches[f"n{j+1}w{-i}"].append(r)
    return batches


def near(r):
    shape, t, box = layout(r)
    tree = roads()
    lines = tree.geometries[tree.query(box.buffer(5200))]
    if not len(lines):
        return np.zeros(shape, bool)
    return geometry_mask(sh.buffer(lines, 1000, quad_segs=24), shape, t, invert=True)


def terrain():
    log = WORK / "tiles"
    done = read(log) if log.exists() else {}
    for key, batch in sorted(tiles().items()):
        if key in done:
            continue
        print(key, [r["cell"] for r in batch], guard(), flush=True)

        def budget():
            return guard() + 2 * 2**30 - LIMIT

        with patch.multiple(nv, WORK=WORK, budget=budget):
            try:
                with nv.staged_tile(key) as (path, source), rasterio.open(path) as src:
                    guard(80000000)
                    digest = us.file_digest(path)
                    for r in batch:
                        shape, t, box = layout(r)
                        target = WORK / f"z{r['cell']}.npz"
                        guard(80000000)
                        if target.exists():
                            with np.load(target) as a:
                                z = a["z"]
                        else:
                            z = np.full(shape, np.nan, "f4")
                        reproject(
                            rasterio.band(src, 1),
                            z,
                            dst_crs=br.UTM,
                            dst_transform=t,
                            init_dest_nodata=False,
                            resampling=Resampling.bilinear,
                        )
                        np.savez_compressed(target, z=z)
                    done[key] = dict(source=source, sha256=digest)
            except (requests.RequestException, rasterio.errors.RasterioIOError) as exc:
                print("Use ImageServer for missing coverage", key, type(exc).__name__, flush=True)
                done[key] = dict(error=type(exc).__name__)
        save(log, done)


@lru_cache(None)
def exclusions():
    # Reproject the pinned NV fee and AIANNH layers into Nevada's UTM zone.
    with patch.multiple(nv.mt, project=br.forward, CRS=br.UTM):
        public, _, tribes = nv.exclusions()
    return public, tribes


def image_gap(z, t, r):
    # Never silently convert a missing source into a negative terrain result.
    h, w = z.shape
    digests = []
    for row in range(0, h, 1400):
        for col in range(0, w, 1400):
            a = z[row : row + 1400, col : col + 1400]
            if np.isfinite(a).all():
                continue
            m, n = a.shape
            x, Y = t * (col, row)
            X, y = t * (col + n, row + m)
            params = dict(
                bbox=f"{x},{y},{X},{Y}",
                bboxSR=br.UTM,
                imageSR=br.UTM,
                size=f"{n},{m}",
                format="tiff",
                pixelType="F32",
                interpolation="RSP_BilinearInterpolation",
                f="image",
            )
            res = requests.get(nv.IMAGE, params=params, timeout=100)
            res.raise_for_status()
            with rasterio.MemoryFile(res.content) as f, f.open() as ds:
                if ds.shape != a.shape or not ds.transform.almost_equals(t * Affine.translation(col, row)):
                    raise ValueError("Image grid")
                np.copyto(a, ds.read(1, masked=True).filled(np.nan), where=~np.isfinite(a))
            digests.append(dict(params=params, sha256=hashlib.sha256(res.content).hexdigest()))
    if not np.isfinite(z).all():
        raise ValueError("Incomplete 3DEP")
    return digests


def compute_mask(r):
    key = r["cell"]
    shape, t, box = layout(r)
    path = WORK / f"z{key}.npz"
    if path.exists():
        with np.load(path) as a:
            z = a["z"]
    else:
        z = np.full(shape, np.nan, "f4")
    gaps = image_gap(z, t, r)
    if gaps:
        np.savez_compressed(path, z=z)
    road = near(r)
    local = np.where(road, z, -np.inf)
    relief = nd.maximum_filter(local, 201) - nd.minimum_filter(np.where(road, z, np.inf), 201)
    land = transform(br.forward, nv.state().intersection(sh.box(*nv.sweep.bounds(r))))
    inside = road & geometry_mask([land], shape, t, invert=True)
    good = inside & (relief >= us.CFG["minimum_vertical_m"])
    blocked = np.zeros(shape, bool)
    counts = []
    for tree in exclusions():
        nearby = tree.geometries[tree.query(box)]
        if len(nearby):
            blocked |= geometry_mask(nearby, shape, t, invert=True)
        counts.append(int((good & ~blocked).sum()))
    query = good & ~blocked
    target = WORK / f"m{key}.npz"
    np.savez_compressed(target, candidate=query)
    return dict(
        cell=key,
        ranges=r["ranges"],
        near=int(inside.sum()),
        relief150=int(good.sum()),
        non_public=counts[0],
        query_pixels=counts[1],
        mask_sha256=us.file_digest(target),
        image=gaps,
    )


def masks(partial=False):
    done = read(WORK / "tiles")
    need = tiles()
    rows = []
    for r in selected():
        key = r["cell"]
        if any(k not in done and r in batch for k, batch in need.items()):
            if partial:
                continue
            raise ValueError("Pending DEM")
        path = WORK / f"m{key}.json"
        if not path.exists():
            save(path, compute_mask(r))
        row = read(path)
        print(key, row["relief150"], row["query_pixels"], flush=True)
        rows.append(row)
    if not partial:
        save(
            META / "relief.json",
            dict(
                crs=br.UTM,
                resolution_m=10,
                window_pixels=201,
                road_m=1000,
                tiles=done,
                roads=read(WORK / "roads"),
                cells=rows,
            ),
        )


def query(**params):
    if not params.get("returnIdsOnly") and not params.get("returnCountOnly"):
        if params.get("outFields") != FIELDS:
            raise ValueError("Unexpected query fields")
    return configured(nv.sweep.query, swan=type("NV", (), dict(DNRC=nv.SERVICE)))(params)


def mask_ids(mask, t, direct):
    ids = set()
    for geom in nv.sweep.batches(mask, t):
        params = dict(
            geometryType="esriGeometryPolygon",
            geometry=geom,
            inSR=br.UTM,
            where="1=1",
            spatialRel="esriSpatialRelIntersects",
            f="json",
        )
        count = query(**params, returnCountOnly="true")["count"]
        keys = query(**params, returnIdsOnly="true")["objectIds"] or []
        if len(set(keys)) != count:
            if count <= 1000:
                page = query(
                    **dict(params, f="geojson"),
                    outFields=FIELDS,
                    outSR=4326,
                    geometryPrecision=8,
                    returnGeometry="true",
                )
                print("direct", count, len(keys), len(page["features"]), flush=True)
                if len(page["features"]) == len(set(keys)) and not page.get("exceededTransferLimit"):
                    # Cross-check full geometry against ID retrieval and log the count discrepancy.
                    direct.extend(page["features"])
                    save(
                        WORK / ("gap-" + hashlib.sha256(str(geom).encode()).hexdigest() + ".json"),
                        dict(count=count, ids=len(keys), features=len(page["features"])),
                    )
                    ids.update(keys)
                    continue
                if len(page["features"]) == count and not page.get("exceededTransferLimit"):
                    direct.extend(page["features"])
                    continue
            if max(mask.shape) < 4:
                raise ValueError("Truncated parcel search")
            axis = np.argmax(mask.shape)
            cut = mask.shape[axis] // 2
            left, right = np.split(mask, [cut], axis=axis)
            shift = Affine.translation(cut if axis == 1 else 0, cut if axis == 0 else 0)
            return mask_ids(left, t, direct) | mask_ids(right, t * shift, direct)
        ids.update(keys)
    return ids


def parcels(row):
    key = row["cell"]
    path = WORK / f"parcels-{key}.json"
    if path.exists():
        return read(path)
    maskfile = WORK / f"m{key}.npz"
    if us.file_digest(maskfile) != row["mask_sha256"]:
        raise ValueError("mask")
    r = next(r for r in selected() if r["cell"] == key)
    shape, t, box = layout(r)
    with np.load(maskfile) as a:
        mask = a["candidate"]
    direct = []
    ids = mask_ids(mask, t, direct)
    features = []
    for f in direct:
        if set(f["properties"]) != set(FIELDS.split(",")):
            raise ValueError("Schema")
        features.append(dict(properties=f["properties"], geometry=f["geometry"]))
    for offset in range(0, len(ids), 300):
        batch = sorted(ids)[offset : offset + 300]
        response = query(
            objectIds=",".join(map(str, batch)),
            outSR=4326,
            outFields=FIELDS,
            geometryPrecision=8,
            returnGeometry="true",
            f="geojson",
        )
        if len(response["features"]) != len(batch):
            raise ValueError("Truncated response")
        for f in response["features"]:
            if set(f["properties"]) != set(FIELDS.split(",")):
                raise ValueError("Schema")
            features.append(dict(properties=f["properties"], geometry=f["geometry"]))
    features = list({json.dumps(f, sort_keys=True): f for f in features}.values())
    save(path, features)
    print("cell", key, len(features), flush=True)
    return features


def acquire():
    guard()
    relief = read(META / "relief.json")
    if set(r["cell"] for r in relief["cells"]) != {r["cell"] for r in selected()}:
        raise ValueError("Regenerate relief for current refit")
    with ThreadPoolExecutor(3) as pool:
        counts = {r["cell"]: len(fs) for r, fs in zip(relief["cells"], pool.map(parcels, relief["cells"]))}
    guard()
    save(
        META / "sources.json",
        dict(
            layer=nv.SERVICE,
            outFields=FIELDS,
            counts=counts,
            count_discrepancies=[read(p) for p in sorted(WORK.glob("gap-*.json"))],
            aiannh=us.file_digest(nv.mt.CACHE / nv.swan.TRIBES),
            pad_us=us.file_digest(nv.mt.CACHE / "truckee/NV.zip"),
            roads=nv.swan.TIGER + "ROADS/",
            staged=nv.TNM,
            image=nv.IMAGE,
        ),
    )


class Mosaic:
    """Read aligned 10 m windows across adjoining unqualified cells without stacking DEMs on disk."""

    def __init__(self, rows):
        grids = {r["cell"]: layout(r) for r in rows}
        x = min(t.c for _, t, _ in grids.values())
        y = max(t.f for _, t, _ in grids.values())
        self.transform = Affine(10, 0, x, 0, -10, y)
        self.blocks = {}
        self.width = self.height = 0
        for k, ((h, w), t, _) in grids.items():
            left, top = int((t.c - x) / 10), int((y - t.f) / 10)
            self.blocks[k] = (left, top, left + w, top + h)
            self.width = max(self.width, left + w)
            self.height = max(self.height, top + h)

    @staticmethod
    @lru_cache(10)
    def tile(k):
        with np.load(WORK / f"z{k}.npz") as ds:
            return ds["z"]

    def window_transform(self, w):
        return rasterio.windows.transform(w, self.transform)

    def read(self, index, window):
        x, y, w, h = map(int, window.flatten())
        out = np.full((h, w), np.nan, "f4")
        for k, (l, t, r, b) in self.blocks.items():
            a, c, A, C = max(l, x), max(t, y), min(r, x + w), min(b, y + h)
            if a < A and c < C:
                out[c - y : C - y, a - x : A - x] = self.tile(k)[c - t : C - t, a - l : A - l]
        return out


def cell_at(p, cells):
    lon, lat = br.inverse(*p.centroid.coords[0])
    for r in cells:
        x, y, X, Y = nv.sweep.bounds(r)
        if x <= lon < X and y <= lat < Y:
            return r
    return None


def range_at(p, r):
    point = transform(br.inverse, p.centroid)
    regions = windows()
    return min(
        r["ranges"],
        key=lambda name: (regions[name].distance(point), regions[name].centroid.distance(point)),
    )


def inventory(cells):
    public, tribes = exclusions()
    records = defaultdict(dict)
    for r in cells:
        for f in read(WORK / f"parcels-{r['cell']}.json"):
            props = f["properties"]
            if set(props) != set(FIELDS.split(",")):
                raise ValueError("Parcel schema")
            records[props["County"], str(props["APN"] or "")][json.dumps(f, sort_keys=True)] = f
    ds = Mosaic(cells)
    stats = Counter()
    valid = defaultdict(dict)
    for (county, pid), features in records.items():
        stats["records"] += 1
        if not county or not re.fullmatch("[0-9A-Z-]{4,20}", pid) or len(features) != 1:
            stats["ambiguous"] += 1
            continue
        f = next(iter(features.values()))
        if not f["geometry"]:
            stats["missing"] += 1
            continue
        g = sh.geometry.shape(f["geometry"])
        if g.geom_type != "Polygon" or not g.is_valid or g.is_empty:
            stats["invalid_or_multipart"] += 1
            continue
        p = transform(br.forward, g)
        if not cell_at(p, cells):
            stats["outside"] += 1
            continue
        if len(tribes.query(p, predicate="intersects")):
            stats["tribal"] += 1
            continue
        if any(not p.touches(public.geometries[j]) for j in public.query(p, predicate="intersects")):
            stats["public"] += 1
            continue
        w = geometry_window(ds, [p], pad_x=4, pad_y=4, boundless=True)
        if (
            w.col_off < 0
            or w.row_off < 0
            or w.col_off + w.width > ds.width
            or w.row_off + w.height > ds.height
        ):
            stats["edge"] += 1
            continue
        stats["private"] += 1
        valid[county][pid] = p
    return valid, stats


NON_SNOW = ("vertical", "road", "steep", "intermediate", "transport")


def ready(gates):
    return all(gates.get(k) is True for k in NON_SNOW)


def assess(metrics, terrain, floor):
    blank = dict(vert_above_floor_m=None, ski_ac_above_floor=None, models=us.capacity(None, None))
    decision = us.evaluate(dict(metrics, **blank))
    gates = {k: g["pass"] for k, g in decision["gates"].items()}
    row = dict(
        tier=decision["tier"],
        passed=False,
        terrain_ready=ready(gates),
        gates=gates,
        binding_gate=decision["binding_gate"],
        shadow_only=True,
        shadow_tier=None,
    )
    if row["terrain_ready"] and floor is not None:
        supported = us.above_floor(terrain, dict(floor_m=floor))
        models = us.capacity(supported["ski_ac_above_floor"], supported["vert_above_floor_m"])
        shadow = us.evaluate(dict(metrics, **supported, models=models))
        row.update(
            shadow_tier=shadow["tier"],
            shadow=dict(
                shadow_only=True,
                floor_m=floor,
                **supported,
                days_without_refill=models[us.CFG["active"]]["days_without_refill"],
                binding_gate=shadow["binding_gate"],
                gates=shadow["gates"],
                shortfall=shadow.get("shortfall"),
            ),
        )
    return row


def measure(ds, p, floor):
    w = geometry_window(ds, [p], pad_x=4, pad_y=4)
    z = ds.read(1, window=w)
    t = ds.window_transform(w)
    inside = geometry_mask([p], z.shape, t, invert=True)
    low = np.unravel_index(np.where(inside, z, np.inf).argmin(), z.shape)
    high = np.unravel_index(np.where(inside, z, -np.inf).argmax(), z.shape)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 10))))
    diagnostic, _ = diagnose(z, inside, 10, "3DEP")
    cat = west.route(z, inside, low, high, 10, 25)
    road = float(p.distance(roads().geometries[roads().nearest(p)]))
    ret = segment_return(z, inside, 10, local=p, dst=t)
    metrics = dict(
        drop=float(z[high]) - float(z[low]),
        return_15_25_m=ret,
        road_m=road,
        steep_sustained=diagnostic["steep_sustained"],
        transport=cat["feasible"],
    )
    return dict(
        **metrics,
        low=float(z[low]),
        high=float(z[high]),
        cat=cat,
        steep_max_run_m=diagnostic["steep_max_run_m"],
        **assess(metrics, (z, inside, slope, 100), floor),
    )


def scan(cells):
    county_groups, stats = inventory(cells)
    print("screen", stats, flush=True)
    ds = Mosaic(cells)
    fits = {(f["cell"], f["range"]): f for f in read(WORK / "fits")["rows"]}
    generate = configured(ak.groups, roads=roads, BACK=br.inverse)
    rows = []
    for county, lots in sorted(county_groups.items()):
        lots = dict(sorted(lots.items(), key=lambda item: item[1].centroid.y))
        print(county, len(lots), max(p.area for p in lots.values()), flush=True)
        for group, mode in generate(ds, lots, dict.fromkeys(lots, "private"), stats):
            p = sh.union_all([lots[k] for k in group])
            if p.geom_type != "Polygon" or not ak.asm.connected(group, ak.asm.connections(group, lots)):
                stats["disconnected"] += 1
                continue
            r = cell_at(p, cells)
            if not r:
                stats["outside_group"] += 1
                continue
            name = range_at(p, r)
            info = measure(ds, p, fits[r["cell"], name]["R2"]["floor_m"])
            lon, lat = br.inverse(*p.centroid.coords[0])
            rows.append(
                dict(
                    county=county,
                    parcels=list(group),
                    lot_count=len(group),
                    mode=mode,
                    cell=r["cell"],
                    range=name,
                    lat=lat,
                    lon=lon,
                    m2=p.area,
                    **info,
                )
            )
            if len(rows) % 100 == 0:
                print(len(rows), flush=True)
    print("routed", len(rows), Counter(r["range"] for r in rows if r["terrain_ready"]), stats, flush=True)
    return rows, stats, county_groups


PRODUCT = "data/snowrecon_us_nv_shadow.json"
PREVIOUS = ("nevada", "snowrecon_us/nv-sweep", "snowrecon_us/nvca-assemblies", "snowrecon_us/carson")
SHARD = ROOT / "docs/nevada/terrain_shadow.json"


def prior():
    old = {}
    for name in PREVIOUS:
        for r in read(ROOT / "docs" / name / "index.json")["rows"]:
            county = r["area"].split(" · ")[-1].split(",")[0]
            old[county, tuple(sorted(i.strip() for i in r["parcel"].split("+")))] = r["snowrecon_id"]
    return old


def site_sets(rows):
    # Match #240's transitive shared-parcel components. Scope APNs by county.
    sites = []
    for r in rows:
        ids = {(r["county"], k) for k in r["parcels"]}
        overlap = [group for group in sites if group & ids]
        sites = [group for group in sites if not group & ids]
        sites.append(ids.union(*overlap))
    return sites


def summary(rows, fits):
    terrain = [r for r in rows if r["terrain_ready"]]
    qualified = {r["cell"] for r in fits if r["R2"]["floor_m"] is not None}
    shadow = [r for r in terrain if r["shadow_tier"] == "pass"]
    untested = [r for r in terrain if r["cell"] not in qualified]
    return dict(
        cells=len({f["cell"] for f in fits}),
        r2_count=len(qualified),
        r2_qualified_cells=sorted(qualified),
        routed=len(rows),
        terrain_ready=len(terrain),
        terrain_ready_sites=len(site_sets(terrain)),
        max_nonsteep_return_m=max(
            (r["return_15_25_m"] for r in rows if not r["steep_sustained"]), default=None
        ),
        failed_gates=Counter(k for r in rows for k in NON_SNOW if not r["gates"][k]),
        shadow_passes=len(shadow),
        distinct_shadow_sites=len(site_sets(shadow)),
        shadow_discretion=sum(r["shadow_tier"] == "discretion" for r in terrain),
        terrain_without_r2=len(untested),
        sites_without_r2=len(site_sets(untested)),
    )


def order(r):
    return (r["lot_count"], r["road_m"], -r["return_15_25_m"], r["county"], r["parcels"])


def cards(rows, polys):
    old = prior()
    result = []
    for r in sorted(rows, key=order):
        if not r["terrain_ready"] or r["lot_count"] >= 10:
            continue
        name = r["county"]
        ids = tuple(sorted(r["parcels"]))
        if (name, ids) in old:
            r["also_in"] = old[name, ids]
            continue
        parts = [polys[name][i] for i in ids]
        p = sh.union_all(parts)
        public, _ = exclusions()

        def outline(g):
            return sh.geometry.mapping(transform(br.inverse, g))

        result.append(
            dict(
                **r,
                deck_rank=len(read(ROOT / "docs/nevada/index.json")["rows"]) + len(result) + 1,
                parcel=" + ".join(ids),
                area=r["range"] + " · " + name + ", NV",
                snowrecon_id="NV-SHADOW-" + ak.asm.digest([name, ids])[:16].upper(),
                geometry=outline(p),
                parcel_shapes=[outline(g) for g in parts],
                public_adjacent=bool(len(public.query(p, predicate="dwithin", distance=50))),
            )
        )
    return result


def publish():
    guard()
    cells = selected()
    table = read(WORK / "fits")
    if {f["cell"] for f in table["rows"]} != {r["cell"] for r in cells}:
        raise ValueError("Fit coverage")
    rows, stats, polys = scan(cells)
    rows.sort(key=order)
    display = cards(rows, polys)
    totals = summary(rows, table["rows"])
    by_range = {
        name: summary(
            [r for r in rows if r["range"] == name], [f for f in table["rows"] if f["range"] == name]
        )
        for name in RANGES
    }
    print(totals, by_range, flush=True)
    save(SHARD, dict(rows=display, diagnostic=True, shadow_only=True))
    guard()
    data = dict(
        diagnostic=True,
        shadow_only=True,
        passes=0,
        distinct_pass_sites=0,
        terrain_cards=len(display),
        refit_status=read(REFIT)["status"] if REFIT.exists() else "pending",
        screen=stats,
        summary=totals,
        ranges=by_range,
        fits=table,
        rows=rows,
        disk_bytes=read(WORK / "disk"),
    )
    save(OUT, stamped(PRODUCT, data))


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True, parents=True)
    guard()
    for step in sys.argv[1:]:
        dict(fits=fits, terrain=terrain, masks=masks, acquire=acquire, publish=publish)[step]()
