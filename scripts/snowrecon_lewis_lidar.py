"""Retry the Lewis County #363 footprints on both hosts without interpolating coverage gaps."""

import gzip, json, hashlib
import numpy as np
import rasterio as rio
import shapely as sh
import snowrecon_fs_edge_wa_south as wa
from snowrecon_fs_edge_wa_south import e, read, save
from unittest.mock import patch

W = e.ROOT / ".west/lewis"
PRIOR = e.west.prior
S3 = "https://prd-tnm.s3.amazonaws.com/StagedProducts/"
TNM = "https://rockyweb.usgs.gov/vdelivery/Datasets/Staged/"
OUT = e.ROOT / "data/snowrecon_us_lewis_lidar.json"


def lot_key(row):
    return "+".join(sorted(k.split(":")[1] for k in row["lots"]))


def inputs():
    (card,) = read(wa.OUT.parent / "wa-south.json")["rows"]
    source = read(wa.OUT / "report.json")["sources"][card["window"]]
    ledger = json.loads(gzip.decompress((wa.OUT.parent / "wa-south.ledger.json.gz").read_bytes()))
    rows = [r for x in ledger for r in x["layouts"] if r.get("site_reference") == card["snowrecon_id"]]
    claims = read(wa.CLAIMS)
    assert set(source["layouts"]) == {r["snowrecon_id"] for r in rows}
    (row,) = [r for r in rows if r["snowrecon_id"] == card["snowrecon_id"]]
    assert sorted(row["lots"]) == sorted(card["lots"])
    claim = claims[lot_key(row)]
    assert claim["lane"] == wa.LANE and claim["layouts"] == [row["snowrecon_id"]]
    assert claim["status"] == "pending_retry"
    return source, rows


def footprints(rows):
    path = W / "footprints"
    if path.exists():
        return read(path)
    wa.W = W
    wa.setup()
    lots = sorted({k.split(":")[1] for r in rows for k in r["lots"]})
    ids = e.query(
        "wa", where="ORIG_PARCEL_ID IN (" + ",".join(repr(k) for k in lots) + ")", returnIdsOnly="true"
    )["objectIds"]
    polygons = {}
    for v, _ in wa.parcel("wa", sorted(ids)):
        if v["county"] != "Lewis":
            continue
        d = wa.inspect(dict(v, comparable=True), wa.layers("wa"))
        assert wa.lot(v) not in polygons
        polygons[wa.lot(v)] = sh.from_wkb(d["shape"])
    result = {}
    for r in rows:
        p = sh.union_all([polygons[k] for k in r["lots"]])
        assert abs(p.area / 4046.8564224 - r["acres"]) < 1e-6
        result[r["snowrecon_id"]] = sh.geometry.mapping(e.transform(e.ll, sh.set_precision(p, 0.0001)))
    save(path, result)
    return result


def mirror(url, host):
    if host not in (S3, TNM) or not url.startswith(S3 + "Elevation/1m/"):
        raise ValueError("Unexpected tile")
    return host + url[len(S3) :]


def windowable(src):
    """Permit range reads of tiled GeoTIFFs even without a COG layout tag."""
    return src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG" or (
        src.driver == "GTiff" and src.is_tiled
    )


def _read_tiled(path, win):
    with rio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MULTIRANGE="SERIAL",
                 GDAL_HTTP_TIMEOUT="60"), rio.open(path) as src:
        pixels = src.read(1, window=win, masked=True)
        return pixels.filled(np.nan), dict(overviews=src.overviews(1), valid_1m=int(pixels.count()),
                                          total_1m=int(pixels.size), nodata=src.nodata)


def read_window(src, win, evidence=None):
    if not windowable(src) or (win.width >= src.width and win.height >= src.height):
        raise ValueError("Expected a partial window on a tiled raster")
    if src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG":
        return src.read(1, window=win, masked=True).filled(np.nan)
    # GDAL may hold the GIL while scanning non-COG mask directories. Keep
    # the metered range server responsive in the parent during that scan.
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context

    with ProcessPoolExecutor(max_workers=1, mp_context=get_context("spawn")) as pool:
        raw, detail = pool.submit(_read_tiled, src.name, win).result()
    if evidence is not None:
        evidence.update(detail)
    return raw


def sample(url, source, meter):
    import rasterio.warp

    x, y, X, Y = source["bounds"]
    t = e.Affine(3, 0, x, 0, -3, Y)
    grid = np.full(((Y - y) // 3, (X - x) // 3), np.nan, dtype="float32")
    with PRIOR.gateway(meter) as register, rio.open(register(url)) as src:
        if not windowable(src):
            return None, dict(status="non_cog")
        assert all(abs(v - 1) <= 0.01 for v in src.res)
        bounds = rasterio.warp.transform_bounds(source["epsg"], src.crs, x, y, X, Y)
        win = (
            src.window(*bounds)
            .intersection(rio.windows.Window(0, 0, src.width, src.height))
            .round_lengths()
        )
        evidence = {}
        raw = read_window(src, win, evidence)
        e.reproject(
            raw,
            grid,
            src_transform=src.window_transform(win),
            src_crs=src.crs,
            dst_transform=t,
            dst_crs=source["epsg"],
            src_nodata=np.nan,
            dst_nodata=np.nan,
            resampling=e.Resampling.bilinear,
        )
        return grid, dict(
            status="read",
            cog=src.tags(ns="IMAGE_STRUCTURE").get("LAYOUT") == "COG",
            block=src.block_shapes[0],
            **evidence,
            bounds=src.window_bounds(win),
            sha256=hashlib.sha256(raw.astype("<f4").tobytes()).hexdigest(),
            finite=int(np.isfinite(grid).sum()),
        )


@patch.object(PRIOR, "LIMIT", e.LIMIT)
def run():
    e.guard()
    W.mkdir(exist_ok=True, parents=True)
    src, rows = inputs()
    shapes = footprints(rows)
    meter = e.Meter()
    if (W / "meter").exists():
        vars(meter).update(read(W / "meter"))
    for host in (S3, TNM):
        for product in src["products"]:
            url = mirror(product, host)
            path = W / hashlib.sha256(url.encode()).hexdigest()
            if path.exists():
                continue
            try:
                grid, detail = sample(url, src, meter)
                if grid is not None:
                    np.save(str(path) + ".npy", grid)
            except (OSError, e.requests.RequestException, ValueError) as err:
                detail = dict(
                    status="unreachable",
                    error=type(err).__name__,
                    http_status=err.args[0][1] if err.args and isinstance(err.args[0], tuple) else None,
                )
            finally:
                save(W / "meter", vars(meter))
            save(path, dict(url=url, **detail))
            print(url, detail, meter.used, flush=True)


PORTAL = "https://lidarportal.dnr.wa.gov/"


def accepts(areas):
    """Both measurements must agree in every independent control area."""
    return len({v["area"] for v in areas}) >= 3 and all(
        all(abs(v["usgs"][k] - v["dnr"][k]) <= 5 for k in ("return_length_m", "steep_max_run_m"))
        for v in areas
    )


def portal(shapes):
    envelope = sh.union_all([sh.geometry.shape(g) for g in shapes.values()]).envelope
    resp = e.requests.get(PORTAL + "project", timeout=35)
    catalog = W / "projects"
    if resp.ok:
        catalog.write_bytes(resp.content)
    elif not catalog.exists():
        return dict(
            portal=PORTAL,
            index_status=resp.status_code,
            controls=[],
            accepted=False,
            used=False,
            reason="Catalog unavailable",
        )
    candidates = []
    for project in read(catalog):
        for d in project["datasets"]:
            if d["name"] != "DTM" or d.get("XMin") is None:
                continue
            if not envelope.intersects(sh.box(d["XMin"], d["YMin"], d["XMax"], d["YMax"])):
                continue
            r = e.requests.head(
                PORTAL + "download", params={"ids": d["ID"]}, timeout=25, allow_redirects=False
            )
            candidates.append(
                dict(project=project["name"], dataset=d["ID"], url=r.url, head_status=r.status_code)
            )
    query = e.requests.post(PORTAL + "query", data={"geojson": sh.to_geojson(envelope)}, timeout=30)
    if query.ok or any(v["head_status"] != 403 for v in candidates):
        raise RuntimeError("DNR availability changed. Check control windows before publication.")
    return dict(
        portal=PORTAL,
        index_status=200,
        index_retry_status=resp.status_code,
        index_sha256=e.us.file_digest(catalog),
        query_bounds=envelope.bounds,
        query_status=query.status_code,
        extent_candidates=candidates,
        scope="Project bounds intersect the envelope. Actual coverage is unknown.",
        controls=[],
        accepted=accepts([]),
        used=False,
        gate="At least three distinct areas. On corresponding lines both 15–25 degree return length and maximum steep run must agree within 5 m in every area.",
    )


def coverage(src, shapes, host):
    x, y, X, Y = src["bounds"]
    t = e.Affine(3, 0, x, 0, -3, Y)
    grid = np.full(((Y - y) // 3, (X - x) // 3), np.nan, dtype="float32")
    attempts = []
    for product in src["products"]:
        url = mirror(product, host)
        path = W / hashlib.sha256(url.encode()).hexdigest()
        d = read(path)
        assert d["url"] == url
        attempts.append(d)
        if d["status"] == "read":
            v = np.load(str(path) + ".npy")
            np.copyto(grid, v, where=np.isnan(grid))
    missing = {}
    for uid, g in shapes.items():
        code, p, _ = e.west.rt.project(dict(geometry=g, lon=sh.geometry.shape(g).centroid.x))
        assert code == src["epsg"]
        win = rio.windows.from_bounds(*p.buffer(10).bounds, t).round_offsets().round_lengths()
        z = grid[win.toslices()]
        needed = e.geometry_mask([p.buffer(5)], z.shape, rio.windows.transform(win, t), invert=True)
        count = int((needed & ~np.isfinite(z)).sum())
        if not count:
            raise RuntimeError("Complete footprint needs R0 analysis before publication")
        missing[uid] = dict(missing_cells=count, required_cells=int(needed.sum()))
    return dict(
        attempts=attempts,
        grid_sha256=hashlib.sha256(grid.astype("<f4").tobytes()).hexdigest(),
        layouts=missing,
    )


def publish():
    src, rows = inputs()
    shapes = footprints(rows)
    hosts = {host: coverage(src, shapes, host) for host in (S3, TNM)}
    assert len({v["grid_sha256"] for v in hosts.values()}) == 1
    assert all(a["status"] == "read" for v in hosts.values() for a in v["attempts"])
    # Preserve the original failed DNR probe. No DNR measurements enter this retry.
    dnr = read(OUT)["dnr"]
    assert not accepts(dnr["controls"]) and not dnr["used"]
    meter = read(W / "meter")
    assert meter["used"] <= e.LIMIT
    layouts = []
    for r in rows:
        uid = r["snowrecon_id"]
        layouts.append(
            dict(
                id=uid,
                lots=r["lots"],
                basis=wa.BASIS,
                tier=r["tier"],
                proposed_tier="pending_lidar",
                previous_missing=src["retry"]["missing_cells"][uid],
                reason="Incomplete USGS coverage. No equivalent DNR source verified.",
                coarse={
                    k: r[k] for k in ("acres", "floor_m", "vertical_m", "return_m", "road_m", "days")
                },
            )
        )
    data = dict(
        base="1f2cc1d207ae9c76c5ed4d1712ba49d45f6225ab",
        source_m=1,
        grid_m=3,
        buffer_m=5,
        bounds=src["bounds"],
        epsg=src["epsg"],
        hosts=hosts,
        dnr=dnr,
        layouts=layouts,
        representative=rows[0]["site_reference"],
        meter=dict(meter, limit=e.LIMIT, end=e.guard()),
    )
    key = data["representative"]
    counts = [v["layouts"][key] for v in hosts.values()]
    if counts[0] != counts[1] or dnr.get("query_status") != 403:
        raise RuntimeError("Evidence changed. Review the card before publication.")
    packet = read(wa.OUT.parent / "wa-south.json")
    (card,) = packet["rows"]
    assert card["snowrecon_id"] == key and card["tier"] == "pending_lidar"
    tiled = [a for a in hosts[S3]["attempts"] if not a["cog"]]
    assert tiled and all(a["valid_1m"] == 0 for a in tiled)
    card["lidar_followup"] = (
        f"All {len(src['products'])} USGS windows read on both hosts. "
        f"The {len(tiled)} tiled 2016 windows contain only NoData. "
        f"USGS S3 and RockyWeb each lack {counts[0]['missing_cells']:,} of {counts[0]['required_cells']:,} required 3 m cells. WA DNR returned HTTP 403. Equivalence unverified."
    )
    save(wa.OUT.parent / "wa-south.json", packet)
    OUT.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    print([v["layouts"] for v in hosts.values()])


if __name__ == "__main__":
    run()
    publish()
