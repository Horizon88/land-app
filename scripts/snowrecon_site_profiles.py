"""Display-only profiles for the original Western assembly deck."""

import math, shutil, sys
from pathlib import Path

import numpy as np
import shapely as sh
from shapely.ops import transform
from scipy.ndimage import map_coordinates
from rasterio.features import geometry_mask, geometry_window
import snowrecon_mtidwy_assemblies as a
from snowrecon_terrain import segment_return

OUT = a.OUT
FILE = OUT / "sites.json"


def guard():
    free = shutil.disk_usage(a.ROOT).free
    if free < 5 * 2**30:
        raise RuntimeError("Disk guard")
    return free


def order(r):
    return (not r["passed"], -r["vert_above_snowline_m"], r["road_m"], len(a.members(r)), a.identity(r))


def groups(rows):
    ranked = sorted((r for r in rows if r["tier"] in ("pass", "discretion")), key=order)
    passes = [set(k) for k in a.sites(ranked)]
    buckets = [[] for _ in passes]
    extra = []
    for r in ranked:
        ids = set(a.members(r))
        hits = [(len(ids & s), -i) for i, s in enumerate(passes) if ids & s]
        if hits:
            buckets[-max(hits)[1]].append(r)
        else:
            extra.append(r)
    for s in a.sites([dict(r, passed=True) for r in extra]):
        buckets.append([r for r in extra if set(s).intersection(a.members(r))])
    return buckets


def extent(seed, audit):
    keys = {k for r in audit["rows"] if r["seed"] == seed for k in r["parcels"]}
    box = sh.box(*sh.total_bounds([a.swan.project(audit["parcels"][k]) for k in sorted(keys)]))
    return transform(a.mt.inverse, box).envelope


MDT = "https://services1.arcgis.com/dKlvxNSUvl36IGMp/arcgis/rest/services/Winter_LOS2020/FeatureServer/0"
PARK = (
    "https://services6.arcgis.com/o8tYBvi7zCbkyszZ/arcgis/rest/services/Snow_Plow_Routes/FeatureServer/526"
)


def winter(r):
    import requests

    poly = sh.geometry.shape(r["geometry"])
    urls = [MDT] if r["area"].endswith("MT") else []
    if r["area"] == "Park, MT":
        urls.append(PARK)
    hits = {}
    for url in urls:
        params = dict(
            f="json",
            where="1=1",
            returnCountOnly="true",
            inSR=4326,
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, poly.buffer(0.002).bounds)),
            spatialRel="esriSpatialRelIntersects",
        )
        hits[url] = requests.get(url + "/query", params=params, timeout=30).json()["count"]
    return hits


def shared(p, polys):
    """Union common linework once, even if two land records overlap."""
    return float(sh.union_all([p.boundary.intersection(q.boundary) for q in polys]).length)


def pad(state, kind, where, columns):
    path, digest = {
        "MT": (a.belt.CACHE / "mt.zip", a.belt.PAD_SHA),
        "ID": (a.c.CACHE / "id.zip", a.c.PAD_SHA),
        "WY": (a.recovery.ranch.CACHE / "PADUS4_0_State_WY_GDB.zip", a.recovery.ranch.PAD_HASH),
    }[state]
    if a.us.file_digest(path) != digest:
        raise ValueError("PAD-US checksum")
    meta, _, geoms, fields = a.belt.read(
        f"/vsizip/{path}/PADUS4_0_State{state}.gdb",
        layer=f"PADUS4_0{kind}_State_{state}",
        columns=columns,
        where=where,
    )
    project = a.belt.Transformer.from_crs(meta["crs"], a.mt.CRS, always_xy=True).transform
    for i, g in enumerate(geoms):
        if g:
            yield sh.make_valid(transform(project, sh.from_wkb(g))), {
                k: v[i] for k, v in zip(meta["fields"], fields)
            }


def lands(reps):
    result = {}
    wild = [
        (g, f["Unit_Nm"])
        for state in ("MT", "ID", "WY")
        for g, f in pad(state, "Designation", "Des_Tp='WA'", ["Des_Tp", "Unit_Nm"])
    ]
    for state in ("MT", "ID", "WY"):
        guard()
        records = [
            (g, f)
            for g, f in pad(state, "Fee", "Own_Type <> 'PVT'", ["Own_Type", "Mang_Name", "Unit_Nm"])
            if not g.is_empty
        ]
        tree = sh.STRtree([g for g, _ in records])
        for r in reps:
            if not r["area"].endswith(state):
                continue
            p = a.swan.project(r["geometry"])
            nearby = [records[i] for i in tree.query(p, predicate="dwithin", distance=50)]
            public = [g for g, f in nearby]
            forest = [g for g, f in nearby if f["Mang_Name"] == "USFS"]
            exact = shared(p, forest)
            length = shared(p, public)
            dist, name = min((p.distance(g), name) for g, name in wild)
            units = sorted(
                set(f["Unit_Nm"] for g, f in nearby if f["Mang_Name"] == "USFS" and f["Unit_Nm"])
            )
            agencies = sorted(set(f["Mang_Name"] for g, f in nearby if f["Mang_Name"]))
            gap = min((p.distance(g) for g in forest), default=None)
            if bool(forest) != r["usfs_adjacent"]:
                raise ValueError("USFS discrepancy")
            result[a.identity(r)] = dict(
                usfs_shared_m=exact,
                public_shared_m=length,
                usfs_gap_within_50_m=gap,
                usfs_units=units,
                agencies=agencies,
                inholding=length >= 0.75 * p.length,
                wilderness_m=dist,
                wilderness=name,
            )
            print(r["area"], gap, exact, units, agencies, name, flush=True)
        del tree, records
    return result


def roads(r, area):
    p = a.swan.project(r["geometry"])
    choices = []
    for code, g in a.recovery.counties(r["area"][-2:].lower()).values():
        if not g.intersects(area.buffer(0.025)):
            continue
        for attr, line in a.belt.tiger(f"tl_2025_{code}_roads.zip", area):
            if attr["MTFCC"] in ("S1100", "S1200", "S1400"):
                choices.append((p.distance(line), attr["MTFCC"]))
    dist = min(choices)[0]
    if abs(dist - r["road_m"]) > 0.001:
        raise ValueError("Road distance")
    return sorted({code for d, code in choices if abs(d - dist) < 1e-5})


# Use one staged 3DEP tile for the two Wyoming representatives. Never pull a second tile.
ALLOW = "n43w111"


def tile(key):
    local = a.recovery.tile(key)
    alt = Path.home() / ".cache/snowrecon/us-controls" / (key + ".tif")
    if local.startswith("/vsicurl/"):
        if alt.is_file():
            return str(alt)
        if key != ALLOW:
            return None
    return local


def terrain(r, area):
    guard()
    paths = [tile(t) for t in a.mt.tiles(area.bounds)]
    paths = [p for p in paths if p]
    p = a.swan.project(r["geometry"])
    if not paths:
        return None
    # Match #240's seed crop even if a remote tile only covers unused padding.
    with a.recovery.rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_TIMEOUT="60", GDAL_HTTP_MAX_RETRY="4"
    ):
        raster, t = a.recovery.merge(
            paths, bounds=area.buffer(0.022).bounds, masked=True, target_aligned_pixels=True
        )
    z, dst = a.aligned(
        raster.filled(-999999)[0],
        src_transform=t,
        src_crs=4269,
        src_nodata=-999999,
        dst_crs=a.mt.CRS,
        dst_resolution=10,
        dst_nodata=np.nan,
        resampling=a.mt.Resampling.bilinear,
    )
    ds = a.SimpleNamespace(transform=dst, width=z.shape[1], height=z.shape[0])
    window = geometry_window(ds, [p], pad_x=2, pad_y=2)
    z = z[window.toslices()]
    dst = a.recovery.rasterio.windows.transform(window, dst)
    inside = geometry_mask([p], z.shape, dst, invert=True)
    if not np.isfinite(z).all():
        return None
    low = np.unravel_index(np.where(inside, z, np.inf).argmin(), z.shape)
    high = np.unravel_index(np.where(inside, z, -np.inf).argmax(), z.shape)
    evidence = {}
    drop = segment_return(z, inside, dst.a, local=p, dst=dst, evidence=evidence)
    if drop != r["return_15_25_m"] or float(z[high] - z[low]) != r["drop"]:
        raise ValueError(("DEM mismatch", r["area"], drop, r["return_15_25_m"]))
    points = evidence["path"]
    elevations = map_coordinates(z, points.T, order=1, output=float)
    angles = np.degrees(np.arctan(-np.diff(elevations) / 30))
    path = [a.mt.inverse(*(dst * (x + 0.5, y + 0.5))) for y, x in points]
    length = float(np.linalg.norm(np.subtract(high, low)) * dst.a)
    n = math.ceil(length / dst.a) + 1
    heights = map_coordinates(z, np.linspace(low, high, n).T, order=1)
    grades = np.degrees(np.arctan(np.diff(heights) * (n - 1) / length))
    dy, dx = np.gradient(z, dst.a, dst.a)
    steep = np.degrees(np.arctan(np.hypot(dx, dy))) > 35
    # Every accepted return chord has pitch in [15,25]. Sample 10 m subsegments too.
    samples = np.concatenate(
        [np.linspace(x, y, 3, endpoint=False) for x, y in zip(points, points[1:])] + [points[-1:]]
    )
    pitches = np.degrees(np.arctan(-np.diff(map_coordinates(z, samples.T, order=1, output=float)) / 10))
    longest = run = 0
    for pitch in pitches:
        run = run + 10 if pitch > 35 else 0
        longest = max(longest, run)
    return dict(
        return_line=path,
        length_m=30 * len(angles),
        mean_deg=float(angles.mean()),
        max_deg=float(angles.max()),
        return_steep_run_m=longest,
        steep_pct=float(100 * steep[inside].mean()),
        chord_m=length,
        grade_deg=grades.tolist(),
    )


def dem(reps, audit):
    result = {}
    for r in reps:
        data = terrain(r, extent(r["seed"], audit))
        result[a.identity(r)] = data
        print(r["area"], data and data["length_m"], flush=True)
    return result


PRODUCT = "docs/snowrecon_us/mtidwy-assemblies/sites.json"
WEIGHTS = {
    "road": (30, "TIGER proximity, linear to the shared road limit."),
    "return": (20, "15–25° return vertical divided by the largest representative return."),
    "steep": (10, "Full credit below the sustained-run threshold, zero for sustained terrain."),
    "cat": (10, "Cat vertical per round-trip km relative to the best representative."),
    "tracked": (5, "Tracked vertical per round-trip km relative to the best representative."),
    "storm": (
        8,
        "Five days divided by SNWD storm interval, capped at one. No credit without observations.",
    ),
    "capacity": (10, "Private tracked days without refill divided by five, capped at one."),
    "lift": (5, "Existing straight-chord surface-lift feasibility flag."),
    "views": (2, "Share of the 16 clear 1 km sight lines."),
}
SOURCES = {
    "representative, members, also_in, tier": "#240 index and report · original assembly IDs grouped by transitive parcel overlap. Discretion variants join the pass site with greatest overlap, breaking ties by sorted site keys.",
    "cat, tracked": "#240 3DEP least-cost routes · feasible flag, one-way km and vertical metres per round-trip km.",
    "vertical_per_lap_m, laps_per_day": "#240 R0 above-floor vertical in metres and shared private_tracked capacity model laps per day.",
    "return_vertical_m, return_tier": "#240 intermediate gate · metres of descent and unchanged gate decision.",
    "return_line, length_m, mean_deg, max_deg": "3DEP segment_return · WGS84 longitude/latitude degrees, plan length in metres, mean and maximum pitch of 30 m chords in degrees.",
    "steep_max_run_m, steep_pct, return_steep_run_m": "#240 longest D8 run in metres, percent of interior 10 m cells above 35°, longest consecutive descent above 35° on 10 m return samples in metres.",
    "storm": "#240 seed SNOTEL station, NOAA GHCN via #161 · elevation m, SNWD and WTEQ diagnostic intervals in days, winter and event-pair counts, medians in cm and mm respectively.",
    "capacity": "#240 shared operating models · days without refill, at least three and five days flags.",
    "road_m, road_classes": "2025 TIGER roads · minimum polygon distance in metres and all tied MTFCC classes.",
    "winter_status, maintenance": "ArcGIS public feature service search for county plow routes and state winter maintenance. Montana layer counts for each plot envelope plus 0.002° padding. No confirmed winter approach.",
    "usfs_shared_m, public_shared_m, usfs_gap_within_50_m, inholding": "PAD-US 4.0 non-private fee boundaries in EPSG:32612 · union of exact common lines in metres, shortest USFS gap in metres within 50 m, public share at least 75%.",
    "agencies, usfs_units, wilderness_m, wilderness": "PAD-US 4.0 · management codes and USFS unit names within 50 m, nearest designated wilderness in MT, ID and WY and polygon distance in metres.",
    "lift, chord_m, grade_deg": "#240 lift flag and 3DEP low-to-high chord length in metres with signed pitch in degrees at even steps no longer than 10 m.",
    "view_rays": "#240 3DEP · clear sight lines out of 16.",
    "composite": "Display points out of 100. Lane B ranking weights, independent of gate decisions.",
    "profile, missing_tiles": "#240 3DEP coverage · partial means no full representative crop within the single additional tile allowance.",
    "free_before, free_after, scratch_bytes": "Filesystem free bytes and disk scratch bytes. In-memory raster reads only.",
}
SEARCH = {
    "MT": "Montana MDT snow plow",
    "ID": "Idaho ITD winter maintenance",
    "WY": "WYDOT winter maintenance",
}


def efficiency(r, key):
    return r[key].get("round_trip_m_per_km") or 0


def composite(r, reps, interval):
    factors = {
        "road": max(0, 1 - r["road_m"] / a.us.CFG["road_limit_m"]),
        "return": r["return_15_25_m"] / max(x["return_15_25_m"] for x in reps),
        "steep": int(not r["steep_sustained"]),
        "storm": min(1, 5 / interval) if interval else 0,
        "capacity": min(1, r["calibration"]["models"]["private_tracked"]["days_without_refill"] / 5),
        "lift": int(r["lift"]),
        "views": r["view_rays"] / 16,
    }
    for key in ("cat", "tracked"):
        best = max(efficiency(x, key) for x in reps)
        factors[key] = efficiency(r, key) / best if best else 0
    return sum(WEIGHTS[key][0] * v for key, v in factors.items())


def base_profile(group, reps, interval):
    r = group[0]
    ids = [a.identity(x) for x in group]
    models = {}
    for model, details in r["calibration"]["models"].items():
        days = details["days_without_refill"]
        models[model] = dict(days_without_refill=days, three=days >= 3, five=days >= 5)
    return dict(
        representative=ids[0],
        members=ids,
        also_in=a.PRODUCT,
        tier=r["tier"],
        cat=r["cat"],
        tracked=r["tracked"],
        vertical_per_lap_m=r["vert_above_snowline_m"],
        laps_per_day=a.us.CFG["laps"],
        return_vertical_m=r["return_15_25_m"],
        return_tier="pass" if r["gates"]["intermediate"] else "discretion",
        steep_max_run_m=r["steep_max_run_m"],
        capacity=models,
        road_m=r["road_m"],
        winter_status="unknown",
        lift=r["lift"],
        view_rays=r["view_rays"],
        composite=composite(r, reps, interval),
    )


DETAIL = "return_line length_m mean_deg max_deg return_steep_run_m steep_pct chord_m grade_deg".split()


def assemble(rows, audit, land, access, terrain_data, free_before, scratch_bytes=0):
    buckets = groups(rows)
    reps = [b[0] for b in buckets]
    sites = []
    for b in buckets:
        r = b[0]
        key = a.identity(r)
        trace = terrain_data[key]
        missing = [] if trace else [t for t in a.mt.tiles(extent(r["seed"], audit).bounds) if not tile(t)]
        base = base_profile(b, reps, access[key]["storm"]["snwd"]["interval"])
        sites.append(
            dict(
                base,
                **access[key],
                **land[key],
                **(trace or dict.fromkeys(DETAIL)),
                profile="complete" if trace else "partial",
                missing_tiles=missing,
            )
        )
    sites.sort(key=lambda s: (s["tier"] != "pass", -s["composite"], s["representative"]))
    result = dict(
        sites=sites,
        sources=SOURCES,
        weights={k: dict(points=v, source=why) for k, (v, why) in WEIGHTS.items()},
        winter_search=SEARCH,
        free_before=free_before,
        free_after=guard(),
        scratch_bytes=scratch_bytes,
    )
    validate(result, rows)
    a.mt.save(FILE, a.stamped(PRODUCT, result))


def build():
    free = guard()
    rows = a.read(OUT / "index.json")["rows"]
    reps = [b[0] for b in groups(rows)]
    audit = a.read(OUT / "assemblies.json")
    access = {
        a.identity(r): dict(
            road_classes=roads(r, extent(r["seed"], audit)),
            maintenance=winter(r),
            storm=a.us.weather(r["station"]),
        )
        for r in reps
    }
    assemble(rows, audit, lands(reps), access, dem(reps, audit), free)


# Only reviewed public features, codes and numerical measurements may be added.
UNITS = {
    "Beaverhead National Forest",
    "Boise National Forest",
    "Bridger National Forest",
    "Clearwater National Forest",
    "Gallatin National Forest",
    "Payette National Forest",
    "St. Joe National Forest",
}
WILD = {
    "Absaroka-Beartooth Wilderness",
    "Bridger Wilderness",
    "Cabinet Mountains Wilderness",
    "Frank Church-River Of No Return Wilderness",
    "Gros Ventre Wilderness",
    "Hells Canyon Wilderness",
    "Lee Metcalf Wilderness",
    "Scapegoat Wilderness",
    "Selway-Bitterroot Wilderness",
}


def number(value):
    return type(value) in (float, int) and math.isfinite(value)


def validate(data, rows):
    import re

    if (
        set(data) != set("sites sources weights winter_search free_before free_after scratch_bytes".split())
        or data["sources"] != SOURCES
        or data["winter_search"] != SEARCH
        or data["weights"] != {k: dict(points=v, source=why) for k, (v, why) in WEIGHTS.items()}
        or min(data["free_before"], data["free_after"]) < 5 * 2**30
        or not 0 <= data["scratch_bytes"] <= 2 * 2**30
    ):
        raise ValueError("Profile metadata")
    buckets = groups(rows)
    reps = [g[0] for g in buckets]
    sites = data["sites"]
    if (
        len(sites) != len(reps)
        or {s["representative"] for s in sites} != {a.identity(r) for r in reps}
        or sites != sorted(sites, key=lambda s: (s["tier"] != "pass", -s["composite"], s["representative"]))
    ):
        raise ValueError("Site coverage")
    for b in buckets:
        r = b[0]
        s = next(x for x in sites if x["representative"] == a.identity(r))
        storm = s["storm"]
        if (
            set(storm) != {"triplet", "ghcn_id", "elev_m", "snwd", "wteq"}
            or not re.fullmatch(r"\d+:(MT|ID|WY):SNTL", storm["triplet"])
            or storm["ghcn_id"] != r["station"]
            or not number(storm["elev_m"])
        ):
            raise ValueError("Station")
        for m in ("snwd", "wteq"):
            if set(storm[m]) != {"interval", "pairs", "winters", "median"} or any(
                v is not None and not number(v) for v in storm[m].values()
            ):
                raise ValueError("Storm")
        base = base_profile(b, reps, storm["snwd"]["interval"])
        extra = "profile missing_tiles road_classes maintenance storm usfs_shared_m public_shared_m usfs_gap_within_50_m usfs_units agencies inholding wilderness_m wilderness"
        if set(s) != set(base) | set(extra.split()) | set(DETAIL) or any(
            s[k] != v for k, v in base.items()
        ):
            raise ValueError("Decision or fields")
        if (
            not set(s["road_classes"]) <= {"S1100", "S1200", "S1400"}
            or not s["road_classes"]
            or not set(s["maintenance"]) <= {MDT, PARK}
            or not all(type(v) == int and v >= 0 for v in s["maintenance"].values())
        ):
            raise ValueError("Road")
        gap = s["usfs_gap_within_50_m"]
        if (
            not set(s["agencies"]) <= {"USFS", "BLM", "SDOL", "SLB", "UNK"}
            or not set(s["usfs_units"]) <= UNITS
            or s["wilderness"] not in WILD
            or not number(s["wilderness_m"])
            or s["wilderness_m"] < 0
            or not 0 <= s["usfs_shared_m"] <= s["public_shared_m"]
            or s["inholding"] != r["inholding"]
            or (gap is not None) != r["usfs_adjacent"]
            or ("USFS" in s["agencies"]) != r["usfs_adjacent"]
            or gap is not None
            and not 0 <= gap <= 50
            or s["usfs_shared_m"]
            and gap != 0
        ):
            raise ValueError("Fee evidence")
        if not all(re.fullmatch(r"n\d\dw\d{3}", t) for t in s["missing_tiles"]):
            raise ValueError("Tile")
        if s["profile"] == "partial":
            if not s["missing_tiles"] or any(s[k] is not None for k in DETAIL):
                raise ValueError("Partial")
            continue
        if (
            s["profile"] != "complete"
            or s["missing_tiles"]
            or not all(number(x) for x in s["grade_deg"])
            or not all(number(s[k]) for k in DETAIL if k not in ("return_line", "grade_deg"))
            or not all(len(pt) == 2 and all(number(x) for x in pt) for pt in s["return_line"])
        ):
            raise ValueError("Terrain")
        p = a.swan.project(r["geometry"])
        line = transform(a.mt.project, sh.LineString(s["return_line"]))
        if (
            abs(line.length - s["length_m"]) > 0.001
            or not p.buffer(0.001).covers(line)
            or not 15 <= s["mean_deg"] <= s["max_deg"] <= 25
            or not 0 <= s["steep_pct"] <= 100
            or len(s["grade_deg"]) != math.ceil(s["chord_m"] / 10)
        ):
            raise ValueError("Terrain line")


def check(folder=OUT):
    validate(a.payload(PRODUCT, a.read(folder / "sites.json")), a.read(folder / "index.json")["rows"])


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
    elif sys.argv[1:] == ["check"]:
        check()
    else:
        raise SystemExit("Specify build or check")
