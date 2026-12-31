"""R0-first Montana and Wyoming USFS inventory. Evidence only."""

import requests, time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import threading
import os, subprocess
from snowrecon_rank_mt63 import PIN, pinned
import sys, json, hashlib, re
from pathlib import Path
from unittest.mock import patch
from collections import Counter
import numpy as np
import shapely as sh
from shapely.ops import transform
import fiona
import snowrecon_fs_edge_corners as edge
import snowrecon_us_gates as us
from snowrecon_rank_mt67 import rb, m, b, e, n, old, prev, read, save

W = edge.ROOT / ".west/r70"
OUT = edge.ROOT / "data/snowrecon_us_inholdings70"
DOC = edge.ROOT / "docs/snowrecon_us/inholdings70"
STATES = {"MT": "30", "WY": "56"}
STEP = 2000


def init():
    W.mkdir(exist_ok=True, parents=True)
    rb.W = W
    rb.disk()
    b.W = e.WORK = m.W = old.W = prev.W = W
    b.init()
    for st in STATES:
        (W / (st + ".work")).mkdir(exist_ok=True)
    (W / "height/inputs").mkdir(parents=True, exist_ok=True)
    OUT.mkdir(exist_ok=True)
    DOC.mkdir(exist_ok=True)


def state(st):
    with fiona.open("zip://" + str(edge.mt.CACHE / "tl_2025_us_county.zip")) as src:
        return transform(
            edge.xy,
            sh.union_all(
                [
                    sh.geometry.shape(f.geometry)
                    for f in src
                    if f.properties["STATEFP"] == STATES[st]
                ]
            ),
        )


def mask():
    for st in STATES:
        region = state(st)
        sh.prepare(region)
        x, y, X, Y = region.bounds
        xx, yy = np.meshgrid(
            np.arange(np.ceil(x / STEP), np.ceil(X / STEP)),
            np.arange(np.ceil(y / STEP), np.ceil(Y / STEP)),
        )
        inside = sh.contains_xy(region, xx * STEP, yy * STEP)
        xx, yy = xx[inside].astype(int), yy[inside].astype(int)
        lon, lat = edge.ll(xx * STEP, yy * STEP)
        members = [[] for _ in xx]
        stations = {}
        with patch.object(
            us.sl, "fetch", lambda name, url: (us.sl.CACHE / name).read_text()
        ):
            for k, (code, h, (a, o)) in sorted(us.inventory().items()):
                near = np.flatnonzero((abs(lat - a) < 1) & (abs(lon - o) < 1))
                hits = [
                    j for j in near if us.sl.distance((lat[j], lon[j]), (a, o)) <= 60
                ]
                if not hits or not us.annual(k):
                    continue
                assert code.startswith("USS")
                stations[k] = dict(
                    ghcn=code,
                    lat=a,
                    lon=o,
                    elev_m=h,
                    snow_days=us.annual(k)["snow_days"],
                )
                for j in hits:
                    members[j].append(k)
        refs = {}
        fits = []
        nodes = []
        good = []
        for i, j, keys in zip(xx.tolist(), yy.tolist(), members):
            key = tuple(keys)
            if key not in refs:
                refs[key] = len(fits)
                f = us.fitted([us.annual(t) for t in keys])
                fits.append(
                    dict(stations=keys, n=f["n"], r2=f["r2"], floor_m=f["floor_m"])
                )
            idx = refs[key]
            nodes.append([i, j, idx])
            if fits[idx]["floor_m"] is not None:
                good.append(
                    sh.box(
                        i * STEP - 1000,
                        j * STEP - 1000,
                        i * STEP + 1000,
                        j * STEP + 1000,
                    )
                )
        poly = sh.coverage_union_all(good).intersection(region)
        print(st, len(nodes), len(fits), len(good), poly.area / 1e6, flush=True)
        save(
            OUT / (st + ".json"),
            dict(
                crs="EPSG:5070",
                spacing_m=STEP,
                columns=["x_index", "y_index", "fit_index"],
                nodes=nodes,
                fits=fits,
                stations=stations,
                qualified=len(good),
            ),
        )
        save(DOC / (st + ".geojson"), sh.geometry.mapping(transform(edge.ll, poly)))
        (W / st).write_bytes(poly.wkb)


NAMES = {
    "MT": [
        "Bitterroot",
        "Lolo",
        "Helena",
        "Lewis & Clark",
        "Beaverhead",
        "Deerlodge",
        "Custer",
        "Gallatin",
    ],
    "WY": ["Bridger", "Teton", "Shoshone", "Bighorn", "Medicine Bow"],
}


def fee(st):
    archive = edge.mt.CACHE / (
        "bigbelt-seam/mt.zip" if st == "MT" else "wy-ranch/PADUS4_0_State_WY_GDB.zip"
    )
    meta, _, g, cols = edge.pyogrio.raw.read(
        f"/vsizip/{archive}/PADUS4_0_State{st}.gdb",
        layer=f"PADUS4_0Fee_State_{st}",
        columns=["Own_Type", "Mang_Name", "Unit_Nm"],
    )
    fields = dict(zip(meta["fields"], cols))
    forest = (fields["Mang_Name"] == "USFS") & np.isin(
        fields["Unit_Nm"], [v + " National Forest" for v in NAMES[st]]
    )
    assert len(set(fields["Unit_Nm"][forest])) == len(NAMES[st])
    return sh.from_wkb(g), forest, fields["Own_Type"] != "PVT"


def polygon(st):
    return sh.from_wkb((W / st).read_bytes())


def lines():
    for st in STATES:
        poly = polygon(st)
        if poly.is_empty:
            raise SystemExit("Empty mask: stop before parcels")
        g, nf, _ = fee(st)
        forest = sh.union_all(sh.make_valid(g[nf]))
        line = forest.boundary.intersection(poly)
        (W / (st + ".edge")).write_bytes(line.wkb)
        print(
            st,
            line.length,
            sh.get_num_coordinates(line),
            len(list(edge.batches(line))),
            flush=True,
        )


URL = {"MT": b.URL, "WY": edge.SRC["wy"][1]}


def metadata():
    for st, url in URL.items():
        data = m.query(url)
        fields = [v["name"] for v in data["fields"]]
        print(st, fields[:80], flush=True)
        save(
            W / (st + ".meta"),
            dict(
                url=url,
                oid=data["objectIdField"],
                fields=fields,
                limit=data["maxRecordCount"],
            ),
        )


def post(st, **args):
    for attempt in range(3):
        rb.disk()
        try:
            with requests.post(
                URL[st] + "/query",
                data=dict({"f": "json", "where": "1=1"}, **args),
                timeout=100,
                stream=True,
            ) as r:
                r.raise_for_status()
                buf = bytearray()
                for chunk in r.iter_content(65536):
                    n.locked_reserve(len(chunk))
                    buf.extend(chunk)
                data = json.loads(buf)
                if "error" in data:
                    raise ValueError(data["error"].get("code"))
                return data
        except (requests.exceptions.SSLError, requests.HTTPError):
            raise
        except (ValueError, requests.RequestException):
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def inventory():
    def one(task):
        st, i, paths = task
        path = W / (st + ".work") / f"{i}.ids"
        if path.exists():
            return
        geom = json.dumps(
            dict(paths=paths, spatialReference=dict(wkid=5070)), separators=(",", ":")
        )
        data = post(
            st,
            geometry=geom,
            geometryType="esriGeometryPolyline",
            inSR=5070,
            distance=5,
            units="esriSRUnit_Meter",
            spatialRel="esriSpatialRelIntersects",
            returnIdsOnly="true",
        )
        save(path, sorted(set(data["objectIds"] or [])))
        print(st, i, len(read(path)), flush=True)

    tasks = []
    for st in STATES:
        line = sh.from_wkb((W / (st + ".edge")).read_bytes())
        tasks.extend((st, i, paths) for i, paths in enumerate(edge.batches(line)))
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(one, tasks))
    for st in STATES:
        ids = sorted(
            {i for path in (W / (st + ".work")).glob("*.ids") for i in read(path)}
        )
        print(st, len(ids), flush=True)
        save(W / (st + ".ids"), ids)


def chunks(seq, count):
    return [seq[j : j + count] for j in range(0, len(seq), count)]


def fields(st):
    return (
        ("OBJECTID", "PARCELID", "PropType")
        if st == "MT"
        else ("FID", "parcelnb", "jurisdicti")
    )


def attrs():
    def job(task):
        st, j, ids = task
        dest = W / (st + ".work") / f"{j}.attr"
        if dest.exists():
            return
        oid, key, kind = fields(st)
        data = post(
            st,
            objectIds=",".join(map(str, ids)),
            outFields=",".join(fields(st)),
            returnGeometry="false",
        )
        assert len(data["features"]) == len(ids)
        result = {}
        for f in data["features"]:
            a = f["attributes"]
            i = str(a[key] or "").strip()
            result[a[oid]] = dict(
                pid=i if edge.valid_id(i) and i != "99999999999999999" else None,
                kind=a[kind],
            )
        save(dest, result)

    tasks = [
        (st, j, ids)
        for st in STATES
        for j, ids in enumerate(chunks(read(W / (st + ".ids")), 500))
    ]
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(job, tasks))
    for st in STATES:
        save(
            W / (st + ".attrs"),
            {
                k: v
                for path in sorted((W / (st + ".work")).glob("*.attr"))
                for k, v in read(path).items()
            },
        )


def exclude():
    import gzip

    hits = {}
    ids = {
        r["pid"]
        for st in STATES
        for r in read(W / (st + ".attrs")).values()
        if r["pid"]
    }
    files = [
        p
        for folder in ["data", "docs"]
        for p in (edge.ROOT / folder).glob("snowrecon*/**/*")
        if p.name.endswith((".json", ".json.gz", ".csv"))
        and "inholdings70" not in str(p)
        and "/masks/" not in str(p)
    ]
    files += list(edge.ROOT.glob("data/snowrecon*.json")) + list(
        edge.ROOT.glob("docs/snowrecon*.json")
    )
    for path in sorted(
        set(files),
        key=lambda f: (
            not f.name.endswith("ledger.json.gz"),
            "claims" not in f.name,
            str(f),
        ),
    ):
        raw = gzip.open(path).read() if path.suffix == ".gz" else path.read_bytes()
        for k in set(re.findall(rb"[0-9A-Za-z]{8,}", raw)):
            key = k.decode()
            if key in ids:
                hits.setdefault(key, str(path.relative_to(edge.ROOT)))
    save(W / "known", hits)
    for st in STATES:
        records = read(W / (st + ".attrs"))
        for r in records.values():
            i = r["pid"]
            if not i:
                r["reason"] = "no unique parcel ID"
            elif i in hits:
                r.update(reason="previously inventoried", citation=hits[i])
            elif st == "MT" and r["kind"] not in ("Vacant Land", "Improved Property"):
                r["reason"] = "not private property class"
        print(
            st,
            len(records),
            Counter(v.get("reason") for v in records.values()),
            flush=True,
        )
        save(W / (st + ".screen"), records)


@lru_cache(None)
def surfaces(st):
    g, nf, public = fee(st)
    return tuple(sh.STRtree(sh.get_parts(g[sel])) for sel in (nf, public))


def clip(tree, p):
    box = p.envelope.buffer(20).envelope
    return edge.clip(tree, box)


def private(st, q):
    forest, public = surfaces(st)
    area = clip(public, q)
    cut = q.intersection(area)
    if cut.area:
        depth = edge.ob.overlap(q, cut)["max_depth_m"]
        width = m.width(cut)
    else:
        depth = width = 0
    return q.difference(area), dict(area_m2=cut.area, depth_m=depth, width_m=width)


def getlots(st, ids):
    oid, key, kind = fields(st)
    names = ["OwnerName"] if st == "MT" else ["ownername1", "ownername2"]
    data = post(
        st,
        f="geojson",
        objectIds=",".join(map(str, ids)),
        outFields=",".join([oid, key, kind, *names]),
        outSR=4326,
        geometryPrecision=9,
    )
    assert len(data["features"]) == len(ids)
    for f in data["features"]:
        a = f["properties"]
        token = tuple(v for field in names if (v := edge.ob.normalize(a[field])))
        public = bool(
            re.search(
                r"\b(united states|usda|forest service|bureau of land management|state of|tribes?|tribal|national forest|department of|city of|county of|public lands|state land|usfs|blm|wyoming state|u s a|state land board)\b",
                " ".join(token),
            )
        )
        yield str(a[oid]), str(a[key] or "").strip(), a[kind], token, public, f[
            "geometry"
        ]


def screen():
    for st in STATES:
        mask = polygon(st)
        sh.prepare(mask)
        rows = read(W / (st + ".screen"))
        ids = [i for i, v in rows.items() if "reason" not in v]
        forest, _ = surfaces(st)
        line = sh.from_wkb((W / (st + ".edge")).read_bytes())
        tree = sh.STRtree(sh.get_parts(line))
        geo = {}

        def job(ids):
            for i, pid, kind, token, public, geom in getlots(st, ids):
                v = rows[i]
                assert v["pid"] == pid
                if public or not token:
                    v["reason"] = "public owner" if public else "unverified ownership"
                    continue
                if not geom:
                    v["reason"] = "missing geometry"
                    continue
                q = edge.polygon(transform(edge.xy, sh.geometry.shape(geom)))
                if q.is_empty or not q.area:
                    v["reason"] = "no area"
                    continue
                v["outside_m2"] = q.difference(mask).area if not mask.covers(q) else 0
                v["gap_m"] = q.distance(tree.geometries[tree.nearest(q)])
                if v["outside_m2"] > 0:
                    v["reason"] = (
                        "crosses mask boundary"
                        if q.intersects(mask)
                        else "outside mask"
                    )
                    continue
                if v["gap_m"] > 5:
                    v["reason"] = "forest gap over 5 m"
                    continue
                pp, layer = private(st, q)
                v["pad"] = layer
                if not m.permitted({"pad": layer}) or not pp.area:
                    v["reason"] = "PAD-US boundary review"
                    continue
                poly = transform(edge.ll, pp)
                fit = old.fit(poly)
                v["fit"] = fit
                if fit["floor_m"] is None:
                    v["reason"] = "no exact R0 floor"
                    continue
                v["reason"] = "triage"
                geo[i] = dict(private=pp.wkb_hex, original=q.wkb_hex)

        # Warm station cache before threaded geometry checks.
        old.fit(transform(edge.ll, mask))
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(job, chunks(ids, 75)))
        print(st, Counter(v["reason"] for v in rows.values()), flush=True)
        save(W / (st + ".geo"), geo)
        save(OUT / (st + "-inventory.json"), rows)


def ground():
    edge.W = W / "height"
    dest = edge.W / "inputs" / "todo.land"
    tasks = []
    urls = {}
    for st in STATES:
        for v in read(W / (st + ".geo")).values():
            tasks.append(dict(shape=v["private"]))
    for v in tasks:
        for tile in edge.terrain_files(
            transform(edge.ll, sh.from_wkb(v["shape"]).envelope.buffer(100))
        ):
            path = tile + "/USGS_13_" + tile + ".tif"
            urls["/" + path] = edge.mt.AWS + path
    save(dest, tasks)
    e.setup()
    with e.a.ThreadingHTTPServer(("127.0.0.1", 0), e.a.Meter) as server:
        server.urls = urls
        server.sizes, server.failure = {}, None
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with patch.object(
            edge.mt, "AWS", f"http://127.0.0.1:{server.server_port}/"
        ), patch.object(edge, "guard", rb.disk), patch.object(e.a, "guard", rb.disk):
            edge.ground()
        server.shutdown()
    save(W / "tiles", urls)


def triage_one(st, key, pp, f):
    edge.W = W / "height"
    floor = f["floor_m"]
    assert floor is not None
    q = transform(edge.ll, pp)
    r = n.row(key, q)
    result = dict(status="triage_only", floor_m=floor)
    try:
        z, t, poly, mask, inv = edge.window(pp, r)
    except (ValueError, IndexError) as ex:
        return dict(result, reason="missing 10 m window", error=type(ex).__name__)
    if not mask.any():
        return dict(result, reason="no 10 m cell", area_m2=pp.area)
    hi, lo = float(z[mask].max()), float(z[mask].min())
    vert = max(0, hi - max(lo, floor))
    result.update(high_m=hi, low_m=lo, vertical_m=vert, vertical_margin_m=vert - 150)
    if vert < 145:
        return dict(result, reason="less than 145 m above floor")
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 10))))
    edges = edge.west.rt.links(z, mask, poly, t)
    line = edge.west.rt.descent(edges, z, slope, floor)
    ret = float(z.flat[line[0]] - z.flat[line[-1]]) if line else 0.0
    result.update(
        return_m=ret, return_margin_m=ret - 150, margin_m=min(vert, ret) - 150
    )
    return dict(
        result,
        reason=(
            "short vertical"
            if vert < 150
            else "short return" if ret < 150 else "check block"
        ),
    )


def triage():
    for st in STATES:
        records = read(OUT / (st + "-inventory.json"))
        rows = {}
        for i, v in read(W / (st + ".geo")).items():
            rec = records[i]
            rows[i] = dict(
                pid=rec["pid"],
                **triage_one(st, i, sh.from_wkb(v["private"]), rec["fit"]),
            )
        save(OUT / (st + "-triage.json"), rows)
        print(
            st,
            Counter(v["reason"] for v in rows.values()),
            sorted(
                [(v["margin_m"], i) for i, v in rows.items() if "margin_m" in v],
                reverse=True,
            )[:18],
            flush=True,
        )


def seeds(st):
    return {
        i: v
        for i, v in read(OUT / (st + "-triage.json")).items()
        if v.get("high_m", 0) - v["floor_m"] >= 145
    }


def ring():
    for st in STATES:
        geo = read(W / (st + ".geo"))

        def job(i):
            dest = W / (st + ".work") / (i + ".ring")
            if dest.exists():
                return
            root = sh.from_wkb(geo[i]["original"])
            bounds = transform(edge.ll, root).buffer(0.00001).bounds
            data = post(
                st,
                geometry=",".join(map(str, bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                returnIdsOnly="true",
            )
            ids = list(map(str, data["objectIds"]))
            assert i in ids
            records = {
                j: (pid, kind, token, pub, g)
                for batch in chunks(ids, 100)
                for j, pid, kind, token, pub, g in getlots(st, batch)
            }
            own = records[i][2]
            assert own
            out = {}
            for j, (pid, kind, token, pub, g) in records.items():
                if not g:
                    continue
                q = edge.polygon(transform(edge.xy, sh.geometry.shape(g)))
                if i != j and not root.intersects(q):
                    continue
                contact = b.contact(root, q) if i != j else None
                same = token == own
                reason = (
                    "anchor"
                    if i == j
                    else (
                        "other or unknown ownership"
                        if not same
                        else (
                            "unconnected"
                            if not contact["connected"]
                            else (
                                "public class"
                                if pub
                                or (
                                    st == "MT"
                                    and kind not in ("Vacant Land", "Improved Property")
                                )
                                else "same block"
                            )
                        )
                    )
                )
                pid = pid if edge.valid_id(pid) and pid != "99999999999999999" else None
                out[j] = dict(pid=pid, contact=contact, same_block=same, reason=reason)
                if reason in ("same block", "anchor"):
                    out[j]["shape"] = q.wkb_hex
            save(dest, out)
            print(
                st,
                i,
                len(out),
                sum(r["reason"] == "same block" for r in out.values()),
                flush=True,
            )

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(job, seeds(st)))


def shape(st, i, field="original"):
    return sh.from_wkb(read(W / (st + ".geo"))[i][field])


def layer_check(task):
    st, i = task
    dest = W / (st + ".work") / (i + ".land")
    if dest.exists():
        return
    q = shape(st, i)
    geo = transform(edge.ll, q)
    area = geo.buffer(0.0002).envelope
    layers = {"pad": read(OUT / (st + "-inventory.json"))[i]["pad"]}
    raw = [shape(st, i, "private")]
    nf = []
    for k, url in [("sma", m.top.SMA)] + ([("state", b.STATE)] if st == "MT" else []):
        query = dict(
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, area.bounds)),
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
            where="1=1",
            returnGeometry="false",
            returnIdsOnly="true",
        )
        if k == "sma":
            query.pop("returnIdsOnly")
            data = m.query(
                url + "/query", **query, outFields="OBJECTID,ADMIN_AGENCY_CODE"
            )
            assert not data.get("exceededTransferLimit")
            ids = [
                v["attributes"]["OBJECTID"]
                for v in data["features"]
                if v["attributes"]["ADMIN_AGENCY_CODE"]
                not in ("PVT", "UNK", "Private", "Unk", "P", "PRIVATE", None)
            ]
        else:
            ids = m.query(url + "/query", **query)["objectIds"] or []
        parts = []
        for oid in ids:
            src = W / (k + str(oid) + ".json")
            if not src.exists():
                r = rb.checked(
                    url + "/query",
                    params=dict(
                        f="geojson",
                        objectIds=oid,
                        returnGeometry="true",
                        outFields="ADMIN_AGENCY_CODE" if k == "sma" else "OBJECTID",
                        outSR=4326,
                    ),
                    timeout=90,
                )
                r.raise_for_status()
                (feat,) = r.json()["features"]
                tmp = src.with_suffix("." + i)
                save(tmp, feat)
                tmp.replace(src)
            feat = read(src)
            code = feat["properties"].get("ADMIN_AGENCY_CODE")
            if k == "sma" and code in (
                "PVT",
                "UNK",
                "Private",
                "Unk",
                "P",
                "PRIVATE",
                None,
            ):
                continue
            g = transform(
                edge.xy,
                sh.make_valid(
                    sh.clip_by_rect(sh.geometry.shape(feat["geometry"]), *area.bounds)
                ),
            )
            parts.append(g)
            if code == "USFS":
                nf.append(g)
        public = sh.union_all(parts)
        cut = q.intersection(public)
        raw[0] = raw[0].difference(public)
        layers[k] = dict(
            area_m2=cut.area,
            depth_m=edge.ob.overlap(q, cut)["max_depth_m"] if cut.area else 0,
            width_m=m.width(cut) if cut.area else 0,
        )
    gap = raw[0].distance(sh.union_all(nf)) if nf and not raw[0].is_empty else None
    record = dict(
        sources=layers,
        sma_forest_m=gap,
        private=raw[0].wkb_hex,
        forest=sh.union_all(nf).wkb_hex,
    )
    save(dest, record)
    print(st, i, gap, m.permitted(layers), flush=True)


def layers():
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(layer_check, [(st, i) for st in STATES for i in seeds(st)]))


def candidates(graph, blocks, roots):
    same = {
        i: {j for j in graph[i] if blocks[i] and blocks[i] == blocks[j]} for i in graph
    }
    return sorted(edge.ob.groups(same, roots), key=lambda ids: (len(ids), ids))


def benchmark():
    d = read(edge.ob.OUT)
    graph = edge.ob.edges(
        {
            k: transform(edge.mt.project, sh.geometry.shape(g))
            for k, g in d["benchmark_parcels"].items()
        }
    )
    blocks = {
        k: next(i + 1 for i, v in enumerate(d["blocks"]) if k in v) for k in graph
    }
    groups = candidates(graph, blocks, {edge.ob.SWEET_IDS[0]})
    trio = tuple(sorted(edge.benchmark()))
    assert trio in groups
    return trio


def land(st, i):
    return read(W / (st + ".work") / (i + ".land"))


def blocks(states=STATES):
    table = {}
    jobs = {}
    for st in states:
        records = read(OUT / (st + "-inventory.json"))
        roots = seeds(st)
        rings = {}
        eligible = {}
        for i in roots:
            ring = read(W / (st + ".work") / (i + ".ring"))
            for j, v in ring.items():
                v.pop("shape", None)
                v["boundary"] = v.pop("contact")
                if v["reason"] == "same block" and j not in roots:
                    r = records[j]
                    v.update(
                        reason=r["reason"], pad=r.get("pad"), citation=r.get("citation")
                    )
            a = land(st, i)
            private = sh.from_wkb(a.pop("private"))
            a.pop("forest")
            if not m.permitted(a["sources"]):
                reason = "boundary review"
            elif a["sma_forest_m"] is None or a["sma_forest_m"] > 5:
                reason = "no SMA forest contact within 5 m"
            else:
                reason = "eligible"
                eligible[i] = private
            rings[i] = dict(**a, reason=reason, pid=records[i]["pid"], contacts=ring)
        graph = {
            i: {
                j
                for j, v in rings[i]["contacts"].items()
                if j in eligible and v["reason"] == "same block"
            }
            for i in eligible
        }
        assert all(i in graph[j] for i in graph for j in graph[i])
        names = {
            i: min(edge.ob.component(i, graph, dict.fromkeys(graph, 1))) for i in graph
        }
        save(OUT / (st + "-rings.json"), rings)
        for group in candidates(graph, names, graph):
            ids = sorted(records[i]["pid"] for i in group)
            key = edge.bid(st, ids)
            q = sh.union_all([eligible[i] for i in group])
            geo = transform(edge.ll, q)
            f = old.fit(geo)
            v = table[key] = dict(
                state=st,
                lots=ids,
                objects=group,
                block=names[group[0]],
                fit=f,
                claim=False,
                promote=False,
            )
            if q.geom_type != "Polygon":
                v.update(reason="disconnected after clip", parts=len(sh.get_parts(q)))
                continue
            if f["floor_m"] is None:
                v.update(reason="no exact R0 floor")
                continue
            v["triage"] = triage_one(st, key, q, f)
            roads = n.roads(geo, geo.centroid.x)
            assert roads is not None
            v["road_m"] = transform(n.w.projector(geo.centroid.x)[0], geo).distance(
                roads
            )
            jobs[key] = n.row(key, geo)
            print(
                st,
                key,
                ids,
                v["triage"].get("vertical_m"),
                v["triage"].get("return_m"),
                v["road_m"],
                flush=True,
            )

    def order(k):
        v = table[k]
        t = v["triage"]
        return (-t.get("margin_m", -150), -t.get("vertical_m", 0), len(v["lots"]), k)

    jobs = {k: jobs[k] for k in sorted(jobs, key=order)[:15]}
    save(W / "jobs", jobs)
    save(W / "layouts", table)


def acquire():
    def one(k):
        rb.disk()
        e.acquire(k)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, read(W / "jobs")))


def cad():
    import snowrecon_mt59_screen as c

    c.W = W
    ids = sorted(
        {
            i
            for v in read(W / "layouts").values()
            if v["state"] == "MT"
            for i in v["lots"]
        }
    )
    save(W / "blocks", {"mt": dict(geo=dict.fromkeys(ids))})
    if not (W / "areas").exists():
        c.polygons()
    if not (W / "match").exists():
        c.run()
    save(W / "r135-0.ledger", dict.fromkeys(ids, dict(block=True)))
    m.flags()


def travel():
    items = [[k, None, None, r["geometry"]] for k, r in read(W / "jobs").items()]
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", items)]
    )
    save(W / "travel", {k: n.travel(data, k) for k, *_ in items})


def lidar_gate(source, controls=()):
    return source == "USGS 1 m native" or (
        source in ("MT QL2", "MT Phase 6", "WY state")
        and len({c["area"] for c in controls if c["passed"]}) >= 2
    )


def corners(v, q, z, t, roads):
    st = v["state"]
    fwd, inv, _ = n.w.projector(q.centroid.x)

    def project(p):
        return transform(fwd, transform(edge.ll, p))

    out = {}
    for i in v["objects"]:
        a = land(st, i)
        p = sh.from_wkb(a["private"])
        poly = project(p)
        forests = [project(clip(surfaces(st)[0], p)), project(sh.from_wkb(a["forest"]))]
        band = poly
        for g in forests:
            band = band.intersection(g.buffer(5.05))
        cells = (
            b.a.geometry_mask([band], z.shape, t, invert=True)
            if not band.is_empty
            else np.zeros(z.shape, bool)
        )
        ix = np.flatnonzero(cells & np.isfinite(z))
        high = None
        for j in ix[np.argsort(-z.flat[ix], kind="stable")]:
            y, x = divmod(int(j), z.shape[1])
            pt = sh.Point(t * (x + 0.5, y + 0.5))
            gaps = [pt.distance(g) for g in forests]
            if poly.covers(pt) and max(gaps) <= 5:
                lon, lat = inv(pt.x, pt.y)
                high = dict(
                    lon=lon,
                    lat=lat,
                    elevation_m=float(z.flat[j]),
                    pad_m=gaps[0],
                    sma_m=gaps[1],
                )
                break
        out[i] = dict(high=high, road_m=poly.distance(roads), sources=a["sources"])
    return out


def measure():
    table = read(W / "layouts")
    for key, row in read(W / "jobs").items():
        v = table[key]
        q = sh.geometry.shape(row["geometry"])
        d = W / key
        d.mkdir(exist_ok=True)
        if (d / "result").exists():
            continue
        for suffix in (".info", ".npy"):
            if not (d / ("block" + suffix)).exists():
                os.link(W / (key + suffix), d / ("block" + suffix))
        z, t = m.raster(d)
        meta = read(d / "block.info")
        assert (
            meta["sha256"] == hashlib.sha256(z.tobytes()).hexdigest()
            and not meta["missing"]
        )
        if not (d / "native").exists():
            with patch.object(m, "A", d):
                m.native()
            (W / "native").replace(d / "native")
        native = read(d / "native")
        assert (
            native
            and all("USGS_1M_" in url for url in native)
            and lidar_gate("USGS 1 m native")
        )
        roads = n.roads(q, q.centroid.x)
        r = m.evaluate(d, key, q, z, t, roads)
        assert r["fit"]["floor_m"] == v["fit"]["floor_m"]
        save(
            d / "result",
            dict(grid=meta, native=native, details=corners(v, q, z, t, roads), lidar=r),
        )


def rule10():
    prev.maps()
    # Load UsaD's unmodified screen with its two relative inputs in private scratch.
    os.environ["SG_WORK"] = str(W)
    d = W / "club"
    d.mkdir(exist_ok=True)
    for name in (
        "screen60.py",
        "maps.py",
        "../snowrecon_us_mt_o19_alt/ring.json",
        "../snowrecon_us_mt_o19_alt/rule10.json",
    ):
        path = d / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(
            pinned(name)
            if "/" not in name
            else subprocess.check_output(["git", "show", PIN + ":data/" + name[3:]])
        )
    sys.path[:0] = [
        str(d),
        str(e.D / "snowrecon_us_sweetgrass_rule10"),
        str(e.D / "snowrecon_us_mt_cadastral"),
    ]
    import screen60 as screen

    screen.guarded = rb.checked
    stats, names, features = screen.index()
    ext = {}
    from snowrecon_dd_mt import classify

    rows = read(W / "layouts")
    lots = {}
    for st in STATES:
        ids = sorted({i for v in rows.values() if v["state"] == st for i in v["lots"]})
        ref = screen.eo(st, names, ext)
        if st == "MT":
            geo, owners = screen.parcel(st, ids)
            for f in post(
                st,
                where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
                outFields="PARCELID,OwnerName,CertificateOfSurvey,Subdivision",
                returnGeometry="false",
            )["features"]:
                a = f["attributes"]
                lots[a["PARCELID"]] = dict(
                    owner_type=classify(a["OwnerName"] or ""),
                    survey=bool(a["CertificateOfSurvey"]),
                    subdivision=bool(a["Subdivision"]),
                )
        else:
            geo = {}
            owners = {}
            values = {}
            objects = sorted(
                {i for v in rows.values() if v["state"] == st for i in v["objects"]}
            )
            for f in post(
                st,
                f="geojson",
                objectIds=",".join(objects),
                outFields="FID,parcelnb,ownername1,ownername2,mailaddres,mailcity,mailstate,mailzipcod,actualvalu",
                outSR=4326,
            )["features"]:
                a = f["properties"]
                i = a["parcelnb"].strip()
                geo[i] = sh.make_valid(sh.geometry.shape(f["geometry"]))
                addr = screen.address(
                    *(
                        a[k] or ""
                        for k in ("mailaddres", "mailcity", "mailstate", "mailzipcod")
                    )
                )
                owners[i] = [
                    (screen.normalize(a[k]), addr)
                    for k in ("ownername1", "ownername2")
                    if a[k]
                ]
                lots[i] = dict(
                    owner_type=classify(a["ownername1"] or ""),
                    subdivision=None,
                    improved=None,
                    high_value=None,
                )
                if a["actualvalu"]:
                    values[i] = float(a["actualvalu"]) / transform(edge.xy, geo[i]).area
            for i, v in values.items():
                lots[i]["high_value"] = bool(v >= 3 * np.median(list(values.values())))
        assert set(geo) == set(ids)
        checks = screen.measure(geo, features)
        for i in ids:
            lots[i].update(
                irs_eo=screen.match(owners[i], ref) if ref else "not_checked",
                openskimap=checks[i],
            )
    save(W / "rule10", dict(maps=stats, extracts=ext, lots=lots, pin=PIN))
    print(ext)


def disposition(a):
    osm = a["openskimap"]
    if osm["inside"] or a.get("cadastral", {}).get("inside"):
        return "not a lead: resort or club land"
    if (
        osm["nearest_m"] <= 5
        or a["irs_eo"].startswith("match")
        or a.get("cadastral", {}).get("match", "").startswith("match")
    ):
        return "operating land review"
    return "affiliation unresolved"


def publish():
    rb.disk()
    audit = read(W / "rule10")
    audit["cadastral"] = read(W / "match")
    flags = read(W / "flags")
    for pid, a in audit["lots"].items():
        a["recorded_class"] = a.pop("owner_type")
        if pid in flags:
            a.update(**flags[pid], cadastral=audit["cadastral"]["lots"][pid])
        a["status"] = disposition(a)
    save(OUT / "rule10.json", audit)
    rows = read(W / "layouts")
    travel_data = read(W / "travel")
    summary = {}
    for st in STATES:
        nodes = read(OUT / (st + ".json"))
        inventory = read(OUT / (st + "-inventory.json"))
        rings = read(OUT / (st + "-rings.json"))
        summary[st] = dict(
            nodes=len(nodes["nodes"]),
            qualified=nodes["qualified"],
            km2=polygon(st).area / 1e6,
            records=len(inventory),
            reasons=Counter(v["reason"] for v in inventory.values()),
            anchors=len(rings),
            contacts=sum(len(r["contacts"]) - 1 for r in rings.values()),
            held={
                r["pid"]: r["sources"]
                for r in rings.values()
                if r["reason"] != "eligible"
            },
        )
    for k, v in rows.items():
        v.update(read(W / k / "result"), getting_there_km=travel_data[k])
        v["rule10"] = {i: audit["lots"][i] for i in v["lots"]}
        v["status"] = max(
            (a["status"] for a in v["rule10"].values()),
            key=[
                "affiliation unresolved",
                "operating land review",
                "not a lead: resort or club land",
            ].index,
        )
        assert v["lidar"]["assessment"] == "fail"
    save(
        OUT / "footprints.json", {k: v["geometry"] for k, v in read(W / "jobs").items()}
    )
    save(DOC / "cards.json", dict(summary=summary, layouts=rows))
    log = list(map(int, (W / "disk").read_text().split()))
    meter = int((W / "bytes").read_text())
    assert min(log) >= 5 * 2**30 and meter <= 2**31
    save(
        OUT / "run.json",
        dict(
            bytes=meter,
            free_bytes=log,
            parcels=URL,
            forests=NAMES,
            tiles=read(W / "tiles"),
            sma=m.top.SMA,
            state=b.STATE,
            benchmark=benchmark(),
        ),
    )
    print(summary, meter, min(log))


if __name__ == "__mp_main__":
    rb.W = b.W = e.WORK = W
if __name__ == "__main__":
    init()
    for cmd in sys.argv[1:]:
        globals()[cmd]()
