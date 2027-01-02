"""Whole SGID geometries. Never read an R0 mask or require a bottom above snow."""

from live117 import *
import grid, proxy, native, gzip, math
from collections import defaultdict
from rasterio.features import geometry_mask
from rasterio.warp import reproject, Resampling
import snowrecon_search_gate2 as gate
import rasterio
from shapely.ops import transform

regions = {
    "Wasatch / Bear River": [
        "Cache",
        "Rich",
        "Weber",
        "Morgan",
        "Davis",
        "Summit",
        "Wasatch",
    ],
    "Uintas": ["Duchesne", "Daggett", "Uintah"],
}
cal = read("data/gate74d/calibration.json")["corridor"]["calibration"]


def exclusions():
    old = set(grid.load(Path("data/ut71/prior.json.gz")))
    for key in [*read("data/ut110/population.json"), *read("data/ut71/cards.json")]:
        old.update(key.split("|")[-1].split("+"))
    old.update(ids)
    for group in read("data/ut108/review.json")["excluded"].values():
        for k in group:
            old.update(k.split("|")[-1].split("+"))
    for r in prior("ring"):
        old.add(r["lot"])
    for p in Path("data/ut114").glob("*-block.json"):
        old.update(read(p)["lots"])
    for p in Path("data").glob("ut*/review.json"):
        if p.parent.name == "ut71":
            continue
        old.update(
            re.findall(
                r"(?<![0-9])(?:[0-9]{2}-[0-9]{3}-[0-9]{4}|[0-9]{2}-[0-9]{4}-[0-9]{4}|23[0-9]{7}|CD-\d+)(?![0-9])",
                p.read_text(),
            )
        )
    return old


def cached(c):
    d = defaultdict(list)
    for f in sorted(grid.W.glob(c + ".*.geo.gz")):
        for i, g in grid.load(f)["rows"]:
            if (
                i
                and re.fullmatch("[a-zA-Z0-9./ -]+", i)
                and any(x.isdigit() for x in i)
            ):
                d[i].append(sh.make_valid(sh.geometry.shape(g)))
    return {i: sh.union_all(gs) for i, gs in d.items()}


def coarse(p):
    g = transform(grid.inv, p)
    z, t = proxy.raster(g)
    a, b, c, d = p.buffer(25).bounds
    dest = np.full((math.ceil((d - b) / 10), math.ceil((c - a) / 10)), np.nan)
    dst = n.from_origin(a, d, 10, 10)
    reproject(
        z,
        dest,
        src_transform=t,
        src_crs=4326,
        dst_transform=dst,
        dst_crs=32612,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    pix = dest[geometry_mask([p], dest.shape, dst, invert=True)]
    if not len(pix) or not np.isfinite(pix).all():
        raise ValueError("coverage")
    v = next(gate.paths(dest, dst, footprint=p), None)
    drop = v["drop_m"] if v else 0
    return dict(
        proxy_m=drop,
        r_median_m=cal["median"] * drop,
        r_p90_m=cal["p90"] * drop,
        high_m=float(pix.max()),
        low_m=float(pix.min()),
    )


def inventory():
    assert get117("calibration") == load116("calibration")
    old = exclusions()
    out = []
    for region, cs in regions.items():
        for c in cs:
            lots = cached(c)
            group = []
            for i, g in sorted(lots.items()):
                r = dict(region=region, county=c, lot=i, area_m2=g.area)
                if i in old:
                    r.update(status="prior or excluded ID")
                else:
                    try:
                        r.update(coarse(g), status="ranked")
                    except Exception as ex:
                        r.update(status="pending 10 m · " + type(ex).__name__)
                group.append(r)
            out += group
            print(
                c,
                len(lots),
                Counter(r["status"] for r in group),
                max([r.get("proxy_m", 0) for r in group]),
                flush=True,
            )
            write(W / "inventory", out)
    grid.dump(D / "inventory.json.gz", out)


if __name__ == "__main__":
    inventory()
