"""Operating-area sensitivity check. Never writes a deck or supplies a gating fit."""

import hashlib
import json
import math
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import requests
from rasterio.features import geometry_mask
from rasterio.io import MemoryFile
from shapely.geometry import Polygon

import snowrecon_core as core
import snowrecon_us_gates as us
from snowrecon_inholdings import DEM
from snowrecon_ladder_controls import SITES

PRODUCT = "data/snowrecon_us_ladder_validation.json"
OUT = us.ROOT / PRODUCT
CACHE = Path.home() / ".cache/snowrecon"
RUNGS = ("R0", "R1", "R2")
EXTRA = {
    1228627171: "MT",
    1254863688: "MT",
    1388573249: "MT",
    1388583977: "ID",
    1225427361: "MT",  # Lookout Pass centroid, TIGERweb State_County
    1470441271: "ID",
    1244099443: "ID",
    1074335726: "WY",
    1306486693: "OR",
    826310580: "OR",
    1458661286: "WA",
}
CARDS = (
    "13136604101030000",
    "13146721101410000",
    "13146709101190000",
    "13146733101270000",
    "13146709101240000",
)


def outline(key, cache):
    query = f'[out:json][timeout:30];way({key})["landuse"="winter_sports"];out geom;'
    try:
        (way,) = core.overpass(query, timeout=38, cache=cache, max_age=None)["elements"]
    except OSError:
        # Reuse the discovery responses for these two ways if Overpass is rate limited.
        names = {1306486693: "Bachelor", 1458661286: "Bluewood"}
        if key not in names:
            raise
        lookup = f'[out:json][timeout:30];way["landuse"="winter_sports"]["name"~"{names[key]}",i](37,-123,49,-109);out geom;'
        (way,) = [w for w in core.overpass(lookup, cache=cache, max_age=None)["elements"] if w["id"] == key]
    pts = [(v["lon"], v["lat"]) for v in way["geometry"]]
    poly = Polygon(pts)
    if (
        way["id"] != int(key)
        or way["tags"]["landuse"] != "winter_sports"
        or pts[0] != pts[-1]
        or not poly.is_valid
    ):
        raise ValueError(key)
    return way["tags"]["name"], poly


def window(projected, crs, pad=100):
    left, bottom, right, top = projected.buffer(pad).bounds
    w, h = math.ceil((right - left) / 10), math.ceil((top - bottom) / 10)
    bounds = (left, bottom, left + 10 * w, bottom + 10 * h)
    if max(w, h) > 2048:
        raise ValueError("Oversized control")
    response = requests.get(
        DEM,
        params=dict(
            bbox=",".join(map(str, bounds)),
            bboxSR=crs,
            imageSR=crs,
            size=f"{w},{h}",
            format="tiff",
            pixelType="F32",
            f="image",
        ),
        timeout=45,
    )
    response.raise_for_status()
    with MemoryFile(response.content) as mem, mem.open() as ds:
        if (
            ds.crs.to_epsg() != crs
            or ds.shape != (h, w)
            or not np.allclose(ds.bounds, bounds, rtol=0, atol=0.1)
        ):
            raise ValueError("Misaligned DEM")
        z = ds.read(1, masked=True).astype(float).filled(np.nan)
        mask = geometry_mask([projected], z.shape, ds.transform, invert=True)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 10))))
        if not mask.any() or not np.all(z[mask] > 0) or not np.isfinite(slope[mask]).all():
            raise ValueError("Incomplete DEM")
        return z, mask, slope, 100


def terrain(poly):
    crs = core.local_crs(poly)
    projected = core.to_metres(poly, crs)
    left, bottom, right, top = core.from_metres(projected.buffer(100), crs).bounds
    # Give the original calibration routine only complete local sets. Never invoke its downloader.
    with tempfile.TemporaryDirectory() as folder:
        for y in range(math.floor(bottom) + 1, math.ceil(top) + 1):
            for x in range(math.ceil(-right), math.ceil(-left) + 1):
                name = f"n{y}w{x}.tif"
                src = CACHE / "us-controls" / name
                if not src.is_file():
                    src = CACHE / "us/dem" / ("USGS_13_" + name)
                if not src.is_file():
                    for pad in (100, 120, 150):
                        try:
                            return "3DEP ImageServer", window(projected, crs, pad)
                        except (requests.RequestException, OSError, ValueError):
                            if pad == 150:
                                raise
                (Path(folder) / name).symlink_to(src)
        inputs = defaultdict(dict)
        grid = us.control_terrain(Path(folder), poly, inputs)
        return "USGS_13 " + ", ".join(inputs["3dep"]), grid


def leave_out(stations):
    floors = {
        s["id"]: us.fitted(stations[:i] + stations[i + 1 :])["floor_m"] for i, s in enumerate(stations)
    }
    valid = [h for h in floors.values() if h is not None]
    return dict(
        by_omitted_station_m=floors,
        qualified=len(valid),
        spread_m=max(valid) - min(valid) if len(valid) >= 2 else None,
    )


def ladder(lat, lon, state, crest, grid=None):
    result = {}
    for rung, f in us.station_ladder(lat, lon, state, crest).items():
        row = {k: v for k, v in f.items() if k != "stations"}
        row["leave_one_out"] = leave_out(f["stations"])
        if grid is not None:
            row.update(us.above_floor(grid, f))
            row["floor_tier"] = us.floor_test(row)[1]
        result[rung] = row
    return result


def control(key, state, cache, name=None, crest=None):
    label, poly = outline(key, cache)
    lat, lon = poly.centroid.y, poly.centroid.x
    lines = us.CFG["diagnostics"]["crests"]
    if not crest:
        crest = min(lines, key=lambda k: min(us.sl.distance((lat, lon), p) for p in lines[k]["line"]))
    try:
        source, grid = terrain(poly)
    except (requests.RequestException, OSError, ValueError) as e:
        print(label, type(e).__name__, flush=True)
        source, grid = "no_dem", None
    fits = ladder(lat, lon, state, crest, grid)
    base = top = None
    if grid is None:
        for f in fits.values():
            f["floor_tier"] = "no_dem"
    else:
        z, mask = grid[:2]
        base, top = float(z[mask].min()), float(z[mask].max())
    print(label, source, base, top, flush=True)
    return name or label, dict(
        osm_way=int(key),
        polygon_sha256=hashlib.sha256(poly.wkb).hexdigest(),
        lat=lat,
        lon=lon,
        state=state,
        crest=crest,
        crest_selection="original" if name else "nearest configured vertex",
        crest_vertex_km=min(us.sl.distance((lat, lon), p) for p in lines[crest]["line"]),
        dem_source=source,
        base_m=base,
        top_m=top,
        rungs=fits,
    )


def controls(cache):
    ref = json.loads((us.ROOT / "data/snowrecon_us_calibration.json").read_bytes())
    result = {}
    for name, (state, crest) in SITES.items():
        old = ref["controls"][name]
        key = old["osm_way"]
        _, site = control(key, state, cache, name, crest)
        if site["polygon_sha256"] != ref["control_inputs"]["ways"][str(key)]["sha256"]:
            raise ValueError((name, "changed polygon"))
        if any(site["rungs"]["R0"][k] != old[k] for k in ("n", "r2", "floor_m", "se_m", "floor_tier")):
            raise ValueError((name, "R0 regression"))
        result[name] = site
    for key, state in EXTRA.items():
        name, site = control(key, state, cache)
        result[name] = site
    return result


def bitterroot(rows, sites):
    cards = {}
    for key in CARDS:
        (row,) = [r for r in rows if r["ids"] == [key]]
        fits = ladder(row["lat"], row["lon"], "MT", "bitterroot")
        for f in fits.values():
            h = f["floor_m"]
            # Published endpoints bound vertical but do not establish ski acreage.
            drop = None if h is None else max(0.0, row["high"] - max(row["low"], h))
            f["vertical_bound_m"] = drop
            f["bound_result"] = (
                "unverified"
                if drop is None
                else ("fail" if drop < us.CFG["minimum_vertical_m"] else "needs terrain")
            )
        cards[key] = dict(lat=row["lat"], lon=row["lon"], low=row["low"], high=row["high"], rungs=fits)
    verdict = {}
    for rung in RUNGS:
        fits = [c["rungs"][rung] for c in cards.values()]
        floors = [f["floor_m"] for f in fits if f["floor_m"] is not None]
        failed = sum(f["bound_result"] == "fail" for f in fits)
        verdict[rung] = (
            f"{failed} of {len(cards)} below the vertical cutoff, {len(cards)-len(floors)} unverified."
        )
        if floors:
            verdict[rung] += f" Fitted floors span {min(floors):.1f}–{max(floors):.1f} m."
    comparison = {
        name: {
            r: {k: f[k] for k in ("floor_m", "se_m", "floor_tier")}
            | {"spread_m": f["leave_one_out"]["spread_m"]}
            for r, f in sites[name]["rungs"].items()
        }
        for name in ("Lost Trail", "Montana Snowbowl")
    }
    return dict(
        ward=dict(lat=46.25, lon=-114.23, rungs=ladder(46.25, -114.23, "MT", "bitterroot")),
        cards=cards,
        comparison=comparison,
        verdict=verdict,
    )


def summarize(sites):
    result = {}
    for rung in RUNGS:
        fits = [s["rungs"][rung] for s in sites.values()]
        counts = Counter(f["floor_tier"] for f in fits)
        result[rung] = dict(
            passes=counts["pass"],
            false_negatives=counts["fail"],
            unverified=counts["unverified"],
            no_dem=counts["no_dem"],
            fits_losing_qualification=sum(
                f["floor_m"] is not None and f["leave_one_out"]["qualified"] < f["n"] for f in fits
            ),
        )
    return result


def report(sites, rows):
    return dict(
        diagnostic=True,
        geometry_source="© OpenStreetMap contributors, ODbL. Operating ski area winter_sports ways.",
        summary=summarize(sites),
        interpretation="Operating areas test false negatives only. No negative controls or independent snowfall truth. Keep R0 as the only gating fit.",
        r1_scope="Expanded sites use the nearest configured crest vertex, which can be outside the local range. Treat these as sensitivity probes only.",
        original_controls=summarize({k: sites[k] for k in SITES}),
        bitterroot=bitterroot(rows, sites),
        controls=sites,
    )


def main():
    cache = CACHE / "ladder-validation"
    sites = controls(cache)
    rows = json.loads((us.ROOT / "docs/bitterroot/index.json").read_bytes())["rows"]
    data = us.stamped(PRODUCT, report(sites, rows))
    OUT.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    print(
        "Raster scratch 0 bytes (memory only). OSM cache bytes",
        sum(p.stat().st_size for p in cache.glob("*.json")),
    )


if __name__ == "__main__":
    main()
