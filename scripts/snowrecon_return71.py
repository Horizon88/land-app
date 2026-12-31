"""Replay only #549 objects before considering any new parcel search."""

import sys
from collections import defaultdict, Counter
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import shapely as sh
import snowrecon_inholdings70 as a
from snowrecon_inholdings70 import save, read, edge, transform, old, m, n, b, rb

W = edge.ROOT / ".west/r71"
OUT = edge.ROOT / "data/snowrecon_us_return71"
DOC = edge.ROOT / "docs/snowrecon_us/return71"


def init():
    a.W = W
    a.init()
    OUT.mkdir(exist_ok=True)
    DOC.mkdir(exist_ok=True)
    edge.W = W / "height"


def prior(st, kind):
    return read(a.OUT / (st + "-" + kind + ".json"))


def fetch():
    for st in a.STATES:
        mask = transform(edge.xy, sh.geometry.shape(read(a.DOC / (st + ".geojson"))))
        sh.prepare(mask)
        tri = prior(st, "triage")
        rings = prior(st, "rings")
        ids = sorted(set(tri) | {j for v in rings.values() for j in v["contacts"]})

        def batch(group):
            return list(a.getlots(st, group))

        owners = defaultdict(list)
        shapes = {}
        rows = {}
        with ThreadPoolExecutor(4) as pool:
            for group in pool.map(batch, a.chunks(ids, 60)):
                for i, pid, kind, token, pub, g in group:
                    q = edge.polygon(transform(edge.xy, sh.geometry.shape(g)))
                    r = rows[i] = dict(
                        pid=(
                            pid
                            if edge.valid_id(pid) and pid != "99999999999999999"
                            else None
                        ),
                        screened=i in tri,
                        anchor=i in rings,
                    )
                    if i in tri:
                        assert pid == tri[i]["pid"]
                    if q.is_empty or not q.area:
                        r["reason"] = "no area"
                        continue
                    r["outside_m2"] = 0 if mask.covers(q) else q.difference(mask).area
                    if r["outside_m2"] > 0:
                        r["reason"] = "outside or crosses mask"
                        continue
                    if pub or (
                        st == "MT" and kind not in ("Vacant Land", "Improved Property")
                    ):
                        r["reason"] = "public or non-private class"
                        continue
                    if not token or not r["pid"]:
                        r["reason"] = "unverified identity"
                        continue
                    p, pad = a.private(st, q)
                    r["pad"] = pad
                    if p.is_empty or not m.permitted({"pad": pad}):
                        r["reason"] = "PAD-US boundary review"
                        continue
                    owners[token].append(i)
                    shapes[i] = dict(original=q.wkb_hex, private=p.wkb_hex)
        for members in owners.values():
            for i in members:
                rows[i]["block"] = min(members)
        print(
            st,
            len(rows),
            Counter(v.get("reason") for v in rows.values()),
            max(map(len, owners.values())),
            flush=True,
        )
        save(W / (st + ".geo"), shapes)
        save(W / (st + ".rows"), rows)


def ground():
    a.ground()


from unittest.mock import patch
from functools import lru_cache


def layers():
    tasks = []
    tables = {}
    for st in a.STATES:
        table = tables[st] = read(W / (st + ".geo"))
        rows = read(W / (st + ".rows"))
        save(W / (st + "-inventory.json"), rows)
        tasks.extend(
            (st, i) for i in sorted(table, key=lambda i: rows[i]["block"] != "35452707")
        )

    def shape(st, i, field="original"):
        return sh.from_wkb(tables[st][i][field])

    query = m.query

    @lru_cache(None)
    def tile(url, bounds):
        return query(
            url,
            geometryType="esriGeometryEnvelope",
            geometry=bounds,
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
            where="1=1",
            returnGeometry="false",
            outFields="OBJECTID,ADMIN_AGENCY_CODE",
        )

    def cached(url, **args):
        if not url.startswith(m.top.SMA):
            return query(url, **args)
        x, y, X, Y = map(float, args["geometry"].split(","))
        data = tile(
            url,
            ",".join(
                str(f(v * 10) / 10)
                for f, v in [(np.floor, x), (np.floor, y), (np.ceil, X), (np.ceil, Y)]
            ),
        )
        if any(v["attributes"]["ADMIN_AGENCY_CODE"] == "UND" for v in data["features"]):
            data = query(url, **args)
            if any(v["attributes"]["OBJECTID"] == 1120 for v in data["features"]):
                # Object 1120 returns HTTP 500 for geometry. Keep the lot
                # explicitly unresolved while measuring known public layers.
                save(
                    W / (task_local.i + ".unknown"),
                    dict(code="UND", http=500, object_id=1120),
                )
                return dict(
                    features=[
                        v
                        for v in data["features"]
                        if v["attributes"]["OBJECTID"] != 1120
                    ]
                )
        return data

    import threading

    task_local = threading.local()

    def check(task):
        task_local.i = task[1]
        a.layer_check(task)

    # Reuse parsed agency geometries across parcels, still clipping each
    # source to the exact lot envelope in the shared checker.
    orig_shape = sh.geometry.shape

    @lru_cache(None)
    def feature(path):
        item = read(path)
        if "geometry" in item:
            item["geometry"] = orig_shape(item["geometry"])
        return item

    def parsed(value):
        return value if isinstance(value, sh.Geometry) else orig_shape(value)

    def write(path, data):
        # The enclosing tile may contain USFS geometry outside this envelope.
        if path.suffix == ".land" and sh.from_wkb(data["forest"]).is_empty:
            data["sma_forest_m"] = None
        save(path, data)

    with patch.object(a, "save", write), patch.object(a, "read", feature), patch.object(
        sh.geometry, "shape", parsed
    ), patch.object(a, "OUT", W), patch.object(a, "shape", shape), patch.object(
        m, "query", cached
    ), ThreadPoolExecutor(
        6
    ) as pool:
        list(pool.map(check, tasks))


def path(z, t, poly, mask, floor):
    # The shared descent checks the start height. Remove every subfloor
    # vertex first so a path can terminate at the floor, never below it.
    supported = mask & (z >= floor)
    if not supported.any():
        return []
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 10))))
    return edge.west.rt.descent(
        edge.west.rt.links(z, supported, poly, t), z, slope, floor
    )


def proxy(poly, key):
    geo = transform(edge.ll, poly)
    f = old.fit(geo)
    r = dict(fit=f, proxy_m=None, triage_only=True)
    if f["floor_m"] is None:
        return dict(r, reason="no R0 floor")
    z, t, p, mask, inv = edge.window(poly, n.row(key, geo))
    if not mask.any():
        return dict(r, reason="no 10 m centre", area_m2=poly.area)
    line = path(z, t, p, mask, f["floor_m"])
    r.update(high_m=float(z[mask].max()), low_m=float(z[mask].min()), proxy_m=0.0)
    if line:
        d = edge.west.rt.describe(line, z, t, p, inv)
        assert z.flat[line[-1]] >= f["floor_m"]
        r.update(
            proxy_m=d["vertical_m"],
            end_m=float(z.flat[line[-1]]),
            start_m=float(z.flat[line[0]]),
            length_m=d["length_m"],
            line=d["polyline"],
        )
    r.update(margin_m=r["proxy_m"] - 140, return_margin_m=r["proxy_m"] - 150)
    return dict(
        r,
        reason=(
            "no supported descent"
            if not line
            else "below 140 m" if r["proxy_m"] < 140 else "lidar queue"
        ),
    )


def groups(rows, geo):
    graph = {i: set() for i in geo}
    blocks = {i: rows[i]["block"] for i in geo}
    for i, p in geo.items():
        for j, q in geo.items():
            if (
                i < j
                and blocks[i] == blocks[j]
                and p.intersects(q)
                and b.contact(p, q)["connected"]
            ):
                graph[i].add(j)
                graph[j].add(i)
    return a.candidates(graph, blocks, graph)


def rank():
    table = {}
    for st in a.STATES:
        rows = read(W / (st + ".rows"))
        shapes = read(W / (st + ".geo"))
        originals = {i: sh.from_wkb(v["original"]) for i, v in shapes.items()}
        opts = groups(rows, originals)
        print(st, len(opts), flush=True)
        for opt in opts:
            k = st + "-" + "+".join(opt)
            q = sh.union_all([sh.from_wkb(shapes[i]["private"]) for i in opt])
            dest = W / (k + ".proxy")
            if not dest.exists():
                r = proxy(q, k)
                save(dest, r)
            r = read(dest)
            table[k] = dict(
                **r,
                objects=opt,
                lots=[rows[i]["pid"] for i in opt],
                block=rows[opt[0]]["block"]
            )
        print(
            sorted([(v["proxy_m"] or 0, k) for k, v in table.items()], reverse=True)[
                :12
            ],
            flush=True,
        )
        save(W / "proxy", table)


PAIR = ("35452707", "35452709")
EXT = "35458181"


def crossing():
    # Maximise drop from a pair cell to a cell in the additional lower lot.
    shapes = [sh.from_wkb(a.land("MT", i)["private"]) for i in (*PAIR, EXT)]
    q = sh.union_all(shapes)
    geo = transform(edge.ll, q)
    fit = old.fit(geo)
    z, t, p, mask, inv = edge.window(q, n.row("extension", geo))
    fwd = n.w.projector(geo.centroid.x)[0]
    lower = transform(fwd, transform(edge.ll, shapes[-1]))
    target = edge.geometry_mask([lower], z.shape, t, invert=True)
    src, dst, length, grade = edge.west.rt.links(z, mask & (z >= fit["floor_m"]), p, t)
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 10))))
    band = (slope >= 15) & (slope <= 25)
    ok = band.flat[src] & band.flat[dst] & (abs(grade) >= 15) & (abs(grade) <= 25)
    top = np.where(grade[ok] > 0, dst[ok], src[ok])
    low = np.where(grade[ok] > 0, src[ok], dst[ok])
    starts = {}
    for idx in np.argsort(-z.flat[top]):
        i, j = top[idx], low[idx]
        start = starts.get(i, None if target.flat[i] else i)
        if start is not None and (j not in starts or z.flat[starts[j]] < z.flat[start]):
            starts[j] = start
    choices = [
        float(z.flat[i] - z.flat[j]) for j, i in starts.items() if target.flat[j]
    ]
    best = max(choices, default=0.0)
    return dict(
        crossing_edges=int((~target.flat[top] & target.flat[low]).sum()),
        reachable_cells=len(choices),
        proxy_m=best,
        shortfall_m=150 - best,
    )


def travel(geo):
    items = [[k, None, None, v] for k, v in geo.items()]
    data = n.access.build(
        a.Path.home() / ".cache/snowrecon/story/access", [("audit", items)]
    )
    return {k: n.travel(data, k) for k in geo}


def benchmark():
    d = read(edge.ob.OUT)
    geo = {
        k: transform(edge.mt.project, sh.geometry.shape(v))
        for k, v in d["benchmark_parcels"].items()
    }
    rows = {
        k: dict(block=next(i + 1 for i, v in enumerate(d["blocks"]) if k in v))
        for k in geo
    }
    trio = tuple(sorted(a.benchmark()))
    assert trio in groups(rows, geo)
    return trio


def order(item):
    k, v = item
    return (-(v["proxy_m"] if v["proxy_m"] is not None else -1), len(v["lots"]), k)


def finish():
    preliminary = read(W / "proxy")
    prior_cards = read(a.DOC / "cards.json")["layouts"]
    operating = {
        i: v["status"]
        for r in prior_cards.values()
        for i, v in r["rule10"].items()
        if v["status"] != "affiliation unresolved"
    }
    records = {}
    table = {}
    footprints = {}
    for st in a.STATES:
        rows = read(W / (st + ".rows"))
        shapes = read(W / (st + ".geo"))
        for i in shapes:
            land = a.land(st, i)
            r = rows[i]
            r.update(sources=land["sources"], sma_forest_m=land["sma_forest_m"])
            if (W / (i + ".unknown")).exists():
                r.update(reason="SMA unresolved", unresolved=read(W / (i + ".unknown")))
            if not m.permitted(land["sources"]):
                r["reason"] = "boundary review"
            if r["pid"] in operating:
                r["operating"] = operating[r["pid"]]
        records[st] = rows
        for k, r in preliminary.items():
            if not k.startswith(st + "-"):
                continue
            opt = r["objects"]
            parts = [sh.from_wkb(a.land(st, i)["private"]) for i in opt]
            q = sh.union_all(parts)
            v = table[k] = dict(
                objects=opt,
                lots=r["lots"],
                block=r["block"],
                pad_proxy_m=r["proxy_m"],
                triage_only=True,
            )
            v["holds"] = {i: rows[i]["reason"] for i in opt if "reason" in rows[i]}
            v["operating"] = {
                i: rows[i]["operating"] for i in opt if "operating" in rows[i]
            }
            if q.is_empty:
                v.update(proxy_m=None, reason="no private remainder")
                continue
            if len(parts) > 1 and not any(
                len(g) == len(parts) for g in groups(rows, dict(zip(opt, parts)))
            ):
                v["disconnected"] = True
            v.update(proxy(q, k))
            footprints[k] = sh.geometry.mapping(transform(edge.ll, q))
        print(st, len(table), flush=True)
    table = dict(sorted(table.items(), key=order))
    print(
        [(k, v["proxy_m"], v["holds"]) for k, v in list(table.items())[:8]], flush=True
    )
    assert len(table) == len(preliminary) == 832
    assert (
        max(
            r["proxy_m"] or 0
            for r in table.values()
            if not r["holds"] and not r["operating"] and not r.get("disconnected")
        )
        < 140
    )
    prior_pair = next(
        v for v in prior_cards.values() if sorted(v["objects"]) == list(PAIR)
    )
    extra = prior("MT", "rings")[PAIR[1]]["contacts"][EXT]
    pair = dict(
        pair="MT-" + "+".join(PAIR),
        extended="MT-" + "+".join((*PAIR, EXT)),
        extra=extra,
        crossing=crossing(),
        lidar={k: prior_pair["lidar"][k] for k in ("vertical_m", "return_m")},
    )
    print(pair, flush=True)
    save(OUT / "footprints.json", footprints)
    save(OUT / "records.json", records)
    save(W / "table", table)
    save(W / "pair", pair)
    save(W / "travel", travel(footprints))


def classes():
    from snowrecon_dd_mt import classify

    for st in a.STATES:
        rows = read(W / (st + ".rows"))
        ids = [i for i, r in rows.items() if "block" in r]
        by = {}
        for batch in a.chunks(ids, 100):
            for i, pid, kind, token, pub, g in a.getlots(st, batch):
                assert rows[i]["pid"] == pid and token and not pub
                by[i] = classify(" ".join(token))
        save(W / (st + ".classes"), by)


def verify_und():
    unknown = sorted(W.glob("*.unknown"))

    def job(p):
        q = transform(edge.ll, a.shape("WY", p.stem)).buffer(0.0002)
        data = m.query(
            m.top.SMA + "/query",
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, q.bounds)),
            inSR=4326,
            spatialRel="esriSpatialRelIntersects",
            where="1=1",
            returnGeometry="false",
            outFields="OBJECTID,ADMIN_AGENCY_CODE",
        )
        ids = [
            v["attributes"]["OBJECTID"]
            for v in data["features"]
            if v["attributes"]["ADMIN_AGENCY_CODE"] == "UND"
        ]
        print(p.stem, ids, flush=True)
        return ids

    with ThreadPoolExecutor(4) as pool:
        found = dict(zip([p.stem for p in unknown], pool.map(job, unknown)))
    assert all(v == [1120] for v in found.values())
    if found:
        response = rb.checked(
            m.top.SMA + "/query",
            params=dict(
                f="geojson",
                objectIds=1120,
                returnGeometry="true",
                outFields="ADMIN_AGENCY_CODE",
                outSR=4326,
            ),
            timeout=90,
        )
        assert response.status_code == 500
        save(
            W / "und", dict(http=response.status_code, object_id=1120, count=len(found))
        )


def eligible(r):
    return (
        not (r["holds"] or r["operating"] or r.get("disconnected"))
        and r["proxy_m"] is not None
    )


def publish():
    rb.disk()
    records = read(OUT / "records.json")
    summary = {}
    for st, rows in records.items():
        classes_by_id = read(W / (st + ".classes"))
        rings = prior(st, "rings")
        for i, r in rows.items():
            if i in classes_by_id:
                r["recorded_class"] = classes_by_id[i]
            r["adjacent_to"] = [
                j for j, anchor in rings.items() if i != j and i in anchor["contacts"]
            ]
            if r["screened"] and (
                r.get("sma_forest_m") is None or r["sma_forest_m"] > 5
            ):
                r.setdefault("reason", "no SMA USFS contact within 5 m")
        summary[st] = dict(
            screened=sum(r["screened"] for r in rows.values()),
            anchors=len(rings),
            contacts=sum(len(r["adjacent_to"]) for r in rows.values()),
            distinct=len(rows),
        )
    save(OUT / "records.json", records)
    table = read(W / "table")
    travel_data = read(W / "travel")
    for k, r in table.items():
        st = k[:2]
        for i in r["objects"]:
            v = records[st][i]
            if v.get("reason"):
                r["holds"][i] = v["reason"]
        r["getting_there_km"] = travel_data.get(k)
        r["classes"] = [records[st][i]["recorded_class"] for i in r["objects"]]
        r["over_limit_m"] = {
            i: {
                s: dict(width_m=x["width_m"], depth_m=x["depth_m"])
                for s, x in records[st][i]["sources"].items()
                if not m.permitted({s: x})
            }
            for i in r["holds"]
        }
        if any("unresolved" in records[st][i] for i in r["objects"]):
            r["sma_unresolved"] = True
        if r["reason"] == "lidar queue" and not eligible(r):
            r["reason"] = "held despite proxy"
    ranked = [k for k, v in table.items() if eligible(v)]
    assert ranked and table[ranked[0]]["proxy_m"] < 140
    save(
        DOC / "returns.json",
        dict(summary=summary, layouts=table, pair=read(W / "pair"), ranked=ranked),
    )
    free = list(map(int, (W / "disk").read_text().split()))
    meter = int((W / "bytes").read_text())
    assert min(free) >= 5 * 2**30 and meter <= 2**31
    save(
        OUT / "run.json",
        dict(
            bytes=meter,
            free_bytes=free,
            source="68153e78821ddff8a05fc5077e2e2936ed35e6d3",
            tiles=read(W / "tiles"),
            unresolved=read(W / "und"),
            benchmark=benchmark(),
            lidar_queue=[],
            stop="no eligible proxy at 140 m",
        ),
    )
    print(summary, len(ranked), ranked[0], meter, min(free))


if __name__ == "__main__":
    init()
    for cmd in sys.argv[1:]:
        globals()[cmd]()
