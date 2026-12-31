"""Offline SNTL fits only, before any parcel work."""

from pathlib import Path
from functools import lru_cache
from unittest.mock import patch
import ast, json, math
import shapely as sh
from shapely.ops import transform
from pyproj import Transformer
from floor64 import read, ak
import snowrecon_us_gates as us

D = Path(__file__).parent
W = Path(".west/mask70")


def save(path, d):
    path.write_text(json.dumps(d, allow_nan=False, separators=(",", ":")) + "\n")


def project(a, b):
    return Transformer.from_crs(a, b, always_xy=True).transform


def cached(name, url):
    return (us.sl.CACHE / name).read_text()


@lru_cache(None)
def alaska():
    base = read("data/snowrecon_us_ak_snowfit.json")
    result = read("data/snowrecon_us_ak_snowfit_2.json")
    loc = {s["id"]: s for s in base["stations"]}
    stations = [{**loc[s["id"]], **s} for s in result["stations"] if s["eligible"]]
    assert len(stations) == 37 and all(
        s["source"] == "ghcn" and s["ghcn_id"].startswith("USS") for s in stations
    )
    return stations


def fits(region, x, y):
    with patch.object(us.sl, "fetch", cached):
        if region == "AK":
            f = ak.local(alaska(), y, x)
            ids = f["stations"]
        else:
            f = us.floor(y, x, 60)
            ids = [s["id"] for s in f["stations"]]
    return dict(n=f["n"], r2=f["r2"], floor_m=f["floor_m"], stations=ids)


def qualifies(v):
    return v["n"] >= 6 and (v["r2"] or 0) >= 0.4 and v["floor_m"] is not None


def windows():
    mod = ast.parse(Path("scripts/snowrecon_nevada.py").read_text())
    boxes = ast.literal_eval(
        next(
            a.value
            for a in mod.body
            if isinstance(a, ast.Assign)
            and getattr(a.targets[0], "id", None) == "WINDOWS"
        )
    )
    return {
        k: v
        for k, v in boxes.items()
        if k
        in (
            "Ruby",
            "East Humboldt",
            "Jarbidge",
            "Independence",
            "Toiyabe North",
            "Toiyabe South",
            "Santa Rosa",
        )
    }


def feature(g, props, epsg):
    return dict(
        type="Feature",
        properties=props,
        geometry=sh.geometry.mapping(
            transform(project(epsg, 4326), sh.segmentize(g, 1000))
        ),
    )


def domains():
    cells = read("data/snowrecon_us_ak_snowfit.json")["regions"]["Southcentral"][
        "cells"
    ]
    q = read("data/snowrecon_us_ak_snowfit_2.json")["after"]["Southcentral"][
        "qualified_cells"
    ]
    areas = {}
    features = []
    for i, c in enumerate(cells):
        f = fits("AK", c["lon"], c["lat"])
        if qualifies(f):
            x, y = c["x"], c["y"]
            half = ak.STEP / 2
            areas[i] = sh.box(x - half, y - half, x + half, y + half)
            features.append(
                feature(areas[i], dict(index=i, lat=c["lat"], lon=c["lon"], **f), 3338)
            )
    assert list(areas) == q and len(q) == 9
    save(D / "ak0b.geojson", dict(type="FeatureCollection", features=features))
    nv = {
        k: transform(project(4326, 32611), sh.segmentize(sh.box(*b), 0.005))
        for k, (_, b) in windows().items()
    }
    return {
        "NV": (32611, nv),
        "AK": (3338, {"Southcentral": sh.union_all(list(areas.values()))}),
    }


def generate():
    assert us.CFG["radius_km"] == 60
    features = []
    for region, (epsg, areas) in domains().items():
        inv = project(epsg, 4326)
        nodes = []
        for name, p in areas.items():
            a, b, c, d = p.bounds
            cells = []
            start = len(nodes)
            for x in range(math.floor(a / 2000) * 2000, math.ceil(c), 2000):
                for y in range(math.floor(b / 2000) * 2000, math.ceil(d), 2000):
                    if not p.covers(sh.Point(x, y)):
                        continue
                    lon, lat = inv(x, y)
                    f = fits(region, lon, lat)
                    nodes.append(dict(range=name, x=x, y=y, lon=lon, lat=lat, **f))
                    if qualifies(f):
                        cells.append(sh.box(x - 1000, y - 1000, x + 1000, y + 1000))
            geom = sh.union_all(cells).intersection(p)
            print(name, len(nodes) - start, len(cells), geom.area / 1e6, flush=True)
            if cells:
                features.append(
                    feature(
                        geom,
                        dict(
                            region=region,
                            range=name,
                            qualified=len(cells),
                            area_m2=geom.area,
                        ),
                        epsg,
                    )
                )
        if region == "NV":
            invt = us.inventory()
            catalog = {i: invt[i][0] for n in nodes for i in n["stations"]}
        else:
            catalog = {s["id"]: s["ghcn_id"] for s in alaska()}
        assert all(s.startswith("USS") for s in catalog.values())
        save(
            D / f"{region}.json",
            dict(epsg=epsg, step_m=2000, stations=catalog, nodes=nodes),
        )
    save(D / "mask.geojson", dict(type="FeatureCollection", features=features))


if __name__ == "__main__":
    generate()
