from screen70 import *
from acquire70 import get, query
from snowrecon_top_leads import SMA
from snowrecon_ak_matsu_land import geometry
from snowrecon_nv_sweep import IMAGE
from concurrent.futures import ThreadPoolExecutor
import rasterio, math


def parcels(s):
    rows = read(W / (s + "-ledger.json"))
    ids = {r["parcel"] for r in rows if r["reason"] == "candidate"}
    for n in sorted({r["range"] for r in rows}):
        for a, g in records(n):
            k = list(a.values())[0]
            if k in ids:
                yield k, g


def verify(item):
    k, g = item
    dst = W / ("sma-" + k)
    if dst.exists():
        return
    try:
        v = query(
            SMA,
            geometry=",".join(map(str, g.buffer(0.0002).bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            outSR=4326,
            spatialRel="esriSpatialRelIntersects",
            outFields="ADMIN_AGENCY_CODE",
            returnGeometry="true",
        )
        assert not v.get("exceededTransferLimit")
        save(
            dst,
            [
                [
                    a["attributes"]["ADMIN_AGENCY_CODE"],
                    sh.geometry.mapping(sh.make_valid(geometry(a["geometry"]))),
                ]
                for a in v["features"]
            ],
        )
        print(k, len(v["features"]))
    except Exception as e:
        print(k, type(e).__name__, str(e)[:90])


def download(item):
    code, x, y = item
    path = W / f"{code}-{x}-{y}.tif"
    if path.exists():
        return
    bounds = (x - 20, y - 20, x + 5020, y + 5020)
    try:
        r = get(
            IMAGE,
            params=dict(
                bbox=",".join(map(str, bounds)),
                bboxSR=code,
                imageSR=code,
                size="504,504",
                format="tiff",
                pixelType="F32",
                interpolation="RSP_BilinearInterpolation",
                f="image",
            ),
        )
        with rasterio.MemoryFile(r.content) as mem, mem.open() as ds:
            assert (
                ds.shape == (504, 504)
                and max(abs(a - b) for a, b in zip(ds.bounds, bounds)) < 0.001
                and ds.crs.to_epsg() == code
            )
        path.write_bytes(r.content)
    except Exception as e:
        print(item, type(e).__name__, str(e)[:90], flush=True)


def tiles(code, g):
    a, b, c, d = g.bounds
    for x in range(math.floor(a / 5000) * 5000, math.ceil(c), 5000):
        for y in range(math.floor(b / 5000) * 5000, math.ceil(d), 5000):
            if g.intersects(sh.box(x, y, x + 5000, y + 5000)):
                yield code, x, y


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(verify, parcels("NV")))


def verify_land(s):
    from snowrecon_rank_mt55 import width

    rows = read(W / (s + "-ledger.json"))
    cand = {r["parcel"]: r for r in rows if r["reason"] == "candidate"}
    code = 32611 if s == "NV" else 3338
    xy = project(4326, code)
    if s == "AK":
        unknown = sh.STRtree(
            [g for a, g in records("sma") if a["ADMIN_AGENCY_CODE"] == "UND"]
        )
    public = sh.STRtree([g for _, g in land(s)])
    jobs = set()
    for k, g in parcels(s):
        r = cand[k]
        r.update(owner="not_available", basis="ownership_unverified")
        p = transform(xy, g)
        if s == "NV":

            def crop(h):
                return transform(
                    xy, sh.geometry.shape(h).intersection(g.envelope.buffer(0.001))
                )

            data = [(m, crop(h)) for m, h in read(W / ("sma-" + k))]
            edge = sh.union_all([q for m, q in data if m in ("USFS", "BLM")])
            c = sh.union_all([q for m, q in data if m != "PVT"]).intersection(p)
            r["sma_edge_m"] = p.distance(edge) if not edge.is_empty else None
            if c.area:
                o = overlap(p, c)
                r["sma_overlap"] = {
                    a: b for a, b in o.items() if not a.startswith("bounds")
                }
                r["sma_overlap"]["width_m"] = width(c)
            if c.area and (o["status"] != "strip" or width(c) > 5):
                r.update(reason="SMA overlap")
            elif edge.is_empty or p.distance(edge) > 5:
                r.update(reason="SMA gap")
            elif not any(m == "PVT" and p.intersection(q).area for m, q in data):
                r.update(reason="private unverified")
        elif len(unknown.query(g, predicate="intersects")):
            r.update(reason="SMA undetermined")
        if "overlap" in r:
            c2 = cut(public, transform(project(4326, 5070), g) if s == "NV" else p)
            r["overlap"]["width_m"] = width(c2)
            if width(c2) > 5:
                r.update(reason="public overlap")
        if r["reason"] == "candidate":
            jobs.update(tiles(code, p))
    print(s, Counter(r["reason"] for r in cand.values()), len(jobs), flush=True)
    save(W / (s + "-screen.json"), rows)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(download, sorted(jobs)))


def crop_missing(item):
    import numpy as np

    code, x, y = item
    path = W / f"{code}-{x}-{y}.tif"
    if path.exists():
        return
    z = np.full((504, 504), np.nan, dtype="float32")
    parts = [sh.geometry.shape(p) for p in read(W / "AK-blocks")["lots"].values()]
    a, b, c, d = (
        sh.union_all(parts).intersection(sh.box(x, y, x + 5000, y + 5000)).bounds
    )
    l, r = math.floor((a - x) / 10), math.ceil((c - x) / 10) + 4
    i, j = math.floor((y + 5000 - d) / 10), math.ceil((y + 5000 - b) / 10) + 4
    bounds = (x - 20 + l * 10, y + 5020 - j * 10, x - 20 + r * 10, y + 5020 - i * 10)
    response = get(
        IMAGE,
        params=dict(
            bbox=",".join(map(str, bounds)),
            bboxSR=code,
            imageSR=code,
            size=f"{r-l},{j-i}",
            format="tiff",
            pixelType="F32",
            interpolation="RSP_BilinearInterpolation",
            f="image",
        ),
    )
    with rasterio.MemoryFile(response.content) as mem, mem.open() as ds:
        assert (
            ds.shape == (j - i, r - l)
            and max(abs(a - b) for a, b in zip(ds.bounds, bounds)) < 0.001
            and ds.crs.to_epsg() == code
        )
        z[i:j, l:r] = ds.read(1, masked=True).filled(np.nan)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=504,
        height=504,
        count=1,
        dtype="float32",
        crs=f"EPSG:{code}",
        transform=rasterio.transform.from_origin(x - 20, y + 5020, 10, 10),
    ) as ds:
        ds.write(z, 1)
