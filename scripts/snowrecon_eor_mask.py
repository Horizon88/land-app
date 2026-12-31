"""Eastern Oregon R0 gate. Offline station cache and Census county boundaries only."""

import json, csv
from pathlib import Path
from functools import lru_cache
from unittest.mock import patch
import fiona
import numpy as np
import shapely as sh
from pyproj import Transformer
from shapely.ops import transform
import snowrecon_us_gates as us

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/snowrecon_us_eor_mask"
CACHE = Path.home() / ".cache/snowrecon"
COUNTIES = ["41063", "41001", "41061", "41023", "41059", "41025"]
STEP = 2000
project = Transformer.from_crs(4326, 32611, always_xy=True).transform
inverse = Transformer.from_crs(32611, 4326, always_xy=True).transform


def offline(name, url):
    return (us.sl.CACHE / name).read_text()


def qualifies(f):
    return f["n"] >= 6 and (f["r2"] or 0) >= 0.4 and f["floor_m"] is not None


def counties():
    with fiona.open("zip://" + str(CACHE / "us/tl_2025_us_county.zip")) as src:
        shapes = {
            r["properties"]["GEOID"]: transform(project, sh.geometry.shape(r["geometry"]))
            for r in src
            if r["properties"]["GEOID"] in COUNTIES
        }
    assert set(shapes) == set(COUNTIES)
    return shapes


@lru_cache(None)
def fit(keys):
    return us.fitted([us.annual(k) for k in keys if us.annual(k)])


@patch.object(us.sl, "fetch", offline)
def build():
    regions = counties()
    inventory = us.inventory()
    stations = {}
    cells = []
    stats = {}
    with (OUT / "nodes.csv").open("w") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["county", "easting", "northing", "n", "r2", "floor_m", "stations"])
        for code in COUNTIES:
            p = regions[code]
            x, y, X, Y = p.bounds
            a, b = (
                np.mgrid[np.ceil(x / STEP) : np.ceil(X / STEP), np.ceil(y / STEP) : np.ceil(Y / STEP)]
                * STEP
            )
            inside = sh.contains_xy(p, a, b)
            a, b = a[inside].astype(int), b[inside].astype(int)
            lon, lat = inverse(a, b)
            before = len(cells)
            local = [
                (k, point)
                for k, (_, _, point) in sorted(inventory.items())
                if lat.min() - 1 < point[0] < lat.max() + 1 and lon.min() - 2 < point[1] < lon.max() + 2
            ]
            for i, j, lng, lt in zip(a, b, lon, lat):
                f = fit(tuple(k for k, point in local if us.sl.distance((lt, lng), point) <= 60))
                keys = []
                for rec in f["stations"]:
                    k = rec["id"]
                    assert rec["ghcn_id"].startswith("USS")
                    stations[k] = dict(ghcn=rec["ghcn_id"], latlon=inventory[k][2], elev_m=rec["elev_m"])
                    keys.append(k)
                writer.writerow([code, i, j, f["n"], f["r2"], f["floor_m"], "|".join(keys)])
                if qualifies(f):
                    cells.append(sh.box(i - 1000, j - 1000, i + 1000, j + 1000))
            stats[code] = dict(nodes=len(a), qualified=len(cells) - before)
            print(code, stats[code], flush=True)
    union = sh.union_all(cells)
    features = []
    for code, p in regions.items():
        area = p.intersection(union)
        if area.area:
            features.append(
                dict(
                    type="Feature",
                    properties=dict(county=code, m2=area.area),
                    geometry=sh.geometry.mapping(transform(inverse, area)),
                )
            )
    for name, data in [
        ("mask.geojson", dict(type="FeatureCollection", features=features)),
        ("stations.json", dict(crs="EPSG:32611", step_m=STEP, stats=stats, stations=stations)),
    ]:
        (OUT / name).write_text(json.dumps(data, separators=(",", ":"), allow_nan=False) + "\n")


if __name__ == "__main__":
    build()
