"""Geometry-only acquisitions for the ID / WA private comparison. No title inference."""

import hashlib
from concurrent.futures import ThreadPoolExecutor

import fiona
import numpy as np
import snowrecon_cascades as casc
from snowrecon_gaps88 import edge
from snowrecon_retry90 import (
    D,
    W,
    c,
    f,
    m,
    read,
    save,
    setup,
    sh,
    transform,
)

GROUPS = {
    "Panhandle": ["Boundary", "Bonner", "Kootenai"],
    "Clearwater": ["Clearwater", "Latah", "Idaho"],
    "Salmon": ["Custer", "Lemhi"],
    "Sawtooth-Boise-Payette": ["Boise", "Valley", "Blaine", "Camas", "Elmore", "Adams"],
    "North Cascades": ["Whatcom", "Skagit", "Okanogan"],
    "Central Cascades": ["Chelan", "Snohomish", "King", "Kittitas"],
    "South Cascades": ["Lewis", "Pierce", "Skamania", "Klickitat", "Yakima"],
}


def counties():
    want = {i for group in GROUPS.values() for i in group}
    with fiona.open("zip://" + str(edge.mt.CACHE / "tl_2025_us_county.zip")) as src:
        return {
            r.properties["NAME"]: (r.properties["GEOID"], sh.geometry.shape(r.geometry))
            for r in src
            if r.properties["STATEFP"] in ("16", "53")
            and r.properties["NAME"] in want
            and (r.properties["STATEFP"] == "53")
            == (
                r.properties["NAME"]
                in {i for k, v in GROUPS.items() if k.endswith("Cascades") for i in v}
            )
        }


def parcel_url(name):
    if name == "Adams":
        return "https://services1.arcgis.com/Qqv4dYPC8Vv8e3c3/ArcGIS/rest/services/D3_Parcels/FeatureServer/4"
    return m.source(name)[0]


def geom(url, where, area, folder, reverse=False):
    folder.mkdir(exist_ok=True)
    index = folder / "ids"
    if not index.exists():
        d = m.post(
            url,
            where=where,
            geometry=",".join(map(str, area.bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=4326,
            returnIdsOnly="true",
        )
        save(index, sorted(d["objectIds"] or []))
    ids = read(index)
    print(folder.name, len(ids), flush=True)
    size = 1900 if url == f.URL else 700
    field = (
        "FID"
        if folder.name in ("lots-Blaine", "lots-Clearwater", "lots-Adams")
        else "OBJECTID"
    )
    offsets = range(0, len(ids), size)
    for pos in reversed(offsets) if reverse else offsets:
        if int((W / "bytes").read_text()) > 1780000000:
            raise SystemExit("meter stop")
        batch = ids[pos : pos + size]
        path = folder / str(pos)
        if path.exists():
            continue
        data = m.post(
            url,
            objectIds=",".join(map(str, batch)),
            outFields=field,
            outSR=4326,
            geometryPrecision=8,
            f="geojson",
        )
        if len(data["features"]) != len(batch):
            raise ValueError("partial")
        shapes = [
            sh.geometry.shape(r["geometry"])
            for r in data["features"]
            if r.get("geometry")
        ]
        path.write_bytes(sh.GeometryCollection(shapes).wkb)
    (folder / "done").touch()


def acquire(wa=False):
    regions = counties()

    def one(job):
        name, url, where, area = job
        if (W / name / "done").exists():
            return
        try:
            geom(url, where, area, W / name)
        except (ValueError, KeyError, OSError) as e:
            print("blocked", name, type(e).__name__, flush=True)

    jobs = []
    for k, names in GROUPS.items():
        a = sh.union_all([regions[i][1].envelope for i in names])
        jobs.append(
            ("sma-" + k, c.park.SMA, "ADMIN_AGENCY_CODE NOT IN ('PVT','UND','UNK')", a)
        )
        if not k.endswith("Cascades"):
            jobs.append(("idl-" + k, m.u.IDL, "MGMT_AGNCY='PRIVATE'", a))
    for k in (
        "Adams",
        "Boundary",
        "Clearwater",
        "Idaho",
        "Valley",
        "Boise",
        "Bonner",
        "Blaine",
        "Elmore",
        "Camas",
        "Latah",
        "Kootenai",
    ):
        url = parcel_url(k)
        jobs.append(
            (
                "lots-" + k,
                url,
                ("County='" + k + "'") if url == m.adapter.STATE[0] else "1=1",
                regions[k][1],
            )
        )
    if wa:
        jobs = [
            (
                "lots-" + name,
                f.URL,
                "COUNTY_NM='" + str(int(code[2:])) + "'",
                regions[name][1],
            )
            for code, name in casc.codes().items()
            if code.startswith("53")
        ]
    with ThreadPoolExecutor(5) as ex:
        list(ex.map(one, jobs))


def valid(items):
    items = np.asarray(items, dtype=object)
    bad = ~sh.is_valid(items)
    items[bad] = sh.make_valid(items[bad])
    parts = sh.get_parts(items)
    return parts[sh.area(parts) > 0]


def source(folder):
    assert (folder / "done").exists()
    batches = [
        sh.get_parts(sh.from_wkb(p.read_bytes())) for p in sorted(folder.glob("[0-9]*"))
    ]
    return np.concatenate(batches) if batches else np.array([], dtype=object)


def mask(tree, box):
    items = tree.geometries[tree.query(box)]
    return sh.union_all(valid(sh.clip_by_rect(items, *box.buffer(0.00001).bounds)))


def cut(area, private, blocked):
    if private is not None:
        area = area.intersection(private)
    for layer in blocked:
        if area.is_empty:
            break
        area = area.difference(layer)
    return sh.union_all(valid([area]))


def tiles(region, name, county, fee, tribal, sma, idl):
    folder = W / ("lots-" + name)
    dest = W / ("union-" + name)
    dest.mkdir(exist_ok=True)
    proxy = name in ("Custer", "Lemhi")
    features = [county] if proxy else source(folder)
    tree = sh.STRtree(valid(features))
    cx = county.bounds
    bounds = np.floor(np.array(cx) * 10).astype(int)
    digest = hashlib.sha256()
    area = 0
    n = 0
    for i in range(bounds[0], bounds[2] + 1):
        for j in range(bounds[1], bounds[3] + 1):
            box = sh.box(i / 10, j / 10, (i + 1) / 10, (j + 1) / 10)
            refs = tree.query(box)
            if not len(refs) or not county.intersects(box):
                continue
            path = dest / f"{i}_{j}"
            if path.exists():
                p = sh.from_wkb(path.read_bytes())
            else:
                land = box.intersection(county)
                if idl is not None:
                    land = land.intersection(mask(idl, box))
                if not land.area:
                    continue
                lots = sh.union_all(
                    valid(sh.clip_by_rect(tree.geometries[refs], *box.bounds))
                )
                p = cut(lots, land, [mask(t, box) for t in [tribal, sma, fee]])
                if not p.area:
                    continue
                path.write_bytes(p.wkb)
            n += 1
            area += transform(edge.xy, p).area
            digest.update(p.wkb)
    result = {
        "source": m.u.IDL
        if proxy
        else f.URL
        if region.endswith("Cascades")
        else parcel_url(name),
        "status": "parcel source restricted" if proxy else "parcel union",
        "features": 0 if proxy else len(features),
        "requested": None if proxy else len(read(folder / "ids")),
        "tiles": n,
        "area_m2": area,
        "sha256": digest.hexdigest(),
    }
    save(dest / "result", result)
    print(name, len(features), n, area, flush=True)


def build(state):
    shapes = counties()
    with fiona.open("zip://" + str(edge.mt.CACHE / "tl_2025_us_aiannh.zip")) as src:
        tribal = sh.STRtree(
            valid(
                [
                    sh.geometry.shape(r.geometry)
                    for r in src.filter(bbox=(-125, 41, -111, 50))
                ]
            )
        )
    if state == "WA":
        fee = sh.STRtree(
            valid([transform(casc.inverse, x) for x in casc.fees("WA")[0].geometries])
        )
    else:
        fee = sh.STRtree(
            valid([transform(edge.ll, x) for x in c.surfaces("ID")[1].geometries])
        )
    jobs = []
    for region, names in GROUPS.items():
        if region.endswith("Cascades") != (state == "WA"):
            continue
        sma = sh.STRtree(valid(source(W / ("sma-" + region))))
        idl = (
            sh.STRtree(valid(source(W / ("idl-" + region)))) if state == "ID" else None
        )
        for name in names:
            if (
                name in ("Lemhi", "Custer") or (W / ("lots-" + name) / "done").exists()
            ) and not (W / ("union-" + name) / "result").exists():
                jobs.append((region, name, shapes[name][1], fee, tribal, sma, idl))
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda job: tiles(*job), jobs))


def report():
    groups = {}
    for region, names in GROUPS.items():
        entries = {name: read(W / ("union-" + name) / "result") for name in names}
        eligible = [v for v in entries.values() if v["status"] == "parcel union"]
        groups[region] = {
            "counties": entries,
            "features": sum(x["features"] for x in eligible),
            "sha256": hashlib.sha256(
                b"".join(bytes.fromhex(x["sha256"]) for x in eligible)
            ).hexdigest()
            if eligible
            else None,
            "area_m2": sum(x["area_m2"] for x in eligible) if eligible else None,
            "sma_features": len(read(W / ("sma-" + region) / "ids")),
            "idl_features": len(read(W / ("idl-" + region) / "ids"))
            if region in list(GROUPS)[:4]
            else None,
        }
    save(
        D / "unions.json",
        {
            "groups": groups,
            "idl": m.u.IDL,
            "sma": c.park.SMA,
            "tribal": "TIGER 2025 AIANNH",
            "fee": "PAD-US 4.0 non-private fee",
        },
    )


if __name__ == "__main__":
    import sys

    setup()
    if sys.argv[-1] == "report":
        report()
    elif sys.argv[-1] in ["WA", "ID"]:
        build(sys.argv[-1])
    else:
        acquire("wa" in sys.argv)
