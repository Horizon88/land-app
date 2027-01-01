"""Oregon remaining layouts and Warner Mountains S2-P."""

from pathlib import Path
from unittest.mock import patch
from collections import Counter, defaultdict
import json, sys, hashlib, math
import snowrecon_absaroka93 as a
import snowrecon_absaroka93_dogami as dog
from snowrecon_absaroka93 import nw, u, p, v, c, gate, sp, sh, transform, edge, read, save
import snowrecon_warners as wec
import numpy as np

W = Path("/tmp/sr96a")
OUT = Path("data/snowrecon_us_warners96")
DOC = Path("docs/snowrecon_us/warners96")
ORE = read(a.OUT / "parcels.json")
pending = {
    k: r for k, r in read(a.OUT / "layouts.json").items() if r["status"].startswith("pending_lidar")
}


def feature(key):
    code, i = key.split("-")
    return ORE[code]["info"][i]


def refresh():
    from snowrecon_rank61 import norm

    folder = W / "or"
    nw.guard = u.guard
    members = sorted({m for r in pending.values() for m in r["members"]})
    import csv, io, requests

    names = set()
    sources = {}
    for state in ["or", "ca"]:
        url = f"https://www.irs.gov/pub/irs-soi/eo_{state}.csv"
        before = u.guard()
        res = requests.get(url, timeout=90)
        with (folder / "log").open("a") as log:
            print(
                json.dumps(dict(before=before, bytes=len(res.content), http=res.status_code)), file=log
            )
        res.raise_for_status()
        rows = list(csv.DictReader(io.StringIO(res.content.decode("latin1"))))
        names.update(norm(row["NAME"]) for row in rows if row.get("NAME"))
        sources[state] = dict(url=url, records=len(rows), sha256=hashlib.sha256(res.content).hexdigest())
        assert len(rows) > 1000
    save(OUT / "irs.json", sources)
    records = {}
    complete = {}
    for code in sorted({m[:5] for m in members}):
        field = v.source(code)[1]
        name = a.ATTR.get(code, (None,))[0]
        fields = [field] + ([name] if name else [])
        if name:
            d = nw.fetch(folder, a.urls[code], dict(f="json"))
            extras = [x["name"] for x in d["fields"] if "mail" in x["name"].lower()]
            print(code, extras)
            fields += extras
        for m in [m for m in members if m.startswith(code + "-")]:
            d = nw.fetch(
                folder,
                a.urls[code] + "/query",
                dict(
                    where="1=1",
                    orderByFields="OBJECTID",
                    resultOffset=int(m[6:]),
                    resultRecordCount=1,
                    outFields=",".join(fields),
                    outSR=5070,
                    returnM="false",
                    returnZ="false",
                    geometryPrecision=2,
                    f="geojson",
                ),
            )
            (f,) = d["features"]
            attr = f["properties"]
            assert " ".join(str(attr[field]).split()) == feature(m)["lot"], m
            g = sh.make_valid(sh.geometry.shape(f["geometry"]))
            save(folder / m, g.wkb_hex)
            records[m] = [norm(attr.get(k)) for k in fields[1:]]
            complete[m] = bool(
                name
                and (
                    all(
                        norm(attr.get(field))
                        for field in [
                            "mail_address_line_1",
                            "mail_address_city_name",
                            "mail_address_state_code",
                            "mail_address_full_zip_code",
                        ]
                    )
                    if code == "41039"
                    else norm(attr.get("MAILING_AD"))
                )
            )
            print(m, g.area, flush=True)
    proof = {}
    for k, r in pending.items():
        keys = [records[m] for m in r["members"]]
        match = bool(keys[0] and keys[0][0] and all(t[0] == keys[0][0] for t in keys))
        assert len(keys) == 1 or match
        present = all(complete[m] for m in r["members"])
        proof[k] = dict(
            common_record=match,
            mail_present=present,
            full_tuple_match=bool(match and present and all(t == keys[0] for t in keys)),
            irs_exact=keys[0][0] in names if match else None,
        )
    save(OUT / "groups.json", proof)


DTM = dog.dog.o.DTM.replace("/Lidar/", "/lidar/")


def oregon_mask():
    with patch.object(a, "W", W):
        a.sma()


def geos():
    a.W = W
    trees = a.masks()
    kept = {}
    for m in {m for r in pending.values() for m in r["members"]}:
        g = sh.from_wkb(read(W / "or" / m))
        kept[m] = sp.clip_lot(
            g,
            {
                n: (
                    u.clipped(t, g.buffer(10).envelope)[0],
                    feature(m)["layers"][n]["width_m"],
                    feature(m)["layers"][n]["depth_m"],
                )
                for n, t in trees.items()
            },
        )
    geo = {}
    for k, r in pending.items():
        h = transform(edge.ll, sh.union_all([kept[m] for m in r["members"]]))
        assert gate.site_fit(h) == r["fit"], k
        geo[k] = h.wkb_hex
    save(W / "geo", geo)


def projects():
    u.W = W / "or"
    for key, hexg in read(W / "geo").items():
        dest = u.W / (key + ".cat")
        if dest.exists():
            continue
        g = sh.from_wkb(hexg)
        d = u.fetch(
            "dtm",
            DTM + "/query",
            geometry=",".join(map(str, g.bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
            outSR=4326,
            returnGeometry="true",
            outFields="*",
            where="1=1",
            f="json",
        )
        save(dest, d)
        print(key, [f["attributes"].get("Name") for f in d["features"]], flush=True)


def native():
    nw.guard = u.guard
    geo = read(W / "geo")
    rows = {
        k: {**r, "geometry": sh.geometry.mapping(sh.from_wkb(geo[k])), "status": "qualified"}
        for k, r in sorted(pending.items(), key=lambda kv: (-kv[1]["rank_m"], kv[0]))
        if "limit" in r["status"]
    }
    save(W / "selected90", [("OR", k) for k in rows])
    save(W / "WY.queue", {})
    save(W / "OR.queue", rows)
    with patch.multiple(p, W=W, OUT=W), patch.object(p.prev, "structures", lambda st: None):
        p.measure()


CA = {"06049": "Modoc", "06035": "Lassen"}
URL = wec.SOURCES["Modoc"][0]


def parcels():
    u.W = W / "parcels"
    u.URL = dict.fromkeys(CA, URL)
    fetch = u.fetch

    def county(k, url, **params):
        if "where" in params:
            params["where"] = f"UPPER(COUNTYNAME)='{CA[k].upper()}'"
        return fetch(k, url, **params)

    with patch.object(u, "fetch", county):
        for k in CA:
            u.meta(k)
            u.pages(k)


def ca_sma():
    a.W = W
    with patch.multiple(a, urls=dict.fromkeys(CA, URL), codes=CA):
        # Keep the Oregon index available for repeat runs
        with patch.object(a, "save", lambda dest, d: save(dest.with_name("CA.sma"), d)):
            a.sma()


def identify():
    u.W = W / "or"
    for m in sorted({m for r in pending.values() for m in r["members"]}):
        dest = u.W / (m + ".id")
        if dest.exists():
            continue
        g = transform(edge.ll, sh.from_wkb(read(u.W / m)))
        pt = g.representative_point()
        x, y = c.Transformer.from_crs(4326, 6557, always_xy=True).transform(pt.x, pt.y)
        d = u.fetch(
            "dtm",
            DTM + "/identify",
            geometry=f"{x},{y}",
            geometryType="esriGeometryPoint",
            sr=6557,
            pixelSize="3,3",
            returnCatalogItems="true",
            returnGeometry="false",
        )
        ids = [f["attributes"]["Name"] for f in (d.get("catalogItems") or {}).get("features", [])]
        print(m, d["value"], ids, d.get("catalogItemVisibilities"), flush=True)
        save(dest, dict(projects=ids, visibility=d.get("catalogItemVisibilities"), height_ft=d["value"]))


def coverage():
    dog.D = W / "dog"
    dog.D.mkdir(exist_ok=True)
    geos = read(W / "geo")
    with patch.object(dog.dog, "W", dog.D), patch.object(dog.dog.e, "get", dog.get):
        for k, r in sorted(
            pending.items(), key=lambda kv: ("limit" in kv[1]["status"], -kv[1]["rank_m"], kv[0])
        ):
            dest = W / "or" / (k + ".coverage")
            if dest.exists():
                continue
            _, lot, _ = nw.a.route.project(nw.n.row(k, sh.from_wkb(geos[k])))
            x, y, X, Y = [
                int(fn(v / 3)) * 3
                for fn, v in zip([math.floor, math.floor, math.ceil, math.ceil], lot.buffer(15).bounds)
            ]
            t = dog.dog.rio.transform.from_origin(x, Y, 3, 3)
            need = nw.a.geometry_mask([lot.buffer(5)], ((Y - y) // 3, (X - x) // 3), t, invert=True)
            missing = 0
            exports = {}
            for i in range(x // 1200 * 1200, X, 1200):
                for j in range(y // 1200 * 1200, Y, 1200):
                    l, bottom, right, top = max(i, x), max(j, y), min(i + 1200, X), min(j + 1200, Y)
                    sel = need[(Y - top) // 3 : (Y - bottom) // 3, (l - x) // 3 : (right - x) // 3]
                    if not sel.any():
                        continue
                    name = f"dog{i}_{j}"
                    z, _ = dog.dog.export(
                        name, dict(epsg=32610, bounds=[i - 9, j - 9, i + 1209, j + 1209])
                    )
                    tile = z[
                        (j + 1209 - top) // 3 : (j + 1209 - bottom) // 3,
                        (l - i + 9) // 3 : (right - i + 9) // 3,
                    ]
                    missing += int((sel & ~np.isfinite(tile)).sum())
                    exports[name] = hashlib.sha256((dog.D / name).read_bytes()).hexdigest()
            save(dest, dict(required=int(need.sum()), missing=missing, exports=exports))
            print(k, int(need.sum()), missing, flush=True)


def downloads():
    u.W = W / "or"
    for m in sorted({m for r in pending.values() for m in r["members"]}):
        dest = u.W / (m + ".dl")
        if dest.exists():
            continue
        pt = transform(edge.ll, sh.from_wkb(read(u.W / m))).representative_point()
        d = u.fetch(
            "dtm",
            dog.dog.o.DL.replace("/Lidar/", "/lidar/") + "/0/query",
            geometry=f"{pt.x},{pt.y}",
            geometryType="esriGeometryPoint",
            inSR=4326,
            returnGeometry="false",
            outFields="*",
        )
        save(dest, d)
        print(m, str(d)[:100], flush=True)


def ca_masks():
    import fiona, pyogrio

    u.W = W / "mask"
    path = u.CACHE / "truckee/CA.zip"
    m, _, gg, cols = pyogrio.raw.read(
        f"/vsizip/{path}/PADUS4_0_StateCA.gdb",
        layer="PADUS4_0Fee_State_CA",
        columns=["Own_Type", "Mang_Name"],
        bbox=tuple(sh.total_bounds([area for k, _, _, area in u.counties() if k in CA])),
    )
    attrs = dict(zip(m["fields"], cols))
    fee = sh.from_wkb(gg)
    trust = np.isin(attrs["Mang_Name"], ["SLB", "SDOL"])
    public = [
        transform(edge.xy, sh.from_wkb((u.W / f"public{i}").read_bytes()))
        for i in read(u.W / "CA.sma")["objectIds"]
    ]
    with fiona.open("zip://" + str(u.CACHE / "tl_2025_us_aiannh.zip")) as src:
        tribal = [
            transform(edge.xy, sh.geometry.shape(f.geometry))
            for f in src.filter(bbox=(-123, 39, -119, 43))
        ]
    return dict(
        fee=u.index(fee[(attrs["Own_Type"] != "PVT") & ~trust]),
        trust=u.index(fee[trust]),
        sma=u.index(public),
        tribal=u.index(tribal),
    )


def unions():
    with patch.multiple(a, W=W, codes=CA, urls=dict.fromkeys(CA, URL), masks=ca_masks):
        a.dissolve()
        a.unions()
    save(OUT / "coverage.json", {k: read(W / (k + ".info")) for k in CA})


def references():
    nw.guard = u.guard
    folder = W / "or"
    geo = read(W / "geo")
    for code in sorted(set(k[:5] for k in pending)):
        g = sh.union_all([sh.from_wkb(h) for k, h in geo.items() if k.startswith(code)])
        box = g.buffer(0.25).bounds
        d = nw.fetch(
            folder,
            nw.TNM,
            dict(
                bbox=",".join(map(str, box)), datasets="Digital Elevation Model (DEM) 1 meter", max=500
            ),
        )
        assert d["total"] == len(d["items"])
        groups = Counter(f["downloadURL"].split("/")[-3] for f in d["items"])
        print(code, groups, flush=True)
        save(folder / (code + ".refs"), dict(bounds=box, projects=groups))


def triage():
    u.URL = dict.fromkeys(CA, URL)
    scope = sh.union_all([g for k, _, _, g in u.counties() if k in CA])
    rows = {}
    us = gate.us
    with patch.object(us.sl, "fetch", lambda name, url: (us.sl.CACHE / name).read_text()):
        for k, q in p.prev.keys(scope):
            pt = transform(edge.ll, q.centroid)
            fit = gate.site_fit(pt)
            outer = us.floor(pt.y, pt.x, 70)
            ids = [t["ghcn_id"] for t in outer["stations"]]
            assert all(s.startswith("USS") for s in ids)
            assert set(x["ghcn"] for x in fit["stations"]) <= set(ids)
            rows[k] = dict(center_n=fit["n"], upper_n=len(ids), possible=ids)
    print(Counter(r["upper_n"] for r in rows.values()), Counter(r["center_n"] for r in rows.values()))
    save(OUT / "windows.json", rows)


def probes():
    u.W = W / "or"
    nw.guard = u.guard

    def identify_at(pt):
        x, y = c.Transformer.from_crs(4326, 6557, always_xy=True).transform(pt.x, pt.y)
        d = u.fetch(
            "dtm",
            DTM + "/identify",
            geometry=f"{x},{y}",
            geometryType="esriGeometryPoint",
            sr=6557,
            pixelSize="3,3",
            returnCatalogItems="true",
            returnGeometry="false",
        )
        return [
            f["attributes"]["Name"]
            for f, vis in zip(
                (d.get("catalogItems") or {}).get("features", []), d.get("catalogItemVisibilities") or []
            )
            if vis
        ]

    for code in sorted(set(k[:5] for k in pending)):
        dest = u.W / (code + ".probes")
        if dest.exists():
            continue
        d = nw.fetch(
            u.W,
            nw.TNM,
            dict(
                bbox=",".join(map(str, read(u.W / (code + ".refs"))["bounds"])),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
            ),
        )
        rows = {}
        for t in d["items"]:
            bounds = t["boundingBox"]
            pt = sh.box(*[bounds[x] for x in ("minX", "minY", "maxX", "maxY")]).centroid
            rows[t["downloadURL"].split("/")[-1]] = identify_at(pt) if pt.y < 46 else []
        save(dest, rows)
        print(code, Counter(v for row in rows.values() for v in row), flush=True)


def visible(m):
    d = read(W / "or" / (m + ".id"))
    return [n for n, v in zip(d["projects"], d["visibility"]) if v]


def windows():
    """Check native COG blocks at independently located TNM tile centers."""
    import requests

    folder = W / "controls"
    folder.mkdir(exist_ok=True)
    u.W = folder
    urls = {}
    projects = {name for r in pending.values() for m in r["members"] for name in visible(m)}
    for file in sorted((W / "or").glob("*.probes")):
        refs = read(file)
        d = u.fetch(
            "source",
            nw.TNM,
            bbox=",".join(map(str, read(file.with_suffix(".refs"))["bounds"])),
            datasets="Digital Elevation Model (DEM) 1 meter",
            max=500,
        )
        for item in d["items"]:
            url = item["downloadURL"]
            name = url.split("/")[-1]
            for project in set(refs[name]) & projects:
                urls[name] = (url, project)
    save(folder / "targets", urls)
    for name, (url, project) in sorted(urls.items(), key=lambda x: ("SouthEast" not in x[0], x[0])):
        target = folder / name
        dest = target.with_suffix(".window")
        if dest.exists():
            continue

        def get(start, size):
            before = u.guard()
            res = requests.get(url, headers={"Range": f"bytes={start}-{start+size-1}"}, timeout=60)
            with (folder / "log").open("a") as log:
                print(json.dumps(dict(bytes=len(res.content), before=before)), file=log)
            assert res.status_code == 206 and len(res.content) == size
            return res.content, int(res.headers["Content-Range"].split("/")[-1])

        data, size = get(0, 65536)
        with target.open("wb") as f:
            f.write(data)
            f.truncate(size)
        rio = dog.dog.rio
        with rio.open(target) as src:
            assert src.is_tiled
            h, w = src.block_shapes[0]
            row, col = src.height // 2 // h, src.width // 2 // w
            print(name, h, w, flush=True)

            def tag(s):
                return int(src.get_tag_item(f"BLOCK_{s}_{col}_{row}", "TIFF", bidx=1) or 0)

            offset, amount = tag("OFFSET"), tag("SIZE")
            win = src.block_window(1, row, col)
            bounds = src.window_bounds(win)
            epsg = src.crs.to_epsg()
        if amount:
            chunk, _ = get(offset, amount)
            with target.open("r+b") as f:
                f.seek(offset)
                f.write(chunk)
            with rio.open(target) as src:
                z = src.read(1, window=win, masked=True)
                valid = int(z.count())
        else:
            valid = 0
        print(name, offset, amount, valid, flush=True)
        save(
            dest,
            dict(
                url=url,
                project=project,
                valid=valid,
                required=int(win.width * win.height),
                bounds=bounds,
                epsg=epsg,
                offset=offset,
                length=amount,
            ),
        )


def compare():
    p.W = W
    import snowrecon_lidar_idwanv as prior
    from rasterio.warp import reproject, Resampling

    rio = dog.dog.rio
    dog.D = W / "controls"
    for file in sorted(dog.D.glob("*.window")):
        d = read(file)
        dest = file.with_suffix(".pair")
        if d["valid"] != d["required"] or dest.exists():
            continue
        x, y, X, Y = [
            int(fn(v / 3)) * 3
            for fn, v in zip(
                [math.ceil, math.ceil, math.floor, math.floor], sh.box(*d["bounds"]).buffer(-6).bounds
            )
        ]
        with patch.object(dog.dog, "W", dog.D), patch.object(dog.dog.e, "get", dog.get):
            alt, t = dog.dog.export(file.stem + ".dtm", dict(epsg=32610, bounds=[x, y, X, Y]))
        with rio.open(file.with_suffix(".tif")) as src:
            win = src.window(*d["bounds"]).round_offsets().round_lengths()
            data = src.read(1, window=win, masked=True)
            assert data.count() == data.size
            native = np.full_like(alt, np.nan)
            reproject(
                data.data,
                native,
                src_transform=src.window_transform(win),
                src_crs=src.crs,
                dst_transform=t,
                dst_crs=32610,
                resampling=Resampling.bilinear,
                dst_nodata=np.nan,
            )
        if not np.isfinite(alt).all() or (alt == 0).any():
            save(
                dest,
                dict(
                    rejected="incomplete DOGAMI", missing=int(((~np.isfinite(alt)) | (alt == 0)).sum())
                ),
            )
            continue
        assert np.isfinite(native).all()
        datum = float(min(native.min(), alt.min()))
        ll = c.Transformer.from_crs(32610, 4326, always_xy=True).transform
        job = nw.n.row(file.stem, transform(ll, sh.box(x + 12, y + 12, X - 12, Y - 12)))
        job.update(
            floor_m=datum,
            road_m=p.road_lines(sh.geometry.shape(job["geometry"])).distance(
                sh.box(x + 12, y + 12, X - 12, Y - 12)
            ),
        )

        def metrics(z):
            v = prior.measure(job, z.astype(float), t)
            return {k: v[k] for k in ("vert_above_floor_m", "return_m", "steep_max_run_m")}

        ref, value = map(metrics, [native, alt])
        result = dict(
            id=file.stem, lower_datum_m=datum, native=ref, dogami=value, **dog.dog.e.compare(ref, value)
        )
        print(result, flush=True)
        save(dest, result)


def controls():
    out = defaultdict(list)
    for path in sorted((W / "controls").glob("*.window")):
        r = read(path)
        pair = path.with_suffix(".pair")
        if pair.exists():
            check = read(path.with_suffix(".check"))
            assert check["visible"] == [r["project"]]
            r["center"] = check
            if check["value"] == "NoData":
                r["rejected"] = "DOGAMI NoData"
            else:
                r["comparison"] = read(pair)
        out[r.pop("project")].append(r)
    assert len(read(W / "controls/targets")) == sum(map(len, out.values()))
    return out


def accepted(rows):
    pairs = [r["comparison"] for r in rows if "comparison" in r]
    return all(
        "native" in r and dog.dog.e.compare(r["native"], r["dogami"])["accepted"] for r in pairs
    ) and dog.dog.e.accepted(pairs)


def seams():
    u.W = W / "or"
    d = np.load(W / "diag.npz")
    yy, xx = np.where((d["z"] <= 0) & d["need"])
    tr = c.Transformer.from_crs(32610, 6557, always_xy=True).transform

    def inspect(x, y):
        l, b = tr(x, y)
        row = u.fetch(
            "dtm",
            DTM + "/identify",
            geometry=f"{l},{b}",
            geometryType="esriGeometryPoint",
            sr=6557,
            pixelSize="3,3",
            returnCatalogItems="true",
            returnGeometry="false",
        )
        r = dict(
            value=row["value"],
            visible=[
                f["attributes"]["Name"]
                for f, v in zip(
                    (row.get("catalogItems") or {}).get("features", []),
                    row.get("catalogItemVisibilities") or [],
                )
                if v
            ],
        )
        print(r, flush=True)
        return r

    results = {}
    for i in [0, len(xx) // 2, len(xx) - 1]:
        x, y = xx[i] + int(d["x"]) + 0.5, int(d["Y"]) - yy[i] - 0.5
        results[str(i)] = [inspect(x + dx, y) for dx in [-35, 0, 35]]
    save(W / "seams", results)
    for file in sorted((W / "controls").glob("*.pair")):
        g = sh.box(*read(file.with_suffix(".window"))["bounds"])
        save(file.with_suffix(".check"), inspect(g.centroid.x, g.centroid.y))


def audit():
    from rasterio.warp import reproject, Resampling

    rio = dog.dog.rio
    geo = read(W / "geo")
    for k in pending:
        src = W / "or" / (k + ".coverage")
        dest = src.with_suffix(".cells")
        if not src.exists() or dest.exists():
            continue
        g = sh.from_wkb(geo[k])
        epsg, lot, _ = nw.a.route.project(nw.n.row(k, g))
        x, y, X, Y = [
            int(fn(v))
            for fn, v in zip([math.floor, math.floor, math.ceil, math.ceil], lot.buffer(6).bounds)
        ]
        t = rio.transform.from_origin(x, Y, 1, 1)
        z = np.full((Y - y, X - x), np.nan, "float32")
        for name, sha in read(src)["exports"].items():
            f = W / "dog" / name
            assert hashlib.sha256(f.read_bytes()).hexdigest() == sha
            i, j = map(int, name[3:].split("_"))
            l, bot, right, top = max(i, x), max(j, y), min(i + 1200, X), min(j + 1200, Y)
            with rio.open(f) as ds:
                assert ds.res == (3, 3) and ds.crs.to_epsg() == 6557
                reproject(
                    ds.read(1, masked=True).filled(np.nan),
                    z[Y - top : Y - bot, l - x : right - x],
                    src_transform=ds.transform,
                    src_crs=ds.crs,
                    dst_transform=rio.transform.from_origin(l, top, 1, 1),
                    dst_crs=epsg,
                    src_nodata=np.nan,
                    dst_nodata=np.nan,
                    resampling=Resampling.nearest,
                )
        need = nw.a.geometry_mask([lot.buffer(5)], z.shape, t, invert=True)
        missing = int((need & (~np.isfinite(z) | (z <= 0))).sum())
        if k == "41039-2345000000500":
            np.savez(W / "diag", z=z, need=need, x=x, Y=Y)
        save(dest, dict(required=int(need.sum()), missing=missing))
        print(k, int(need.sum()), missing, flush=True)


def citations():
    from snowrecon_inholdings70 import n

    src = Path("docs/snowrecon_us/warners-east-cascades/index.json")
    rows = {r["snowrecon_id"]: r for r in read(src)["rows"] if r["county"] == "Modoc"}
    access = n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [("audit", [[k, None, None, r["geometry"]] for k, r in rows.items()])],
    )
    cited = {}
    for k, r in rows.items():
        rec = dict(deck_rank=r["deck_rank"], source=str(src), getting_there_km=n.travel(access, k))
        for i in [61, 63, 64, 66]:
            path = Path(f"data/snowrecon_us_rank{i}/sites.json")
            evidence = read(path).get(k)
            if evidence:
                rec.update(
                    rank=evidence["rank"],
                    earlier=str(path),
                    outcome=evidence["outcome"],
                    n=evidence["fit"]["n"],
                )
        path = Path("docs/snowrecon_us/west67") / (k + ".json")
        if path.exists():
            evidence = read(path)
            assert evidence["fit"]["floor_m"] is None
            rec.update(
                rank=evidence["rank"], earlier=str(path), outcome="no_R0_floor", n=evidence["fit"]["n"]
            )
        cited[k] = rec
    assert set(cited) == {
        r["id"]
        for r in read(a.OUT / "citations.json")["warners-east-cascades"]
        if r["county"] == "Modoc"
    }
    return cited


def publish():
    assert json.loads((W / "cal").read_text().splitlines()[-1]) == read(Path("data/s2p90/control.json"))
    inventory = read(a.OUT / "operating.json")
    path = next((Path.home() / ".cache/snowrecon/openskimap").glob("78b31b*.geojson"))
    assert hashlib.sha256(path.read_bytes()).hexdigest() == inventory["sha256"]
    for f in read(path)["features"]:
        props = f["properties"]
        if props.get("name") == "Warner Canyon Ski Area":
            inventory["areas"][props["name"]] = dict(
                status=props["status"], geometry=f["geometry"]["type"]
            )
    assert len(inventory["areas"]) == 8 and all(
        x["status"] == "operating" for x in inventory["areas"].values()
    )
    save(OUT / "operating.json", inventory)
    ctrl = controls()
    save(
        OUT / "controls.json",
        dict(
            projects=ctrl,
            seams=read(W / "seams"),
            search={f.stem: read(f) for f in (W / "or").glob("*.refs")},
            dtm=DTM,
            tnm=nw.TNM,
        ),
    )
    native = read(W / "OR-terrain.json")
    groups = read(OUT / "groups.json")
    layouts = {}
    for k, r in sorted(
        pending.items(),
        key=lambda kv: ("limit" in kv[1]["status"], -kv[1]["rank_m"], len(kv[1]["lots"]), kv[0]),
    ):
        (project,) = {name for m in r["members"] for name in visible(m)}
        cells = read(W / "or" / (k + ".cells"))
        assert cells["missing"] or not accepted(ctrl[project])
        dist = min(feature(m)["operating"]["distance_m"] for m in r["members"])
        assert dist > 5
        usgs = dict(source="#647 TNM", products=0)
        if k in native:
            t = native[k]
            assert t["measurement"]["required"] == t["measurement"]["missing"] == cells["required"]
            usgs = dict(
                tiles=t["tiles"], missing=t["measurement"]["missing"], required=cells["required"]
            )
        layouts[k] = dict(
            **{key: v for key, v in r.items() if key != "status"},
            county=a.codes[k[:5]],
            status="pending_lidar_final",
            checked="2027-01-01",
            usgs=usgs,
            project=project,
            download_tiles=sorted(
                {
                    f["attributes"]["Tile_ID"]
                    for m in r["members"]
                    for f in read(W / "or" / (m + ".dl"))["features"]
                }
            ),
            catalog=[
                f["attributes"]["Name"]
                for f in read(W / "or" / (k + ".cat"))["features"]
                if f["attributes"]["Category"] == 1
            ],
            project_samples=[read(W / "or" / (m + ".id")) for m in r["members"]],
            dogami=cells,
            exports=read(W / "or" / (k + ".coverage"))["exports"],
            controls_pass=accepted(ctrl[project]),
            reason=(
                "NoData within buffered footprint"
                if cells["missing"]
                else "fewer than two valid project controls"
            ),
            operating_gap_m=dist,
            verification=groups[k],
        )
    save(OUT / "layouts.json", layouts)
    windows = read(OUT / "windows.json")
    assert max(r["upper_n"] for r in windows.values()) < 5
    blocked = read(a.DOC / "summary.json")["excluded"]
    for r in blocked:
        r["getting_there_km"] = next(
            f["getting_there_km"] for f in ORE[r["id"][:5]]["info"].values() if f["lot"] == r["id"][6:]
        )
    save(
        DOC / "summary.json",
        dict(
            layouts=[
                dict(
                    id=k,
                    **{
                        field: r[field]
                        for field in [
                            "county",
                            "getting_there_km",
                            "fit",
                            "rule10",
                            "operating_gap_m",
                            "dogami",
                            "project",
                            "reason",
                            "built_on",
                            "high_value",
                            "controls_pass",
                            "classification",
                            "status",
                        ]
                    },
                )
                for k, r in layouts.items()
            ],
            excluded=blocked,
            windows=Counter(r["upper_n"] for r in windows.values()),
            coverage=read(OUT / "coverage.json"),
            citations=citations(),
            status=dict(
                Steens="no_R0_floor (2 stations; #587/#623), not run",
                Alaska="closed: no 1 m (Kenai 0 hits) + AWDB blocked, not run",
                Absaroka="ownership_unverified (manual list)",
                Carbon="manual recorded-instrument item",
            ),
        ),
    )
    with patch.multiple(a, W=W, OUT=OUT):
        a.meter()


if __name__ == "__main__":
    for sub in ["or", "parcels", "mask", "native"]:
        (W / sub).mkdir(exist_ok=True, parents=True)
    stages = [
        refresh,
        oregon_mask,
        geos,
        projects,
        native,
        identify,
        downloads,
        references,
        probes,
        windows,
        compare,
        coverage,
        audit,
        seams,
        parcels,
        ca_sma,
        unions,
        triage,
        publish,
    ]
    for stage in sys.argv[1:]:
        next(fn for fn in stages if fn.__name__ == stage)()
