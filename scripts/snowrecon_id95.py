"""Idaho public parcel verification and private traversal. No title data on disk."""

import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import lru_cache
from itertools import chain
from unittest.mock import patch

import numpy as np
from scipy import ndimage
from snowrecon_recovery93 import (
    W,
    base,
    blocks,
    g,
    m,
    r,
    read,
    save,
    scan,
    sh,
    transform,
    u,
)

D = scan.D.parent / "id95"
OLD = D.parent / "recovery93"
GROUPS = {
    "Salmon": ["Custer", "Lemhi"],
    "Big Hole": ["Fremont", "Teton", "Madison", "Bonneville", "Clark"],
    "Caribou": ["Bannock", "Caribou", "Franklin", "Bear Lake"],
    "Albion": ["Cassia", "Twin Falls"],
}


def setup():
    r.setup()
    D.mkdir(exist_ok=True)
    g.D = D
    u.GROUPS = blocks.GROUPS = scan.GROUPS = GROUPS
    blocks.D = scan.D = D


def schema():
    url = read(OLD / "sources.json")["counties"]["Custer"]["alternate"]["url"].rsplit(
        "/", 1
    )[0]
    layers = g.get(url)["layers"]
    records = {}
    for c in chain.from_iterable(GROUPS.values()):
        if c == "Lemhi":
            link = read(OLD / "sources.json")["subset"]["url"]
        else:
            links = [
                url + "/" + str(t["id"])
                for t in layers
                if t["name"].replace("_", " ") == c + " County Parcels"
            ]
            link = links[0] if links else m.source(c)[0]
        meta = g.get(link)
        sql = f"County='{c}'" if link == m.adapter.STATE[0] else "1=1"
        fields = [x["name"] for x in meta["fields"]]
        count = m.post(link, where=sql, returnCountOnly="true")["count"]
        print(c, count, fields[:23], flush=True)
        records[c] = {"url": link, "sql": sql, "fields": fields, "count": count}
        save(W / "schema", records)


def surface(region):
    area = sh.union_all([u.counties()[i][1].envelope for i in GROUPS[region]])
    for prefix, url, sql in [
        ("sma", u.c.park.SMA, "ADMIN_AGENCY_CODE NOT IN ('PVT','UND','UNK')"),
        ("idl", m.u.IDL, "MGMT_AGNCY='PRIVATE'"),
    ]:
        u.geom(url, sql, area, W / (prefix + "-" + region))


def acquire(c):
    path = W / ("lots-" + c)
    path.mkdir(exist_ok=True)
    src = read(W / "schema")[c]
    if not src["count"]:
        return
    if not (path / "ids").exists():
        ids = sorted(
            m.post(src["url"], where=src["sql"], returnIdsOnly="true")["objectIds"]
        )
        assert len(set(ids)) == len(ids) == src["count"]
        save(path / "ids", ids)
    ids = read(path / "ids")
    for offset in range(0, len(ids), 1500):
        dest = path / str(offset)
        if dest.exists():
            continue
        batch = ids[offset : offset + 1500]
        d = m.post(
            src["url"],
            objectIds=",".join(map(str, batch)),
            outFields="OBJECTID",
            outSR=4326,
            geometryPrecision=9,
            f="geojson",
        )
        assert sorted(x["properties"]["OBJECTID"] for x in d["features"]) == batch
        dest.write_bytes(
            sh.GeometryCollection(
                [
                    sh.geometry.shape(x["geometry"])
                    for x in d["features"]
                    if x["geometry"]
                ]
            ).wkb
        )
    (path / "done").touch()
    print(c, len(ids), flush=True)


def masks():
    areas = u.counties()
    trees = base(False)
    for region in list(GROUPS)[1:]:
        surface(region)
        sma, idl = [
            sh.STRtree(u.valid(u.source(W / (p + "-" + region))))
            for p in ("sma", "idl")
        ]
        with ThreadPoolExecutor(3) as pool:
            jobs = {c: pool.submit(acquire, c) for c in GROUPS[region]}
            for c, future in jobs.items():
                try:
                    future.result()
                except (ValueError, OSError, KeyError, AssertionError) as e:
                    print(c, type(e).__name__, flush=True)
                    continue
                if not (W / ("lots-" + c) / "done").exists():
                    continue
                with patch.object(
                    u, "parcel_url", lambda name: read(W / "schema")[name]["url"]
                ):
                    u.tiles(
                        region, c, areas[c][1], trees["pad"], trees["tribal"], sma, idl
                    )


def get_dem(keys):
    import requests

    for key in keys:
        if scan.dem(key):
            continue
        url = scan.edge.mt.AWS + key + "/USGS_13_" + key + ".tif"
        r.guard()
        with requests.get(url, timeout=90, stream=True) as res:
            res.raise_for_status()
            size = int(res.headers["Content-Length"])
            if int((W / "bytes").read_text()) + size > 1750000000:
                break
            temp = W / (key + ".partial")
            with temp.open("wb") as out:
                for chunk in res.iter_content(262144):
                    m.n.locked_reserve(len(chunk))
                    out.write(chunk)
            assert temp.stat().st_size == size
            temp.rename(W / (key + ".tif"))
            print(key, size, flush=True)


def corridor_rows(region):
    return read(
        (OLD if region == "Salmon" else D) / region.replace(" ", "-") / "corridors.json"
    )


def contacts(region, c):
    file = W / (c + ".evidence")
    if file.exists():
        return read(file)
    folder = W / ("lots-" + c)
    src = read(W / "schema")[c]
    traces = {}
    geom = u.source(folder)
    ordered = read(folder / "ids")
    ids = [
        i
        for path in sorted(folder.glob("[0-9]*"))
        for i in ordered[int(path.name) : int(path.name) + 1500]
    ]
    assert len(geom) == len(ids)
    tree = sh.STRtree(geom)
    anchors = set()
    for x in corridor_rows(region):
        line = transform(scan.edge.ll, sh.LineString(x["line"]))
        share = {}
        for idx in tree.query(line):
            part = sh.make_valid(geom[idx]).intersection(line)
            if part.length > 0:
                share[int(idx)] = part.length / line.length
                anchors.add(int(idx))
        if share:
            traces[x["rank"]] = share
    print(c, "roots", len(anchors), flush=True)
    if not anchors:
        return {}
    records = {}

    def fetch(indices):
        pending = sorted(set(indices) - records.keys())
        for batch in r.c.a.chunks(pending, 400):
            data = m.post(
                src["url"],
                objectIds=",".join(str(ids[i]) for i in batch),
                outFields="OBJECTID,Parcel_ID,Owner",
                outSR=4326,
                geometryPrecision=9,
                f="geojson",
            )
            lookup = {x["properties"]["OBJECTID"]: x for x in data["features"]}
            for j in batch:
                f = lookup[ids[j]]
                assert sh.geometry.shape(f["geometry"]).equals_exact(geom[j], 0)
                v = f["properties"]
                k = str(v["Parcel_ID"] or "").strip()
                if not re.fullmatch(r"(?=.*\d{3})[A-Za-z0-9. -]{3,45}", k):
                    k = None
                token = scan.edge.ob.normalize(v.get("Owner") or "")
                pub = bool(token and m.adapter.PUBLIC.search(token))
                flags = {
                    "public": pub if token else None,
                    "recorded_class": g.classify(token) if token else "unknown",
                    "improved": None,
                    "high_value": None,
                }
                records[j] = (k, token if not pub and k else None, flags)

    fetch(anchors)
    projected = {}

    def shape(j):
        if j not in projected:
            projected[j] = transform(scan.edge.xy, sh.make_valid(geom[j]))
        return projected[j]

    ledger = {}
    active = set(anchors)
    for depth in range(5):
        nearby = {}
        for i in sorted(active - ledger.keys()):
            a = shape(i)
            nearby[i] = [
                int(j)
                for j in tree.query(geom[i].envelope.buffer(0.00012))
                if i != j and a.distance(shape(int(j))) <= 5
            ]
        fetch({j for v in nearby.values() for j in v})
        for i, others in nearby.items():
            links = ledger[i] = []
            a = shape(i)
            for j in others:
                b = shape(j)
                k, t, flags = records[j]
                same = g.same(t, records[i][1]) if t and records[i][1] else None
                length = a.boundary.intersection(b.boundary).length
                links.append(
                    dict(
                        lot=k,
                        shared_m=length,
                        gap_m=a.distance(b),
                        overlap_m2=a.intersection(b).area,
                        same_record=same,
                        **flags,
                    )
                )
                if depth < 4 and same and length:
                    active.add(j)

    counts = Counter(v[0] for v in records.values())
    usable = {
        i: records[i][0] for i in active if records[i][0] and counts[records[i][0]] == 1
    }
    result = {
        "traces": {
            rank: {
                "share": {usable[i]: v for i, v in shares.items() if i in usable},
                "unkeyed": [v for i, v in shares.items() if i not in usable],
            }
            for rank, shares in traces.items()
        },
        "unkeyed_contacts": [ledger[i] for i in sorted(anchors) if i not in usable],
        "contacts": {k: ledger[i] for i, k in usable.items()},
        "flags": {k: records[i][2] for i, k in usable.items()},
        "groups": {
            k: sorted(
                l for j, l in usable.items() if g.same(records[i][1], records[j][1])
            )
            for i, k in usable.items()
        },
    }
    save(
        W / (c + ".geo91"),
        {k: sh.geometry.mapping(sh.make_valid(geom[i])) for i, k in usable.items()},
    )
    save(file, result)
    print(c, len(usable), sum(bool(v) for v in result["groups"].values()), flush=True)
    return result


def public_catalog():
    out = {}
    for c, term in [("Cassia", "parcel"), ("Custer", "zoning"), ("Lemhi", "zoning")]:
        data = g.get(
            "https://www.arcgis.com/sharing/rest/search",
            q=f'title:"{c}" AND {term} AND type:"Feature Service"',
            num=100,
        )
        matches = [
            v["url"]
            for v in data["results"]
            if v.get("url")
            and term in v["title"].lower()
            and c.lower() in v["title"].lower()
        ]
        out[c] = matches
        print(c, [x.split("/")[-2] for x in matches][:15], flush=True)
        save(W / "catalog", out)


def triage(region):
    folder = blocks.where(region)
    folder.mkdir(exist_ok=True)
    (W / region).mkdir(exist_ok=True)
    available = {
        c: read(W / ("union-" + c) / "result")
        for c in GROUPS[region]
        if (W / ("union-" + c) / "result").exists()
    }
    manifest = folder / "unions.json"
    save(manifest, {"groups": {region: {"counties": available}}})
    with (
        patch.object(scan, "prior", folder),
        patch.dict(GROUPS, {region: list(available)}),
    ):
        table = scan.files(region)
        for i, j in sorted(table):
            try:
                scan.scan((region, i, j, table))
            except EmptyBand:
                import zlib

                z, _t, tiles = scan.window(i, j)
                core = z[300:-300, 300:-300]
                rec = {
                    "tiles": tiles,
                    "core_cells": int(core.size),
                    "valid": int(np.isfinite(core).sum()),
                    "origins": 0,
                    "paths": [],
                    "status": "no connected private grade band with enough relief",
                }
                (W / region / f"{i}_{j}.z").write_bytes(
                    zlib.compress(json.dumps(rec).encode())
                )
        scan.rank(region)


def prep(region):
    root = blocks.where(region)
    root.mkdir(exist_ok=True)
    if region == "Salmon":
        save(root / "corridors.json", corridor_rows(region))
    data = {}
    for c in GROUPS[region]:
        if not (W / ("lots-" + c) / "done").exists():
            continue
        v = contacts(region, c)
        if v:
            data[c] = v
    save(root / "contacts.json", data)
    blocks.layers(region)
    blocks.layouts(region)


original_polygon = scan.polygon


@lru_cache(None)
def engine():
    import ctypes
    import subprocess
    from pathlib import Path

    source = Path(__file__).with_name("snowrecon_id95_d8.c")
    import os
    import tempfile

    sdk = Path("/Library/Developer/CommandLineTools/SDKs/MacOSX15.sdk")
    env = os.environ.copy()
    if sdk.exists():
        env.setdefault("SDKROOT", str(sdk))
    with tempfile.TemporaryDirectory() as folder:
        lib = Path(folder) / "d8.so"
        subprocess.run(
            ["cc", "-O3", "-fPIC", "-shared", str(source), "-o", str(lib)],
            check=True,
            env=env,
        )
        fn = ctypes.CDLL(str(lib)).retain
    fn.argtypes = [
        ctypes.c_void_p,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_double,
        ctypes.c_void_p,
    ]
    return fn


def possible(z):
    heights = np.ascontiguousarray(z, dtype="float64")
    mask = np.zeros(z.shape, dtype=bool)
    assert z.size < 2**31 and min(z.shape) >= 3
    if engine()(heights.ctypes.data, *z.shape, scan.MIN - 1e-6, mask.ctypes.data):
        raise MemoryError
    return mask


class EmptyBand(Exception):
    pass


def limited(table, i, j):
    z, t, _ = scan.window(i, j)
    mask = possible(z)
    if not mask.any():
        raise EmptyBand
    from rasterio.features import shapes

    mask = ndimage.maximum_filter(mask, size=7)
    cover = sh.union_all(
        [
            sh.geometry.shape(obj)
            for obj, _ in shapes(mask.astype("uint8"), mask=mask, transform=t)
        ]
    )
    p = original_polygon(table, i, j)
    clip = sh.box(*scan.rio.transform.array_bounds(*z.shape, t)).buffer(-1010)
    q = p.intersection(cover).intersection(clip)
    polygons = [
        part
        for part in sh.get_parts(sh.get_parts(q))
        if part.geom_type == "Polygon" and part.area
    ]
    if not polygons:
        raise EmptyBand
    return sh.union_all(polygons)


def run(region):
    with (
        patch.object(scan, "polygon", limited),
        patch.object(scan, "window", lru_cache(1)(scan.window)),
    ):
        triage(region)


TARGETS = (
    "Kelly Canyon",
    "Pebble Creek",
    "Pomerelle",
    "Magic Mountain",
    "Grand Targhee",
    "Beaver Mountain",
    "Lost Trail",
)


@lru_cache(None)
def resorts():
    polys = {}
    box = sh.box(-117, 41, -109, 46)
    path = next((scan.edge.mt.CACHE.parent / "openskimap").glob("78b31b*.geojson"))
    for line in path.open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        feature = json.loads(line.strip().rstrip(b","))
        props = feature["properties"]
        if props["status"] != "operating" or not props.get("name"):
            continue
        shape = sh.geometry.shape(feature["geometry"])
        if not box.intersects(shape):
            continue
        polys[props["name"]] = sh.make_valid(shape)
    named = {
        k: next((s for name, s in polys.items() if k in name), None) for k in TARGETS
    }
    assert all(named.values())
    save(
        D / "operating.json",
        {k: {"status": "operating", "geometry": p.geom_type} for k, p in named.items()},
    )
    return named


@lru_cache(None)
def operating_shapes():
    src = read(W / "shapes")
    return sh.STRtree([sh.from_wkb(x["g"]) for x in src]), src


def check(geo, token, clubs):
    named = resorts()
    project = r.b.n.w.projector(geo.centroid.x)[0]
    p = transform(project, geo)
    gaps = {k: p.distance(transform(project, q)) for k, q in named.items()}
    # The footprint index also includes unnamed areas and duplicate labels.
    tree, rows = operating_shapes()
    near = area = False
    for j in tree.query(geo.buffer(0.002).envelope):
        distance = p.distance(transform(project, tree.geometries[j]))
        if rows[j]["kind"] == "ski_areas":
            area |= distance <= 5
        else:
            near |= distance <= 30
    operator = token in g.operating() if token else None
    club = token in clubs if token else None
    status = g.gate.land_status(
        inside=area,
        affiliated=operator,
        near=near,
        irs_category="ski_or_club" if club else None,
    )
    return {
        "land": status,
        "gap_m": gaps,
        "inside_or_5m": area,
        "run_or_lift_within_30m": near,
        "operating_name": operator,
        "irs_club": club,
        "mail_match": None,
    }


def screens(region):
    root = blocks.where(region)
    data = read(root / "contacts.json")
    clubs = g.exempt("id")
    for c, d in data.items():
        src = read(W / "schema")[c]
        g.SERV[c] = (src["url"], "Parcel_ID", "Owner", "", "")
        geo = read(W / (c + ".geo91"))
        cuts = read(W / (c + ".cuts"))
        screen = d["screen"] = {}
        for ids in r.c.a.chunks(list(geo), 30):
            rows = g.roots(c, ids)
            for i, (p, t, flags) in rows.items():
                assert p.equals(sh.geometry.shape(geo[i]))
                assert bool(t) == bool(d["groups"][i])
                screen[i] = check(p, t[0] if t else None, clubs)
                d["flags"][i]["layers"] = cuts[i]["layers"]
        save(root / "contacts.json", data)
        print(c, len(screen), flush=True)


def zone():
    out = read(W / "catalog")
    status = {}
    for c in ("Cassia", "Custer", "Lemhi"):
        status[c] = []
        for url in out[c]:
            res = r.b.rb.checked(url, params={"f": "json"}, timeout=35).json()
            info = {"url": url, "error": res.get("error", {}).get("code")}
            if c == "Custer":
                info["layers"] = [x["name"] for x in res.get("layers", [])][:10]
            status[c].append(info)
    save(W / "zone", status)


def verified(ids, d):
    return bool(ids) and all(
        set(ids) <= set(d["groups"].get(i, []))
        and isinstance(d["contacts"].get(i), list)
        for i in ids
    )


def plan():
    import snowrecon_native91 as old
    import snowrecon_report91 as previous

    cites, measured = old.history()

    for path in (D.parent / "private91").glob("*/layouts.json"):
        for v in read(path).values():
            for i in v["ids"]:
                cites[i].add(str(path.relative_to(g.ROOT)))
            if v.get("terrain", {}).get("return_m") is not None:
                measured.add(frozenset(v["ids"]))
    rows = {}
    eligible = []
    for region in GROUPS:
        dest = blocks.where(region)
        data = read(dest / "contacts.json")
        corr = read(dest / "corridors.json")
        for k, x in read(dest / "layouts.json").items():
            d = data[x["county"]]
            ids = x["ids"]
            x.update(
                region=region, previous={i: sorted(cites[i]) for i in ids if cites[i]}
            )
            rows[k] = x
            x["lot_checks"] = {
                i: dict(
                    d["screen"][i],
                    **{a: b for a, b in d["flags"][i].items() if a != "layers"},
                )
                for i in ids
            }
            lands = [t["land"] for t in x["lot_checks"].values()]
            x["land"] = (
                g.gate.EXCLUDED
                if g.gate.EXCLUDED in lands
                else "operating land review"
                if "operating land review" in lands
                else "unresolved"
            )
            x["ownership"] = (
                "same record" if verified(ids, d) else "ownership_unverified"
            )
            if x["land"] == g.gate.EXCLUDED:
                x["status"] = g.gate.EXCLUDED
            if x["status"] != "qualified":
                continue
            if not verified(ids, d):
                x["status"] = "ownership_unverified"
                continue
            if frozenset(ids) in measured:
                x["status"] = "previous measurement"
                continue
            best = min(int(i) for i, mv in x["outside_m"].items() if mv == 0)
            x["complete_rank"] = best
            x["status"] = "deferred"
            eligible.append(
                (
                    region != "Salmon",
                    len(ids) > 3,
                    -corr[best - 1]["drop_m"],
                    -len(ids),
                    k,
                )
            )
    previous.citations(rows)
    footprints = {}
    grids = defaultdict(list)
    for *_, k in sorted(eligible)[:15]:
        x = rows[k]
        cuts = read(W / (x["county"] + ".cuts"))
        geom = transform(
            scan.edge.ll, sh.union_all([sh.from_wkb(cuts[i]["geom"]) for i in x["ids"]])
        )
        footprints[k] = sh.geometry.mapping(geom)
        label = next(
            (
                j
                for j, items in grids.items()
                if any(geom.intersection(p).area for p in items)
            ),
            f"id95-{len(grids):02}",
        )
        x.update(grid=label, status="pending_lidar")
        grids[label].append(geom)
        print(label, k, flush=True)
    save(W / "plans", rows)
    save(W / "footprints", footprints)
    save(W / "jobs", {j: r.b.n.row(j, sh.union_all(v)) for j, v in grids.items()})


def native():
    if not read(W / "jobs"):
        return
    r.c.west.metadata()
    r.c.native()
    g.measure()


if __name__ == "__mp_main__":
    r.c.a.e.guard = r.guard
    r.c.a.e.WORK = W


def outcome(row, records):
    if "Lemhi" in row.get("counties", []):
        return (
            "ownership_unverified"
            if row["subset"]["polygons"]
            else "no_open_parcel_geometry"
        )
    matched = []
    for c, d in records.items():
        trace = d["traces"].get(str(row["rank"]))
        if not trace:
            continue
        ids = list(trace["share"])
        if trace["unkeyed"] or not ids or any(not d["groups"][i] for i in ids):
            return "ownership_unverified"
        if not verified(ids, d):
            return "multi_owner_assemblage"
        matched.append(c)
    if len(matched) != 1:
        return "ownership_unverified"
    return "recorded match"


def result():

    rows = read(W / "plans")
    polygons = {p.stem: read(p) for p in W.glob("*.geo91")}
    shapes = {
        k: sh.union_all([sh.geometry.shape(polygons[x["county"]][i]) for i in x["ids"]])
        for k, x in rows.items()
    }
    for region in GROUPS:
        for x in corridor_rows(region):
            shapes[region + str(x["rank"])] = transform(
                scan.edge.ll, sh.LineString(x["line"])
            ).buffer(0.000001)
    travel = g.prev.travel(shapes)
    summary = {
        "status": "partial",
        "checked": date.today().isoformat(),
        "groups": {},
        "controls": read(OLD / "summary.json")["controls"],
        "calibration": read(g.ROOT / "data/s2p90/control.json"),
        "module": scan.PIN,
        "gate_sha256": r.c.SHA,
        "module_commit": "a8a6190304bbed36aa25f69bd970aec3e0c485b7",
        "bytes": int((W / "bytes").read_text()),
        "free_bytes": [int(l.split()[0]) for l in (W / "df").read_text().splitlines()],
        "alaska": "closed: no 1 m coverage (Kenai 0 hits, #594/#584) + AWDB location-blocked",
    }
    assert summary["bytes"] <= 2**31 and min(summary["free_bytes"]) >= 6 * 2**30
    grids = {}
    sites = {}
    for region in GROUPS:
        root = blocks.where(region)
        records = read(root / "contacts.json")
        corr = corridor_rows(region)
        layouts = {k: v for k, v in rows.items() if v["region"] == region}
        for k, x in layouts.items():
            x["travel"] = travel[k]
            if "grid" not in x:
                continue
            label = x["grid"]
            identity = W / (label + ".identity")
            checks = read(identity) if identity.exists() else []
            grids[label] = {"info": read(W / (label + ".info")), "identity": checks}
            t = x["terrain"] = read(W / (k + ".result"))
            if t["missing"]:
                continue
            assert checks and all(
                a["resolution_m"] == 1 and not a["different"] for a in checks
            )
            t.update(
                cat_clear=t["routes"]["cat"]["clear"],
                return_clear=t["routes"]["return"]["clear"],
                shortfall_m=150 - t["return_m"],
            )
            x["status"] = g.gate.decision(
                r.f.inputs(t),
                x["fit"],
                native_verified=True,
                lots=[records[x["county"]]["flags"][i]["layers"] for i in x["ids"]],
                cat_clear=t["cat_clear"],
                descent_clear=t["return_clear"],
                land=x["land"],
            )
            assert x["status"] != "pass"
        save(
            root / "layouts.json",
            dict(
                sorted(
                    layouts.items(), key=lambda item: item[1]["land"] == g.gate.EXCLUDED
                )
            ),
        )
        statuses = Counter()
        for row in corr:
            rank = row["rank"]
            key = region + str(rank)
            status = outcome(row, records)
            statuses[status] += 1
            refs = [k for k, x in layouts.items() if rank in x["ranks"]]
            lots = {
                i: dict(
                    d["screen"][i],
                    **{a: v for a, v in d["flags"][i].items() if a != "layers"},
                )
                for d in records.values()
                for i in d["traces"].get(str(rank), {}).get("share", {})
            }
            sites[key.replace(" ", "-")] = {
                "region": region,
                "rank": rank,
                "status": status,
                "county": row.get("counties")
                or [c for c, d in records.items() if str(rank) in d["traces"]],
                "travel": travel[key],
                "line": row["line"],
                "drop_m": row["drop_m"],
                "upper_m": row["upper"]["upper_m"],
                "lots": lots,
                "excluded": any(x["land"] == g.gate.EXCLUDED for x in lots.values()),
                "outcomes": Counter(layouts[k]["status"] for k in refs),
                "native": {
                    k: layouts[k]
                    for k in refs
                    if "grid" in layouts[k] and layouts[k]["outside_m"][str(rank)] == 0
                },
            }
        info = summary["groups"][region] = {
            "traces": len(corr),
            "outcomes": statuses,
            "layouts": Counter(x["status"] for x in layouts.values()),
        }
        if region != "Salmon":
            coverage = read(root / "coverage.json")
            info.update(
                windows=len(coverage["windows"]),
                missing=sum(not v["valid"] for v in coverage["windows"].values()),
                bottoms=coverage["distinct_bottoms"],
            )
    save(
        D / "manual.json",
        {
            "checked": summary["checked"],
            "sources": ["sources.json", "../recovery93/sources.json"],
            "ambiguous_adjoining": {
                c: sorted(
                    {
                        edge["lot"]
                        for links in d["contacts"].values()
                        for edge in links
                        if edge["same_record"]
                        and edge["shared_m"]
                        and edge["lot"] not in d["groups"]
                    }
                )
                for region in GROUPS
                for c, d in read(blocks.where(region) / "contacts.json").items()
            },
            "traces": {
                k: v["status"]
                for k, v in sites.items()
                if v["status"] in ("no_open_parcel_geometry", "ownership_unverified")
            },
        },
    )
    info = read(W / "schema")
    for v in info.values():
        fields = v.pop("fields")
        v.update(
            parcel_key="Parcel_ID" if "Parcel_ID" in fields else None,
            recorded_field="Owner" if "Owner" in fields else None,
        )
    save(
        D / "sources.json",
        {
            "checked": summary["checked"],
            "counties": info,
            "catalog": read(W / "zone"),
            "zoning": {
                "Custer": "unknown, catalog result refers to Montana (WKID 6514)",
                "Lemhi": "unknown, no matching public catalog layer",
            },
            "operating": read(W / "pins"),
            "custer_planning": "https://custercountyidaho.org/departments/planning-and-zoning/",
            "custer_plan_map": "https://custercountyidaho.org/documents/comprehensive-plan-map/",
        },
    )
    save(D / "grids.json", grids)
    save(
        D / "sites.json",
        dict(sorted(sites.items(), key=lambda item: item[1]["excluded"])),
    )
    save(D / "summary.json", summary)
    print(summary["groups"])


def collect():
    schema()
    surface("Salmon")
    acquire("Custer")
    if not (W / "shapes").exists():
        m.footprints()
    prep("Salmon")
    screens("Salmon")
    public_catalog()
    zone()
    masks()
    get_dem(["n44w112", "n43w112", "n43w115", "n43w113"])
    for region in list(GROUPS)[1:]:
        run(region)
        prep(region)
        screens(region)


if __name__ == "__main__":
    setup()
    steps = {"collect": collect, "plan": plan, "native": native, "result": result}
    for step in sys.argv[1:] or steps:
        steps[step]()
