"""Offline E-6-2 sensitivity analysis. Nothing here changes a listing."""

import json, shutil, subprocess, sys
from collections import Counter, defaultdict

from functools import lru_cache
from affine import Affine
import rasterio
from rasterio.warp import reproject, Resampling
import math
import numpy as np
import shapely as sh
from shapely.ops import transform
from pyproj import Transformer
from pyogrio.raw import read
from scipy.ndimage import label, binary_dilation
import snowrecon_bitterroot_evidence as ev
import snowrecon_mtidwy_assemblies as asm
from snowrecon_public_contact import public_contact
from snowrecon_mtidwy_assemblies import us, mt, swan, belt
from snowrecon_terrain import steep_runs, SUSTAINED_M

ROOT = asm.ROOT
OUT = ROOT / "data/snowrecon_us_base_usfs_shadow.json"
PLAN = OUT.with_suffix(".plan.json")
BASE = "71a5579fd6b353ed3ddb83015c4f424c0ffefcf3"
DECKS = {
    240: "mtidwy-assemblies",
    246: "idwy-assemblies-2",
    247: "mt-assemblies-2",
    250: "orwa-assemblies-2",
    251: "idwy-assemblies-3",
    252: "mt-assemblies-3",
    256: "idwy-newsites",
    258: "orwa-assemblies-3",
}
PINS = {
    251: "06eb6d7e46383c8aee4f3fcd004a741e9fa87bf4",
    256: "75cce77b2e40dff70a157e43c5aa3f524bd30374",
    258: "ec532b39b9ad4d5f0eda24b0713edceaa6cac04f",
}
ARCHIVES = {
    "MT": "bigbelt-seam/mt.zip",
    "ID": "clearwater/id.zip",
    "WY": "wy-ranch/PADUS4_0_State_WY_GDB.zip",
    "OR": "wa-west/OR.zip",
    "WA": "wa-west/WA.zip",
}
GATES = {"intermediate", "capacity", "vertical"}


def guard():
    free = shutil.disk_usage(ROOT).free
    if free < 5 * 2**30:
        raise RuntimeError("Below 5 GiB")
    return free


def source(pr, name):
    path = "docs/snowrecon_us/" + DECKS[pr] + "/" + name + ".json"
    pin = PINS.get(pr, BASE)
    return json.loads(subprocess.check_output(["git", "show", pin + ":" + path], cwd=ROOT))


def rows(pr):
    data = source(pr, "assemblies")
    for item in (source(pr, "index") if pr == 252 else data)["rows"]:
        r = item.get("row", item)
        parts = sorted(k.strip() for k in r["parcel"].split("+"))

        def polygon(pr=pr, r=r, parts=parts, item=item, data=data):
            if pr == 252:
                return swan.project(r["geometry"])
            if pr in (250, 258):
                library = item.get("parts", data.get("parts"))
                keys = [
                    next(
                        k
                        for k in library
                        if k.split(":")[1] == pid and k.startswith(r["snowrecon_id"].split("-")[1] + ":")
                    )
                    for pid in parts
                ]
            else:
                library, keys = data["parcels"], parts
            return sh.union_all([swan.project(library[k]) for k in keys])

        yield r, parts, polygon


def exclude(r):
    g = r.get("calibration", r)["gates"]
    if r["floor_m"] is None or any(t["pass"] is None for t in g.values()):
        return "unverified"
    if r["tier"] not in ("fail", "near"):
        return r["tier"]
    misses = {k for k, t in g.items() if not t["pass"]}
    for key in ["floor", "steep", "road", "transport"]:
        if key in misses:
            return key
    if not misses or not misses <= GATES or r["binding_gate"] not in GATES:
        raise ValueError("Unexpected gate")


def land(state, kind):
    path = mt.CACHE / ARCHIVES[state]
    layer, where = (
        ("Fee", "Mang_Name='USFS' AND Own_Type <> 'PVT'")
        if kind == "fee"
        else ("Designation", "Des_Tp='WA'")
    )
    meta, _, geom, _ = read(
        f"/vsizip/{path}/PADUS4_0_State{state}.gdb",
        layer=f"PADUS4_0{layer}_State_{state}",
        columns=["Mang_Name", "Own_Type", "Des_Tp"],
        where=where,
    )
    project = Transformer.from_crs(meta["crs"], mt.CRS, always_xy=True).transform
    shapes = []
    for b in geom:
        if b is None:
            continue
        p = sh.transform(sh.from_wkb(b), lambda xy: np.column_stack(project(*xy.T)))
        if not p.is_valid:
            p = sh.make_valid(p)
        shapes.extend(g for g in sh.get_parts(p) if g.geom_type == "Polygon")
    if not shapes:
        raise ValueError((state, kind))
    return sh.STRtree(shapes)


def collect():
    stats = {}
    jobs = defaultdict(list)
    for pr in DECKS:
        counters = stats[str(pr)] = dict(total=0, excluded=Counter(), seeds=Counter(), eligible=Counter())
        for r, parts, polygon in rows(pr):
            state = r["area"][-2:]
            counters["total"] += 1
            reason = exclude(r)
            if reason:
                counters["excluded"][reason] += 1
                continue
            counters["eligible"][r["binding_gate"]] += 1
            jobs[state].append((pr, r, parts, polygon()))
    print({k: len(v) for k, v in jobs.items()}, flush=True)
    return stats, jobs


@lru_cache(None)
def permitted(pr):
    # Only a source's explicit tile inventory authorizes a DEM read.
    if pr == 250:
        return set()
    return {t for row in source(pr, "plan").get("rows", []) for t in row["tiles"]}


def window(p):
    x, y, X, Y = p.bounds
    return tuple(10 * math.floor(v / 10) - 3040 for v in (x, y)) + tuple(
        10 * math.ceil(v / 10) + 3040 for v in (X, Y)
    )


INVERSE = Transformer.from_crs(mt.CRS, 4326, always_xy=True)


def needed(bounds):
    x, y, X, Y = INVERSE.transform_bounds(*bounds)
    return sorted(
        f"n{j+1}w{-i}"
        for j in range(math.floor(y), math.ceil(Y))
        for i in range(math.floor(x), math.ceil(X))
    )


def local(k):
    return mt.CACHE / "dem" / f"USGS_13_{k}.tif"


def screen(state, items, tree, stats):
    out = []
    for pr, r, parts, poly in items:
        count = stats[str(pr)]
        m = public_contact(poly, tree)
        if not m:
            count["excluded"]["no_contact"] += 1
            continue
        count["seeds"][r["binding_gate"]] += 1
        tiles = needed(window(poly))
        row = dict(
            pr=pr,
            id=r["snowrecon_id"],
            area=r["area"],
            parcels=parts,
            gate=r["binding_gate"],
            contact_m=m,
            tiles=tiles,
            unlisted=sorted(set(tiles) - permitted(pr)),
            missing=[t for t in tiles if not local(t).is_file()],
        )
        out.append(row)
    return out


def preflight(path):
    free = guard()
    stats, jobs = collect()
    records = []
    for state, items in jobs.items():
        guard()
        tree = land(state, "fee")
        batch = screen(state, items, tree, stats)
        records += batch
        print(
            state,
            len(batch),
            Counter(x["area"] for x in batch if not x["unlisted"] and not x["missing"]),
            flush=True,
        )
        del tree
    path.write_text(
        json.dumps(
            dict(
                diagnostic=True,
                inputs={k: dict(deck=v, commit=PINS.get(k, BASE)) for k, v in DECKS.items()},
                free_before=free,
                by_source=stats,
                seeds=records,
            ),
            separators=(",", ":"),
        )
        + "\n"
    )


def crops(tree, bounds):
    result = []
    for p in tree.geometries.take(tree.query(sh.box(*bounds))):
        clipped = sh.clip_by_rect(p, *bounds)
        if not clipped.is_empty:
            result.append(clipped if clipped.is_valid else sh.make_valid(clipped))
    return result


def elevation(bounds, tiles):
    x, y, X, Y = bounds
    grid = Affine(10, 0, x, 0, -10, Y)
    shape = ((Y - y) // 10, (X - x) // 10)
    if max(shape) > 2000:
        raise ValueError("Window too large")
    z = np.full(shape, np.nan, np.float32)
    for key in tiles:
        with rasterio.open(local(key)) as src:
            reproject(
                rasterio.band(src, 1),
                z,
                dst_transform=grid,
                dst_crs=mt.CRS,
                init_dest_nodata=False,
                resampling=Resampling.bilinear,
                warp_mem_limit=16,
            )
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 10))))
    return grid, z, slope


def raster(bounds, tiles, fee, wild, tribes):
    grid, z, slope = elevation(bounds, tiles)
    shape = z.shape
    mask = ev.eligible(crops(fee, bounds), crops(wild, bounds) + crops(tribes, bounds), [], shape, grid)
    return grid, z, slope, mask


def connected(mask, private):
    # Only four-connected public components with a shared pixel edge to the base.
    components, n = label(mask & ~private)
    keep = np.zeros(n + 1, bool)
    keep[components[binary_dilation(private)]] = True
    keep[0] = False
    return keep[components]


def base_return(z, mid, private, public, h):
    # #199 D8 propagation, extended through the parcel. Require the top
    # on fee land above the floor and the low point on the private base.
    low = np.where(mid & private, z, np.inf)
    front = np.flatnonzero(np.isfinite(low))
    w = z.shape[1]
    while len(front):
        changes = []
        for step in (1, -1, w, -w, w + 1, w - 1, 1 - w, -1 - w):
            target = front + step
            ok = mid.flat[target] & (z.flat[target] > z.flat[front]) & (low.flat[target] > low.flat[front])
            if abs(step) in (w - 1, w + 1):
                dy = w if step > 0 else -w
                ok &= mid.flat[front + dy] & mid.flat[front + step - dy]
            low.flat[target[ok]] = low.flat[front[ok]]
            changes.append(target[ok])
        front = np.unique(np.concatenate(changes))
    return float((z - low)[public & (z >= h)].max(initial=0))


def measure(z, slope, private, public, r):
    h = r["floor_m"]
    combined = private | public
    if not np.isfinite(z[combined]).all() or not np.isfinite(slope[combined]).all():
        raise ValueError("DEM void")
    if not private.any() or not public.any():
        return None
    mid = (slope >= 15) & (slope <= 25)
    edge = public & binary_dilation(private)
    ret, snow = ev.returns(z, mid & public, edge, h)
    extended = base_return(z, mid & combined, private, public, h)
    best = max(r["return_15_25_m"], snow, extended)
    stats = us.above_floor((z, combined, slope, 100), dict(floor_m=h))
    pub = us.above_floor((z, public, slope, 100), dict(floor_m=h))
    steep = float(steep_runs(z, combined & (slope > 35), 10)[0])
    models = us.capacity(stats["ski_ac_above_floor"], stats["vert_above_floor_m"])
    orig = r.get("calibration", r)["gates"]
    check = us.evaluate(
        dict(
            **stats,
            models=models,
            return_15_25_m=best,
            steep_sustained=steep >= SUSTAINED_M,
            transport=orig["transport"]["pass"],
            road_m=r["road_m"],
            drop=float(np.ptp(z[combined])),
        )
    )
    missing = sorted(k for k, v in orig.items() if not v["pass"])
    cured = [k for k in missing if check["gates"].get(k, {}).get("pass")]
    return dict(
        public_pixels=int(public.sum()),
        public_vert_above_floor_m=pub["vert_above_floor_m"],
        public_ski_ac=pub["ski_ac_above_floor"],
        public_return_m=ret,
        public_return_from_above_floor_m=snow,
        through_base_m=extended,
        combined_return_m=best,
        combined_vertical_m=stats["vert_above_floor_m"],
        combined_ski_ac=stats["ski_ac_above_floor"],
        capacity_days=models[us.CFG["active"]]["days_without_refill"],
        steep_run_m=steep,
        original_misses=missing,
        cured=cured,
        remaining=sorted(k for k, v in check["gates"].items() if not v["pass"]),
    )


def analyze(state, items):
    fee = land(state, "fee")
    wild = land(state, "wilderness")
    a = transform(mt.inverse, sh.box(*sh.total_bounds([p for _, r, p in items])).buffer(5000))
    tribes = sh.STRtree([g for _, g in belt.tiger(swan.TRIBES, a)])

    @lru_cache(3)
    def chunk(box, tiles):
        return raster(box, tiles, fee, wild, tribes)

    for i, (record, r, p) in enumerate(sorted(items, key=lambda job: job[2].bounds)):
        guard()
        b = window(p)
        larger = tuple(int((math.floor if j < 2 else math.ceil)(v / 2000)) * 2000 for j, v in enumerate(b))
        tiles = record["tiles"]
        if needed(larger) == tiles:
            b = larger
        t, z, slope, available = chunk(b, tuple(tiles))
        parcel = ev.pixels([p], z.shape, t)
        area = ev.pixels([p.buffer(3000, quad_segs=64)], z.shape, t)
        mask = connected(area & available, parcel)
        metrics = measure(z, slope, parcel, mask, r)
        row = dict(
            record,
            floor_m=r["floor_m"],
            road_m=r["road_m"],
            private_return_m=r["return_15_25_m"],
            wilderness_m=float(p.distance(wild.geometries[wild.nearest(p)])),
            osv_status="unknown",
            osv_source="No local OSVUM coverage verified",
            passed=False,
            diagnostic=True,
        )
        if metrics:
            row.update(metrics)
            if not row["remaining"]:
                row["tier"] = "base-usfs"
        else:
            row["excluded"] = "no_contiguous_pixels"
        if i % 50 == 0:
            print(state, i, len(items), record["area"], flush=True)
        yield row
    chunk.cache_clear()


def ready(r):
    return not r["missing"] and not r["unlisted"]


def compute():
    guard()
    plan = json.loads(PLAN.read_text())
    selected = {r["id"]: r for r in plan["seeds"] if ready(r)}
    work = defaultdict(list)
    for pr in sorted({v["pr"] for v in selected.values()}):
        for r, parts, polygon in rows(pr):
            key = r["snowrecon_id"]
            if key in selected:
                record = selected[key]
                if record["parcels"] != parts or not set(record["tiles"]) <= permitted(pr):
                    raise ValueError("Seed drift")
                work[r["area"][-2:]].append((record, r, polygon()))
    result = []
    with rasterio.Env(GDAL_CACHEMAX=32 * 1024**2):
        for state, items in work.items():
            guard()
            for row in analyze(state, items):
                result.append(row)
    if len(result) != len(selected):
        raise ValueError("Coverage")
    return result


def controls(results):
    # The official private gate uses chords. Repeat #199 on just private
    # pixels to separate the routing-method effect from public terrain.
    shadow = {r["id"]: r for r in results if "tier" in r}
    for pr in {r["pr"] for r in shadow.values()}:
        for r, parts, polygon in rows(pr):
            row = shadow.get(r["snowrecon_id"])
            if row is None:
                continue
            guard()
            p = polygon()
            x, y, X, Y = window(p)
            grid, z, slope = elevation((x + 3000, y + 3000, X - 3000, Y - 3000), row["tiles"])
            private = ev.pixels([p], z.shape, grid)
            _, ret = ev.returns(z, private & (slope >= 15) & (slope <= 25), private, row["floor_m"])
            row["lat"] = r["lat"]
            row["lon"] = r["lon"]
            row["private_d8_return_m"] = ret
            row["private_capacity_days"] = r.get("calibration", r)["gates"]["capacity"]["value"]
            row["requires_public"] = (
                "capacity" in row["original_misses"]
                or "vertical" in row["original_misses"]
                or ret < us.CFG["minimum_return_m"]
            )


def previous():
    # Use the pinned baseline even after another deck lands.
    prior = set()
    names = subprocess.check_output(
        ["git", "ls-tree", "--name-only", "-r", BASE, "docs/snowrecon_us"], cwd=ROOT, text=True
    )
    paths = [p for p in names.splitlines() if p.endswith(("/index.json", "/plots.json", "/screen.json"))]
    for path in paths + ["docs/snowrecon_inholdings.json"]:
        d = json.loads(subprocess.check_output(["git", "show", BASE + ":" + path], cwd=ROOT))
        if not isinstance(d, dict):
            continue
        for r in d.get("rows", []):
            if not isinstance(r, dict) or not r.get("passed") or not r.get("parcel"):
                continue
            for k in r["parcel"].split("+"):
                prior.add((r.get("area", "")[-2:], k.strip()))
    for pr in PINS:
        for r, parts, _ in rows(pr):
            if r["passed"]:
                prior.update((r["area"][-2:], k) for k in parts)
    return prior


def sites(rows):
    # Connected components including indirect parcel overlap.
    groups = []
    for r in rows:
        keys = set(r["parcels"])
        overlap = [g for g in groups if keys.intersection(g)]
        groups = [g for g in groups if g not in overlap] + [keys.union(*overlap)]
    return sorted(sorted(g) for g in groups)


def summary(plan, results):
    states = {}
    for state in ARCHIVES:
        seeds = [r for r in plan["seeds"] if r["area"].endswith(", " + state)]
        measured = [r for r in results if r["area"].endswith(", " + state)]
        shadow = [r for r in measured if "tier" in r]
        groups = sites(shadow)
        old = {k for r in shadow for k in r["prior_members"]}
        robust = sites([r for r in shadow if r["requires_public"]])
        states[state] = dict(
            seeds=len(seeds),
            scanned=len(measured),
            pending=len(seeds) - len(measured),
            no_contiguous_pixels=sum("excluded" in r for r in measured),
            shadow_rows=len(shadow),
            capacity_cures=sum("capacity" in r["cured"] for r in shadow),
            return_cures=sum("intermediate" in r["cured"] for r in shadow),
            private_d8_already_sufficient=sum(
                "intermediate" in r["cured"] and r["private_d8_return_m"] >= us.CFG["minimum_return_m"]
                for r in shadow
            ),
            public_alone_sufficient_return=sum(
                r["public_return_from_above_floor_m"] >= us.CFG["minimum_return_m"] for r in shadow
            ),
            distinct_sites=len(groups),
            new_sites=sum(old.isdisjoint(s) for s in groups),
            public_dependent_sites=len(robust),
            new_public_dependent_sites=sum(old.isdisjoint(s) for s in robust),
            sites=[
                dict(
                    parcels=group,
                    prior_members=sorted(old.intersection(group)),
                    new=old.isdisjoint(group),
                    ids=sorted(r["id"] for r in shadow if r["parcels"][0] in group),
                )
                for group in groups
            ],
            known_osv_sites=len(sites([r for r in shadow if r["osv_status"] != "unknown"])),
            cured=Counter(k for r in measured for k in r.get("cured", [])),
            remaining=Counter(k for r in measured for k in r.get("remaining", [])),
        )
    return states


def write(path, d):
    path.write_text(json.dumps(d, separators=(",", ":"), allow_nan=False) + "\n")


def publish(results, scratch_bytes=0):
    guard()
    plan = json.loads(PLAN.read_text())
    if not 0 <= scratch_bytes <= 500000000:
        raise ValueError("Scratch limit")
    controls(results)
    prior = previous()
    for r in results:
        if "tier" in r:
            r["prior_members"] = [k for k in r["parcels"] if (r["area"][-2:], k) in prior]
    pending = [r["id"] for r in plan["seeds"] if not ready(r)]
    if len(results) + len(pending) != len(plan["seeds"]):
        raise ValueError("Incomplete coverage")
    plan["not_scanned"] = pending
    plan["sha256"] = {
        name: us.file_digest(mt.CACHE / path) for name, path in ARCHIVES.items() if name != "OR"
    }
    plan["sha256"]["tribal"] = us.file_digest(mt.CACHE / swan.TRIBES)
    for key in sorted({k for r in results for k in r["tiles"]}):
        guard()
        plan["sha256"][key] = us.file_digest(local(key))
    write(PLAN, plan)
    result = dict(
        diagnostic=True,
        rule="E-6-2",
        baseline=BASE,
        plan_sha256=us.file_digest(PLAN),
        permit="Commercial use needs a USFS outfitter-guide special-use permit.",
        scope="R0 private road distance and transport retained. Winter access and public motorized use unverified.",
        caution="The 10 m D8 sensitivity and R0 chord test differ. A boundary return is not a verified route to a road. Capacity assumes all connected ski terrain is usable.",
        contact_rule="Positive perimeter length within 10 m of USFS fee. Terrain needs edge-connected cells after all-touched exclusions and a one-cell halo.",
        source="PAD-US 4.0 USFS-managed non-private fee, WA designations, TIGER 2025 AIANNH, cached 3DEP 1/3 arc-second.",
        method="3 km, 10 m pixels, edge-connected public land. #199 uphill D8 return to private base. No R0 changes.",
        states=summary(plan, results),
        rows=results,
    )
    result["disk"] = dict(
        free_before=plan["free_before"],
        free_after=guard(),
        scratch_limit_bytes=500000000,
        peak_scratch_bytes=scratch_bytes,
        grid_scratch_bytes=0,
        grid_storage="in memory",
    )
    write(OUT, result)


def validate():
    plan = json.loads(PLAN.read_text())
    data = json.loads(OUT.read_text())
    if not plan["diagnostic"] or not data["diagnostic"] or us.file_digest(PLAN) != data["plan_sha256"]:
        raise ValueError("Plan")
    live = {r["id"] for r in plan["seeds"] if ready(r)}
    if {r["id"] for r in data["rows"]} != live or len(live) != len(data["rows"]):
        raise ValueError("Coverage")
    if set(plan["not_scanned"]) != {r["id"] for r in plan["seeds"] if not ready(r)}:
        raise ValueError("Pending")
    if data["disk"]["peak_scratch_bytes"] > 500000000:
        raise ValueError("Scratch limit")
    if data["states"] != summary(plan, data["rows"]):
        raise ValueError("Summary")
    for r in data["rows"]:
        if "excluded" not in r:
            days = us.capacity(r["combined_ski_ac"], r["combined_vertical_m"])[us.CFG["active"]][
                "days_without_refill"
            ]
            if days != r["capacity_days"]:
                raise ValueError("Capacity")
            if ("tier" in r) != (not r["remaining"]):
                raise ValueError("Tier")
        if (
            r["passed"] is not False
            or r["diagnostic"] is not True
            or r.get("tier") not in (None, "base-usfs")
        ):
            raise ValueError("Diagnostic")
        if "tier" in r and (r["remaining"] or not r["cured"] or not r["public_pixels"]):
            raise ValueError("Shadow")


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        preflight(PLAN)
        publish(compute())
    elif sys.argv[1:] != ["check"]:
        raise SystemExit("Specify build or check")
    validate()
