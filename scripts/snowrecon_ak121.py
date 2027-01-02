"""Recheck the 180496 site before the bounded TNM metadata follow-up."""

from pathlib import Path
from unittest.mock import patch
import re
import snowrecon_pilot120 as p
from snowrecon_pilot120 import q, read, save, sh, a

BASE = p.D
D = BASE.parent / "snowrecon_us_ak121"
W = Path("/tmp/sra121-UsaA")
ROOT = "18049628101010000"


def run(fn):
    D.mkdir(exist_ok=True)
    with patch.object(p, "D", D), patch.object(p, "W", W):
        if not W.exists():
            p.stage("start")
        fn()


def query(tag, **params):
    d = p.get(
        tag, q.c.url, dict(f="geojson", outSR=4326, geometryPrecision=9, **params)
    )
    assert not d.get("exceededTransferLimit") and not d.get("properties", {}).get(
        "exceededTransferLimit"
    )
    return d["features"]


def montana():
    old = read(BASE / "dd.json")["lots"]
    g = read(BASE / "outlines.json")
    bounds = sh.union_all([sh.geometry.shape(g[i]) for i in old]).envelope.buffer(
        0.0002
    )
    fields = "PARCELID,OwnerName,OwnerAddress1,OwnerAddress2,OwnerAddress3,OwnerCity,OwnerState,OwnerZipCode,PropType,Subdivision,TotalValue,TotalBuildingValue"
    refs = {i for row in q.field.controls()[:2] for i in row["lots"]}
    controls = query(
        "MT control",
        outFields=fields,
        where="PARCELID IN (" + ",".join(map(repr, sorted(refs))) + ")",
    )

    def identity(f):
        return q.r.idaho.identity("MT", f["properties"])

    assert len(controls) == len(refs)
    matches = [identity(f) for f in controls]
    features = query(
        "MT ring",
        outFields=fields,
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, bounds.bounds)),
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
    )
    rows = {f["properties"]["PARCELID"]: f for f in features}
    assert len(rows) == len(features)
    shapes = {i: q.c.geometry(f) for i, f in rows.items()}
    names = q.r.idaho.old.operating()
    operating = [
        s
        for _, s in q.r.idaho.maps()
        if not s.is_empty and all(abs(x) < 1e8 for x in s.bounds)
    ]
    result = {}
    for i in old:
        z = rows[i]["properties"]
        name, address = identity(rows[i])
        geom = shapes[i]
        checks = dict(
            known_operator=name in names,
            reference_name=bool(name and any(n == name for n, _ in matches)),
            reference_mail=bool(
                address and any(addr == address for _, addr in matches)
            ),
            inside=any(t.intersects(geom) for t in operating),
            nearest_m=min(t.distance(geom) for t in operating),
            subdivision=bool(z["Subdivision"]),
            built=z["PropType"] == "Improved Property"
            or (z["TotalBuildingValue"] or 0) > 0,
            high_value=(z["TotalValue"] or 0) >= 1000000
            or (z["TotalBuildingValue"] or 0) >= 500000,
            affiliation="unresolved",
        )
        assert not any(
            checks[k]
            for k in [
                "known_operator",
                "reference_name",
                "reference_mail",
                "inside",
                "subdivision",
            ]
        )
        result[i] = dict(rule10=checks, neighbors={})

    def group(i):
        z = rows[i]["properties"]
        return (
            q.c.comparable(z["OwnerName"])
            if z["PropType"] in ("Improved Property", "Vacant Land")
            else None
        )

    for i, r in result.items():
        for j, t in shapes.items():
            if i == j or shapes[i].distance(t) > 5:
                continue
            hit = q.c.contact(shapes[i], t)
            r["neighbors"][j] = dict(
                **hit, same=bool(group(i) and group(i) == group(j))
            )
        r["added"] = sorted(r["neighbors"].keys() - old[i]["neighbours"].keys())
        r["missing"] = sorted(old[i]["neighbours"].keys() - r["neighbors"].keys())
        print(i, len(r["neighbors"]), r["added"], r["missing"], r["rule10"], flush=True)
    save(D / "ring.json", result)
    assert all(group(i) == group(ROOT) and group(i) for i in old)
    save(W / "shapes", {i: shapes[i].wkb_hex for i in old})


def blocks():
    links = read(p.US / "corners104/neighbours.json")[ROOT]
    current = read(D / "ring.json")
    for i, v in current.items():
        assert not v["missing"] and not v["added"]
        for j, e in v["neighbors"].items():
            assert (e["connected"] and e["same"]) == (
                links[i][j]["reason"] == "same group"
            )
    graph = {
        i: {j for j, e in edges.items() if e["reason"] == "same group"}
        for i, edges in links.items()
    }
    source = read(p.US / "corners104/layouts.json")
    sets = {frozenset([ROOT])}
    for _ in range(2):
        sets |= {s | {j} for s in sets for i in s for j in graph[i]}
    keys = sorted("+".join(sorted(s)) for s in sets)
    assert set(keys) == {k for k in source if ROOT in k}
    prior = read(BASE / "finds.json")
    table = {}
    for k in keys:
        if k in prior and prior[k]["status"] == "floor_sensitive":
            table[k] = dict(
                status="floor_sensitive",
                route_lots=prior[k]["route_lots"],
                fit=prior[k]["fit"],
                sensitivity=dict(fit=source[k]["fit"]),
            )
        else:
            assert source[k]["fit"]["n"] == 5
            table[k] = dict(status="floor_near_miss", fit=source[k]["fit"])
    save(D / "blocks.json", table)


def compare():
    site = sh.union_all([sh.from_wkb(g) for g in read(W / "shapes").values()])
    fields = "PARCELID," + ",".join(" ".join(q.r.idaho.SOURCE["MT"][1:]).split())
    rows = query(
        "MT comparison",
        outFields=fields,
        where="PARCELID IN (" + ",".join(map(repr, read(W / "shapes"))) + ")",
    )

    def token(f):
        return q.r.idaho.identity("MT", f["properties"])

    local = list(map(token, rows))
    out = []
    for _, t in q.r.idaho.maps():
        if t.distance(site) > 20000:
            continue
        assert t.geom_type == "Point"
        g = a.transform(q.edge.ll, t)
        hit = query(
            "MT operating point",
            outFields=fields,
            geometryType="esriGeometryPoint",
            geometry=f"{g.x},{g.y}",
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
        )
        pairs = list(map(token, hit))
        out.append(
            dict(
                distance_m=t.distance(site),
                geometry=t.geom_type,
                parcels=len(hit),
                complete=sum(all(x) for x in pairs),
                name_hit=any(n and n == m for n, _ in local for m, _ in pairs),
                mail_hit=any(addr and addr == b for _, addr in local for _, b in pairs),
                extent="unknown",
            )
        )
    save(D / "operating.json", out)


def replay():
    shapes = {i: sh.from_wkb(g) for i, g in read(W / "shapes").items()}
    out = {}
    for k, v in read(BASE / "finds.json").items():
        if ROOT not in k:
            continue
        assert all(
            max(c["depth_m"], c["width_m"]) <= 5
            for lot in v["boundary"].values()
            for c in lot.values()
        )
        geom = a.transform(q.edge.ll, sh.union_all([shapes[i] for i in v["lots"]]))
        trial = v["sensitivity"]
        r = dict(fit=trial["fit"], urls=v["urls"])
        p.measure("triple" + str(len(out)), geom, r)
        assert r["stops"] == trial["stops"]
        for key in ["identity", "exposure"]:
            assert r[key] == v[key], key
        assert all(
            trial["measurement"][key] == value
            for key, value in r["measurement"].items()
            if key != "status"
        )
        out[k] = dict(
            fit=v["fit"],
            route_lots=v["route_lots"],
            identity=r["identity"],
            sensitivity=dict(
                fit=r["replay_fit"],
                stops=r["stops"],
                vertical_m=r["measurement"]["vertical_m"],
                days=r["measurement"]["days"],
            ),
            exposure=r["exposure"],
            metrics={
                key: r["measurement"][key]
                for key in [
                    "return_m",
                    "cat_clear",
                    "return_line_clear",
                    "steep_max_run_m",
                    "pct_35p",
                ]
            },
            travel=v["travel"],
            status="floor_sensitive",
            discretion=False,
            affiliation="unresolved",
            lead=False,
        )
        save(D / "replay.json", out)
    assert len(out) == 2
    p.stage("MT complete")


def windows():
    sites = read(BASE.parent / "snowrecon_us_ak64/floors.json")["sites"]
    for area in ("matsu", "anchorage"):
        fits = [v for k, v in sites.items() if k.split("-")[1] == area.upper()]
        assert len(fits) == 2
        x, y = zip(*(v["centroid"] for v in fits))
        yield area, [min(x), min(y), max(x), max(y)], fits


def catalog():
    from concurrent.futures import ThreadPoolExecutor

    assert len(read(D / "replay.json")) == 2
    prior = read(BASE / "kenai.json")
    save(
        D / "kenai.json",
        {
            k: {
                t: v.get(t)
                for t in [
                    "url",
                    "processed",
                    "supported",
                    "sampled",
                    "valid",
                    "native_products",
                    "native_comparisons",
                    "aligned_comparisons",
                    "max_error_m",
                    "reason",
                    "solver_run",
                    "status",
                    "gate",
                ]
            }
            for k, v in prior.items()
        },
    )

    def fetch(job):
        area, box, label, dataset = job
        path = W / (area + label)
        if path.exists():
            return
        for limit in [100, 500, 50]:
            try:
                z = p.get(
                    area + " " + label,
                    a.rt.TNM,
                    dict(
                        bbox=",".join(map(str, box)),
                        datasets=dataset,
                        max=limit,
                        outputFormat="JSON",
                    ),
                )
                assert not z.get("errors") and len(z["items"]) == z["total"]
                save(path, z["items"])
                print(area, label, z["total"], flush=True)
                return
            except OSError as e:
                if str(e) not in ["HTTP 502", "HTTP 503", "HTTP 504"] or limit == 50:
                    raise

    with ThreadPoolExecutor(4) as pool:
        list(
            pool.map(
                fetch,
                [
                    (area, box, label, dataset)
                    for area, box, _ in windows()
                    for label, dataset in [
                        ("LPC", "Lidar Point Cloud (LPC)"),
                        ("DEM", "Digital Elevation Model (DEM) 1 meter"),
                    ]
                ],
            )
        )


def metadata(area):
    import xml.etree.ElementTree as et
    from urllib.parse import urlparse, parse_qs

    link = read(W / (area + "LPC"))[0]["vendorMetaUrl"]
    prefix = parse_qs(urlparse(link).query)["prefix"][0]
    data = p.get(
        area + " metadata index",
        "https://prd-tnm.s3.amazonaws.com/",
        {"list-type": 2, "prefix": prefix},
        binary=True,
    )
    keys = [v.text for v in et.fromstring(data).findall(".//{*}Key")]
    print(len(keys), keys[:10], flush=True)
    save(W / (area + "keys"), keys)


def noaa():
    url = "https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/dem/AK_Anchorage_DEM_2015_8431/"
    for name, file, cap in [
        ("noaa", "ak2015_anchorage_dem_m8431_met.xml", 2**20),
        ("index", "stac/noaa_items_m8431.ndjson", 32 * 2**20),
    ]:
        (W / name).write_bytes(
            p.get("Anchorage NOAA metadata", url + file, binary=True, cap=cap)
        )


def sources():
    for area, lpc, dtm in [
        ("matsu", "Classified_Point", "Hydroflattened_Digital"),
        ("anchorage", "Classified_LAS", "MOA_DTM"),
    ]:
        for label, part in [("las", lpc), ("dtm", dtm)]:
            (key,) = [k for k in read(W / (area + "keys")) if part in k]
            url = "https://prd-tnm.s3.amazonaws.com/" + key
            (W / (area + label)).write_bytes(
                p.get(area + " " + label + " XML", url, binary=True)
            )


def get_tile(tile, resume=False):
    import hashlib, subprocess, json
    import snowrecon_jeff_lpc as j

    path = W / "local.laz"
    assert path.exists() == resume
    n = tile["sizeInBytes"]
    assert 0 < n < 100 * 2**20
    url = tile["downloadURL"]
    p.guard()
    with path.open("ab" if resume else "xb") as f:
        for start in range(f.tell(), n, 8 * 2**20):
            end = min(start + 8 * 2**20, n)
            _, body = p.get(
                "Anchorage LAZ",
                url,
                headers={
                    "Range": f"bytes={start}-{end-1}",
                    "Accept-Encoding": "identity",
                },
                cap=end - start,
                expected=f"bytes {start}-{end-1}/{n}",
            )
            f.write(body)
    assert path.stat().st_size == n
    meta = json.loads(subprocess.check_output([j.PDAL, "info", "--metadata", path]))[
        "metadata"
    ]
    save(
        W / "local.meta",
        dict(
            url=url,
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            count=meta["count"],
            srs=meta["srs"]["proj4"],
            units=meta["srs"]["units"],
        ),
    )
    print(read(W / "local.meta"), flush=True)


def at_centers():
    for area, _, fits in windows():
        if area != "anchorage":
            continue
        for fit in fits:
            x, y = fit["centroid"]
            hits = []
            for r in read(W / (area + "LPC")):
                b = r["boundingBox"]
                if b["minX"] <= x <= b["maxX"] and b["minY"] <= y <= b["maxY"]:
                    hits.append(r)
            assert len(hits) == 1
            yield hits[0], fit


def list_controls():
    import xml.etree.ElementTree as et

    blob = p.get(
        "MatSu NOAA control index",
        "https://noaa-nos-coastal-lidar-pds.s3.amazonaws.com/",
        {"list-type": 2, "prefix": "dem/AK", "delimiter": "/"},
        binary=True,
    )
    entries = [
        v.text for v in et.fromstring(blob).findall(".//{*}CommonPrefixes/{*}Prefix")
    ]
    print(len(entries), [k for k in entries if "mat" in k.lower() or "2019" in k])
    save(W / "noaaKeys", entries)


def noaa_asset():
    import json

    fits = dict((k, v) for k, _, v in windows())["anchorage"]
    matches = [
        f["assets"]["data"]
        for f in map(json.loads, (W / "index").read_text().splitlines())
        if all(
            sh.geometry.shape(f["geometry"]).contains(sh.Point(*v["centroid"]))
            for v in fits
        )
    ]
    (asset,) = matches
    assert (
        asset["proj:transform"][0] == 3
        and asset["raster:bands"][0]["unit"] == "US survey foot"
    )
    return asset


def summary():
    import hashlib

    out = {}
    for area, box, fits in windows():
        rows = read(W / (area + "LPC"))
        assert len(rows) == 6 and not read(W / (area + "DEM"))
        anchored = area == "anchorage"
        source = {}
        for label, part in zip(
            ["las", "dtm"],
            (
                ["Classified_LAS", "MOA_DTM"]
                if anchored
                else ["Classified_Point", "Hydroflattened_Digital"]
            ),
        ):
            (key,) = [k for k in read(W / (area + "keys")) if part in k]
            source[label] = dict(
                url="https://prd-tnm.s3.amazonaws.com/" + key,
                sha256=hashlib.sha256((W / (area + label)).read_bytes()).hexdigest(),
            )
        text = " ".join(
            (W / (area + tag)).read_text(errors="replace") for tag in ("las", "dtm")
        )
        assert (
            "Class 2 = Bare-earth Ground" if anchored else "Class 2 (ground)"
        ) in text
        data = out[area] = dict(
            bounds=box, fits=fits, tnm_dem=0, source=source, products=[]
        )
        for r in rows:
            assert r["format"] == "LAZ"
            b = r["boundingBox"]
            footprint = sh.box(b["minX"], b["minY"], b["maxX"], b["maxY"])
            centers = [
                v["centroid"]
                for v in fits
                if footprint.covers(sh.Point(*v["centroid"]))
            ]
            data["products"].append(
                dict(
                    id=r["sourceId"],
                    url=r["downloadURL"],
                    bytes_available=r["sizeInBytes"],
                    bounds=b,
                    centers=centers,
                    ground_class=2,
                    nominal_spacing_m=0.7 if anchored else 0.71,
                    supported=None,
                    comparisons=None,
                    aligned=None,
                    max_error_m=None,
                    status="unresolved",
                    solver_run=False,
                )
            )
    save(D / "catalog.json", out)


def samples(fit):
    import numpy as np
    from pyproj import Transformer

    center = Transformer.from_crs(4326, 26906, always_xy=True).transform(
        *fit["centroid"]
    )
    origin = np.floor(np.array(center) / 3) * 3 + 1.5
    return origin + np.array([[3 * i, 3 * j] for j in [-1, 1] for i in range(-3, 4)])


def controls():
    import rasterio as rio
    from pyproj import Transformer

    asset = noaa_asset()
    url = asset["href"]
    n = 65536
    h, blob = p.get(
        "NOAA header",
        url,
        headers={"Range": f"bytes=0-{n-1}", "Accept-Encoding": "identity"},
        cap=n,
    )
    size = int(h["Content-Range"].split("/")[-1])
    target = W / "control.tif"
    p.guard()
    with target.open("wb") as f:
        f.write(blob)
        f.truncate(size)
    ranges = {}
    with rio.open(target) as ds:
        print(ds.crs, ds.block_shapes, ds.units, flush=True)
        tr = Transformer.from_crs(26906, ds.crs, always_xy=True)
        for tile, fit in at_centers():
            for x, y in samples(fit):
                row, col = ds.index(*tr.transform(x, y))
                for dy in [-20, 20]:
                    for dx in [-20, 20]:
                        i, j = (row + dy) // ds.block_shapes[0][0], (
                            col + dx
                        ) // ds.block_shapes[0][1]

                        def tag(key):
                            return int(
                                ds.get_tag_item(f"BLOCK_{key}_{j}_{i}", "TIFF", bidx=1)
                            )

                        ranges[tag("OFFSET")] = tag("SIZE")
    print(ranges, flush=True)
    with target.open("r+b") as f:
        for start, count in ranges.items():
            end = start + count - 1
            _, b = p.get(
                "NOAA control block",
                url,
                headers={
                    "Range": f"bytes={start}-{end}",
                    "Accept-Encoding": "identity",
                },
                cap=count,
                expected=f"bytes {start}-{end}/{size}",
            )
            f.seek(start)
            f.write(b)


def check(fit, source="native.tif"):
    import subprocess, json
    import snowrecon_jeff_lpc as j
    import numpy as np
    import rasterio as rio
    from pyproj import Transformer

    meta = read(W / "local.meta")
    assert (
        "+zone=6 " in meta["srs"]
        and "+vunits=m " in meta["srs"]
        and "+units=m " in meta["srs"]
    )
    centers = samples(fit)
    x, y = centers.min(axis=0) - 11
    X, Y = centers.max(axis=0) + 11
    csv = W / "ground.csv"
    pipeline = [
        str(W / "local.laz"),
        dict(type="filters.expression", expression="Classification == 2"),
        dict(type="filters.crop", bounds=f"([{x},{X}],[{y},{Y}])"),
        dict(
            type="writers.text",
            filename=str(csv),
            order="X,Y,Z,Classification",
            keep_unspecified=False,
            precision=6,
        ),
    ]
    p.guard()
    subprocess.run(
        [j.PDAL, "pipeline", "--stdin"], input=json.dumps(pipeline).encode(), check=True
    )
    pts = np.loadtxt(csv, delimiter=",", skiprows=1).reshape(-1, 4)
    assert np.all(pts[:, 3] == 2)
    _, counts = j.idw(pts, centers)
    offsets = np.array(
        [(i, k) for i in range(-10, 11) for k in range(-10, 11) if i or k]
    )
    errors = []
    aligned = []
    paired = []
    with rio.open(W / source) as ds:
        scale = 1
        if source == "control.tif":
            assert ds.units[0] == "US survey foot" and ds.transform.a == 3
            scale = 1200 / 3937
        else:
            assert ds.crs.to_epsg() == 26906 and ds.transform.a == 1
        tr = Transformer.from_crs(26906, ds.crs, always_xy=True)
        for center in centers:
            xy = center + offsets
            z, _ = j.idw(pts, xy)
            u, v = ~ds.transform * tr.transform(*xy.T)
            col, row = np.floor(u).astype(int), np.floor(v).astype(int)
            win = rio.windows.Window(
                col.min(), row.min(), np.ptp(col) + 1, np.ptp(row) + 1
            )
            dem = (
                ds.read(1, window=win, masked=True)
                .astype(float)
                .filled(np.nan)[row - row.min(), col - col.min()]
                * scale
            )
            assert np.isfinite(dem).any() and np.nanmax(dem) > 0
            axy = np.array(
                tr.transform(
                    *(ds.transform * (col + 0.5, row + 0.5)), direction="INVERSE"
                )
            ).T
            keep = np.max(np.abs(axy - center), axis=1) <= 10
            alt, _ = j.idw(pts, axy[keep])
            diff = z - dem
            delta = alt - dem[keep]
            paired.append([int(np.isfinite(d).sum()) for d in [diff, delta]])
            errors.extend(diff[np.isfinite(diff)])
            aligned.extend(delta[np.isfinite(delta)])

    def stats(d):
        return dict(
            pairs=len(d),
            above_half_m=int(np.sum(np.abs(d) > 0.5)),
            max_abs_m=float(np.max(np.abs(d))) if d else None,
        )

    passed = (
        j.gate(counts, errors)
        and j.gate(counts, aligned)
        and all(min(pair) > 0 for pair in paired)
    )
    return dict(
        meta=meta,
        centers_26906=centers.tolist(),
        support=counts.tolist(),
        supported=int((counts > 0).sum()),
        paired=paired,
        comparisons=stats(errors),
        aligned=stats(aligned),
        ground_points=len(pts),
        sample_gate=passed,
        status="additional checks needed" if passed else "failed control",
    )


def dggs():
    url = "https://geoportal.dggs.dnr.alaska.gov/arcgis/rest/services/elevation/"
    try:
        d = p.get("MatSu DGGS control index", url, dict(f="json"))
        names = [
            s["name"]
            for s in d["services"]
            if re.search(r"mat.?su|matanuska|susitna", s["name"], re.I)
        ]
        print(len(d["services"]), names)
        save(W / "dggs", dict(url=url, count=len(d["services"]), matched=names))
    except OSError as err:
        save(W / "dggs", dict(url=url, error=str(err)))


def originals():
    import xml.etree.ElementTree as et

    prefix = "StagedProducts/Elevation/OPR/Projects/AK_"
    url = "https://prd-tnm.s3.amazonaws.com/"
    data = p.get(
        "MatSu OPR index",
        url,
        {"list-type": 2, "prefix": prefix, "delimiter": "/"},
        binary=True,
    )
    keys = [
        v.text for v in et.fromstring(data).findall(".//{*}CommonPrefixes/{*}Prefix")
    ]
    matches = [k for k in keys if re.search(r"mat.?su|matanuska|susitna", k, re.I)]
    print(len(keys), matches)
    save(W / "opr", dict(url=url, prefix=prefix, count=len(keys), matches=matches))


def listing(prefix):
    import xml.etree.ElementTree as et

    data = p.get(
        "AK OPR index",
        "https://prd-tnm.s3.amazonaws.com/",
        {
            "list-type": 2,
            "prefix": "StagedProducts/Elevation/OPR/Projects/" + prefix,
            "delimiter": "/",
        },
        binary=True,
    )
    root = et.fromstring(data)
    vals = [
        v.text
        for t in ["CommonPrefixes/{*}Prefix", "Key"]
        for v in root.findall(".//{*}" + t)
    ]
    print(len(vals), vals[:3])
    return vals


def projects():
    for area, _, _ in windows():
        base = (
            read(W / (area + "LPC"))[0]["downloadURL"]
            .split("/Projects/")[1]
            .rsplit("/", 2)[0]
            + "/"
        )
        keys = listing(base)
        (vrt,) = [k for k in keys if k.endswith(".vrt")]
        data = p.get(
            area + " OPR VRT",
            "https://prd-tnm.s3.amazonaws.com/" + vrt,
            binary=True,
            cap=16 * 2**20,
        )
        (W / (area + ".vrt")).write_bytes(data)


def match():
    import xml.etree.ElementTree as et

    data = read(D / "catalog.json")
    for area, v in data.items():
        root = et.parse(W / (area + ".vrt"))
        urls = [
            e.text.removeprefix("/vsicurl/") for e in root.findall(".//SourceFilename")
        ]
        for r in v["products"]:
            suffix = Path(r["url"]).stem.split("_")[-1]
            hit = [u for u in urls if u.endswith("_" + suffix + ".tif")]
            assert len(hit) <= 1
            r.update(
                tile=suffix,
                control=hit[0] if hit else None,
                control_grid_m=(
                    (1 if area == "anchorage" else 3600 / 3937) if hit else None
                ),
                selected=bool(hit and r["centers"]),
                reason=(
                    "no matching OPR tile"
                    if not hit
                    else (
                        "outside both catalog centers"
                        if not r["centers"]
                        else "matched native control"
                    )
                ),
            )
            if area == "anchorage":
                r["additional_control"] = noaa_asset()["href"]
            print(suffix, len(hit), r["selected"])
    save(D / "catalog.json", data)


def native_control(row):
    dst = W / "native.tif"
    assert not dst.exists()
    dst.write_bytes(
        p.get("AK OPR control", row["control"], binary=True, cap=10 * 2**20)
    )
    import rasterio as rio

    with rio.open(dst) as ds:
        print(ds.units, ds.transform, ds.crs)


def resume_first():
    tile, fit = next(at_centers())
    data = read(D / "catalog.json")
    (record,) = [
        v for v in data["anchorage"]["products"] if v["url"] == tile["downloadURL"]
    ]
    try:
        get_tile(tile, resume=True)
    except OSError as exc:
        if str(exc) != "HTTP 429":
            raise
        record.update(
            reason="HTTP 429 repeated after backoff, incomplete LAZ discarded",
            bytes_received=(W / "local.laz").stat().st_size,
        )
        for area in data.values():
            for v in area["products"]:
                if v["selected"] and v != record:
                    v.update(
                        reason="same host rate limit, not requested", bytes_received=0
                    )
    else:
        record.update(check(fit), bytes_received=tile["sizeInBytes"])
        record["additional"] = check(fit, "control.tif")
    save(D / "catalog.json", data)


def finish():
    import json

    p.stage("end")
    log = D / "disk.jsonl"
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    alaska = False
    for r in rows:
        if r.get("stage") == "MT complete":
            alaska = True
        if "region" in r:
            r["region"] = "AK" if alaska else "MT"
    assert sum(r.get("bytes", 0) for r in rows) < p.GiB
    log.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))


def evidence():
    """Only metadata and prior public checks survive scratch cleanup."""
    import hashlib
    import rasterio as rio
    from pyproj import Transformer

    data = read(D / "catalog.json")
    for area, v in data.items():
        path = W / (area + ".vrt")
        key = v["products"][0]["control"].split("/TIFF/")[0]
        v["source"]["vrt"] = dict(
            url=key + "/" + key.split("/")[-1] + ".vrt",
            sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        v["checked"] = p.desk.df()["utc"][:10]
        for t in v["products"]:
            t["control_catalog_match"] = bool(t["control"])
            t["processed"] = False
            t["bytes_received"] = t.get("bytes_received", 0)
            t["gate"] = "unresolved"
            assert t["status"] == "unresolved" and t["comparisons"] is None
            if t["bytes_received"]:
                with rio.open(W / "native.tif") as ds:
                    xy = Transformer.from_crs(4326, ds.crs, always_xy=True).transform(
                        *t["centers"][0]
                    )
                    row, col = ds.index(*xy)
                    z = ds.read(
                        1,
                        window=rio.windows.Window(col - 25, row - 25, 51, 51),
                        masked=True,
                    )
                    t["native_window"] = dict(
                        resolution_m=ds.transform.a, cells=z.size, valid=int(z.count())
                    )
    save(D / "catalog.json", data)
    prior = read(BASE / "dd.json")
    save(
        D / "diligence.json",
        dict(
            checked=prior["checked"],
            recorded_class=prior["recorded_class"],
            source="snowrecon_us_pilot120/dd.json",
            deed_limits=prior["deed_limits"],
            exchange=prior["exchange"],
            winter_access=prior["winter_access"],
            sale_status=prior["sale_status"],
            affiliation="unresolved",
            reference_lots=5,
            trigger_km=20,
            lots={
                i: {k: v for k, v in r.items() if k != "neighbours"}
                for i, r in prior["lots"].items()
            },
        ),
    )
