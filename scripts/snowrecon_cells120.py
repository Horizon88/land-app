"""Locate cached terrain maxima, never parcel centres or route endpoints."""

import math
from pathlib import Path

import numpy as np
import rasterio as rio
import shapely as sh
from affine import Affine
from PIL import Image
from pyproj import Geod, Transformer
from rasterio.features import geometry_mask
from shapely.geometry import shape
from shapely.ops import transform
from snowrecon_sources120 import W, get, mtids, read, utlots

geo = Geod(ellps="WGS84")


def project(a, b):
    return Transformer.from_crs(a, b, always_xy=True).transform


def us(k):
    return read("docs/snowrecon_us/" + k + ".json")


def plots():
    inv = read(W / "inv")
    viewer = {r[0]: r[3] for t, rows in inv for r in rows if r[3]}
    groups = utlots()
    result = {}
    for i, key in groups.items():
        c, lots = key.split("|")
        p = W / ("ut-" + c)
        if p.exists() and all(k in read(p) for k in lots.split("+")):
            result[i] = sh.union_all(
                [sh.make_valid(shape(read(p)[k])) for k in lots.split("+")]
            )
    for i, v in enumerate(us("discretion-wy/cards").values(), 6):
        result[i] = transform(project(5070, 4326), shape(v["map"]["site"]))
    for i, key in [
        (9, "MT-4794AFC2C63919B1"),
        (41, "MB-25033610101010000-25033611101010000-25033614101010000"),
        (42, "ASM-ID-B64B7BA1A6FFC3E4"),
    ]:
        result[i] = shape(viewer[key])
    result[8] = shape(read("docs/dossiers/us-mt96.json")[0]["geometry"])
    result[22] = shape(
        viewer["MB-43159405101010000-43169529101010000-43169532101010000"]
    )
    for i, lots in mtids().items():
        if i != 9:
            result[i] = sh.union_all([shape(read(W / "mtpar")[k]) for k in lots])
    for i, key in [
        (1, "shoshone"),
        (2, "benewah"),
        (5, "nv-lots"),
        (19, "king"),
        (42, "adamslots"),
    ]:
        result[i] = sh.union_all([shape(v) for v in read(W / key).values()])
    for i, key in [(3, "RP38N14E270010A"), (10, "RP36N14E110010A")]:
        result[i] = shape(read(W / "id-lots")[key])
    kc = read(W / "koot")
    keys = ["48N01E345800"] + sorted(set(kc) - {"48N01E345800"})
    for i, v in enumerate(read("data/snowrecon_us_peaks118/peaks.json")[10:18], 11):
        result[i] = sh.union_all(
            [shape(kc[keys[int(x[1:]) - 1]]) for x in v["label"].split()[1].split("+")]
        )
    return result


half = math.pi * 6378137
width = 2 * half / 4096


def local(g):
    p = (
        Path.home()
        / ".cache/snowrecon/us/dem"
        / f"USGS_13_n{math.ceil(g.centroid.y)}w{math.ceil(-g.centroid.x)}.tif"
    )
    if p.exists():
        with rio.open(p) as ds:
            if sh.box(*ds.bounds).contains(g):
                return p


def tiles(g):
    a, b, c, d = transform(project(4326, 3857), g).bounds
    return [
        (x, y)
        for x in range(int((a + half) / width), int((c + half) / width) + 1)
        for y in range(int((half - d) / width), int((half - b) / width) + 1)
    ]


def tilepath(x, y):
    return W / f"t-{x}-{y}"


def download():
    for i, g in sorted(plots().items()):
        if i in (9, 42) or local(g) or (W / f"dem{i}").exists():
            continue
        for x, y in tiles(g):
            p = tilepath(x, y)
            if not p.exists():
                b = get(
                    p.name,
                    f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/12/{x}/{y}.png",
                )
                if b:
                    p.write_bytes(b)


def grids(i, g):
    if i == 9:
        a = np.load(W / "cal/grid.npz")
        yield a["z"], Affine(*a["t"][:6]), 32612, "Sweet Grass 3 m native-derived cache"
        return
    p = local(g) or W / f"dem{i}"
    if p.exists():
        with rio.open(p) as ds:
            win = rio.windows.from_bounds(
                *transform(project(4326, ds.crs), g).bounds, ds.transform
            )
            win = rio.windows.Window(
                math.floor(win.col_off),
                math.floor(win.row_off),
                math.ceil(win.width) + 2,
                math.ceil(win.height) + 2,
            )
            yield (
                ds.read(1, window=win, masked=True).filled(np.nan),
                ds.window_transform(win),
                ds.crs.to_epsg(),
                p.name,
            )
        return
    for x, y in tiles(g):
        p = tilepath(x, y)
        a = np.asarray(Image.open(p), dtype=float)
        yield (
            a[:, :, 0] * 256 + a[:, :, 1] + a[:, :, 2] / 256 - 32768,
            Affine(width / 256, 0, x * width - half, 0, -width / 256, half - y * width),
            3857,
            p.name,
        )


def high(i, g):
    options = []
    for a, t, epsg, src in grids(i, g):
        inside = geometry_mask(
            [transform(project(4326, epsg), g)], a.shape, t, invert=True
        )
        if not inside.any():
            continue
        if not np.isfinite(a[inside]).all():
            raise ValueError(i)
        z = a[inside].max()
        for r, c in zip(*np.where(inside & (a == z))):
            xy = project(epsg, 4326)(*(t * (c + 0.5, r + 0.5)))
            assert g.covers(sh.Point(xy))
            options.append(
                {
                    "source": src,
                    "epsg": epsg,
                    "affine": list(t)[:6],
                    "cell": [int(r), int(c)],
                    "point": xy,
                    "z": float(z),
                }
            )
    options.sort(key=lambda v: -v["z"])
    top = options[0]
    top["ties"] = sum(o["z"] == top["z"] for o in options)
    return top


def candidates():
    peaks = [
        (state, *v)
        for state in ["MT", "WY", "UT", "WA", "ID", "NV"]
        for v in read(
            W / ("gnis-" + state) if (W / ("gnis-" + state)).exists() else W / state
        )
    ]
    rows = {}
    for i, g in plots().items():
        if i == 42:
            continue
        h = high(i, g)
        x, y = h["point"]
        nearby = []
        for state, k, name, a, b in peaks:
            if abs(x - a) > 0.16 or abs(y - b) > 0.11:
                continue
            az, _, d = geo.inv(x, y, a, b)
            if d <= 10000:
                nearby.append(
                    {
                        "gnis": k,
                        "summit": name,
                        "state": state,
                        "point": [a, b],
                        "bearing_deg": az % 360,
                        "distance_m": d,
                    }
                )
        rows[i] = {"origin": h, "nearby": sorted(nearby, key=lambda n: n["distance_m"])}
    return rows


def profiles():
    rows = read(W / "origins")
    for k, v in sorted(
        rows.items(), key=lambda e: (e[0] not in ("6", "7", "9"), int(e[0]))
    ):
        xy = v["origin"]["point"]
        n = v["nearby"][0]
        line = sh.LineString([xy, n["point"]])
        if local(line):
            continue
        for x, y in tiles(line):
            p = tilepath(x, y)
            if not p.exists():
                b = get(
                    p.name,
                    f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/12/{x}/{y}.png",
                )
                if b:
                    p.write_bytes(b)


def profile(origin, n):
    xy = origin["point"]
    line = sh.LineString([xy, n["point"]])
    d = n["distance_m"]
    pts = [xy, *geo.npts(*xy, *n["point"], max(1, math.ceil(d / 10) - 1)), n["point"]]
    p = local(line)
    if p:
        with rio.open(p) as ds:
            z = np.array([t[0] for t in ds.sample(pts)])
    else:
        fn = project(4326, 3857)
        samples = []
        for x, y in (fn(*pt) for pt in pts):
            a, b = (x + half) / width, (half - y) / width
            samples.append((int(a), int(b), int((a % 1) * 256), int((b % 1) * 256)))
        if any(not tilepath(x, y).exists() for x, y, c, r in samples):
            return None
        grids = {
            (x, y): np.asarray(Image.open(tilepath(x, y)), dtype=float)
            for x, y in {(x, y) for x, y, c, r in samples}
        }
        z = np.array(
            [
                grids[x, y][r, c, :3] @ [256, 1, 1 / 256] - 32768
                for x, y, c, r in samples
            ]
        )
    if not np.isfinite(z).all() or z.min() < 0:
        return None
    return {
        "source": p.name if p else "Terrarium z12",
        "ground_m": float(z[-1]),
        "obstruction_m": float(max(z - np.linspace(z[0] + 2, z[-1], len(z)))),
    }


def evaluate(k, r):
    records = []
    for n in r["nearby"]:
        s = profile(r["origin"], n)
        association = "unresolved"
        if n["distance_m"] <= 30:
            association = "coincident"
        elif s and s["ground_m"] > r["origin"]["z"] and s["obstruction_m"] == 0:
            association = "possible"
        records.append(dict(**n, profile=s, association=association))
    best = next((n for n in records if n["association"] != "unresolved"), records[0])
    return {"origin": r["origin"], "peak": best, "alternatives": records}


def export(i, g):
    """Single 10 m 3DEP screen, never native eligibility evidence."""
    p = W / f"dem{i}"
    if p.exists():
        return
    crs = 32600 + int((180 + g.centroid.x) // 6) + 1
    a, b, c, d = transform(project(4326, crs), g).bounds
    box = [
        int(a // 10) * 10 - 10,
        int(b // 10) * 10 - 10,
        int(c // 10) * 10 + 20,
        int(d // 10) * 10 + 20,
    ]
    w, h = (box[2] - box[0]) // 10, (box[3] - box[1]) // 10
    payload = get(
        f"dem{i}",
        "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage",
        {
            "bbox": ",".join(map(str, box)),
            "bboxSR": crs,
            "imageSR": crs,
            "size": f"{w},{h}",
            "format": "tiff",
            "pixelType": "F32",
            "interpolation": "RSP_NearestNeighbor",
            "f": "image",
        },
        12000000,
    )
    if payload and payload[:2] in (b"II", b"MM"):
        p.write_bytes(payload)
