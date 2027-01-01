"""Screen Grant footprints offline without intersecting a snow mask."""

import os

os.environ.setdefault("SNOW_NEIGHBOUR_WORK", ".west/grant118-scratch")
import numpy as np
import rasterio as rio
from rasterio.features import geometry_mask
from rasterio.warp import reproject, Resampling
import shapely as sh
from shapely.ops import transform
from unittest.mock import patch
import snowrecon_eor100 as e
import snowrecon_search_gate2 as gate
import snowrecon_us70 as ski
from snowrecon_field102 import permitted_footprint
from snowrecon_grant118 import D, W, US, read, save, start, close, inventory, SHARED

fs = e.fs
cal = read(US / "gate74/calibration.json")["corridor"]["calibration"]


def masks():
    with patch.dict(fs.SRC, {"or": ("wa-west", "", "", "")}), patch.object(
        fs.pyogrio.raw, "read", e._reader
    ):
        pad, own, mgr = fs.pad("or")
    trust = np.isin(mgr, ["SLB", "SDOL"])
    trees = {
        k: sh.STRtree(sh.get_parts(sh.make_valid(gs)))
        for k, gs in [("fee", pad[(own != "PVT") & ~trust]), ("trust", pad[trust])]
    }
    sma = [
        sh.from_wkb(p.read_bytes()) for p in sorted((SHARED[1] / "land").glob("sma*"))
    ]
    assert len(sma) == 4
    trees["sma"] = sh.STRtree(
        [transform(fs.xy, g) for g in sh.get_parts(sh.make_valid(sma))]
    )
    return trees


def land():
    start()
    with patch.object(ski, "W", W), patch.object(e, "W", W):
        ski.footprints()
        index = e.operating_index()
    trees = masks()
    data = read(D / "recovered.json")
    out = {}
    for k, row in data.items():
        raw = sh.from_wkb(row["shape"])
        p, layers = permitted_footprint(
            raw, {n: fs.clip(t, raw.envelope.buffer(10)) for n, t in trees.items()}
        )
        out[k] = dict(
            shape=sh.to_wkb(p, hex=True),
            layers=layers,
            area_m2=p.area,
            removed_m2=raw.area - p.area,
            **row["flags"],
            **e.screen(raw, index)
        )
    save(D / "land.json", out)
    close("land")


def proxy(p):
    files, tree = e.mosaics()
    geo = transform(fs.ll, p)
    ids = sorted(tree.query(geo))
    if not sh.union_all(tree.geometries[ids]).covers(geo):
        return dict(status="missing_cache")
    x, y, X, Y = p.bounds
    left, bottom = np.floor([x / 10, y / 10]) * 10 - 20
    right, top = np.ceil([X / 10, Y / 10]) * 10 + 20
    t = rio.transform.from_origin(left, top, 10, 10)
    z = np.full((int((top - bottom) / 10), int((right - left) / 10)), np.nan)
    for i in ids:
        with rio.open(files[i]) as src:
            a = np.empty_like(z)
            reproject(
                rio.band(src, 1),
                a,
                dst_transform=t,
                dst_crs=5070,
                dst_nodata=np.nan,
                resampling=Resampling.bilinear,
            )
            np.copyto(z, a, where=~np.isfinite(z))
    inside = geometry_mask([p], z.shape, t, invert=True)
    if not inside.any() or not np.isfinite(z[inside]).all():
        return dict(status="missing_cache")
    drop = next(gate.paths(z, t, footprint=p), {}).get("drop_m", 0.0)
    return dict(
        status="estimate",
        max_m=float(z[inside].max()),
        relief_m=float(np.ptp(z[inside])),
        return_m=drop,
        r_median=drop * cal["median"],
        r_p90=drop * cal["p90"],
    )


def run():
    start()
    data = read(D / "land.json")
    geom = {k: sh.from_wkb(row["shape"]) for k, row in data.items()}
    out = []
    import itertools

    raw = {
        k: sh.from_wkb(row["shape"]) for k, row in read(D / "recovered.json").items()
    }
    for group in read(D / "desk.json"):
        # The original graph indexed only the corners. Check transitive
        # same-record neighbour-to-neighbour edges within each component too.
        for triple in itertools.combinations(group["members"], 3):
            if list(triple) in group["layouts"] or not set(group["seeds"]).intersection(
                triple
            ):
                continue
            if (
                sum(
                    raw[i].boundary.intersection(raw[j].boundary).length > 0
                    for i, j in itertools.combinations(triple, 2)
                )
                >= 2
            ):
                group["layouts"].append(list(triple))
        for keys in group["layouts"]:
            p = sh.union_all([geom[k] for k in keys])
            row = dict(
                group=group["id"],
                lots=keys,
                fit=None,
                proxy=None,
                trigger=any(
                    data[k]["inside_or_5m"] or data[k]["run_or_lift_within_30m"]
                    for k in keys
                ),
            )
            out.append(row)
            if (
                p.is_empty
                or any(geom[k].is_empty for k in keys)
                or len(keys) > 1
                and any(
                    not any(geom[k].intersects(geom[j]) for j in keys if j != k)
                    for k in keys
                )
            ):
                row["status"] = "empty or disconnected after larger cuts"
                continue
            fit = row["fit"] = gate.site_fit(transform(fs.ll, p))
            est = row["proxy"] = proxy(p)
            if est["status"] == "estimate" and fit["floor_m"] is not None:
                est["margin_m"] = est["max_m"] - fit["floor_m"]
            row["status"] = (
                fit["status"]
                if fit["status"] != "qualified"
                else est["status"] if est["status"] != "estimate" else "TNM queue"
            )
    # A resampled mosaic must not erase an included subset's better path.
    for r in out:
        est = r["proxy"]
        if est and est["status"] == "estimate":
            subs = [
                x
                for x in out
                if set(x["lots"]) <= set(r["lots"])
                and (x["proxy"] or {}).get("status") == "estimate"
            ]
            best = max(subs, key=lambda x: x["proxy"]["return_m"])
            est.update(
                best_lots=best["lots"],
                best_m=best["proxy"]["return_m"],
                r_median=best["proxy"]["return_m"] * cal["median"],
                r_p90=best["proxy"]["return_m"] * cal["p90"],
            )
    out.sort(
        key=lambda r: (
            r["status"] != "TNM queue",
            (r["proxy"] or {}).get("margin_m", -1) < 0,
            -(r["proxy"] or {}).get("r_median", 0),
            len(r["lots"]),
            r["lots"],
        )
    )
    save(D / "layouts.json", out)
    close("screen")


if __name__ == "__main__":
    import sys

    for op in sys.argv[1:]:
        globals()[op]()
