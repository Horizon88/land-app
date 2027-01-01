"""Pierce source checks, Kootenai native replay and Salmon terrain-only evidence."""

from datetime import date
from itertools import combinations

import pyproj
import snowrecon_blocks91 as blocks
import snowrecon_private91 as scan
from shapely.ops import transform
from snowrecon_blocks91 import (
    W,
    base,
    g,
    init,
    m,
    r,
    read,
    save,
    services,
    sh,
    u,
    where,
)
from snowrecon_lidar_ept_path import PORTALS, TNM

D = scan.D.parent / "recovery93"


def masks():
    for region in ("Salmon", "Panhandle"):
        counties = u.counties()
        env = sh.union_all([counties[i][1].envelope for i in u.GROUPS[region]])
        for prefix, url, sql in [
            ("sma", u.c.park.SMA, "ADMIN_AGENCY_CODE NOT IN ('PVT','UND','UNK')"),
            ("idl", m.u.IDL, "MGMT_AGNCY='PRIVATE'"),
        ]:
            u.geom(url, sql, env, W / (prefix + "-" + region))
        if region == "Salmon":
            layers = base(False)
            sma, idl = [
                sh.STRtree(u.valid(u.source(W / (p + "-Salmon"))))
                for p in ("sma", "idl")
            ]
            for name in u.GROUPS["Salmon"]:
                u.tiles(
                    region,
                    name,
                    counties[name][1],
                    layers["pad"],
                    layers["tribal"],
                    sma,
                    idl,
                )
            scan.files(region)


def pierce():
    src = read(where("South Cascades") / "layouts.json")
    evidence = {}
    for k, x in src.items():
        if x.get("status") != "pending_lidar":
            continue
        info = read(scan.D / "grids.json")[x["grid"]]["info"]
        bounds = transform(
            pyproj.Transformer.from_crs(info["epsg"], 4326, always_xy=True).transform,
            sh.box(*info["bounds"]),
        ).bounds
        item = evidence[k] = {
            "bounds": bounds,
            "checked": date.today().isoformat(),
            "missing": x["terrain"]["missing"],
            "required": x["terrain"]["required"],
            "fit": x["fit"],
            "travel": x["travel"],
        }
        for kind, ds in [
            ("dem", "Digital Elevation Model (DEM) 1 meter"),
            ("lpc", "Lidar Point Cloud (LPC)"),
        ]:
            path = W / (k + kind)
            if not path.exists():
                res = r.b.rb.checked(
                    TNM,
                    params={
                        "datasets": ds,
                        "bbox": ",".join(map(str, bounds)),
                        "max": 100,
                        "outputFormat": "JSON",
                    },
                    timeout=50,
                )
                res.raise_for_status()
                save(path, res.json())
            d = read(path)
            assert len(d["items"]) == d["total"]
            item[kind] = [v["downloadURL"] for v in d["items"]]
            print(k, kind, d["total"], item[kind][:1], flush=True)
        save(W / "pierce", evidence)


def tiles():
    import requests

    for k in ["n45w114", "n45w115"]:
        if scan.dem(k):
            continue
        url = scan.edge.mt.AWS + k + "/USGS_13_" + k + ".tif"
        r.guard()
        with requests.get(url, stream=True, timeout=60) as res:
            res.raise_for_status()
            path = W / (k + ".part")
            with path.open("wb") as f:
                for chunk in res.iter_content(2**18):
                    m.n.locked_reserve(len(chunk))
                    f.write(chunk)
            assert path.stat().st_size == int(res.headers["Content-Length"])
            path.rename(W / (k + ".tif"))
            print(k, (W / "bytes").read_text(), flush=True)


KO = "Kootenai"


def roots():
    for county in [KO, "Pierce"]:
        g.SERV[county] = services(county)
        if county == KO:
            ids = sorted(
                {
                    i
                    for v in read(where("Panhandle") / "layouts.json").values()
                    if v.get("grid") == "native91-01"
                    for i in v["ids"]
                }
            )
        else:
            ids = [k.split("-")[1] for k in read(W / "pierce")]
        data = g.roots(county, ids)
        if county == KO:
            assert all(g.same(data[i][1], data[ids[0]][1]) for i in ids)
            contacts, extra = g.contacts(county, data)
            assert set(extra) <= set(ids)
            save(W / "neighbors", contacts)
            print(county, len(ids), len(extra))
        save(
            W / (county + ".geo91"),
            {i: sh.geometry.mapping(x[0]) for i, x in data.items()},
        )


def kplan():
    blocks.layers("Panhandle")
    cuts = read(W / (KO + ".cuts"))
    shapes = {}
    plans = {}
    for size in range(1, 5):
        for ids in combinations(sorted(cuts), size):
            key = "+".join(ids)
            p = sh.union_all([sh.from_wkb(cuts[i]["geom"]) for i in ids])
            if p.geom_type != "Polygon":
                plans[key] = {
                    "status": "disconnected",
                    "parts": [v.area for v in sh.get_parts(p)],
                }
                continue
            geo = transform(scan.edge.ll, p)
            fit = r.f.fit(geo)
            shapes[key] = sh.geometry.mapping(geo)
            plans[key] = {"grid": "K93", "fit": fit}
    save(W / "plans", plans)
    save(W / "footprints", shapes)
    area = sh.geometry.shape(shapes["+".join(sorted(cuts))])
    job = r.b.n.row("K93", area)
    job["preferred"] = [
        x["url"] for x in read(scan.D / "grids.json")["native91-01"]["info"]["windows"]
    ]
    save(W / "jobs", {"K93": job})
    r.c.west.metadata()
    r.c.native()
    assert (
        read(W / "K93.info")["sha256"]
        == read(scan.D / "grids.json")["native91-01"]["info"]["sha256"]
    )
    g.measure()


if __name__ == "__mp_main__":
    r.c.a.e.guard = r.guard
    r.c.a.e.WORK = W


def margins():
    """Fill the other Salmon tiles only where the window or its halo can read them."""
    import io

    import requests
    from PIL import Image

    region = "Salmon"
    halo = sh.union_all(
        [
            sh.box(i / 10 - 0.08, j / 10 - 0.07, i / 10 + 0.18, j / 10 + 0.17)
            for i, j in scan.files(region)
        ]
    )
    sh.prepare(halo)
    for lat, lon in [
        (44, 114),
        (44, 115),
        (45, 116),
        (45, 113),
        (44, 116),
        (44, 113),
        (46, 116),
    ]:
        k = f"n{lat}w{lon}"
        if scan.dem(k) or not halo.intersects(sh.box(-lon, lat - 1, 1 - lon, lat)):
            continue
        url = scan.edge.mt.AWS + k + "/USGS_13_" + k + ".tif"

        def block(a, b, url=url):
            r.guard()
            with requests.get(
                url, headers={"Range": f"bytes={a}-{b}"}, timeout=60, stream=True
            ) as res:
                assert res.status_code == 206 and res.headers[
                    "Content-Range"
                ].startswith(f"bytes {a}-{b}/")
                m.n.locked_reserve(b - a + 1)
                data = res.content
                assert len(data) == b - a + 1
                return data

        head = block(0, 65535)
        with Image.open(io.BytesIO(head)) as im:
            tw, th = im.tag_v2[322], im.tag_v2[323]
            offsets, sizes = im.tag_v2[324], im.tag_v2[325]
            x, y = im.tag_v2[33922][3:5]
            dx, dy = im.tag_v2[33550][:2]
            cols = (im.width + tw - 1) // tw
        ranges = []
        for n, (off, size) in enumerate(zip(offsets, sizes)):
            j, i = divmod(n, cols)
            left, top = x + tw * i * dx, y - th * j * dy
            if not halo.intersects(sh.box(left, top - th * dy, left + tw * dx, top)):
                continue
            if ranges and off - ranges[-1][1] < 32:
                ranges[-1][1] = off + size - 1
            else:
                ranges.append([off, off + size - 1])
        path = W / (k + ".partial")
        with path.open("wb") as dest:
            dest.write(head)
            dest.truncate(max(a + b for a, b in zip(offsets, sizes)))
            for a, b in ranges:
                dest.seek(a)
                dest.write(block(a, b))
        path.rename(W / (k + ".tif"))
        print(k, len(ranges), (W / "bytes").read_text(), flush=True)


def salmon():
    from unittest.mock import patch

    region = "Salmon"
    (W / region).mkdir(exist_ok=True)
    table = scan.files(region)
    for i, j in sorted(table):
        scan.scan((region, i, j, table))
    with patch.object(scan, "D", D):
        scan.rank(region)


def sources():
    out = {
        "checked": date.today().isoformat(),
        "state": m.adapter.STATE[0],
        "idl": m.u.IDL,
        "sma": u.c.park.SMA,
        "pad": "PAD-US 4.0 fee",
        "counties": {},
    }
    for county in ("Custer", "Lemhi"):
        listing = out["counties"][county] = {}
        listing["state_parcels"] = m.post(
            out["state"], where=f"County='{county}'", returnCountOnly="true"
        )["count"]
        q = g.get(
            "https://www.arcgis.com/sharing/rest/search",
            q=f'title:"{county}" AND (parcel OR cadastral) AND type:"Feature Service"',
            num=100,
        )
        listing["services"] = [
            x["url"]
            for x in q["results"]
            if x.get("url") and "FeatureServer" in x["url"]
        ]
        save(W / "sources", out)
    for key in ("wa", "aws"):
        res = r.b.rb.checked(PORTALS[key], timeout=45)
        out[key] = {"url": PORTALS[key], "http": res.status_code}
        if key == "aws" and res.ok:
            data = res.json()
            for k, x in read(W / "pierce").items():
                out[key][k] = [
                    v["properties"].get("name")
                    for v in data["features"]
                    if v.get("geometry")
                    and sh.geometry.shape(v["geometry"]).intersects(
                        sh.box(*x["bounds"])
                    )
                ]
        save(W / "sources", out)


def catalogs():
    data = read(W / "sources")
    for county, entry in data["counties"].items():
        tested = {}
        for url in entry.pop("services"):
            if "RVR_Parcels" in url:
                continue
            if "parcel" not in url.lower() and "cadastral" not in url.lower():
                continue
            if url in tested:
                continue
            summary = tested[url] = {}
            try:
                meta = g.get(url)
                if "error" in meta:
                    summary["error"] = meta["error"]["code"]
                    continue
                for layer in meta.get("layers", []):
                    if (
                        "Grazing_Hunting" in url
                        and layer["name"] != "Custer_County_Parcels"
                    ):
                        continue
                    if layer.get("geometryType") not in (None, "esriGeometryPolygon"):
                        continue
                    ix = str(layer["id"])
                    d = g.get(url + "/" + ix)
                    if d.get("geometryType") != "esriGeometryPolygon":
                        continue
                    area = u.counties()[county][1]
                    bounds = d["extent"]
                    code = bounds["spatialReference"].get(
                        "latestWkid", bounds["spatialReference"]["wkid"]
                    )
                    box = pyproj.Transformer.from_crs(
                        code, 4326, always_xy=True
                    ).transform_bounds(
                        *[bounds[k] for k in ("xmin", "ymin", "xmax", "ymax")]
                    )
                    summary[ix] = {"bounds": box}
                    if sh.box(*box).intersects(area):
                        summary[ix]["count"] = m.post(
                            url + "/" + ix,
                            geometry=",".join(map(str, area.bounds)),
                            geometryType="esriGeometryEnvelope",
                            inSR=4326,
                            returnCountOnly="true",
                        )["count"]
            except (ValueError, OSError, KeyError, RuntimeError) as e:
                summary["unavailable"] = type(e).__name__
            print(county, url.split("/")[-2], summary, flush=True)
        entry["checked"] = tested
    for key in ["aws2", "index"]:
        res = r.b.rb.checked(PORTALS[key], timeout=60)
        data[key] = {"url": PORTALS[key], "http": res.status_code}
        if res.ok:
            features = res.json()["features"]
            for k, x in read(W / "pierce").items():
                data[key][k] = [
                    v["properties"].get("name")
                    for v in features
                    if v.get("geometry")
                    and sh.geometry.shape(v["geometry"]).intersects(
                        sh.box(*x["bounds"])
                    )
                ]
            break
    save(W / "catalogs", data)


def all_lines(geo):
    """Independent reverse dynamic program on all eligible directed links."""
    import numpy as np
    from affine import Affine
    from rasterio.warp import Resampling, reproject

    nw = r.c.a.m.nw
    z, t = r.c.a.m.raster(W / "K93")
    epsg, p, _ = g.gate.rt.project(r.b.n.row("K93", geo))
    small = np.empty((z.shape[0] // 3, z.shape[1] // 3), dtype="float32")
    t3 = t * Affine.scale(3)
    reproject(
        z,
        small,
        src_transform=t,
        src_crs=epsg,
        dst_transform=t3,
        dst_crs=epsg,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    z = small.astype(float)
    mask = nw.a.geometry_mask([p], z.shape, t3, invert=True)
    slope = nw.e.slope(z, 3)
    a, b, _, grade = g.gate.rt.links(z, mask, p, t3)
    band = (slope >= 15) & (slope <= 25)
    ok = band.flat[a] & band.flat[b] & (abs(grade) >= 15) & (abs(grade) <= 25)
    a, b = a[ok], b[ok]
    h = z.ravel()
    lo = np.where(h[a] < h[b], a, b)
    hi = np.where(h[a] < h[b], b, a)
    ends = np.arange(h.size)
    for i in np.argsort(h[hi]):
        if h[ends[lo[i]]] < h[ends[hi[i]]]:
            ends[hi[i]] = ends[lo[i]]
    starts = np.unique(hi)
    drops = h[starts] - h[ends[starts]]
    best = int(starts[drops.argmax()])
    return {
        "edges": len(hi),
        "starts": len(starts),
        "best_m": float(drops.max()),
        "start_m": h[best],
        "finish_m": h[ends[best]],
        "starts_at_150": int((drops >= 150).sum()),
    }


def audit():
    shapes = {k: sh.geometry.shape(v) for k, v in read(W / "footprints").items()}
    travel = g.prev.travel(shapes)
    records = read(W / "plans")
    data = read(where("Panhandle") / "contacts.json")[KO]
    for k, v in records.items():
        if k not in shapes:
            v["travel"] = g.prev.travel(
                {k: sh.union_all([shapes[i] for i in k.split("+")])}
            )[k]
            continue
        result = read(W / (k + ".result"))
        assert not result["missing"]
        v.update(
            terrain=result,
            travel=travel[k],
            short_m=150 - result["return_m"],
            land="unresolved",
        )
        assert v["short_m"] > 5
        v["status"] = "no_same_owner_recovery"
    full = max(shapes, key=len)
    proof = all_lines(shapes[full])
    assert proof["best_m"] == max(
        x["terrain"]["return_m"] for x in records.values() if "terrain" in x
    )
    save(
        D / "kootenai.json",
        {
            "grid": read(W / "K93.info"),
            "identity": read(W / "K93.identity"),
            "checks": {i: data["screen"][i] for i in full.split("+")},
            "neighbors": read(W / "neighbors"),
            "layers": {i: v["layers"] for i, v in read(W / "Kootenai.cuts").items()},
            "proof": proof,
            "layouts": records,
        },
    )
    print(proof)


def strict(covered, required, errors):
    return (
        required > 0
        and covered <= required
        and covered * 100 >= required * 99
        and bool(errors)
        and all(abs(x) <= 0.5 for x in errors)
    )


def ladder():
    from collections import defaultdict

    import snowrecon_lidar69 as li

    src = read(W / "pierce")
    county = read(D / "pierce-projects.json")
    old = read(where("South Cascades") / "contacts.json")["Pierce"]
    for k, x in src.items():
        i = k.split("-")[1]
        poly = sh.geometry.shape(read(W / "Pierce.geo91")[i])
        code, p, _ = g.gate.rt.project(r.b.n.row(k, poly))
        total, count = li.mask_counter(p.buffer(5), code)
        print(i, total, x["required"], flush=True)
        assert total == x["required"] and not x["dem"]
        groups = defaultdict(list)
        for prod in read(W / (k + "lpc"))["items"]:
            groups[prod["downloadURL"].split("/")[-3]].append(li.bounds(prod))
        x.update(
            check=old["screen"][i],
            neighbors=old["contacts"][i],
            projects={},
            source=TNM,
            status="pending_lidar_final",
            native="no indexed 1 m DEM",
            alternate="no raster for paired controls",
        )
        for name, boxes in groups.items():
            covered = count(boxes)
            if name in county["projects"]:
                raise ValueError(
                    "Same-survey raster found. Require ground points and paired controls before closing."
                )
            x["projects"][name] = {
                "reason": "envelope below 99%"
                if covered * 100 < total * 99
                else "no same-survey reference DEM for strict control",
                "tiles": len(boxes),
                "envelope_cells": covered,
                "required": total,
                "control_cells": 0,
                "accepted": strict(covered, total, []),
            }
            print(name, covered, flush=True)
    save(D / "pierce.json", src)


def project_check():
    box = u.counties()["Pierce"][1].bounds
    projects = set()
    offset = 0
    while True:
        d = r.b.rb.checked(
            TNM,
            params={
                "datasets": "Digital Elevation Model (DEM) 1 meter",
                "bbox": ",".join(map(str, box)),
                "max": 100,
                "offset": offset,
                "outputFormat": "JSON",
            },
            timeout=60,
        ).json()
        projects.update(x["downloadURL"].split("/")[-3] for x in d["items"])
        offset += len(d["items"])
        if offset == d["total"]:
            break
        assert d["items"]
    save(
        D / "pierce-projects.json",
        {
            "bounds": box,
            "checked": date.today().isoformat(),
            "products": offset,
            "projects": sorted(projects),
        },
    )


def alternate():
    url = next(
        i
        for i in read(W / "sources")["counties"]["Custer"]["services"]
        if "Grazing_Hunting" in i
    )
    d = g.get(url)
    out = {}
    for layer in d["layers"]:
        if layer["name"] not in ("Custer_County_Parcels", "Lemhi_County_Parcels"):
            continue
        link = url + "/" + str(layer["id"])
        meta = g.get(link)
        res = m.post(link, returnCountOnly="true")
        print(
            layer["name"],
            link,
            res,
            [
                x["name"]
                for x in meta["fields"]
                if any(
                    s in x["name"].lower() for s in ["id", "parcel", "pin", "county"]
                )
            ],
            flush=True,
        )
        out[layer["name"]] = {
            "url": link,
            "count": res["count"],
            "modified": meta.get("editingInfo", {}).get("lastEditDate"),
        }
        save(W / "alt", out)


def partial():
    url = (
        next(
            x
            for x in read(W / "sources")["counties"]["Lemhi"]["services"]
            if "RVR_Parcels" in x
        )
        + "/0"
    )
    d = m.post(url, outFields="FID", outSR=4326, f="geojson", geometryPrecision=8)
    features = [
        sh.make_valid(sh.geometry.shape(v["geometry"]))
        for v in d["features"]
        if v.get("geometry")
    ]
    (W / "subset.wkb").write_bytes(sh.GeometryCollection(features).wkb)
    counties = u.counties()
    host = next(
        x
        for x in read(W / "sources")["counties"]["Lemhi"]["services"]
        if "LemhiParcels" in x
    )
    save(
        W / "lemhi-code",
        r.b.rb.checked(host, params={"f": "json"}, timeout=25)
        .json()
        .get("error", {})
        .get("code"),
    )
    save(
        W / "subset",
        {
            "url": url,
            "features": len(features),
            "by_county": {
                k: len([p for p in features if p.intersection(counties[k][1]).area])
                for k in ("Custer", "Lemhi")
            },
        },
    )


def manual():
    src = read(W / "catalogs")
    src["subset"] = read(W / "subset")
    for x in src["counties"].values():
        for url in list(x["checked"]):
            if "RVR_Parcels" in url:
                x["checked"][url] = {"partial_geometry": True}
            if "Grazing_Hunting" in url:
                x["checked"][url] = {"55": x["checked"][url]["55"]}
    src["counties"]["Lemhi"]["county_http_error"] = read(W / "lemhi-code")
    src["counties"]["Custer"]["alternate"] = read(W / "alt")["Custer_County_Parcels"]
    custer = sh.STRtree(u.valid(u.source(W / "custer-alt")))
    subset = sh.STRtree(
        u.valid(sh.get_parts(sh.from_wkb((W / "subset.wkb").read_bytes())))
    )
    src["counties"]["Custer"]["valid_geometries"] = len(custer.geometries)
    save(D / "sources.json", src)
    ranked = read(D / "Salmon/corridors.json")
    lines = {
        str(x["rank"]): transform(scan.edge.ll, sh.LineString(x["line"]))
        for x in ranked
    }
    distances = g.prev.travel({k: p.buffer(0.000001) for k, p in lines.items()})
    counties = u.counties()
    for x in ranked:
        key = str(x["rank"])
        line = lines[key]
        x.update(
            travel=distances[key],
            basis="private_by_exclusion",
            ownership="ownership_unverified",
            status="manual ownership review",
            counties=[
                i for i in ("Custer", "Lemhi") if line.intersects(counties[i][1])
            ],
        )
        for label, tree in [("custer", custer), ("subset", subset)]:
            hits = tree.query(line, predicate="intersects")
            outside = (
                sh.LineString(x["line"])
                .difference(
                    transform(scan.edge.xy, sh.union_all(tree.geometries[hits]))
                )
                .length
            )
            x[label] = {"polygons": len(hits), "outside_m": outside}
    save(D / "Salmon/corridors.json", ranked)
    print(
        len(ranked),
        sum(bool(x["custer"]["polygons"]) for x in ranked),
        sum(bool(x["subset"]["polygons"]) for x in ranked),
    )
    summary = {
        "bytes": int((W / "bytes").read_text()),
        "free_bytes": [int(l.split()[0]) for l in (W / "df").read_text().splitlines()],
        "modes": read(scan.g.ROOT / "data/s2p90/control.json"),
        "private_module": scan.PIN,
        "controls": read(scan.D / "summary.json")["controls"],
        "masks": {i: read(W / ("union-" + i) / "result") for i in ("Custer", "Lemhi")},
    }
    assert summary["bytes"] <= 2**31 and min(summary["free_bytes"]) >= 6 * 2**30
    for v in summary["masks"].values():
        v["status"] = "private_by_exclusion"
    save(D / "summary.json", summary)


def custer():
    alternate()
    u.geom(
        read(W / "alt")["Custer_County_Parcels"]["url"],
        "1=1",
        u.counties()["Custer"][1],
        W / "custer-alt",
    )


if __name__ == "__main__":
    import sys

    init()
    D.mkdir(exist_ok=True)
    for step in [
        pierce,
        roots,
        project_check,
        ladder,
        masks,
        kplan,
        audit,
        sources,
        catalogs,
        custer,
        partial,
        tiles,
        margins,
        salmon,
        manual,
    ]:
        if not sys.argv[1:] or step.__name__ in sys.argv[1:]:
            step()
