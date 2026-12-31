"""Powell southern layouts: source and strict control audit on the #460 grid."""

from pathlib import Path
import os, json, subprocess, hashlib, requests
from pyproj import Transformer
import snowrecon_exposure_blocks as b
from snowrecon_exposure_blocks import POW, read, save, sh, np

W = Path(os.getenv("POWELL_WORK", "/tmp/ps48"))
ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "data/snowrecon_us_exposure"
BLOCK = read(BASE / "finish.json")["blocks"][POW]
SOURCES = read(ROOT / "data/snowrecon_us_nv_mt_lidar/sources.json")
BOUNDS = BLOCK["comparison_grid"]["bounds"]
BOX = Transformer.from_crs(32612, 4326, always_xy=True).transform_bounds(*BOUNDS)


def guard(reserve=0):
    free = (
        int(subprocess.check_output(["df", "-k", str(W)], text=True).splitlines()[-1].split()[3]) * 1024
    )
    if free - reserve < 5 * 2**30:
        raise RuntimeError("disk guard")
    return free


def reserve(limit):
    import fcntl

    with (W / "reserved").open("a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        total = sum(map(int, f.read().split()))
        if total + limit > 2**31:
            raise RuntimeError("transfer guard")
        f.write(str(limit) + "\n")


def get(key, url, params=None, limit=4000000, headers=None):
    dest = W / key
    if dest.exists():
        return dest
    reserve(limit + 262144)
    rec = dict(key=key, url=url, params=params, before=guard(limit), bytes=0)
    h = hashlib.sha256()
    try:
        with requests.get(url, params=params, headers=headers, stream=True, timeout=60) as r:
            rec["http"] = r.status_code
            if headers:
                rec.update(request_range=headers["Range"], content_range=r.headers.get("Content-Range"))
                if r.status_code != 206:
                    raise RuntimeError("No partial content")
                if not headers["Range"].startswith("bytes=-"):
                    assert rec["content_range"].startswith(headers["Range"].replace("=", " ") + "/")
            with (W / (key + ".part")).open("wb") as f:
                for chunk in r.iter_content(262144):
                    rec["bytes"] += len(chunk)
                    if rec["bytes"] > limit:
                        raise RuntimeError("size")
                    f.write(chunk)
                    h.update(chunk)
            rec["sha256"] = h.hexdigest()
            if r.status_code in (200, 206):
                (W / (key + ".part")).replace(dest)
    finally:
        rec["after"] = guard()
        with (W / "log").open("a") as f:
            f.write(json.dumps(rec) + "\n")
        print(key, rec.get("http"), rec["bytes"], flush=True)
    return dest


def survey():
    W.mkdir(exist_ok=True)
    old = SOURCES["montana"]["32"]
    bbox = ",".join(map(str, BOX))
    for k in ["dem", "lpc"]:
        q = old[k]["query"]
        get(k, q["url"], dict(q["params"], bbox=bbox, max=500))
    for key, fields in [("inventory", None), ("query", "Tile_ID,ProjName,AcquisitionDate")]:
        q = old["msl"][key]
        get(
            key,
            q["url"],
            dict(
                q["params"],
                geometry=bbox,
                outFields=fields or q["params"]["outFields"],
                returnGeometry="true",
                outSR=32612,
            ),
        )
    ids = [k for k, v in BLOCK["ledger"].items() if v["reason"] in ("parent", "eligible")]
    get(
        "lots9",
        BLOCK["source"] + "/query",
        dict(
            where="PARCELID IN ('" + "','".join(ids) + "')",
            outFields="PARCELID",
            returnGeometry="true",
            outSR=4326,
            f="geojson",
            geometryPrecision=9,
        ),
    )


QUAD = next(t for t in SOURCES["tiles"] if "46112c5" in t["id"])


def entries():
    import zipfile, io

    end = get("directory", QUAD["url"], headers={"Range": "bytes=-131072"}).read_bytes()
    for t in zipfile.ZipFile(io.BytesIO(end)).infolist():
        if not t.filename.endswith("_HFDEM.tif"):
            continue
        t.header_offset += QUAD["archive_bytes"] - len(end)
        yield t


def native(t):
    import struct, zlib
    from concurrent.futures import ThreadPoolExecutor

    label = t.filename.split("/")[0]
    target = W / (label + ".tif")

    def part(start, n):
        key = "part" + str(start)
        for trial in range(3):
            try:
                path = get(key, QUAD["url"], limit=n, headers={"Range": f"bytes={start}-{start+n-1}"})
                if not path.exists():
                    raise RuntimeError("range unavailable")
                data = path.read_bytes()
                assert len(data) == n
                return data
            except requests.exceptions.SSLError:
                raise
            except requests.RequestException:
                if trial == 2:
                    raise

    if not target.exists():
        guard(t.file_size * 3)
        head = part(t.header_offset, 1024)
        length, extra = struct.unpack_from("<HH", head, 26)
        assert head[30 : 30 + length].decode() == t.filename
        start = t.header_offset + 30 + length + extra
        step = 4 * 2**20
        dec = zlib.decompressobj(-15)
        crc = 0
        with ThreadPoolExecutor(5) as pool, target.with_suffix(".tmp").open("wb") as f:
            for buf in pool.map(
                lambda i: part(start + i, min(step, t.compress_size - i)),
                range(0, t.compress_size, step),
            ):
                raw = dec.decompress(buf)
                crc = zlib.crc32(raw, crc)
                f.write(raw)
        assert dec.eof and crc == t.CRC
        target.with_suffix(".tmp").replace(target)
    dest = W / (label + ".cog.tif")
    if not dest.exists():
        b.nv.convert(target, dest)
    proof = b.nv.identity(target)
    assert proof == b.nv.identity(dest)
    for prev in SOURCES["tiles"]:
        if prev["id"] == t.filename:
            assert prev["native"]["sha256"] == proof["sha256"]
    print(label, proof, flush=True)
    return target


PDAL = Path("~/.cache/snowrecon/pdal-env/bin/pdal").expanduser()


def laz():
    assert "2.10.2" in subprocess.check_output([PDAL, "--version"], text=True)
    for tile in read(W / "lpc")["items"]:
        name = tile["downloadURL"].split("/")[-1]
        size = tile["sizeInBytes"]
        ranged(tile)
        path = W / name
        assert path.stat().st_size == size
        meta = json.loads(subprocess.check_output([PDAL, "info", "--metadata", path]))["metadata"]
        print(name, meta["srs"]["proj4"], meta["minz"], flush=True)


def state():
    import zipfile, io

    url = (
        next(
            x["attributes"]["ProjectDownload"]
            for x in read(W / "inventory")["features"]
            if x["attributes"]["ProjectName"] == "DEERLODGE_2019_DLcnty"
        ).rstrip("/")
        + "/"
    )
    p = get("zipdir", url + "Mosaics/HFDEM.zip", headers={"Range": "bytes=-131072"})
    with zipfile.ZipFile(io.BytesIO(p.read_bytes())) as archive:
        return archive.getinfo("HFDEM.tif").compress_size


def layouts():
    geo = {
        x["properties"]["PARCELID"]: sh.geometry.shape(x["geometry"])
        for x in read(W / "lots9")["features"]
    }
    assert set(geo) == {k for k, v in BLOCK["ledger"].items() if v["reason"] in ("parent", "eligible")}
    for k, v in BLOCK["layouts"].items():
        if v["status"] == "pending":
            g = sh.union_all([geo[i] for i in k.split("+")])
            yield k, b.a.route.project(b.n.row(k, g))[1]


def transform(step):
    x, y, X, Y = BOUNDS
    return b.a.Affine(step, 0, x, 0, -step, Y)


def mask(g, step=1):
    x, y, X, Y = BOUNDS
    return b.a.geometry_mask(
        [g.buffer(5)], ((Y - y) // step, (X - x) // step), transform(step), invert=True
    )


def warp(path, step=1):
    x, y, X, Y = BOUNDS
    dest = np.full(((Y - y) // step, (X - x) // step), np.nan, dtype="float32")
    with b.a.rio.open(path) as src:
        win = src.window(*b.e.transform_bounds(32612, src.crs, *BOUNDS)).round_offsets().round_lengths()
        raw = src.read(1, window=win, masked=True, boundless=True).filled(np.nan)
        b.e.reproject(
            raw,
            dest,
            src_transform=src.window_transform(win),
            src_crs=src.crs,
            dst_transform=transform(step),
            dst_crs=32612,
            src_nodata=np.nan,
            dst_nodata=np.nan,
            resampling=b.e.Resampling.nearest if step == 1 else b.e.Resampling.bilinear,
        )
    return dest


def pdal_pipeline(paths, dest):
    x, y, X, Y = BOUNDS
    return [str(p) for p in paths] + [
        dict(type="filters.merge"),
        dict(type="filters.expression", expression="Classification == 2"),
        dict(type="filters.reprojection", out_srs="EPSG:32612"),
        dict(type="filters.crop", bounds=f"([{x-5},{X+5}],[{y-5},{Y+5}])"),
        dict(type="filters.assign", value="Z = Z * 0.3048"),
        dict(
            type="writers.text",
            filename=str(dest),
            order="X,Y,Z,Classification",
            keep_unspecified=False,
            precision=6,
        ),
    ]


def ground():
    guard(500000000)
    paths = sorted(W.glob("*.laz"))
    assert len(paths) == len(read(W / "lpc")["items"])
    for path in paths:
        meta = json.loads(subprocess.check_output([PDAL, "info", "--metadata", path]))["metadata"]
        assert "+vunits=ft" in meta["srs"]["proj4"]
    target = W / "ground.csv"
    if not target.exists():
        subprocess.run(
            [PDAL, "pipeline", "--stdin"],
            input=json.dumps(pdal_pipeline(paths, W / "ground.tmp")).encode(),
            check=True,
        )
        (W / "ground.tmp").replace(target)
    pts = np.loadtxt(target, delimiter=",", skiprows=1)
    assert set(pts[:, 3]) == {2}
    return pts[:, :3]


def ranged(tile):
    from concurrent.futures import ThreadPoolExecutor

    url = tile["downloadURL"]
    name = url.split("/")[-1]
    size = tile["sizeInBytes"]
    dest = W / name
    if dest.exists():
        return
    step = 2**21

    def part(i):
        j = min(i + step, size) - 1
        path = get(name + "." + str(i), url, limit=j - i + 1, headers={"Range": f"bytes={i}-{j}"})
        assert path.stat().st_size == j - i + 1
        return path.read_bytes()

    with ThreadPoolExecutor(5) as pool:
        out = b"".join(pool.map(part, range(0, size, step)))
    assert len(out) == size
    dest.write_bytes(out)


def strict(covered, required, controls, different=False):
    if not (0 < required and covered <= required and covered * 100 >= 99 * required):
        return False
    if not controls:
        return False
    if different and not {"east", "west"} <= {c.get("window") for c in controls}:
        return False
    return all(
        c["same_steep"]
        and all(c[key]["count"] and c[key]["max_abs_m"] <= 0.5 for key in ("grid", "aligned"))
        for c in controls
    )


def errors(delta):
    a = np.abs(delta[np.isfinite(delta)])
    return dict(
        count=len(a), outside_half_m=int((a > 0.5).sum()), max_abs_m=float(a.max()) if len(a) else None
    )


def steep(z, mask):
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z))))
    run, _ = b.a.route.terrain.steep_runs(z, mask & (slope > 35), 1)
    return float(run)


def compare(ref, obs, common, aligned):
    first = steep(ref, common)
    second = steep(obs, common)
    return dict(
        grid=errors(obs[common] - ref[common]),
        aligned=errors(aligned),
        native_run_m=first,
        candidate_run_m=second,
        same_steep=(first >= 100) == (second >= 100),
    )


def points(idx):
    row, col = np.nonzero(idx)
    return np.column_stack(transform(1) * (col + 0.5, row + 0.5))


def native_centers(path, xy):
    with b.a.rio.open(path) as d:
        project = Transformer.from_crs(32612, d.crs, always_xy=True)
        col, row = ~d.transform * project.transform(*xy.T)
        col, row = np.floor(col).astype(int), np.floor(row).astype(int)
        center = np.column_stack(d.transform * (col + 0.5, row + 0.5))
        z = d.read(1, masked=True).filled(np.nan)[row, col]
        return np.column_stack(project.transform(*center.T, direction="INVERSE")), z


def nearest(path, xy):
    with b.a.rio.open(path) as d:
        x, y = Transformer.from_crs(32612, d.crs, always_xy=True).transform(*xy.T)
        col, row = ~d.transform * (x, y)
        col, row = np.floor(col).astype(int), np.floor(row).astype(int)
        valid = (col >= 0) & (row >= 0) & (col < d.width) & (row < d.height)
        z = np.full(len(xy), np.nan)
        z[valid] = d.read(1, masked=True).filled(np.nan)[row[valid], col[valid]]
        return z


def seam(ref, obs, powell, deer):
    # Two disjoint controls plus the entire common route box. No outlier removal.
    overlap = np.isfinite(ref) & np.isfinite(obs)
    xy = points(overlap)
    centers, base = native_centers(powell, xy)
    aligned = nearest(deer, centers) - base
    mid = (BOUNDS[0] + BOUNDS[2]) / 2
    controls = []
    for name, sel in [
        ("west", xy[:, 0] < mid - 50),
        ("east", xy[:, 0] > mid + 50),
        ("all", np.ones(len(xy), bool)),
    ]:
        m = overlap.copy()
        m[overlap] = sel
        controls.append(dict(window=name, **compare(ref, obs, m, aligned[sel])))
    return controls


def idw(tree, heights, xy):
    vals = np.full(len(xy), np.nan)
    for i in range(0, len(xy), 50000):
        q = xy[i : i + 50000]
        groups = tree.query_ball_point(q, 1.0)
        rows = np.repeat(np.arange(len(q)), [len(ids) for ids in groups])
        if not len(rows):
            continue
        ids = np.concatenate(groups).astype(int)
        r2 = np.sum((tree.data[ids] - q[rows]) ** 2, axis=1)
        exact = r2 == 0
        weights = 1 / np.maximum(r2, 1.0e-30)
        if exact.any():
            coincident = np.isin(rows, rows[exact])
            weights[coincident] = exact[coincident]
        den = np.bincount(rows, weights, minlength=len(q))
        num = np.bincount(rows, weights * heights[ids], minlength=len(q))
        hit = den > 0
        vals[i : i + len(q)][hit] = num[hit] / den[hit]
    return vals


def point_grid(ref, jeff):
    from scipy.spatial import cKDTree

    pts = ground()
    tree = cKDTree(pts[:, :2])
    z = np.full_like(ref, np.nan, dtype=float)
    # An empty 1 m neighbourhood cannot contribute to an IDW cell.
    mask0 = np.zeros(z.shape, bool)
    col, row = ~transform(1) * (pts[:, 0], pts[:, 1])
    for dr in [-1, 0, 1]:
        for dc in [-1, 0, 1]:
            i, j = np.floor(row).astype(int) + dr, np.floor(col).astype(int) + dc
            sel = (i >= 0) & (j >= 0) & (i < z.shape[0]) & (j < z.shape[1])
            mask0[i[sel], j[sel]] = True
    z[mask0] = idw(tree, pts[:, 2], points(mask0))
    common = np.isfinite(z) & np.isfinite(ref)
    centers, base = native_centers(jeff, points(common))
    paired = compare(ref, z, common, idw(tree, pts[:, 2], centers) - base)
    return z, dict(
        ground_points=len(pts), covered_box_cells=int(np.isfinite(z).sum()), controls=[paired]
    )


def exclusions():
    rows = read(BASE / "measurements.json")["sites"]
    return {
        k: r["reason"]
        for k, r in rows.items()
        if r["status"] == "not_computed" and (k.startswith("FSE-28-MT-") or "-WA-" in k)
    }


def sources():
    files = {}
    for t in entries():
        path = native(t)
        files[t.filename] = dict(
            native=b.nv.identity(path),
            converted=b.nv.identity(path.with_suffix(".cog.tif")),
            bytes=t.file_size,
            compressed=t.compress_size,
            crc32=t.CRC,
            url=QUAD["url"],
        )
    records = [json.loads(line) for line in (W / "log").read_text().splitlines()]
    meter = sum(x["bytes"] for x in records)
    assert meter <= 2**31 and all(min(x["before"], x["after"]) >= 5 * 2**30 for x in records)
    return dict(
        bytes=meter,
        deer_lodge_mosaic_compressed_bytes=state(),
        acquisitions=records,
        tiles=files,
        tnm={k: read(W / k)["total"] for k in ["dem", "lpc"]},
        laz=[
            dict(
                project=t["title"],
                url=t["downloadURL"],
                bytes=t["sizeInBytes"],
                sha256=hashlib.sha256((W / t["downloadURL"].split("/")[-1]).read_bytes()).hexdigest(),
            )
            for t in read(W / "lpc")["items"]
        ],
        state_projects=[x["attributes"] for x in read(W / "inventory")["features"]],
        state_tiles=[x["attributes"] for x in read(W / "query")["features"]],
        finish_free=guard(),
    )


OUT = ROOT / "data/snowrecon_us_powell_south"


def audit():
    powell, jeff, deer = [next(W.glob(k + "*.cog.tif")) for k in ["POWELL", "JEFF", "DEER"]]
    ref = warp(powell)
    other = warp(jeff)
    alt = warp(deer)
    controls = seam(ref, alt, powell, deer)
    print("deer", controls, flush=True)
    native_grid = np.where(np.isfinite(ref), ref, other)
    cloud, lpc = point_grid(other, jeff)
    print("laz", lpc, flush=True)
    rows = {}
    for k, g in layouts():
        need = mask(g)
        required = int(need.sum())
        missing = need & ~np.isfinite(native_grid)
        assert BLOCK["layouts"][k]["1m"] == dict(required=required, missing=int(missing.sum()))
        row = dict(
            required=required,
            missing=int(missing.sum()),
            getting_there_km=BLOCK["layouts"][k]["getting_there_km"],
        )
        for source, z, checks in [
            ("original_laz", cloud, lpc["controls"]),
            ("deer_lodge", alt, controls),
        ]:
            filled = int(np.isfinite(z[missing]).sum())
            count = required - row["missing"] + filled
            ok = strict(count, required, checks, source == "deer_lodge")
            row[source] = dict(additional=filled, covered=count, missing=required - count, accepted=ok)
        rows[k] = row
        print(k, row, flush=True)
    return dict(
        id=POW,
        pdal="2.10.2",
        grid_32612=BOUNDS,
        excluded=exclusions(),
        neighbour_ledger="data/snowrecon_us_exposure/finish.json#blocks/" + POW,
        parent=BLOCK["parent"],
        best_measured=BLOCK["best"],
        best_return_m=BLOCK["layouts"][BLOCK["best"]]["return_m"],
        lpc=lpc,
        deer_lodge_controls=controls,
        layouts=rows,
    )


def run():
    survey()
    state()
    for t in entries():
        native(t)
    laz()
    result = audit()
    save(W / "audit", result)
    publish(result)


def publish(result):
    src = sources()
    assert src["tnm"] == dict(dem=0, lpc=5)
    assert all(v["native"] == v["converted"] for v in src["tiles"].values())
    c = result["deer_lodge_controls"][-1]
    l = result["lpc"]["controls"][0]
    assert c["window"] == "all" and c["grid"]["outside_half_m"] and l["aligned"]["outside_half_m"]
    path = ROOT / "docs/snowrecon_us/exposure.json"
    cards = read(path)
    lines = cards[POW]["block"]
    # Preserve the original comparison, exposure, travel and due diligence.
    lines = lines[
        : next(
            i
            for i, line in enumerate(lines)
            if line.startswith(tuple(result["layouts"])) or line.startswith("Southern layouts")
        )
    ]
    lines.append(
        "Southern layouts · Neither has a verified return. Whether either closes the published shortfall remains unknown."
    )
    for k, row in result["layouts"].items():
        assert not any(row[key]["accepted"] for key in ["deer_lodge", "original_laz"])
        assert row["original_laz"]["additional"] == 0
        row.update(
            status="pending_lidar",
            reason="USGS ground points add no missing cells. Deer Lodge fails the 0.5 m grid control.",
        )
        lines.append(
            f"{k} · pending · {row['missing']}/{row['required']} required 1 m cells missing. Deer Lodge would leave {row['deer_lodge']['missing']} missing before quality checks."
        )
        d = row["getting_there_km"]
        lines.append(
            f"Getting there · airstrip {d['strip']} km · public {d['public']} km · airline {d['airline']} km · major {d['major']} km · town {d['town']} km · city 50k {d['city50k']} km · city 100k {d['city100k']} km"
        )
    lines.extend(
        [
            f"USGS · No new coverage. At native centres {l['aligned']['outside_half_m']}/{l['aligned']['count']} errors exceed 0.5 m.",
            f"Deer Lodge · {c['grid']['outside_half_m']}/{c['grid']['count']} grid errors exceed 0.5 m. Maximum {c['grid']['max_abs_m']} m. Native-centre maximum {c['aligned']['max_abs_m']} m. Both checks must pass.",
        ]
    )
    cards[POW]["block"] = lines
    OUT.mkdir(exist_ok=True)
    save(OUT / "results.json", result)
    save(OUT / "sources.json", src)
    save(path, cards)


if __name__ == "__main__":
    run()
