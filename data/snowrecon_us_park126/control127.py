"""Bounded range read of one MSDI member, then sequential OPR control windows."""

from probe127 import W, D, get, log, requests, shutil, datetime, json
from park import read, save, rows, sh
import zipfile, zlib, struct, rasterio, numpy as np, hashlib
from rasterio.warp import transform_bounds, reproject, Resampling
from rasterio.windows import from_bounds


def powell():
    info = next(
        i
        for i in zipfile.ZipFile(W / "quad").infolist()
        if i.filename.endswith("HFDEM.tif") and i.filename.startswith("POWELL")
    )
    url = next(
        v["url"]
        for v in map(json.loads, log.read_text().splitlines())
        if v["key"] == "quad"
    )
    # Absolute ZIP member offsets from the dated HTTP HEAD Content-Length.
    start = 2111645557 - (W / "quad").stat().st_size + info.header_offset
    free = shutil.disk_usage("/").free
    assert free > 7 * 2**30
    hdr = {
        "Range": f"bytes={start}-{start+info.compress_size+2047}",
        "User-Agent": "SnowRecon public land evidence (github.com/Horizon88/land-app)",
    }
    event = dict(
        utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        free=free,
        url=url,
        host="ftpgeoinfo.msl.mt.gov",
        key="powell",
        retry_after=None,
        bytes=0,
        range=hdr["Range"],
        status="unknown",
    )
    try:
        with requests.get(url, headers=hdr, timeout=60, stream=True) as r:
            event.update(status=r.status_code, retry_after=r.headers.get("Retry-After"))
            assert r.status_code == 206 and r.headers["Content-Range"].startswith(
                f"bytes {start}-"
            )
            head = r.raw.read(30)
            assert head[:4] == b"PK\x03\x04"
            a, b = struct.unpack("<HH", head[-4:])
            assert r.raw.read(a).decode() == info.filename
            r.raw.read(b)
            event["bytes"] = 30 + a + b
            un = zlib.decompressobj(-15)
            left = info.compress_size
            crc = 0
            with (W / "powell.tif").open("wb") as f:
                while left:
                    chunk = r.raw.read(min(left, 2**20))
                    assert chunk and shutil.disk_usage("/").free > 6 * 2**30
                    left -= len(chunk)
                    event["bytes"] += len(chunk)
                    out = un.decompress(chunk)
                    f.write(out)
                    crc = zlib.crc32(out, crc)
            assert crc == info.CRC and un.eof
            event.update(crc=crc, member=info.filename)
    finally:
        event["end"] = datetime.datetime.now(datetime.timezone.utc).timestamp()
        with log.open("a") as f:
            f.write(json.dumps(event) + "\n")
    with rasterio.open(W / "powell.tif") as ds:
        print(ds.crs, ds.res, ds.bounds, ds.nodata, ds.units, flush=True)
        b = transform_bounds(
            4326, ds.crs, *sh.geometry.shape(rows[11]["outline"]).bounds
        )
        win = from_bounds(*b, transform=ds.transform).round_offsets().round_lengths()
        arr = ds.read(1, window=win, masked=True)
        print(win, arr.count(), arr.min(), arr.max(), flush=True)
        np.savez(
            W / "sample",
            arr=arr.astype(float).filled(np.nan),
            transform=tuple(ds.window_transform(win)),
            crs=str(ds.crs),
        )
    (W / "powell.tif").unlink()


if __name__ == "__main__":
    powell()


def metrics(z, t, mask):
    """Same slopes and directed 15–25 degree links as the #689 stop sweep."""
    from park import mt
    from snowrecon_loop109 import smaller

    sw = mt.sweep
    z, t = smaller(z, t)
    assert mask.shape == z.shape and np.isfinite(z[mask]).all()
    angle = sw.base_angle(z)
    run, sust = mt.rt.terrain.steep_runs(z, mask & (angle > 35), 3)
    p = sh.box(*rasterio.transform.array_bounds(*z.shape, t))
    a, d, _, grade = mt.rt.links(z, mask, p, t)
    band = (angle >= 15) & (angle <= 25)
    ok = band.flat[a] & band.flat[d] & (abs(grade) >= 15) & (abs(grade) <= 25)
    high = np.where(grade[ok] > 0, d[ok], a[ok])
    low = np.where(grade[ok] > 0, a[ok], d[ok])
    start, _ = sw.highest(z, high, low)
    assert len(low)
    return dict(
        cells=int(mask.sum()),
        relief_m=float(np.ptp(z[mask])),
        high_m=float(z[mask].max()),
        return_m=float(np.max(z.flat[start[low]] - z.flat[low])),
        sustained_m=run,
        steep=bool(sust.any()),
    )


def compare(scale):
    from verify127 import front
    from scipy.ndimage import binary_erosion
    from park import transform, xy
    from rasterio import Affine

    data = front()
    src = np.load(W / "sample.npz")
    grid = read(D / "front176.json")["prior"]["info"]
    x, y, X, Y = grid["bounds"]
    t = Affine(1, 0, x, 0, -1, Y)

    def warp(z, crs, tf):
        out = np.full((Y - y, X - x), np.nan, dtype="float32")
        reproject(
            z,
            out,
            src_transform=tf,
            src_crs=crs,
            src_nodata=np.nan,
            dst_transform=t,
            dst_crs=grid["epsg"],
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
        return out

    ref = warp(src["arr"] * scale, str(src["crs"]), Affine(*src["transform"][:6]))
    poly = transform(xy, sh.geometry.shape(rows[11]["outline"]))
    from rasterio.features import geometry_mask

    mask = geometry_mask([poly], ref.shape, t, invert=True)
    data.update(
        date="2027-01-02",
        required=int(mask.sum()),
        missing=int((mask & ~np.isfinite(ref)).sum()),
        msl_transform=src["transform"].tolist(),
        crs=str(src["crs"]),
        scale_to_m=scale,
        controls=[],
        prior_missing=grid["missing"],
    )
    seen = np.zeros_like(mask)
    for item in read(W / "opr2")["items"]:
        key = item["title"].split()[-1]
        raw = get(key, item["downloadURL"])
        if not raw:
            continue
        f = W / key
        try:
            assert len(raw) == item["sizeInBytes"]
            with rasterio.open(f) as tile:
                rec = dict(
                    id=key,
                    url=item["downloadURL"],
                    sha256=hashlib.sha256(raw).hexdigest(),
                    crs=str(tile.crs),
                    res=tile.res,
                    units=tile.units,
                )
                print(rec, flush=True)
                assert tile.res == (1.0, 1.0)
                arr = tile.read(1, masked=True).astype("float32").filled(np.nan)
                opr = warp(arr, tile.crs, tile.transform)
            common = mask & np.isfinite(opr) & np.isfinite(ref) & ~seen
            seen |= common
            core = binary_erosion(common, iterations=8)[
                1 : (Y - y) // 3 * 3 : 3, 1 : (X - x) // 3 * 3 : 3
            ]
            a, b = [metrics(v, t, core) for v in (ref, opr)]
            rec.update(
                msl=a,
                opr=b,
                common=int(common.sum()),
                vertical_delta_m=a["high_m"] - b["high_m"],
                relief_delta_m=a["relief_m"] - b["relief_m"],
                return_delta_m=a["return_m"] - b["return_m"],
                steep_unchanged=a["steep"] == b["steep"],
                max_abs_m=float(abs(ref[common] - opr[common]).max()),
            )
            rec["within_tolerance"] = bool(
                max(abs(rec[k]) for k in ["vertical_delta_m", "return_delta_m"]) <= 0.5
                and rec["steep_unchanged"]
            )
            data["controls"].append(rec)
            print(
                key,
                rec["vertical_delta_m"],
                rec["return_delta_m"],
                rec["steep_unchanged"],
                flush=True,
            )
        finally:
            f.unlink()
            rec["events"] = ["fetched", "used", "deleted"]
        save(W / "comparison.json", data)
    data.update(
        covered=int(seen.sum()),
        passing=sum(x["within_tolerance"] for x in data["controls"]),
    )
    save(W / "comparison.json", data)


def grid():
    from rasterio import Affine
    from rasterio.features import geometry_mask
    from park import xy, transform

    src = np.load(W / "sample.npz")
    meta = read(D / "front176.json")["prior"]["info"]
    x, y, X, Y = meta["bounds"]
    t = Affine(1, 0, x, 0, -1, Y)
    z = np.full((Y - y, X - x), np.nan, "float32")
    reproject(
        src["arr"],
        z,
        src_transform=Affine(*src["transform"][:6]),
        src_crs=str(src["crs"]),
        src_nodata=np.nan,
        dst_transform=t,
        dst_crs=meta["epsg"],
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    poly = transform(xy, sh.geometry.shape(rows[11]["outline"]))
    mask = geometry_mask([poly.buffer(5)], z.shape, t, invert=True)
    assert mask.sum() == meta["missing"]
    return z, t, mask


def assemble():
    """Mosaic the original Phase 6 grid before a single warp, never mix acquisitions."""
    from rasterio import Affine
    from snowrecon_ak124 import controls_ok
    from park import save

    a = read(W / "comparison.json")
    assert controls_ok(False, a["controls"]) and a["covered"] == a["required"]
    z, t, mask = grid()
    parts = []
    for c in a["controls"]:
        k = c["id"] + "-mosaic"
        raw = get(k, c["url"])
        assert raw and hashlib.sha256(raw).hexdigest() == c["sha256"]
        try:
            with rasterio.open(W / k) as src:
                assert src.res == (1, 1) and src.units == ("metre",)
                parts.append(
                    (
                        src.transform,
                        src.read(1, masked=True).astype("float32").filled(np.nan),
                    )
                )
        finally:
            (W / k).unlink()
        c["mosaic_events"] = ["fetched", "used", "deleted"]
    left = min(tf.c for tf, v in parts)
    top = max(tf.f for tf, v in parts)
    right = max(tf.c + v.shape[1] for tf, v in parts)
    bottom = min(tf.f - v.shape[0] for tf, v in parts)
    native = np.full((int(top - bottom), int(right - left)), np.nan, dtype="float32")
    for tf, v in parts:
        i, j = int(top - tf.f), int(tf.c - left)
        assert i == top - tf.f and j == tf.c - left
        view = native[i : i + v.shape[0], j : j + v.shape[1]]
        assert not np.isfinite(view).any()
        view[:] = v
    dst = np.full_like(z, np.nan)
    reproject(
        native,
        dst,
        src_transform=Affine(1, 0, left, 0, -1, top),
        src_crs=6514,
        src_nodata=np.nan,
        dst_transform=t,
        dst_crs=32612,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    a.update(
        msl_crop_missing=int((mask & ~np.isfinite(z)).sum()),
        required_with_buffer=int(mask.sum()),
        opr_missing=int((mask & ~np.isfinite(dst)).sum()),
        opr_grid_sha256=hashlib.sha256(dst.tobytes()).hexdigest(),
        msl_events=["fetched", "used", "deleted"],
    )
    save(W / "mosaic.json", a)
    print(a["opr_missing"])
    if not a["opr_missing"]:
        np.save(W / "phase6", dst)


def evaluate():
    import os

    os.environ["SNOW_NEIGHBOUR_WORK"] = str(W)
    import snowrecon_idwa110 as engine
    from park import mt, E, patch
    from snowrecon_ak124 import controls_ok

    a = read(W / "mosaic.json")
    assert not a["opr_missing"] and controls_ok(False, a["controls"])
    _, t, mask = grid()
    z = np.load(W / "phase6.npy")
    assert (
        np.isfinite(z[mask]).all()
        and hashlib.sha256(z.tobytes()).hexdigest() == a["opr_grid_sha256"]
    )
    v = rows[11]
    geo = sh.geometry.shape(v["outline"])
    key = v["parcels"][0]
    job = mt.f.n.row(key, geo)
    epsg, p, inv = mt.rt.project(job)
    assert epsg == 32612
    with patch.object(engine, "W", W):
        sw = engine.sweep(mt.sweep, key, geo, v["fit"], v["travel"], z, t)
    terrain = mt.terrain((z, t, job, p, inv), sw)
    ring = read(E / "rings.json")[key]
    a.update(
        terrain=terrain,
        stops=sw,
        margin_m=(sw["best"] or sw["longest"])["start_m"] - v["fit"]["floor_m"],
        contacts=ring,
        rule10="unresolved",
    )
    save(W / "measured.json", a)
    print(terrain, sw["endpoints"], sw["above_within"], a["margin_m"])


def publish():
    from park import E

    v = read(W / "measured.json")
    key = rows[11]["parcels"][0]
    roles = read(E / "roles.json")
    v.update(
        status="return and capacity short on Phase 6 OPR",
        parcel=key,
        short_m=150 - v["terrain"]["return_m"],
        short_days=3 - v["terrain"]["days"],
        control_scope="Separate non-overlapping windows of one site, two acquisitions. Three numerical matches. Preserve the fourth discrepancy. No project-wide equivalence.",
        additions={
            r["extra"]: dict(
                edge_m=v["contacts"]["contacts"][r["extra"]]["shared_m"],
                track10_m=r["track10_m"][r["extra"]],
                role="centroid_only",
                capacity="unresolved outside controlled coverage",
            )
            for r in roles.values()
            if r["parent"] == key and r["extra"]
        },
        source="Phase 6 OPR only. Powell quad comparison only. NGS bounds query returned no marks.",
        phase6_events=["fetched", "used", "deleted"],
    )
    assert v["short_m"] > 5 and v["short_days"] > 0
    for name in ["phase6.npy", "sample.npz"]:
        (W / name).unlink()
    v["free_after"] = shutil.disk_usage("/").free
    save(D / "front127.json", v)
