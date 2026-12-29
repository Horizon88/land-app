"""Offline Wyoming screening atlas. Never add rejected options to Plot Swipe."""

import hashlib
import json
import math
import re

import numpy as np
from PIL import Image
import rasterio
from rasterio.transform import from_bounds
from rasterio.warp import reproject, Resampling
from rasterio.windows import from_bounds as window
import shapely as sh
from shapely.geometry import box, shape

from snowrecon_core import local_crs, to_metres, from_metres
import snowrecon_wyoming as wy

OUT = wy.west.DOCS / "snowrecon_us/wyoming"
RADIUS = 2000


def background(ds, area, dest):
    """Draw slope and hillshade in Web Mercator, matching the Leaflet image bounds."""
    w = window(*area.bounds, transform=ds.transform).round_offsets().round_lengths()
    z = ds.read(1, window=w, boundless=True, masked=True).astype(float).filled(np.nan)
    dy, dx = np.gradient(z, abs(ds.transform.e), ds.transform.a)
    pitch = np.degrees(np.arctan(np.hypot(dx, dy)))
    shade = np.clip((0.7 + 0.5 * (dx + dy)) / np.sqrt(1 + dx**2 + dy**2), 0, 1)
    colors = np.array([[40, 69, 73], [67, 101, 102], [120, 103, 166], [159, 102, 204], [213, 132, 255]])
    rgb = colors[np.digitize(pitch, [15, 25, 30, 35])] * (0.45 + shade[..., None] * 0.79)
    rgb[~np.isfinite(z)] = [20, 34, 40]
    bounds = to_metres(area, 3857, ds.crs.to_epsg()).bounds
    size = 512
    dst = np.empty((3, size, size), dtype=np.uint8)
    reproject(
        np.clip(rgb, 0, 255).astype("uint8").transpose(2, 0, 1),
        dst,
        src_transform=ds.window_transform(w),
        src_crs=ds.crs,
        dst_transform=from_bounds(*bounds, size, size),
        dst_crs="EPSG:3857",
        resampling=Resampling.bilinear,
    )
    Image.fromarray(dst.transpose(1, 2, 0)).quantize(96).save(dest, optimize=True)
    return from_metres(box(*bounds), 3857).bounds


def draw(zone, rows):
    crs = local_crs(box(*wy.ZONES[zone][2]))
    field = wy.source(zone)[1]
    lots = [(a[field], g) for a, g in wy.features(zone, "lots") if g.is_valid and not g.is_empty]
    geometries = to_metres([g for _, g in lots], crs)
    tree = sh.STRtree(geometries)
    with rasterio.open(wy.path(zone, "dem")) as ds:
        for v in rows:
            ids = set(v["parcel"].split(" + "))
            poly = to_metres(sh.union_all([shape(g) for g in v["parcels"]]), crs)
            clip = poly.buffer(RADIUS).difference(poly.buffer(0.5))
            neighbors = [geometries[i] for i in sorted(tree.query(clip)) if lots[i][0] not in ids]
            edges = sh.intersection(sh.boundary(neighbors), clip)
            merged = sh.line_merge(sh.union_all(edges, grid_size=0.01))
            lines = [g for g in sh.get_parts(merged) if g.length >= 1]
            if not lines:
                raise ValueError("No neighbor lines for " + v["parcel"])
            v["neighbors"] = [np.round(np.asarray(g.coords), 7).tolist() for g in from_metres(lines, crs)]
            v["id"] = "W3-" + wy.ZONES[zone][0] + "-" + "-".join(v["parcel"].split(" + "))
            v["area"] = wy.ZONES[zone][1] + ", " + wy.ZONES[zone][0]
            dest = OUT / (v["id"] + ".png")
            v["bounds"] = background(ds, box(*poly.buffer(RADIUS).bounds), dest)
            v["sha256"] = hashlib.sha256(dest.read_bytes()).hexdigest()


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    results = json.loads((wy.CACHE / "results.json").read_bytes())
    rows = []
    for zone, stats in results.items():
        details = json.loads(wy.path(zone, "details").read_bytes())
        stats["selected"] = len(stats.pop("rows"))
        if details:
            print(zone, len(details), flush=True)
            draw(zone, details)
            rows.extend(details)
    data = dict(zones=results, rows=rows, thresholds=thresholds())
    (OUT / "screen.json").write_text(json.dumps(data, allow_nan=False, separators=(",", ":")) + "\n")


def thresholds():
    return {
        k: wy.CFG[k]
        for k in (
            "minimum_return_m",
            "minimum_vertical_m",
            "discretion_margin_m",
            "road_limit_m",
            "capacity_target_days",
        )
    }


def check(folder=OUT):
    """Validate the public schema, terrain decisions, and geometry without source downloads."""
    from check_snowrecon_privacy import coordinates, require

    data = json.loads((folder / "screen.json").read_bytes())
    require(
        set(data) == {"zones", "rows", "thresholds"}
        and data["thresholds"] == thresholds()
        and data["zones"].keys() == wy.ZONES.keys(),
        "Wyoming inventory",
    )
    numbers = set("road_m lat lon acres drop floor_m se_m n above_m ski_ac return_m capacity storm".split())
    flags = set("usfs blm cat steep lift tracked".split())
    fields = (
        numbers
        | flags
        | set("parcel zone tier binding_gate parcels station neighbors id area bounds sha256".split())
    )
    seen = set()
    for v in data["rows"]:
        require(
            set(v) == fields
            and all(v[k] is None or type(v[k]) in (int, float) and math.isfinite(v[k]) for k in numbers)
            and all(v[k] is None or type(v[k]) is bool for k in flags),
            "Wyoming fields",
        )
        require(
            v["zone"] in wy.ZONES and re.fullmatch(r"USS[0-9]{4}[A-Z][0-9]{2}S", v["station"]),
            "Wyoming station",
        )
        state, county, extent = wy.ZONES[v["zone"]]
        ids = v["parcel"].split(" + ")
        require(
            1 <= len(ids) == len(set(ids)) == len(v["parcels"]) <= 3
            and all(re.fullmatch(r"[A-Z0-9]{14,17}", i) for i in ids)
            and v["area"] == county + ", " + state
            and v["id"] == "W3-" + state + "-" + "-".join(ids)
            and v["id"] not in seen,
            "Wyoming identity",
        )
        seen.add(v["id"])
        for p in v["parcels"]:
            require(
                set(p) == {"type", "coordinates"}
                and p["type"] in ("Polygon", "MultiPolygon")
                and coordinates(p["coordinates"], 2 if p["type"] == "Polygon" else 3)
                and shape(p).is_valid,
                "Wyoming outline",
            )
        require(
            coordinates(v["neighbors"], 2) and all(len(line) >= 2 for line in v["neighbors"]),
            "Wyoming neighbor fields",
        )
        crs = local_crs(box(*extent))
        poly = to_metres(sh.union_all([shape(g) for g in v["parcels"]]), crs)
        center = from_metres(poly.centroid, crs)
        lines = to_metres(sh.MultiLineString(v["neighbors"]), crs)
        require(
            lines.is_valid
            and poly.disjoint(lines)
            and poly.buffer(RADIUS + 1).covers(lines)
            and abs(poly.area / wy.west.ACRE - v["acres"]) < 0.001
            and center.distance(sh.Point(v["lon"], v["lat"])) < 1e-7,
            "Wyoming cadastral context",
        )
        bounds = v["bounds"]
        require(
            len(bounds) == 4
            and all(type(n) in (int, float) and math.isfinite(n) for n in bounds)
            and box(*bounds).covers(from_metres(poly, crs)),
            "Wyoming bounds",
        )
        image = folder / (v["id"] + ".png")
        require(hashlib.sha256(image.read_bytes()).hexdigest() == v["sha256"], "Wyoming relief image")
        with Image.open(image) as im:
            require(im.format == "PNG" and im.size == (512, 512) and not im.info, "Wyoming image metadata")
            im.verify()
        gate = v["binding_gate"]
        if v["tier"] == "fail":
            require(
                (gate == "road" and v["road_m"] > wy.CFG["road_limit_m"])
                or (
                    gate == "floor"
                    and v["floor_m"] is not None
                    and (v["above_m"] < wy.MIN_RELIEF or v["ski_ac"] == 0)
                )
                or (
                    gate == "return"
                    and v["return_m"] < wy.CFG["minimum_return_m"] - wy.CFG["discretion_margin_m"]
                ),
                "Wyoming failed gate",
            )
        else:
            require(
                state == "ID"
                and gate == "tenure"
                and v["tier"] == "unverified"
                and v["cat"] is True
                and v["steep"] is False
                and v["road_m"] <= wy.CFG["road_limit_m"]
                and v["drop"] >= wy.MIN_RELIEF
                and v["return_m"] >= wy.CFG["minimum_return_m"] - wy.CFG["discretion_margin_m"]
                and (v["floor_m"] is None) == (v["above_m"] is None) == (v["capacity"] is None),
                "Unverified Idaho tenure",
            )
    require({p.stem for p in folder.glob("*.png")} == seen, "Wyoming images")
    for zone, s in data["zones"].items():
        metrics = set("queried screened relief_options evaluated n selected".split())
        require(
            set(s) == metrics | {"rejected", "floor_m", "overlaps"}
            and set(s["rejected"]) == {"road", "floor", "return"}
            and all(type(n) is int and n >= 0 for n in [*(s[k] for k in metrics), *s["rejected"].values()])
            and (s["floor_m"] is None or type(s["floor_m"]) in (int, float) and math.isfinite(s["floor_m"]))
            and isinstance(s["overlaps"], list)
            and all(re.fullmatch(r"[A-Z0-9]{14,17}", p) for p in s["overlaps"])
            and sum(s["rejected"].values()) + s["evaluated"] == s["relief_options"],
            "Wyoming counts",
        )
        rows = [v for v in data["rows"] if v["zone"] == zone]
        require(
            sum(v["tier"] != "fail" for v in rows) == s["selected"]
            and (wy.ZONES[zone][0] != "WY" or len(rows) == s["relief_options"]),
            "Wyoming map coverage",
        )
    print("Checked Wyoming and backup terrain maps", len(seen))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if not parser.parse_args().check:
        build()
    check()
