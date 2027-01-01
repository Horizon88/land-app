"""Montana stop replay using the immutable #696 split and Oregon retry ledger."""

from pathlib import Path
import hashlib, json, subprocess, sys, shutil, requests
from snowrecon_stops110 import (
    read,
    save,
    sh,
    transform,
    nw,
    edge,
    permitted_footprint,
    stops,
    route_grid,
    rt,
    np,
    rio,
)

W = Path("/tmp/sra2111")
D = Path("data/snowrecon_us_queue111a")
DOC = Path("docs/snowrecon_us/queue111a")
US = DOC.parent
PIN = "63115d71eebc475d09d19be772157dea36e6ede0"
HASH = "a1c1767c780bfb32f5b488efdc30831a3375c76fea494d9bf7d6e775d61db66a"


def inventory():
    # #696 was squash-merged. Both objects must give the exact reviewed inventory.
    path = "docs/snowrecon_us/report-ready/mt96/inventory.json"
    merged = "64d95170f3222dd83b20d6648d4bf3bada540bc3"
    obj = (
        PIN
        if subprocess.run(
            ["git", "cat-file", "-e", PIN], stderr=subprocess.DEVNULL
        ).returncode
        == 0
        else merged
    )
    raw = subprocess.check_output(["git", "show", obj + ":" + path])
    assert hashlib.sha256(raw).hexdigest() == HASH
    d = json.loads(raw)
    e = {
        k: x["measurements"]
        for k, x in d.items()
        if x["status"] == "unresolved · endpoint not published"
    }
    p = [k for k, x in d.items() if x["status"] == "pending · 15-layout limit"]
    assert len(e) == 33 and len(p) == 165
    return e, {i: (p[i - 1], d[p[i - 1]]["measurements"]) for i in range(91, 166)}


E, Q = inventory()


def records():
    return (
        [json.loads(x) for x in (W / "meter").read_text().splitlines()]
        if (W / "meter").exists()
        else []
    )


def request(url, params=None, span=None, raw=False):
    before = shutil.disk_usage("/").free
    cap = span[1] - span[0] + 1 if span else 2**25
    if before < 6 * 2**30 or sum(x["bytes"] for x in records()) + cap > 2**30:
        raise RuntimeError("guard")
    r = dict(before=before, bytes=0, host=url.split("/")[2])
    try:
        headers = {"Range": "bytes=%d-%d" % span} if span else {}
        with requests.get(
            url, params=params, headers=headers, stream=True, timeout=55
        ) as res:
            r["http"] = res.status_code
            if span and res.status_code != 206:
                raise RuntimeError("HTTP " + str(res.status_code))
            res.raise_for_status()
            buf = res.raw.read(cap, decode_content=True)
            r["bytes"] = len(buf)
            if span:
                assert (
                    res.headers["Content-Range"].startswith("bytes %d-%d/" % span)
                    and len(buf) == cap
                )
                return buf, int(res.headers["Content-Range"].split("/")[-1])
            return buf if raw else json.loads(buf)
    finally:
        with (W / "meter").open("a") as f:
            print(json.dumps(r), file=f)


def geom(groups=None):
    folder = W / "lots"
    folder.mkdir(exist_ok=True)
    url = "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0/query"
    for k in dict.fromkeys(
        i
        for group in groups or [*E, *[Q[j][0] for j in range(91, 121)]]
        for i in group.split("+")
    ):
        path = folder / k
        if path.exists():
            continue
        try:
            d = request(
                url,
                dict(
                    where=f"PARCELID = '{k}'",
                    outFields="PARCELID",
                    outSR=4326,
                    geometryPrecision=9,
                    f="geojson",
                ),
            )
            (v,) = d["features"]
            assert v["properties"]["PARCELID"] == k
            save(path, v["geometry"])
            print(k, flush=True)
        except Exception as ex:
            print(k, str(ex)[:100], flush=True)
            if records()[-1].get("http") in (401, 403):
                break


from rasterio.warp import reproject, Resampling
from rasterio.features import geometry_mask
from math import ceil


def tile(rec):
    url = rec["url"]
    assert url.startswith(
        "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1m/"
    )
    f = W / url.split("/")[-1]
    meta = f.with_suffix(".ranges")
    spans = read(meta) if meta.exists() else []

    def add(i, j):
        buf, size = request(url, span=(i, j))
        with f.open("r+b" if f.exists() else "wb") as dst:
            dst.truncate(size)
            dst.seek(i)
            dst.write(buf)
        spans.append([i, j])
        save(meta, spans)

    if not f.exists():
        spans = []
    if not spans:
        add(0, 524287)
    x, y, w, h = rec["window"]
    with rio.open(f) as src:
        assert src.res == (1, 1)
        a, b = src.block_shapes[0]
        ranges = []
        for row in range(y // a, ceil((y + h) / a)):
            for col in range(x // b, ceil((x + w) / b)):
                i = int(src.get_tag_item(f"BLOCK_OFFSET_{col}_{row}", "TIFF", 1))
                length = int(src.get_tag_item(f"BLOCK_SIZE_{col}_{row}", "TIFF", 1))
                assert i and length
                if not any(l <= i and i + length - 1 <= r for l, r in spans):
                    ranges.append((i, i + length - 1))
    groups = []
    for i, j in sorted(ranges):
        if groups and i - groups[-1][1] < 65536 and j - groups[-1][0] < 8 * 2**20:
            groups[-1][1] = j
        else:
            groups.append([i, j])
    from concurrent.futures import ThreadPoolExecutor

    # Parallel ranges share one file. Serialize the writes and reserve the full batch.
    if (
        sum(v["bytes"] for v in records()) + sum(j - i + 1 for i, j in groups) + 2**26
        > 2**30
    ):
        raise RuntimeError("guard")

    def fetch(pair):
        return request(url, span=tuple(pair))[0]

    with ThreadPoolExecutor(4) as pool, f.open("r+b") as file:
        for (i, j), buf in zip(groups, pool.map(fetch, groups)):
            file.seek(i)
            file.write(buf)
            file.flush()
            spans.append([i, j])
            save(meta, spans)
    return f


def grid(info, res=1):
    x, y, X, Y = info["bounds"]
    t = rio.Affine(res, 0, x, 0, -res, Y)
    z = np.full(((Y - y) // res, (X - x) // res), np.nan, np.float32)
    for rec in info["windows"]:
        if not rec.get("window") or rec.get("cells") == 0:
            continue
        with rio.open(tile(rec)) as src:
            win = rio.windows.Window(*rec["window"])
            raw = src.read(1, window=win, masked=True).filled(np.nan)
            layer = np.full_like(z, np.nan)
            reproject(
                raw,
                layer,
                src_transform=src.window_transform(win),
                src_crs=src.crs,
                src_nodata=np.nan,
                dst_transform=t,
                dst_crs=info["epsg"],
                dst_nodata=np.nan,
                resampling=Resampling.bilinear if res == 3 else Resampling.nearest,
            )
            np.copyto(z, layer, where=np.isnan(z))
    return z, t


def historical():
    for source, ids in [
        (
            "block_meagher",
            ["06025613101010000", "49025808401010000", "49025820301010000"],
        ),
        (
            "neighbour_evidence",
            ["49025807301010000", "06025623101010000", "49025805301010000"],
        ),
    ]:
        data = read(Path("data/snowrecon_us_" + source + "/windows.json"))["windows"]
        folder = W / source
        folder.mkdir(exist_ok=True)
        for i in ids:
            if (folder / (i + ".npy")).exists():
                continue
            print(i, flush=True)
            z, t = grid(data[i], 3)
            np.save(folder / (i + ".npy"), z)
            save(folder / (i + ".info"), data[i])


def shape(k):
    return sh.union_all(
        [sh.make_valid(sh.geometry.shape(read(W / "lots" / i))) for i in k.split("+")]
    )


def archived(k):
    """Reuse a contained line attaining the published maximum, without assuming uniqueness."""
    if k.startswith("131"):
        higher = load("data/snowrecon_us_rank_mt55/higher.json")["measured"]
        ext = load("data/snowrecon_us_rank_mt58/alternate.json")["extensions"]
        lines = [
            v["routes"]["return"]["line"]["polyline"]
            for v in [*higher.values(), *ext.values()]
            if v.get("return_m") == E[k][0]["return_m"]
        ]
        assert len(lines) == 4 and all(x == lines[0] for x in lines)
        return lines[0]
    f = (
        "FSE-12-MT-E0EBF246D0D6F66C"
        if k.startswith("060601")
        else "FSE-40-MT-9E932E6F128AC778"
    )
    src = load(US / ("fs-edge/mt-corners/" + f + ".json"))
    x = src["comparison_routes"]
    if k in x:
        return x[k]["return_line"]
    (ref,) = x
    for field in ["return_lots", "return_m", "windows"]:
        assert src["layouts"][ref][field] == src["layouts"][k][field]
    assert (
        src["layouts"][ref]["routes"]["return_line"]
        == src["layouts"][k]["routes"]["return_line"]
    )
    return x[ref]["return_line"]


def distance(g, line):
    fwd = nw.n.w.projector(g.centroid.x)[0]
    roads = nw.n.roads(g, g.centroid.x)
    return transform(fwd, sh.Point(line[-1])).distance(roads)


def layers(groups=None):
    import snowrecon_mt96_extension as ext
    from unittest.mock import patch

    def query(label, url, **params):
        cache = W / hashlib.sha256(str((url, params)).encode()).hexdigest()
        if not cache.exists():
            save(cache, request(url, dict({"f": "json"}, **params)))
        result = read(cache)
        # A successful ArcGIS returnIdsOnly query reports null for an empty set.
        if params.get("returnIdsOnly") == "true" and "error" not in result and result["objectIds"] is None:
            return dict(result, objectIds=[])
        return result

    folder = W / "layer"
    folder.mkdir(exist_ok=True)
    for prefix in dict.fromkeys(
        i[:6] for i in groups or [*E, *[Q[j][0] for j in range(91, 121)]]
    ):
        keys = {
            l
            for k in groups or [*E, *[Q[j][0] for j in range(91, 121)]]
            if k.startswith(prefix)
            for l in k.split("+")
            if not (folder / l).exists()
        }
        if not keys:
            continue
        print(prefix, keys, flush=True)
        geo = {k: read(W / "lots" / k) for k in keys}
        save(folder / "upper-polygons.json", geo)
        lookup = {ext.c.geometry(dict(geometry=g)).wkb: k for k, g in geo.items()}

        def clip(p, m):
            q, d = permitted_footprint(p, m)
            save(folder / lookup[p.wkb], dict(kept=q.wkb_hex, checks=d))
            return q, d

        with patch.multiple(
            ext, D=folder, stage=lambda _: folder, links={}, query=query
        ), patch.object(ext.base, "permitted_footprint", clip), patch.object(
            ext.r, "data", lambda key, url, args: request(url, args)
        ):
            ext.layers()


from functools import lru_cache


@lru_cache(None)
def load(path):
    return read(Path(path))


def ref(n):
    k, ms = Q[n]
    m = ms[0]
    d = load(m["source"])
    if n <= 97:
        return d[k], load("data/snowrecon_us_rank_mt63/chain.json")["grid"]
    if n <= 114:
        v = d.get("layouts", d)[m["path"].split("/")[-2]]
        return v, (
            v["grid"]
            if n in [99, 100]
            else v["native"] if 108 <= n <= 113 else d["grids"][v["grid"]]["info"]
        )
    if n <= 118:
        d = load(US / "site87/recovery.json")
        return dict(fit=d["own_fit"]), d["source"]
    x = load("data/snowrecon_us_exposure/finish.json")["blocks"][
        "FSE-32-MT-4143A39BE946148E"
    ]
    return dict(fit=dict(floor_m=x["floor_m"])), x["comparison_grid"]


def digest(z):
    return hashlib.sha256(z.tobytes()).hexdigest()


def native(n):
    v, info = ref(n)
    z, t = grid(info, 3 if n >= 115 else 1)
    if n <= 97:
        assert (
            digest(z)
            == load("data/snowrecon_us_rank_mt63/chain.json")["identity"][
                "extended_sha256"
            ]
        )
        x, _, _, Y = info["bounds"]
        for name in ("survey_grid", "reference_grid"):
            sub = load("data/snowrecon_us_rank_mt63/chain.json")[name]
            patch, _ = grid(sub)
            assert digest(patch) == sub["sha256"]
            l, b, r, h = sub["bounds"]
            z[Y - h : Y - b, l - x : r - x] = patch
    return z, t


def acquire():
    for n in range(91, 119):
        info = ref(n)[1]
        dest = W / (info.get("sha256", "site87") + ".npy")
        if dest.exists():
            continue
        print("start", n, sum(x["bytes"] for x in records()), flush=True)
        z, t = native(n)
        if 98 <= n <= 114:
            assert digest(z) == info["sha256"]
        print(n, digest(z), info.get("sha256") == digest(z), flush=True)
        np.save(dest, z)


def oldline(k):
    source = (
        "block_meagher"
        if E[k][0]["return_m"] == 176.499267578125
        else "neighbour_evidence"
    )
    nw.n.WORK = W / source
    if E[k][0]["return_m"] == 175.72119140625:
        nw.n.WORK = W / "single"
        nw.n.WORK.mkdir(exist_ok=True)
        for f in (W / source).glob("49025807301010000.*"):
            if not (nw.n.WORK / f.name).exists():
                (nw.n.WORK / f.name).symlink_to(f)
    g = shape(k)
    job = nw.n.row(k, g)
    epsg, p, inv = rt.project(job)
    (z, t), used = nw.n.window(job)
    mask = geometry_mask([p], z.shape, t, invert=True)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, t.a))))
    path = rt.descent(rt.links(z, mask, p, t), z, slope, 1983.1754369384037)
    r = rt.describe(path, z, t, p, inv)
    print(k[:16], r["vertical_m"], E[k][0]["return_m"], used, flush=True)
    assert r["vertical_m"] == E[k][0]["return_m"]
    return r["polyline"]


def distances():
    for k, ms in E.items():
        path = W / ("stop" + k)
        if path.exists():
            continue
        g = shape(k)
        if k.startswith("060256"):
            line = oldline(k)
        else:
            line = archived(k)
        assert g.buffer(1e-8).covers(sh.LineString(line))
        road = distance(g, line)
        print(k[:10], road, flush=True)
        save(path, dict(endpoint=line[-1], road_m=road, line=line))


def oregon(start=0, end=10):
    import snowrecon_warners96 as or96
    from unittest.mock import patch

    root = W / "or"
    root.mkdir(exist_ok=True)
    rows = load("data/snowrecon_us_warners96/layouts.json")

    def fetch(key, url, params):
        f = root / key
        if not f.exists():
            save(f, request(url, params))
        return read(f)

    def export(key, url, params, limit):
        f = root / key
        if f.exists():
            return
        before = shutil.disk_usage("/").free
        assert (
            before >= 6 * 2**30 and sum(x["bytes"] for x in records()) + 2**26 < 2**30
        )
        with requests.get(url, params=params, stream=True, timeout=55) as res:
            data = res.raw.read(2**23, decode_content=True)
            with (W / "meter").open("a") as log:
                print(
                    json.dumps(
                        dict(
                            before=before,
                            bytes=len(data),
                            host=url.split("/")[2],
                            http=res.status_code,
                        )
                    ),
                    file=log,
                )
            res.raise_for_status()
            f.write_bytes(data)

    def check(idx):
        k, x = list(rows.items())[idx]
        if idx < start or (root / k).exists():
            return
        lots = []
        for member in x["members"]:
            code = member[:5]
            field = or96.v.source(code)[1]
            lot = or96.feature(member)["lot"]
            data = fetch(
                member,
                or96.a.urls[code] + "/query",
                dict(
                    where=f"{field}='{lot}'", outFields=field, outSR=4326, f="geojson"
                ),
            )
            if not data["features"]:
                data = fetch(
                    "record" + member,
                    or96.a.urls[code] + "/query",
                    dict(
                        where="1=1",
                        orderByFields="OBJECTID",
                        resultOffset=int(member[6:]),
                        resultRecordCount=1,
                        outFields=field,
                        outSR=4326,
                        f="geojson",
                    ),
                )
                assert " ".join(data["features"][0]["properties"][field].split()) == lot
            assert data["features"]
            lots.extend(sh.geometry.shape(t["geometry"]) for t in data["features"])
        g = sh.union_all(lots)
        bbox = ",".join(map(str, g.envelope.buffer(0.0001).bounds))
        dest = root / ("tnm" + str(idx))
        if not dest.exists():
            try:
                fetch(
                    dest.name,
                    nw.TNM,
                    dict(
                        bbox=bbox,
                        datasets="Digital Elevation Model (DEM) 1 meter",
                        max=100,
                    ),
                )
            except requests.HTTPError as err:
                if err.response.status_code != 504:
                    raise
                marker = root / ("timeout" + str(idx))
                if not marker.exists():
                    marker.touch()
                    return
                save(dest, dict(items=[], error="HTTP 504 twice"))
        products = read(dest)
        cat = fetch(
            "dogami" + str(idx),
            or96.DTM + "/query",
            dict(
                geometry=bbox,
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                returnGeometry="false",
                outFields="Name,Category",
                where="1=1",
                f="json",
            ),
        )
        names = sorted(
            {
                t["attributes"]["Name"]
                for t in cat["features"]
                if t["attributes"]["Category"] == 1
            }
        )
        proof = dict(
            error=products.get("error"),
            products=[t["downloadURL"] for t in products["items"]],
            catalog=names,
            additional=sorted(set(names) - set(x["catalog"])),
            verified_exports=[],
        )
        if x["controls_pass"]:
            with patch.object(or96.dog.dog, "W", root), patch.object(
                or96.dog.dog.e, "get", export
            ):
                for name, sig in x["exports"].items():
                    i, j = map(int, name[3:].split("_"))
                    or96.dog.dog.export(
                        name,
                        dict(epsg=32610, bounds=[i - 9, j - 9, i + 1209, j + 1209]),
                    )
                    if hashlib.sha256((root / name).read_bytes()).hexdigest() == sig:
                        proof["verified_exports"].append(name)
        save(root / k, proof)
        print(
            idx,
            proof["products"],
            proof["additional"],
            len(proof["verified_exports"]),
            len(x["exports"]),
            flush=True,
        )

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(3) as pool:
        for i in range(start, min(end, 3)):
            check(i)
        list(pool.map(check, range(max(3, start), end)))


from snowrecon_stops110 import gate


def retained(k):
    return transform(
        edge.ll,
        sh.union_all(
            [sh.from_wkb(read(W / "layer" / i)["kept"]) for i in k.split("+")]
        ),
    )


def segments(roads):
    # Splitting at existing vertices leaves the TIGER linework unchanged and
    # makes nearest-segment search practical on the large connected footprints.
    xy, ids = sh.get_coordinates(sh.get_parts(roads), return_index=True)
    return sh.multilinestrings(
        sh.linestrings(np.stack([xy[:-1], xy[1:]], axis=1)[ids[:-1] == ids[1:]])
    )


def replay(start=91, end=120):
    for n, (k, ms) in Q.items():
        if n < start:
            continue
        if n > end:
            break
        dst = W / str(n)
        if dst.exists():
            continue
        if not all((W / "layer" / i).exists() for i in k.split("+")):
            break
        v, info = ref(n)
        f = W / (info.get("sha256", "site87") + ".npy")
        if not f.exists():
            break
        g = retained(k)
        fit = gate.site_fit(g)
        print(n, fit["floor_m"], v["fit"]["floor_m"], flush=True)
        epsg, p, _ = rt.project(nw.n.row(k, g))
        x, y, X, Y = info["bounds"]
        z = np.load(f, mmap_mode="r")
        sig = digest(z)
        step = 3 if n >= 115 else 1
        t = rio.Affine(step, 0, x, 0, -step, Y)
        assert epsg == info["epsg"]
        if step == 1:
            a, b, c, d = p.buffer(60 if n <= 97 else 55).bounds
            i = max(0, int((Y - d) // 3) * 3)
            j = max(0, int((a - x) // 3) * 3)
            z = z[i : ceil((Y - b) / 3) * 3, j : ceil((c - x) / 3) * 3]
            t = t * rio.Affine.translation(j, i)
        need = geometry_mask([p.buffer(5)], z.shape, t, invert=True)
        assert np.isfinite(z[need]).all()
        if step == 1:
            z, t = route_grid(z, t, epsg)
        roads = nw.n.roads(g, g.centroid.x)
        s = stops(
            z.astype(float),
            t,
            p,
            segments(roads),
            fit["floor_m"] if fit["floor_m"] is not None else np.inf,
        )
        print(n, s["longest"], ms[0]["return_m"], s["within"], flush=True)
        save(
            dst,
            dict(
                stops=s,
                fit=fit,
                required=int(need.sum()),
                sha256=sig,
                original_hash=info.get("sha256"),
                prior_floor_m=v["fit"]["floor_m"],
                bounds=info["bounds"],
                route_transform=list(t),
                shape=list(z.shape),
            ),
        )


def controls():
    import snowrecon_stops110 as prev
    from unittest.mock import patch

    path = tile(prev.pinned("mt96/options")[prev.MT]["native"]["windows"][-1])
    root = W / prev.MT
    root.mkdir(exist_ok=True)
    if not (root / path.name).exists():
        (root / path.name).symlink_to(path)
    with patch.object(prev, "W", W):
        prev.controls()
    assert (
        read(W / "controls")["MT96"]
        == load("data/snowrecon_us_stops110/controls.json")["MT96"]
    )


def powell():
    import snowrecon_nv_mt_lidar_floor as nv
    from unittest.mock import patch
    from concurrent.futures import ThreadPoolExecutor
    import zlib

    tiles = [
        v
        for v in reversed(load("data/snowrecon_us_nv_mt_lidar/sources.json")["tiles"])
        if "46112c5" in v["id"]
    ]
    needed = sum(v["compressed"] + 1024 for v in tiles)
    used = sum(r["bytes"] for r in records())
    print(used, needed, flush=True)
    if used + needed + 8 * 2**20 > 2**30:
        raise RuntimeError("meter reserve")
    refgrid = ref(119)[1]
    for item in tiles:

        def part(v, i, count):
            return request(v["url"], span=(i, i + count - 1))[0]

        with patch.object(nv, "part", part):
            offset = nv.body(item)
        step = 8 * 2**20

        def chunk(i):
            return part(item, offset + i, min(step, item["compressed"] - i))

        path = W / "quad.tif"
        dec = zlib.decompressobj(-15)
        crc = 0
        with ThreadPoolExecutor(4) as pool, path.open("wb") as f:
            for raw in pool.map(chunk, range(0, item["compressed"], step)):
                buf = dec.decompress(raw)
                assert shutil.disk_usage("/").free > 6 * 2**30 + len(buf)
                crc = zlib.crc32(buf, crc)
                f.write(buf)
        assert dec.eof and crc == item["crc"]
        assert nv.identity(path)["sha256"] == item["native"]["sha256"]
        chip = W / (item["id"].split("/")[0] + ".tif")
        with rio.open(path) as src:
            win = (
                src.window(
                    *rio.warp.transform_bounds(
                        refgrid["epsg"], src.crs, *refgrid["bounds"]
                    )
                )
                .round_offsets()
                .round_lengths()
            )
            raw = src.read(1, window=win, masked=True, boundless=True).filled(np.nan)
            with rio.open(
                chip,
                "w",
                driver="GTiff",
                width=raw.shape[1],
                height=raw.shape[0],
                count=1,
                dtype="float32",
                nodata=np.nan,
                transform=src.window_transform(win),
                crs=src.crs,
            ) as dst:
                dst.write(raw, 1)
        path.unlink()
        print(item["id"], flush=True)
    rebuild_powell()


def rebuild_powell():
    from pyproj import Transformer
    import snowrecon_nv_mt_lidar_floor as nv
    from unittest.mock import patch

    refgrid = ref(119)[1]
    files = [
        (name, W / (name.split("/")[0] + ".tif")) for name in refgrid["filled_cells"]
    ]
    # Recreate the archived extent (which also included the southern option).
    frame = transform(
        Transformer.from_crs(refgrid["epsg"], 4326, always_xy=True).transform,
        sh.box(*refgrid["bounds"]).buffer(-151),
    )
    with patch.object(nv, "W", W), patch.object(
        nv.e, "guard", lambda: shutil.disk_usage("/").free
    ):
        nv.mosaic("powell", frame, files)
    print(read(W / "powell.info"), flush=True)
    assert digest(np.load(W / "powell.npy")) == refgrid["sha256"]
    (W / "powell.npy").rename(W / (refgrid["sha256"] + ".npy"))
    replay(119)


def evidence():
    sets = [*E, *[Q[i][0] for i in range(91, 121)]]
    geos = {k: retained(k) for k in sets}
    access = nw.n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [("audit", [[k, None, None, sh.geometry.mapping(g)] for k, g in geos.items()])],
    )
    travel = {k: nw.n.travel(access, k) for k in geos}
    save(W / "travel", travel)
    rows = {}
    for k, ms in E.items():
        g = geos[k]
        fit = gate.site_fit(g)
        r = read(W / ("stop" + k))
        line = sh.LineString(r["line"])
        project = nw.n.w.projector(g.centroid.x)[0]
        outside = transform(project, line.difference(g)).length
        print(k[:9], r["road_m"], fit.get("floor_m"), outside, flush=True)
        rows[k] = dict(
            endpoint=r["endpoint"],
            road_m=r["road_m"],
            fit=fit,
            travel=travel[k],
            outside_m=outside,
            return_m=ms[0]["return_m"],
            prior_vertical_m=ms[0]["vertical_m"],
            prior_days=ms[0]["days"],
            source=ms[0]["source"],
            path=ms[0]["path"],
            private_access="unresolved",
        )
    save(W / "ends", rows)


def continuous(ids):
    geom = {i: sh.from_wkb(read(W / "layer" / i)["kept"]) for i in ids}
    edges = [
        (a, b)
        for a in ids
        for b in ids
        if a < b and geom[a].intersection(geom[b]).length > 0
    ]
    seen = {ids[0]}
    for _ in ids:
        for a, b in edges:
            if seen.intersection([a, b]):
                seen.update([a, b])
    return len(seen) == len(ids)


def same_block(path, blocks):
    invalid = {
        None,
        "",
        "contact_only",
        "ownership_unverified",
        "multi-owner",
        "multi_owner",
        "mail_only",
        "agent_only",
        "tax_only",
    }
    return bool(
        path
        and blocks.get(path[0]) not in invalid
        and all(blocks.get(i) == blocks[path[0]] for i in path)
    )


def check_block():
    from snowrecon_mt59_screen import identity, fields

    ids = sorted({i for k in E if k.startswith("131") for i in k.split("+")})
    records = {}
    flags = {}
    for i in ids:
        v = request(
            "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0/query",
            dict(
                f="json",
                where=f"PARCELID='{i}'",
                returnGeometry="false",
                outFields=fields
                + ",Subdivision,PropType,TotalBuildingValue,TotalValue",
            ),
        )
        (r,) = v["features"]
        a = r["attributes"]
        pair = identity(a)
        records[i] = pair if all(pair) else None
        flags[i] = dict(
            subdivision_present=bool(a["Subdivision"]),
            built=a["PropType"] == "Improved Property"
            or (a["TotalBuildingValue"] or 0) > 0,
            high_value=(a["TotalValue"] or 0) >= 1000000
            or (a["TotalBuildingValue"] or 0) >= 500000,
        )
    print(same_block(ids, records), flags, flush=True)
    save(
        W / "blocks",
        dict(
            flags=flags,
            blocks={
                i: "O19-A" if records[i] and records[i] == records[ids[0]] else None
                for i in ids
            },
        ),
    )


def trigger(drop, vertical, relief, road, days, transport=True):
    if (
        not transport
        or any(v is None for v in (drop, vertical, relief, road, days))
        or days < 3
    ):
        return None
    misses = [
        (key, 150 - v)
        for key, v in [("return", drop), ("vertical", vertical), ("relief", relief)]
        if v < 150
    ]
    if road > 1000:
        misses.append(("road", road - 1000))
    if len(misses) != 1:
        return None
    k, d = misses[0]
    return k if (d <= 250 if k == "road" else 5 < d <= 10) else None


def survey(k, blocks):
    chain = load("data/snowrecon_us_rank_mt63/chain.json")
    ring = load("data/snowrecon_us_mt_o19_alt/ring.json")
    ids = k.split("+")
    assert same_block(ids, blocks["blocks"])
    for i in ids:
        if i in chain["screen"]["lots"]:
            v = chain["screen"]["lots"][i]
            assert not v["openskimap"]["inside"] and not v["openskimap"]["within_5m"]
            c = chain["cadastral"]["lots"][i]
            assert not c["inside"] and c["match"] == "no_match"
        else:
            c = ring["lots"][i]["rule10"]
            assert (
                not c["mapped_intersection"]
                and c["cadastral_affiliation"] == "no_match"
            )
    if k in ring["layouts"]:
        m = ring["layouts"][k]
        cat = m["clear"]["cat"]
        descent = m["clear"]["return"]
        area = m["exposure_m2"]
    else:
        m = (
            load("data/snowrecon_us_rank_mt55/higher.json")["measured"].get(k)
            or load("data/snowrecon_us_rank_mt58/alternate.json")["extensions"][k]
        )
        cat = m["routes"]["cat"]["clear"]
        descent = m["routes"]["return"]["clear"]
        area = m["exposure"]["avalanche_exposure"]["area_m2"]
    return dict(
        block="O19-A",
        rule10="unresolved",
        connected_after_trim=continuous(ids),
        prior_cat_clear=cat,
        prior_descent_clear=descent,
        prior_steep_pct=m["steep_pct"],
        prior_longest_steep_m=m["steep_max_run_m"],
        prior_exposure_m2=area,
    )


def endpoint_table():
    blocks = read(W / "blocks")
    save(D / "screen.json", blocks)
    rows = read(W / "ends")
    for k, v in rows.items():
        if not k.startswith("060256"):
            assert archived(k)[-1] == v["endpoint"]
        v["status"] = "outside mapped road gate"
        if v["road_m"] <= 1000:
            v.update(survey(k, blocks))
            v["status"] = (
                "survey only · retained footprint"
                if v["prior_cat_clear"]
                else "survey only · prior cat route fails"
            )
        elif v["road_m"] <= 1250:
            prev = load(US / "review84/review.json")["comparison"][k]
            assert (
                trigger(
                    v["return_m"],
                    prev["vertical_m"],
                    prev["relief_m"],
                    v["road_m"],
                    prev["days"],
                    prev["cat"] and prev["descent"],
                )
                == "road"
            )
            assert len(k.split("+")) == 5
            v["status"] = "road trigger · five lots already"
    save(D / "endpoints.json", rows)
    return rows


def queue():
    rows = []
    travel = read(W / "travel")
    for n, (k, ms) in Q.items():
        m = ms[0]
        row = dict(
            rank=n,
            id=k,
            source=m["source"],
            path=m["path"],
            prior={
                key: m[key]
                for key in (
                    "return_m",
                    "vertical_m",
                    "relief_m",
                    "days",
                    "base_m",
                    "bands",
                )
            },
        )
        if n > 120:
            row.update(status="queued · 30-layout limit")
        elif not (W / str(n)).exists():
            row.update(status="queued · Powell archive meter reserve")
        else:
            result = read(W / str(n))
            s = result["stops"]
            assert s["longest"]["drop_m"] >= m["return_m"] and s["within"] == 0
            assert result["fit"]["status"] == "qualified"
            status = "replayed"
            if result["original_hash"] and result["original_hash"] != result["sha256"]:
                status = "replayed · composite hash unresolved"
            if not result["original_hash"]:
                status = "replayed · no prior grid hash"
            best = s["longest"]
            band = trigger(
                best["drop_m"],
                s["vertical_m"],
                s["relief_m"],
                best["road_m"],
                m["days"],
            )
            row.update(status=status, travel=travel[k], trigger=band, **result)
        rows.append(row)
    save(D / "ranks.json", rows)
    return rows


def retries():
    rows = []
    for n, (k, x) in enumerate(
        load("data/snowrecon_us_warners96/layouts.json").items()
    ):
        row = dict(
            id=k,
            project=x["project"],
            reason=x["reason"],
            dogami=x["dogami"],
            controls_pass=x["controls_pass"],
            travel=x["getting_there_km"],
            status="queued · ten-layout limit",
        )
        if n < 10:
            result = read(W / "or" / k)
            assert not result["additional"]
            if x["controls_pass"]:
                assert sorted(result["verified_exports"]) == sorted(x["exports"])
            if not result["error"]:
                assert sorted(result["products"]) == sorted(
                    t["url"] for t in x["usgs"].get("tiles", [])
                )
            row.update(
                result,
                status="pending lidar",
                prior_native_missing=x["usgs"].get("missing"),
            )
        rows.append(row)
    save(D / "oregon.json", rows)
    return rows


def publish():
    ends = endpoint_table()
    ranks = queue()
    oregon_rows = retries()
    cards = sorted(
        (dict(id=k, **v) for k, v in ends.items() if v["road_m"] <= 1000),
        key=lambda v: (not v["prior_cat_clear"], v["id"].count("+"), v["id"]),
    )
    completed = [r for r in ranks if "stops" in r]
    assert len(completed) <= 30
    save(
        DOC / "summary.json",
        dict(
            cards=cards,
            ends=[dict(id=k, **v) for k, v in ends.items()],
            ranks=ranks,
            oregon=oregon_rows,
            done=len(completed),
            total=sum(r["stops"]["endpoints"] for r in completed),
        ),
    )
    save(
        D / "boundaries.json",
        {f.name: read(f)["checks"] for f in sorted((W / "layer").glob("[0-9]*"))},
    )
    save(D / "controls.json", read(W / "controls"))
    logs = records()
    total = sum(x["bytes"] for x in logs)
    minimum = min(x["before"] for x in logs)
    assert total <= 2**30 and minimum >= 6 * 2**30
    save(
        D / "meter.json",
        dict(
            total_bytes=total,
            minimum_free_bytes=minimum,
            by_host={
                host: dict(
                    bytes=sum(x["bytes"] for x in logs if x["host"] == host),
                    responses=[
                        x["http"] for x in logs if x["host"] == host and x.get("http")
                    ],
                )
                for host in sorted(set(x["host"] for x in logs))
            },
        ),
    )


if __name__ == "__main__":
    W.mkdir(exist_ok=True)
    stages = [
        geom,
        historical,
        distances,
        layers,
        check_block,
        acquire,
        replay,
        oregon,
        controls,
        powell,
        evidence,
        publish,
    ]
    for op in sys.argv[1:]:
        {fn.__name__: fn for fn in stages}[op]()
