"""Read-only western follow-up. Fit the exact union before any terrain work."""

import csv
import hashlib
import io
import itertools
import json
import re
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlparse

import requests
import snowrecon_inland as h
import snowrecon_ut65 as ut
from snowrecon_dd_west import classify
from snowrecon_inland import nw
from snowrecon_us34_follow import postal
from snowrecon_ut63 import ID, LOTS, W, n, prev, read, save, sh, transform, u

OUT = ut.OUT.parent / "west67"
R = {r["rank"]: r for r in read(OUT / "rank.json")["sites"]}


@lru_cache(None)
def row(i):
    tab = R[i]["tab"]
    folder = {"west-us": "panhandle", "nevada": "../nevada"}.get(tab, tab)
    return next(
        v
        for v in read(
            OUT.parent
            / folder
            / ("terrain_shadow.json" if tab == "nevada" else "index.json")
        )["rows"]
        if v["snowrecon_id"] == R[i]["id"]
    )


@lru_cache(None)
def polygon(i):
    return sh.make_valid(sh.geometry.shape(row(i)["geometry"]))


def fit(poly):
    p = poly.centroid
    with patch.object(
        prev.us.sl, "fetch", lambda name, url: (prev.us.sl.CACHE / name).read_text()
    ):
        f = prev.us.floor(p.y, p.x)
    return dict(f, lon=p.x, lat=p.y)


def triage():
    for i in R:
        f = fit(polygon(i))
        save(W / str(i), f)
        print(i, f["n"], f["r2"], f["floor_m"], flush=True)


def config():
    prev.configure()
    h.W = nw.W = W / "work"
    h.W.mkdir(exist_ok=True)
    nw.fetch = lambda w, url, params, limit=None: ut.a.fetch(url, **params)


def parent(i):
    return polygon(i)


def coverage(i):
    box = polygon(i)
    d = ut.a.fetch(
        nw.TNM,
        bbox=",".join(map(str, box.bounds)),
        datasets="Digital Elevation Model (DEM) 1 meter",
        max=500,
    )
    assert len(d["items"]) == d["total"]
    save(h.folder(i) / "catalog", d)
    print(i, d["total"], flush=True)


def norm(s):
    return " ".join(re.findall("[A-Z0-9]+", str(s or "").upper()))


def address(street, city, state, z):
    z = str(z or "").strip()
    if all(norm(x) for x in (street, city, state)) and re.fullmatch(
        r"\d{5}(?:-?\d{4})?", z
    ):
        return (
            postal(street.replace("#", " UNIT ")),
            postal(city),
            postal(state),
            z[:5],
        )


def match(records, ref):
    names = {x for x, _ in ref if x}
    mail = {y for _, y in ref if y}
    if any(x and x in names for x, y in records):
        return "exact name"
    if any(y and y in mail for x, y in records):
        return "full mailing tuple"
    return "no match" if all(x and y for x, y in records) and records else "incomplete"


KLICK = "https://services9.arcgis.com/jOyAPi8TFd9XL78l/arcgis/rest/services/KlickitatParcels_2026/FeatureServer/0"
KZONE = "https://services8.arcgis.com/BZwiHsYt8rydnuHu/arcgis/rest/services/Zoning_KlickitatSkamania___Klickitat/FeatureServer/31"


def zone(i, url, field):
    p = parent(i)
    try:
        hits = [
            a[field]
            for a, g in nw.query(h.folder(i), url, field, bounds=p.bounds)
            if p.intersection(g).area > 0
        ]
        return {
            "source": url,
            "hits": len(hits),
            "flag": any(
                re.search(r"\b(resort|ski|club)\b", str(v), re.IGNORECASE) for v in hits
            ),
        }
    except (ValueError, RuntimeError, requests.RequestException) as ex:
        return {"source": url, "status": retry(url, ex)}


def retry(url, ex):
    return f"pending_retry ({urlparse(url).hostname}) · {type(ex).__name__}"


def klick(i, clubs):
    from statistics import median

    w = h.folder(i)
    ids = read(w / "scope") if i == 439 else R[i]["lots"]
    rows = list(
        nw.query(
            w,
            KLICK,
            "PARCEL_NUM,NAME,ADDRESS,ACRES,IMPRV,TOTAL_AV,LEGAL",
            bounds=(sh.union_all(list(block().values())) if i == 439 else parent(i))
            .buffer(0.00025)
            .bounds,
        )
    )

    def density(a):
        return (
            float(a["TOTAL_AV"]) / float(a["ACRES"])
            if a["TOTAL_AV"] and float(a["ACRES"] or 0) > 0
            else None
        )

    prices = [density(a) for a, p in rows if density(a)]
    geo = {str(a["PARCEL_NUM"]).strip(): p for a, p in rows}
    rejected = 0
    print(i, len(geo), len(rows), set(ids) - set(geo), flush=True)
    assert all(j in geo for j in ids)
    area = sh.union_all([geo[j] for j in ids])
    proj = n.w.projector(area.centroid.x)[0]
    led = {}
    blocks = {}
    for a, p in rows:
        if not area.intersects(p):
            continue
        k = str(a["PARCEL_NUM"]).strip()
        if not re.fullmatch("[0-9A-Za-z-]+", k) or k in led:
            rejected += 1
            continue
        name = norm(a["NAME"])
        raw = str(a["ADDRESS"] or "")
        m = re.fullmatch(
            r"(.+?)[,\n]+\s*([^,\n]+?)[, ]+([A-Z]{2})\s+(\d{5}(?:-\d{4})?)",
            raw.strip().upper(),
        )
        addr = address(*m.groups()) if m else None
        token = (name, norm(raw))
        led[k] = {
            "block": blocks.setdefault(token, len(blocks) + 1) if all(token) else None,
            "classification": classify(name),
            "improved": float(a["IMPRV"]) > 0 if a["IMPRV"] is not None else None,
            "high_value": density(a) >= 3 * median(prices) if density(a) else None,
            "subdivision": bool(
                re.search(
                    r"\b(SUBDIVISION|PLAT|SUBDIV)\b", str(a["LEGAL"]), re.IGNORECASE
                )
            ),
            "irs": compare([(name, addr)], clubs),
            "contacts": {
                j: nw.contact(transform(proj, p), transform(proj, geo[j]))
                for j in ids
                if j != k and p.intersects(geo[j])
            },
        }
    save(
        w / "ledger",
        {
            "source": KLICK,
            "parents": R[i]["lots"],
            "ledger": led,
            "unkeyed_or_duplicate": rejected,
        },
    )
    save(w / "geo", {k: sh.geometry.mapping(geo[k]) for k in led})
    save(
        w / "review",
        {"zoning": zone(i, KZONE, "ZoneDesc"), "lots": {j: led[j] for j in ids}},
    )


def compare(records, clubs):
    return match(records, clubs) if clubs is not None else "not_checked (www.irs.gov)"


def references(st):
    url = ut.a.IRS.replace("_ut.", f"_{st.lower()}.")
    try:
        rows = csv.DictReader(io.StringIO(u.get(url).content.decode("latin1")))
        refs = [
            (norm(x["NAME"]), address(x["STREET"], x["CITY"], x["STATE"], x["ZIP"]))
            for x in rows
            if x["SUBSECTION"].zfill(2) == "07" or x["NTEE_CD"].startswith("N68")
        ]
    except requests.RequestException:
        refs = None
    save(W / st, {"url": url, "rows": len(refs) if refs is not None else None})
    return refs


def block():
    return {
        k: sh.geometry.shape(g) for k, g in read(h.folder(439) / "scopegeo").items()
    }


def groups():
    geo = block()
    ledger = read(h.folder(439) / "ledger")["ledger"]
    result = {}
    for size in range(1, min(5, len(geo)) + 1):
        for ids in itertools.combinations(sorted(geo), size):
            if (
                len({ledger[i]["block"] for i in ids}) != 1
                or not ledger[ids[0]]["block"]
            ):
                continue
            p = sh.union_all([geo[i] for i in ids])
            if p.geom_type == "Polygon":
                result["+".join(ids)] = p
    return result


def footprints():
    cache = Path.home() / ".cache/snowrecon"
    areas = {}
    shapes = []
    hashes = {}
    box = sh.box(-126, 34, -108, 51)
    for key in ("ski_areas", "runs", "lifts"):
        path = (
            next((cache / "openskimap").glob("78b31b*.geojson"))
            if key == "ski_areas"
            else cache / "honshu-retry" / (key + ".geojson")
        )
        sha = hashlib.sha256()
        with path.open("rb") as stream:
            for line in stream:
                sha.update(line)
                if not line.startswith(b'{"geometry"'):
                    continue
                feature = json.loads(line.strip().rstrip(b","))
                p = feature["properties"]
                if p["status"] != "operating":
                    continue
                if key == "ski_areas":
                    areas[p["id"]] = feature["geometry"]["type"] in (
                        "Polygon",
                        "MultiPolygon",
                    )
                    if not areas[p["id"]]:
                        continue
                else:
                    links = [v["properties"]["id"] for v in p["skiAreas"]]
                    if links and not any(areas.get(j) is False for j in links):
                        continue
                g = sh.force_2d(sh.geometry.shape(feature["geometry"]))
                if box.intersects(g):
                    shapes.append((sh.make_valid(g), key, p.get("uses")))
        hashes[key] = sha.hexdigest()
        assert hashes[key] == (
            "78b31b493ef19e989b8abe636200c9fbbb5afc99c92db530e4ac6ea3fd28c7f9"
            if key == "ski_areas"
            else "f9bc020ef387ee0c7312c2ee465ab9e088bad823dd61c46133c78ebd6498e377"
            if key == "runs"
            else ut.BASE["operating"]["files"][key]["sha256"]
        )
    save(W / "pins", hashes)
    tree = sh.STRtree([v[0] for v in shapes])
    for i, p in itertools.chain(((i, polygon(i)) for i in R), block().items()):
        if (h.folder(i) / "footprint").exists():
            continue
        proj = n.w.projector(p.centroid.x)[0]
        q = transform(proj, p)
        hits = []
        for j in tree.query(p.buffer(2).envelope):
            g, key, uses = shapes[j]
            x = transform(proj, g)
            if q.distance(x) > 180000:
                continue
            fp = x if key == "ski_areas" else x.buffer(25)
            hits.append(
                {
                    "layer": key,
                    "uses": uses,
                    "distance_m": q.distance(fp),
                    "overlap_m2": q.intersection(fp).area if q.intersects(fp) else 0,
                }
            )
        v = min(hits, key=lambda x: x["distance_m"])
        v.update(
            inside=any(x["overlap_m2"] > 0 for x in hits),
            within_5m=v["distance_m"] <= 5,
            intersections=[dict(x) for x in hits if x["distance_m"] <= 5],
        )
        save(h.folder(i) / "footprint", v)
        print(i, v["distance_m"], flush=True)


def sma(i):
    w = h.folder(i)
    box = sh.union_all(list(block().values())).envelope.buffer(0.001)
    if not (w / "ids").exists():
        d = nw.fetch(
            w,
            h.SMA + "/query",
            {
                "f": "json",
                "where": "1=1",
                "geometry": ",".join(map(str, box.bounds)),
                "geometryType": "esriGeometryEnvelope",
                "inSR": 4326,
                "returnGeometry": "false",
                "outFields": "OBJECTID,ADMIN_AGENCY_CODE",
            },
        )
        assert not d.get("exceededTransferLimit")
        save(w / "ids", [r["attributes"] for r in d["features"]])
    records = []
    for item in read(w / "ids"):
        if item["ADMIN_AGENCY_CODE"] == "PVT":
            continue
        data = nw.fetch(
            w,
            h.SMA + "/query",
            {
                "f": "geojson",
                "returnZ": "false",
                "returnM": "false",
                "where": "OBJECTID=" + str(item["OBJECTID"]),
                "outFields": "ADMIN_AGENCY_CODE",
                "outSR": 4326,
            },
            120000000,
        )
        assert len(data["features"]) == 1
        p = sh.make_valid(
            sh.clip_by_rect(
                sh.geometry.shape(data["features"][0]["geometry"]), *box.bounds
            )
        )
        if not p.is_empty:
            records.append(
                {
                    "forest": item["ADMIN_AGENCY_CODE"] == "USFS",
                    "geometry": sh.geometry.mapping(p),
                }
            )
    save(w / "sma", records)


def land():
    i = 439
    w = h.folder(i)
    box = sh.union_all(list(block().values())).envelope.buffer(0.001)
    import fiona
    from pyproj import Transformer

    xy = Transformer.from_crs(4326, 5070, always_xy=True).transform
    ll = Transformer.from_crs(5070, 4326, always_xy=True).transform
    z = n.w.CACHE / "wa-west/WA.zip"
    entries = []
    with fiona.open(
        f"/vsizip/{z}/PADUS4_0_StateWA.gdb",
        layer="PADUS4_0Fee_State_WA",
        include_fields=["Own_Type", "Mang_Name"],
    ) as src:
        for feat in src.filter(bbox=transform(xy, box).bounds):
            if feat.properties["Own_Type"] == "PVT":
                continue
            q = transform(
                ll, sh.make_valid(sh.geometry.shape(feat.geometry))
            ).intersection(box)
            if not q.is_empty:
                entries.append(
                    {
                        "forest": feat.properties["Mang_Name"] == "USFS",
                        "geometry": sh.geometry.mapping(q),
                    }
                )
    save(w / "pad", entries)
    with fiona.open("zip://" + str(n.w.CACHE / "tl_2025_us_aiannh.zip")) as src:
        tribe = sh.union_all(
            [sh.geometry.shape(v.geometry) for v in src.filter(bbox=box.bounds)]
        )
    save(w / "tribal", {j: bool(tribe.intersects(p)) for j, p in block().items()})
    if not (w / "sma").exists():
        sma(i)
    save(w / "state", read(w / "sma"))
    d = ut.a.fetch(
        nw.TNM,
        bbox=",".join(map(str, box.bounds)),
        datasets="Digital Elevation Model (DEM) 1 meter",
        max=500,
    )
    assert len(d["items"]) == d["total"]
    save(w / "dem", d)
    print([(v["downloadURL"].split("/")[-1], v["sizeInBytes"]) for v in d["items"]])


def native(items):
    return all(
        "/Elevation/1m/" in x["downloadURL"]
        and x["title"].startswith(("USGS 1 Meter", "USGS one meter"))
        for x in items
    )


def transfer(i):
    w = h.folder(i)
    items = read(w / ("catalog" if i == 404 else "dem"))["items"]
    assert native(items)
    # Share the request budget across all native range readers.
    used = int((W / "bytes").read_text()) + sum(
        json.loads(x)["bytes"]
        for log in h.W.glob("*/transfer")
        for x in log.read_text().splitlines()
    )
    if (W / "ranges_reserved").exists():
        used = int((W / "bytes").read_text())
    if used >= 2**31:
        raise RuntimeError("budget")
    for item in items:
        u.disk_sample()
        if (h.W / item["downloadURL"].split("/")[-1]).exists():
            nw.tile(str(i), item)
            continue
        original = requests.get

        def reserve(url, original=original, **kwargs):
            start, end = map(int, kwargs["headers"]["Range"].split("=")[1].split("-"))
            n.locked_reserve(end - start + 1)
            return original(url, **kwargs)

        with patch.object(requests, "get", reserve):
            nw.tile(str(i), item)
    if i == 404:
        import rasterio.mask
        from pyproj import Transformer

        result = []
        for item in items:
            path = h.W / item["downloadURL"].split("/")[-1]
            with rasterio.open(path) as src:
                g = transform(
                    Transformer.from_crs(4326, src.crs, always_xy=True).transform,
                    polygon(i),
                )
                win = rasterio.features.geometry_window(src, [g])
                inside = rasterio.features.geometry_mask(
                    [g],
                    (int(win.height), int(win.width)),
                    src.window_transform(win),
                    invert=True,
                )
                valid = src.read_masks(1, window=win) > 0
                result.append(
                    {
                        "url": item["downloadURL"],
                        "resolution": src.res,
                        "required": int(inside.sum()),
                        "valid": int((inside & valid).sum()),
                    }
                )
        save(w / "coverage", result)


def review(i, clubs):
    import snowrecon_east_or as east
    import snowrecon_warners as west

    w = h.folder(i)
    r = R[i]
    zones = {}
    if i in (403, 424):
        with patch.object(h, "parent", parent):
            h.zones(i)
        zones = read(w / "zones")
        url, fields = n.w.URLS["ID-Bonner"], "pin,owner1,owner2"
    elif i in (402, 407, 427):
        url, fields = (
            west.SOURCES["Lake"][0],
            "MapTaxlot,OwnerLine1,MailAdd1,MailAdd2,MailCity,MailState,MailZip,Dwelling",
        )
    elif i == 410:
        url, _, fields = east.SOURCES["Wallowa"]
    elif i == 422:
        url, fields = east.SOURCES["Grant"][0], "MapTaxlot,MNAM,MZON,AIMP"
    elif i == 406:
        url, _, fields = west.SOURCES["Modoc"]
    elif i == 426:
        ut.subdivision(r)
        save(
            w / "review",
            {
                "subdivision": read(W / (r["id"] + ".sub")),
                "zoning": read(W / "Wasatch"),
                "status": "pending_retry (maps.wasatch.utah.gov)",
                "irs": "not_checked — no full cadastral tuple",
                "lots": {},
            },
        )
        return
    elif i == 425:
        klick(i, clubs)
        return
    else:
        assert i in (404, 434, 436)
        url, fields = n.w.URLS["WA"], "ORIG_PARCEL_ID,VALUE_BLDG,VALUE_LAND"
    out = {"source": url, "lots": {}, "zoning": zones or "unknown"}
    try:
        for v, g in nw.query(w, url, fields, bounds=polygon(i).bounds):
            k = str(v[fields.split(",")[0]]).strip()
            if "Taxlot" in v:
                k += "-" + str(v["Taxlot"])
            if k not in r["lots"]:
                continue
            addr = address(
                " ".join(str(v.get(x) or "") for x in ["MailAdd1", "MailAdd2"]),
                v.get("MailCity"),
                v.get("MailState"),
                v.get("MailZip"),
            )
            records = [
                (norm(v[j]), addr)
                for j in ("owner1", "owner2", "OwnerLine1", "MNAM")
                if v.get(j)
            ]
            value = v.get("VALUE_BLDG", v.get("AIMP"))
            out["lots"][k] = {
                "classification": classify(records[0][0]) if records else "unknown",
                "irs": compare(records, clubs),
                "zoning_flag": bool(
                    re.search("resort|club|ski", str(v["MZON"]), re.IGNORECASE)
                )
                if v.get("MZON")
                else None,
                "improved": bool(value) if value is not None else None,
            }
        out["missing"] = sorted(set(r["lots"]) - out["lots"].keys())
    except (ValueError, RuntimeError, requests.RequestException) as ex:
        out["status"] = retry(url, ex)
    save(w / "review", out)


def state(i):
    x = R[i]["id"]
    if x.startswith(("UT-", "NV-")):
        return x[:2]
    if x.startswith("NW-ID"):
        return "ID"
    return {"41": "OR", "53": "WA", "06": "CA"}[x.split("-")[1][:2]]


def needs(i):
    return (
        i in (403, 424, 426, 439)
        or read(h.folder(i) / "footprint")["distance_m"] <= 20000
    )


def checks():
    for st in ("UT", "ID", "CA", "WA", "OR"):
        refs = references(st)
        for i in R:
            if state(i) == st and i != 439 and needs(i):
                review(i, refs)
                print(i, read(h.folder(i) / "review").get("missing"), flush=True)


def verdict(foot, lots):
    if foot["inside"] or any(
        x.get("irs") in ("exact name", "full mailing tuple") for x in lots.values()
    ):
        return "not a lead: resort or club land"
    return "unresolved"


def boundary(ids, depths, tribe):
    return all(
        not tribe[i] and all(v["depth_m"] <= 5 for v in depths[i].values()) for i in ids
    )


def gate():
    w = h.folder(439)
    assert u.qualified(read(W / "439")) and read(w / "review")["lots"].keys() == set(
        block()
    )
    led = read(w / "ledger")["ledger"]
    for k in block():
        assert (
            verdict(read(h.folder(k) / "footprint"), {k: led[k]}) == "unresolved"
            and "irs" in led[k]
        )


def measure():
    gate()
    w = h.folder(439)
    geo = block()
    g = groups()
    fits = {k: fit(p) for k, p in g.items()}
    assert any(u.qualified(x) for x in fits.values())
    nw.e.guard = nw.guard
    travel = n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [("compare", [[k, None, None, sh.geometry.mapping(p)] for k, p in g.items()])],
    )
    z, t, grid = nw.grid(w, geo)
    clipped, info = nw.private(w, geo, z, t)
    area = sh.union_all(list(geo.values()))
    roads = n.roads(area, area.centroid.x)
    assert roads is not None
    depths = {j: {} for j in geo}
    proj = n.w.projector(area.centroid.x)[0]
    for source in ["pad", "sma"]:
        layer = sh.union_all(
            [sh.geometry.shape(x["geometry"]) for x in read(w / source)]
        )
        for j, p in geo.items():
            cut = transform(proj, p.intersection(layer))
            overlap = n.ob.overlap(transform(proj, p), cut)
            depths[j][source] = {
                "area_m2": cut.area,
                "depth_m": overlap["max_depth_m"] if overlap else 0,
            }
    tribe = read(w / "tribal")
    rows = {}
    for key, v in fits.items():
        ids = key.split("+")
        if not u.qualified(v):
            result = {"status": "no_R0_floor"}
        elif not boundary(ids, depths, tribe):
            result = {"status": "boundary_review"}
        else:
            nw.guard()
            with patch.object(nw, "snow", lambda _, current=v: current):
                result = nw.measure(
                    w, key, sh.union_all([clipped[j] for j in ids]), z, t, roads
                )
        rows[key] = dict(
            result,
            fit=v,
            source="USGS 1 m",
            lots=ids,
            travel_km=n.travel(travel, key),
            rule10="unresolved",
            lead=False,
        )
        print(
            key,
            result["status"],
            result.get("return_m"),
            result.get("missing"),
            flush=True,
        )
    save(
        w / "results",
        {
            "layouts": rows,
            "grid": grid,
            "depths": depths,
            "tribal": tribe,
            "details": info,
        },
    )


def bound(i, d):
    import numpy as np

    w = h.folder(i)
    geo = block()
    data = read(w / "lpc")
    assert len(data["items"]) == data["total"]
    matched = []
    for item in data["items"]:
        if "WA_FEMAHQ_2018_D18" not in item["title"]:
            continue
        matched.append(item["boundingBox"])
    proj = n.w.projector(next(iter(geo.values())).centroid.x)[0]
    boxes = [
        transform(
            proj, sh.box(b["minX"], b["minY"], b["maxX"], b["maxY"])
        ).envelope.buffer(10)
        for b in matched
    ]
    x, _y, _X, Y = d["grid"]["bounds"]
    t = h.a.Affine(1, 0, x, 0, -1, Y)
    z = np.load(w / "block.npy", mmap_mode="r")
    # Upper bound only. Treat every same-project envelope plus 10 m as perfect.
    public = sh.union_all(
        [
            sh.geometry.shape(r["geometry"])
            for layer in ["sma", "pad"]
            for r in read(w / layer)
        ]
    )
    mask = np.isfinite(z)
    if boxes:
        mask |= h.a.geometry_mask(boxes, z.shape, t, invert=True, all_touched=True)
    for key, r in d["layouts"].items():
        if r["status"] != "pending_lidar":
            continue
        shape = sh.union_all([geo[k].difference(public) for k in key.split("+")])
        need = h.a.geometry_mask(
            [transform(proj, shape).buffer(5)], z.shape, t, invert=True
        )
        assert int(need.sum()) == r["required"]
        r["missing_at_least"] = int((need & ~mask).sum())
        assert (
            r["missing_at_least"] * 100 > r["required"]
            and r["missing_at_least"] <= r["missing"]
        )
        print(i, key, r["missing_at_least"], int(need.sum()), r["required"])
    d["lpc"] = {
        "total": data["total"],
        "same_project": matched,
        "padding_m": 10,
        "other_project": sorted(
            {
                x["title"].split()[4]
                for x in data["items"]
                if "WA_FEMAHQ_2018_D18" not in x["title"]
            }
        ),
    }


def cluster():
    pairs = {}
    for i, j in itertools.combinations(R, 2):
        if state(i) != state(j):
            assert polygon(i).disjoint(polygon(j))
            continue
        proj = n.w.projector(polygon(i).centroid.x)[0]
        p, q = transform(proj, polygon(i)), transform(proj, polygon(j))
        v = nw.contact(p, q)
        if v["gap_m"] < 5:
            print("close", i, j, v, flush=True)
        if v["connected"]:
            v.update(
                lots=sorted(set(R[i]["lots"] + R[j]["lots"])),
                fit=fit(polygon(i).union(polygon(j))),
            )
        pairs[f"{i}+{j}"] = v
    unions = {
        k: sh.union_all([polygon(int(i)) for i in k.split("+")])
        for k, v in pairs.items()
        if v["connected"]
    }
    travel = n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [
            (
                "compare",
                [[k, None, None, sh.geometry.mapping(p)] for k, p in unions.items()],
            )
        ],
    )
    for k in unions:
        pairs[k].update(travel_km=n.travel(travel, k), lead=False)
    save(W / "pairs", pairs)


def utah():
    for i, r in R.items():
        if state(i) == "UT":
            g = ut.a.geom(ut.county(r), r["lots"])
            v = fit(sh.union_all(list(g.values())))
            save(W / str(i), v)
            print(i, v["n"], v["r2"], flush=True)


def expand():
    w = h.folder(439)
    roots = R[439]["lots"]
    pending = polygon(439)
    selected = set(roots)
    for level in range(5):
        data = list(
            nw.query(
                w,
                KLICK,
                "PARCEL_NUM,NAME,ADDRESS",
                bounds=pending.buffer(0.00025).bounds,
            )
        )
        keys = {
            str(a["PARCEL_NUM"]).strip(): (norm(a["NAME"]), norm(a["ADDRESS"]))
            for a, p in data
        }
        geo = {str(a["PARCEL_NUM"]).strip(): p for a, p in data}
        for k in geo:
            if keys[k] == keys[roots[0]]:
                parts = [p for a, p in data if str(a["PARCEL_NUM"]).strip() == k]
                assert k.isdigit() and len(parts) == 1
        assert all(keys[roots[0]]) and keys[roots[0]] == keys[roots[1]]
        assert selected <= geo.keys()
        same = {
            k
            for k, p in geo.items()
            if keys[k] == keys[roots[0]] and pending.intersects(p) and k not in selected
        }
        proj = n.w.projector(pending.centroid.x)[0]
        fresh = {
            k
            for k in same
            if any(
                nw.contact(transform(proj, geo[k]), transform(proj, geo[j]))[
                    "connected"
                ]
                for j in selected
            )
        }
        print(level, len(data), len(same), len(fresh), pending.bounds, flush=True)
        if not fresh or level == 4:
            break
        selected.update(fresh)
        pending = sh.union_all([geo[k] for k in selected])
    save(w / "scope", sorted(selected))
    save(w / "scopegeo", {k: sh.geometry.mapping(geo[k]) for k in selected})


def close_weber():
    old = read(ut.OUT / (ID + ".json"))
    geo = {k: sh.geometry.shape(g) for k, g in read(W / "weber").items()}
    layouts = {}
    for key, v in old["layouts"].items():
        own = fit(sh.union_all([geo[i] for i in key.split("+")]))
        assert own["floor_m"] == old["floor_m"] and u.qualified(own)
        layouts[key] = dict(v, fit=own, lots=key.split("+"))
    best = ut.a.choose(layouts)
    alt = max(layouts, key=lambda k: layouts[k]["days"])
    assert best == LOTS[0] and alt == "+".join(LOTS[:2])
    return dict(
        ut.a.SITE,
        best=best,
        alternative=alt,
        layouts=layouts,
        flags=old["houses"],
        zoning=old["zoning"],
        rule7=ut.BASE["rule7"],
        travel_km=old["travel_km"],
        rule10="unresolved",
        lead=False,
        outcome="hold",
    )


def reasons(f):
    missing = []
    if f["n"] < 6:
        missing.append(f"{f['n']} stations below 6")
    if f["r2"] is None:
        missing.append("R² unavailable")
    elif f["r2"] < 0.4:
        missing.append(f"R² {f['r2']} below 0.4")
    return missing


def logs():
    u.disk_sample()
    samples = [
        int(x.split()[3]) * 1024
        for x in ((W / "start").read_text() + (W / "disk").read_text()).splitlines()
        if x.startswith("/dev/")
    ]
    records = [
        json.loads(x)
        for i in (404, 439)
        for x in (h.folder(i) / "transfer").read_text().splitlines()
    ]
    size = int((W / "bytes").read_text())
    tiles = sum(r["bytes"] for r in records)
    minimum = min(samples + [r[k] for r in records for k in ("before", "after")])
    if (W / "ranges_reserved").exists():
        size -= tiles
    assert minimum >= 5 * 2**30 and size + tiles <= 2**31
    save(
        OUT / "run.json",
        {
            "start_free": samples[0],
            "minimum_sample": minimum,
            "end_free": samples[-1],
            "reserved_bytes": size + tiles,
            "requests": size,
            "tile_bytes": tiles,
            "limit": 2**31,
            "openskimap": read(W / "pins"),
            "date": ut.date.today().isoformat(),
        },
    )


def evidence():
    w = h.folder(439)
    data = read(w / "results")
    assert set(data["layouts"]) == set(groups())
    for k, p in groups().items():
        assert data["layouts"][k]["fit"] == fit(p)
    bound(439, data)
    ledger = read(w / "ledger")
    for k, v in ledger["ledger"].items():
        if k in data["details"]:
            v["footprint"] = read(h.folder(k) / "footprint")
            v["parts"] = len(sh.get_parts(block()[k]))
            v["area_m2"] = transform(
                n.w.projector(block()[k].centroid.x)[0], block()[k]
            ).area
            v["reason"] = (
                "disconnected parcel parts" if v["parts"] > 1 else "same block"
            )
        else:
            v["reason"] = "different or unverified record"
    return dict(
        data,
        **ledger,
        parcel_shapes=read(w / "scopegeo"),
        sources={
            "sma": h.SMA,
            "pad": "PAD-US 4.0 Washington fee, wa-west/WA.zip",
            "tribal": "TIGER 2025 AIANNH",
            "roads": "TIGER 2025",
            "native": [x["downloadURL"] for x in read(w / "dem")["items"]],
        },
    )


def publish():
    config()
    cards = {}
    data = read(n.ROOT / "docs/snowrecon_access.json")

    def put(d, lines):
        k = d["id"]
        save(OUT / (k + ".json"), d)
        cards[k] = {"tab": d["tab"], "lines": lines}

    d = close_weber()
    v = d["layouts"][d["best"]]
    pair = d["layouts"][d["alternative"]]
    put(
        d,
        [
            f"Weber · hold · smallest terrain option {d['best']}",
            f"{v['return_m']} m return · {v['days']} days. Adding {LOTS[1]} gains {pair['capacity_gain_days']} days. Road reach is unchanged.",
            "All three lots · built_on conflicting. State 1, county 0, Microsoft 0 m². High total values on 230110005 and 230110010.",
            "No Weber zone intersects. Rich trim is FR-40. Verify official boundaries and affiliation.",
        ],
    )
    save(
        OUT / "handoff.json",
        [
            {
                "id": ID,
                "lots": LOTS,
                "ask": "Confirm official resort and club boundaries, affiliation and plat. Reconcile state house indicators with county and footprint records. Check recorded restrictions, mineral reservations, legal crossings, winter service and sale status for the single and pair.",
            }
        ],
    )
    pairs = read(W / "pairs")
    save(OUT / "clusters.json", pairs)
    for i, r in R.items():
        k = r["id"]
        w = h.folder(i)
        fit0 = read(W / str(i))
        foot = read(w / "footprint")
        review = read(w / "review") if needs(i) else None
        decision = verdict(foot, review["lots"] if review else {})
        d = dict(
            r,
            fit=fit0,
            operating=foot,
            lead=False,
            travel_km=n.travel(data, k),
            rule10=decision,
            review=review,
            clusters=[],
        )
        lines = []
        if review:
            d["references"] = read(W / state(i))
            lines.append(
                f"Resort screen · {decision} · mapped distance {foot['distance_m']} m."
            )
            if i == 426:
                lines.append(
                    "Wasatch map timed out. Ownership and zoning unresolved. High market value $5,243,850."
                )
        r2 = fit0["r2"] if fit0["r2"] is not None else "unavailable"
        lines.append(f"Rank {i} · {fit0['n']} stations · R² {r2}")
        for key, x in pairs.items():
            if str(i) in key.split("+") and x["connected"]:
                d["clusters"].append(key)
                assert not u.qualified(x["fit"])
                lines.append(f"Ranks {key} together · {' · '.join(reasons(x['fit']))}.")
        if not u.qualified(fit0):
            assert reasons(fit0)
            d.update(outcome="no_r0_floor", reasons=reasons(fit0))
            lines.append(
                "No R0 floor · " + " · ".join(d["reasons"]) + ". Terrain unmeasured."
            )
        else:
            assert i == 439 and decision == "unresolved"
            d.update(evidence())
            d["outcome"] = d["layouts"][n.key(r["lots"])]["status"]
            lines.append(
                f"Floor {fit0['floor_m']} m · {len(d['layouts'])} same-record layouts."
            )
            lines.append(
                f"Boundary review · {r['lots'][0]} has {d['depths'][r['lots'][0]]['sma']['depth_m']} m of public overlap depth."
            )
            measured = [x for x in d["layouts"].values() if x["status"] == "measured"]
            pending = sum(x["status"] == "pending_lidar" for x in d["layouts"].values())
            lines.append(
                f"{len(measured)} measured · longest return {max(x['return_m'] for x in measured)} m. {pending} lack lidar coverage. {len(d['layouts']) - pending - len(measured)} require boundary review."
            )
        if i == 404:
            d["coverage"] = read(w / "coverage")
            lines.append(
                "Native 1 m coverage · "
                + " and ".join(f"{x['valid']}/{x['required']}" for x in d["coverage"])
                + " cells on the two tiles."
            )
        put(d, lines)
    save(OUT / "cards.json", cards)
    logs()


def main():
    import subprocess
    import sys

    if sys.argv[1:] == ["publish"]:
        publish()
        return
    if sys.argv[1:] != ["collect"]:
        raise ValueError("collect or publish")
    W.mkdir(exist_ok=True)
    with (W / "bytes").open("x") as stream:
        stream.write("0")
    (W / "start").write_text(subprocess.check_output(["df", "-k", "."], text=True))
    (W / "ranges_reserved").touch()
    config()
    n.guard()
    save(
        W / "weber",
        {k: sh.geometry.mapping(v) for k, v in ut.a.geom("Weber", LOTS).items()},
    )
    close_weber()
    triage()
    utah()
    ut.retry("Wasatch", lambda: ut.host("Wasatch"))
    cluster()
    assert [i for i in R if u.qualified(read(W / str(i)))] == [439]
    coverage(404)
    expand()
    klick(439, references("WA"))
    footprints()
    checks()
    gate()
    land()
    transfer(439)
    measure()
    nw.survey("439")
    transfer(404)
    publish()


if __name__ == "__main__":
    main()
