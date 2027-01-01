"""Source inventory on the eight exact #660 native grids."""

from snowrecon_dossier101 import (
    W,
    D,
    US,
    DAY,
    plots,
    operating,
    setup,
    links,
    r,
    read,
    save,
    sh,
    transform,
    json,
    re,
)
from pyproj import Transformer
from snowrecon_lidar_ept_path import MT, TNM

windows = {k: v for k, v in read(US / "sweep100/layouts.json").items() if "native" in v}
assert len(windows) == 8


def boxes():
    for key, x in windows.items():
        n = x["native"]
        yield key, Transformer.from_crs(
            n["epsg"], 4326, always_xy=True
        ).transform_bounds(*n["bounds"])


def catalog():
    setup("carbon")
    rows = plots({i for x in windows.values() for i in x["lots"]})
    save(D / "red-lodge.json", operating(rows, False))
    meta = r.data("MSDI inventory", MT, dict(f="json"))
    if meta:
        print([x["name"] for x in meta["fields"]], flush=True)
    links("County GIS", "https://carboncountymt.gov/", "gis|map|lidar|geodata")
    links(
        "State library",
        "https://msl.mt.gov/geoinfo/data/lidar/",
        "inventory|download|lidar|dem",
    )
    for label in ["Digital Elevation Model (DEM) 1 meter", "Lidar Point Cloud (LPC)"]:
        key, b = next(boxes())
        q = r.data(
            label,
            TNM,
            dict(
                bbox=",".join(map(str, b)), datasets=label, max=500, outputFormat="JSON"
            ),
        )
        if q:
            print(q["total"], str(q["items"][0])[:850], flush=True)
            save(W / "carbon" / ("dem" if "DEM" in label else "lpc"), q)


def downloads():
    setup("products")
    d = next(iter(read(D / "windows.json").values()))
    for i in d["msdi"]:
        if i.get("ProjectDownload"):
            url = i["ProjectDownload"].rstrip("/") + "/"
            urls = links("MSDI index", url, ".")
            for u in urls:
                if re.search(r"(Mosaics|DEM|Raster)/?$", u, re.I):
                    links("MSDI DEM index", u, ".")
    for u in [
        "https://www.carboncountymt.gov/",
        "https://co.carbon.mt.us/",
        "https://msl.mt.gov/geoinfo/",
    ]:
        links("Portal", u, "gis|map|lidar|elevation")


def union():
    setup("carbon")
    bounds = sh.union_all([sh.box(*b) for k, b in boxes()]).bounds
    cache = W / "carbon"
    for label, short in [
        ("Digital Elevation Model (DEM) 1 meter", "regional_dem"),
        ("Lidar Point Cloud (LPC)", "regional_lpc"),
    ]:
        if (cache / short).exists():
            continue
        raw = r.get(
            label,
            TNM,
            dict(
                bbox=",".join(map(str, bounds)),
                datasets=label,
                max=500,
                outputFormat="JSON",
            ),
        )
        d = json.loads(raw)
        if "error" in d:
            print(str(d["error"])[:160])
            continue
        assert d["total"] == len(d["items"])
        save(cache / short, d)
        print(short, len(d["items"]), flush=True)
    links(
        "Carbon GIS", "https://carbonmt.gov/gis-addressing/", "data|map|lidar|elevation"
    )
    links(
        "MSDI portal",
        "https://msl.mt.gov/geoinfo/msdi/elevation/index",
        "download|lidar",
    )
    rows = r.spatial(
        "MSDI union",
        MT,
        "ProjectName,ProjectDownload,QualityLevel,BeDEM,Year_Collected,CollectionStatus",
        bounds,
    )
    save(cache / "polys", [(g.wkb_hex, z) for g, z in rows])


def controls():
    import snowrecon_native97 as native, zipfile, io
    import rasterio as rio

    setup("products")
    path = W / "products"
    url = read(W / "carbon/dem")["items"][0]["downloadURL"]
    if not (path / "us1.tif").exists():
        raw = r.get("Phase 5 control raster", url, limit=150 * 2**20)
        if raw:
            (path / "us1.tif").write_bytes(raw)
    with rio.open(path / "us1.tif") as ds:
        print(ds.bounds, ds.shape, ds.read_masks(1).astype(bool).sum(), flush=True)
    for quad in ["45109a3", "45109b3", "45109a2", "45109b2"]:
        url = (
            "https://ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/Quads/"
            + quad
            + ".zip"
        )
        size = int(native.size(url).headers["Content-Length"])
        count = min(131072, size)
        end = native.chunk(
            "GET",
            url,
            {"Range": f"bytes={size-count}-{size-1}"},
            count,
            f"bytes {size-count}-{size-1}/{size}",
        )[1]
        (path / quad).write_bytes(end)
        print(
            quad,
            size,
            [
                (v.filename, v.compress_size)
                for v in zipfile.ZipFile(io.BytesIO(end)).infolist()
                if "HFDEM" in v.filename
            ],
            flush=True,
        )


def report():
    setup("carbon")
    cache = W / "carbon"
    polys = read(cache / "polys")
    out = {}
    for key, b in boxes():
        x = windows[key]
        n = x["native"]
        p = sh.box(*n["bounds"])
        forward = Transformer.from_crs(4326, n["epsg"], always_xy=True).transform
        result = dict(
            grid=x["grid"],
            bounds=n["bounds"],
            epsg=n["epsg"],
            missing=n["missing"],
            valid=sum(v["valid"] for v in x["identity"]),
            travel_km=x["travel_km"],
            flags=x["flags"],
            fit=x["fit"],
            drop_m=x["screen"]["max_drop_m"],
            lots=x["lots"],
            checked=DAY,
        )
        for short in ["dem", "lpc"]:
            q = read(cache / ("regional_" + short))
            urls = []
            for row in q["items"]:
                g = row["boundingBox"]
                if sh.box(g["minX"], g["minY"], g["maxX"], g["maxY"]).intersects(
                    sh.box(*b)
                ):
                    urls.append(row["downloadURL"])
            result[short] = sorted(set(urls))
        assert result["dem"] == x["products"] and not result["valid"]
        assert all("Phase6_D24" in u for u in result["lpc"])
        result["msdi"] = [
            dict(
                **v,
                window_pct=100
                * transform(forward, sh.from_wkb(g)).intersection(p).area
                / p.area,
            )
            for g, v in polys
        ]
        out[key] = result
    save(D / "windows.json", out)


def portal():
    setup("carbon")
    links(
        "County data hub",
        "https://maps-carbonmt.hub.arcgis.com/",
        "lidar|terrain|elevation|data",
    )
    d = r.data(
        "County catalog",
        "https://www.arcgis.com/sharing/rest/search",
        dict(q='"Carbon County" Montana (lidar OR elevation)', num=100, f="json"),
    )
    if d:
        print([(x["title"], x.get("url")) for x in d["results"] if x.get("url")][:12])


if __name__ == "__main__":
    catalog()
    union()
    report()
    portal()
    downloads()
    controls()
