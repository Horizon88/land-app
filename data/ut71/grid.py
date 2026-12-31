"""Utah 2 km statewide grid. Offline GHCN only."""

from mask70 import (
    read,
    save,
    project,
    transform,
    us,
    cached,
    patch,
    qualifies,
    feature,
    sh,
    Path,
)
import numpy as np, fiona, gzip, json
from functools import lru_cache

D = Path(__file__).parent
W = Path(".west/ut71")
CACHE = Path.home() / ".cache/snowrecon/us"
xy = project(4326, 32612)
inv = project(32612, 4326)


def dump(path, obj):
    path.write_bytes(
        gzip.compress(
            json.dumps(obj, separators=(",", ":"), allow_nan=False).encode(), mtime=0
        )
    )


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def counties():
    with fiona.open("zip://" + str(CACHE / "tl_2025_us_county.zip")) as ds:
        return {
            f.properties["NAME"]: transform(xy, sh.geometry.shape(f.geometry))
            for f in ds
            if f.properties["STATEFP"] == "49"
        }


@lru_cache(None)
def stations():
    with patch.object(us.sl, "fetch", cached):
        return [
            (k, x, y)
            for k, (_, _, (y, x)) in sorted(us.inventory().items())
            if 36 < y < 43 and -116 < x < -108
        ]


@lru_cache(None)
def fit(ids):
    with patch.object(us.sl, "fetch", cached):
        r = us.fitted([us.annual(i) for i in ids if us.annual(i)])
    return dict(
        n=r["n"],
        r2=r["r2"],
        floor_m=r["floor_m"],
        stations=[i["id"] for i in r["stations"]],
    )


def local(x, y):
    return fit(
        tuple(
            k
            for k, a, b in stations()
            if abs(b - y) < 0.6
            and abs(a - x) < 0.8
            and us.sl.distance((y, x), (b, a)) <= 60
        )
    )


def generate():
    p = sh.union_all(list(counties().values()))
    sh.prepare(p)
    a, b, c, d = p.bounds
    rows = []
    cells = []
    for x in range(int(a // 2000) * 2000, int(c) + 1, 2000):
        for y in range(int(b // 2000) * 2000, int(d) + 1, 2000):
            if not sh.contains_xy(p, x, y):
                continue
            f = local(*inv(x, y))
            rows.append(dict(x=x, y=y, **f))
            if qualifies(f):
                cells.append(sh.box(x - 1000, y - 1000, x + 1000, y + 1000))
    catalog = {i: us.inventory()[i][0] for r in rows for i in r["stations"]}
    assert all(v.startswith("USS") for v in catalog.values())
    dump(
        D / "nodes.json.gz", dict(epsg=32612, step_m=2000, stations=catalog, nodes=rows)
    )
    mask = sh.union_all(cells).intersection(p)
    save(
        D / "mask.geojson",
        feature(
            mask, dict(nodes=len(rows), qualified=len(cells), area_m2=mask.area), 32612
        ),
    )
    print(len(rows), len(cells), mask.area)


if __name__ == "__main__":
    generate()
