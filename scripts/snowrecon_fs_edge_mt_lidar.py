"""Recheck the five Montana forest-edge coverage exceptions without changing tiers."""

import json
import math
import time
from hashlib import sha256
from unittest.mock import patch

import numpy as np
import requests
import shapely as sh
import snowrecon_fs_edge_corners as edge
from shapely.ops import transform

OUT = edge.ROOT / "data/snowrecon_us_fs_edge_mt_lidar.json"
PRIMARY = "Digital Elevation Model (DEM) 1 meter"
SEAMLESS = "Seamless 1-m DEM (S1M)"
TNM = edge.west.rt.TNM


def selected():
    return [
        r
        for r in edge.read(edge.OUT / "mt.json")["rows"]
        if r["lidar_class"] in {"no_lidar", "pending_lidar"}
    ]


def query(dataset, bounds, meter):
    for attempt in range(3):
        try:
            return request_catalog(dataset, bounds, meter)
        except (requests.RequestException, ValueError):
            if attempt == 2:
                raise OSError("TNM catalog unavailable") from None


def request_catalog(dataset, bounds, meter):
    params = {
        "bbox": ",".join(map(str, bounds)),
        "datasets": dataset,
        "max": 500,
        "outputFormat": "JSON",
    }
    with requests.get(
        TNM,
        params=params,
        stream=True,
        timeout=80,
        headers={"Accept-Encoding": "identity"},
    ) as res:
        res.raise_for_status()
        body = bytearray()
        for chunk in res.iter_content(16384):
            meter.charge(len(chunk))
            body.extend(chunk)

    d = json.loads(body)
    if d.get("errors") or "items" not in d or d.get("total") != len(d["items"]):
        raise ValueError("incomplete TNM catalog")
    return {
        "query": params,
        "total": d["total"],
        "products": list(dict.fromkeys(item["downloadURL"] for item in d["items"])),
    }


def count(mask, valid):
    n = int(mask.sum())
    covered = int((mask & valid).sum())
    return {"cells": n, "covered": covered, "missing": n - covered}


def coverage(row, urls, register):
    """Replay #291's 3 m grid and count the missing private and gradient cells separately."""
    epsg, p, _ = edge.west.rt.project(row)
    x, y, X, Y = [
        (math.floor if i < 2 else math.ceil)(v / 3) * 3
        for i, v in enumerate(p.buffer(24).bounds)
    ]
    t = edge.Affine(3, 0, x, 0, -3, Y)
    z = np.full(((Y - y) // 3, (X - x) // 3), np.nan, dtype="float32")
    tiles = []
    for url in urls:
        with edge.rio.open(register(url)) as src:
            bounds = edge.rio.warp.transform_bounds(epsg, src.crs, x, y, X, Y)
            tile = {"url": url, "extent": list(src.bounds), "crs": str(src.crs)}
            tiles.append(tile)
            if not sh.box(*bounds).intersects(sh.box(*src.bounds)):
                tile["status"] = "outside analysis window"
                continue
            if src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") != "COG" or any(
                abs(a - 1) > 0.01 for a in src.res
            ):
                tile["status"] = "not a 1 m COG"
                continue
            w = (
                src.window(*bounds)
                .intersection(edge.rio.windows.Window(0, 0, src.width, src.height))
                .round_lengths()
            )
            raw = src.read(1, window=w, masked=True).filled(np.nan)
            tmp = np.full_like(z, np.nan)
            edge.reproject(
                raw,
                tmp,
                src_transform=src.window_transform(w),
                src_crs=src.crs,
                dst_transform=t,
                dst_crs=epsg,
                src_nodata=np.nan,
                dst_nodata=np.nan,
                resampling=edge.Resampling.bilinear,
            )
            np.copyto(z, tmp, where=np.isnan(z))
            tile.update(
                status="read",
                window=list(src.window_bounds(w)),
                sha256=sha256(raw.astype("<f4").tobytes()).hexdigest(),
            )
    valid = np.isfinite(z)

    def mask(g):
        return edge.geometry_mask([g], z.shape, t, invert=True)

    private = mask(p)
    fwd = edge.Transformer.from_crs(4326, epsg, always_xy=True).transform
    assert len(row["lots"]) == len(row["parcel_shapes"])
    lots = {
        lot: count(private & mask(transform(fwd, sh.geometry.shape(g))), valid)
        for lot, g in zip(row["lots"], row["parcel_shapes"])
    }
    return {
        "epsg": epsg,
        "bounds": [x, y, X, Y],
        "tiles": tiles,
        "private": count(private, valid),
        "required": count(mask(p.buffer(5)), valid),
        "by_lot": lots,
        "valid_mask_sha256": sha256(valid.tobytes()).hexdigest(),
    }


def decision(r):
    if r.get("error"):
        return "pending_retry", "pending_lidar"
    if not r["primary"]["total"] and not r["seamless"]["total"]:
        return "no_lidar", "pending_lidar"
    if r.get("coverage", {}).get("required", {}).get("missing") == 0:
        raise RuntimeError(
            "Coverage changed: run the shared route and capacity checks before publication"
        )
    return "pending_retry", "pending_lidar"


@patch.object(edge.west.prior, "LIMIT", edge.LIMIT)
def main():
    edge.guard()
    meter = edge.Meter()
    results = []
    for row in selected():
        _, p, inv = edge.west.rt.project(row)
        record = {
            k: row[k]
            for k in (
                "snowrecon_id",
                "lots",
                "area",
                "tier",
                "tier_10m",
                "lidar_class",
                "return_10m",
                "road_m",
            )
        }
        host = "tnmaccess.nationalmap.gov"
        try:
            record["primary"] = query(
                PRIMARY, transform(inv, p.buffer(500).envelope).bounds, meter
            )
            record["seamless"] = query(
                SEAMLESS, sh.geometry.shape(row["geometry"]).bounds, meter
            )
            if record["seamless"]["total"]:
                raise RuntimeError("Review new seamless products before publication")
            if record["primary"]["total"]:
                host = "prd-tnm.s3.amazonaws.com"
                with edge.west.prior.gateway(meter) as register:
                    record["coverage"] = coverage(
                        row, record["primary"]["products"], register
                    )
        except (OSError, requests.RequestException) as exc:
            record["error"] = {"host": host, "reason": type(exc).__name__}
        record["status"], record["proposed_tier"] = decision(record)
        results.append(record)
        print(
            record["snowrecon_id"],
            record["status"],
            record.get("coverage", {}).get("private"),
            meter.used,
            flush=True,
        )
    edge.save(
        OUT,
        {
            "date_utc": time.strftime("%Y-%m-%d", time.gmtime()),
            "endpoint": TNM,
            "meter": dict(vars(meter), limit=edge.LIMIT),
            "rows": results,
        },
    )


if __name__ == "__main__":
    main()
