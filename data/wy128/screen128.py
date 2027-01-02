from parcels128 import *
from snowrecon_mt121 import fit, cached
from functools import lru_cache
import snowrecon_us_gates as us

us.sl.fetch = cached


def prep():
    rows = read(m.W / "rows")
    items = defaultdict(list)
    for r in rows:
        items[r["pid"]].append(r)
    keys = sorted(items)
    parts = {
        i: edge.polygon(
            sh.union_all(
                [
                    transform(edge.xy, sh.make_valid(sh.geometry.shape(x["geometry"])))
                    for x in items[i]
                ]
            )
        )
        for i in keys
    }
    tree = sh.STRtree(list(parts.values()))

    def identity(i):
        groups = {x["block"] for x in items[i]}
        if len(groups) == 1 and not any(x["public"] for x in items[i]):
            return next(iter(groups))

    roots = set()
    traces = {}
    for v in ends():
        path = route(v)
        hits = {
            keys[t]: parts[keys[t]].intersection(path).length
            for t in tree.query(path, predicate="intersects")
        }
        ids = sorted(i for i, h in hits.items() if h > 0)
        roots.update(ids)
        groups = {identity(i) for i in ids}
        reason = (
            "ownership_unverified"
            if None in groups or not ids
            else "different groups" if len(groups) > 1 else "same group"
        )
        traces[v["id"]] = dict(
            region=v["region"],
            rank=v["order"],
            drop10_m=v["drop_m"],
            median_m=v["rank_m"],
            p90_m=v["drop_m"] * old.p.cal["p90"],
            crossed_m=hits,
            lots=ids,
            status=reason,
            uncovered_m=path.difference(sh.union_all([parts[i] for i in ids])).length,
        )
    batch = list(batches())[2]
    roots.update(i for x in batch for i in x["lots"])
    rings = {}
    for i in sorted(roots):
        p = parts[i]
        links = {}
        for t in tree.query(p, predicate="dwithin", distance=5):
            j = keys[t]
            if j == i:
                continue
            g = parts[j]
            length = p.boundary.intersection(g.boundary).length
            links[j] = dict(
                edge_m=length,
                gap_m=p.distance(g),
                same=bool(identity(i) and identity(j) == identity(i)),
                public=any(x["public"] for x in items[j]),
            )
        rings[i] = links
    ids = set(roots)
    for i, v in rings.items():
        ids.update(j for j, d in v.items() if d["same"] and d["edge_m"] > 0)
    usable = sorted(i for i in ids if identity(i) and not i.startswith("object-"))
    print("usable", len(usable), flush=True)
    m.save("ends", traces)
    m.save("batch", batch)
    m.save("neighbors", rings)
    (m.W / "geo").write_text(json.dumps({i: parts[i].wkb_hex for i in usable}))
    (m.W / "groups").write_text(json.dumps({i: identity(i) for i in usable}))


def geos():
    return {k: sh.from_wkb(v) for k, v in read(m.W / "geo").items()}


def surfaces():
    idx = {}
    for k, g in geos().items():
        if g.area > 2e8:
            continue
        group = tuple(int(t / 25000) for t in g.centroid.coords[0])
        idx.setdefault(group, []).append(k)
    gs = geos()
    out = {}
    for n, keys in enumerate(idx.values()):
        bounds = transform(
            edge.ll, sh.union_all([gs[k] for k in keys]).buffer(10)
        ).bounds
        args = dict(
            f="json",
            geometryType="esriGeometryEnvelope",
            geometry=",".join(map(str, bounds)),
            inSR=4326,
            returnGeometry="false",
            spatialRel="esriSpatialRelIntersects",
        )
        key = "sma" + str(n)
        if (m.W / key).exists():
            continue
        r = query(
            key,
            old.v.h.SMA + "/query",
            dict(
                args,
                where="ADMIN_AGENCY_CODE NOT IN ('PVT','UNK','UND')",
                outFields="OBJECTID,ADMIN_AGENCY_CODE",
            ),
        )
        if not r:
            break
        features = r.json()["features"]
        ids = [str(x["attributes"]["OBJECTID"]) for x in features]
        print(n, ids, flush=True)
        (m.W / key).write_text(json.dumps(dict(lots=keys, ids=ids)))
        out.update({i: ids for i in keys})
    (m.W / "sma-index").write_text(json.dumps(out))


if __name__ == "__main__":
    prep()
    surfaces()


def masks():
    data = read(m.W / "sma-index")
    for oid in sorted({i for lot in data.values() for i in lot}, reverse=True):
        key = "agency" + oid
        if (m.W / key).exists():
            continue
        r = query(
            key,
            old.v.h.SMA + "/query",
            dict(
                f="geojson",
                returnZ="false",
                returnM="false",
                where="OBJECTID=" + oid,
                outFields="ADMIN_AGENCY_CODE",
                outSR=5070,
                geometryPrecision=3,
            ),
        )
        if r:
            (x,) = r.json()["features"]
            (m.W / key).write_bytes(sh.geometry.shape(x["geometry"]).wkb)
            print(key, x["properties"], len(r.content), flush=True)


def state():
    polys = [
        list(sh.ops.orient(transform(edge.ll, g).envelope, sign=-1).exterior.coords)
        for g in geos().values()
    ]
    features = []
    for j in range(0, len(polys), 5):
        r = query(
            "compactState" + str(j),
            wy.STATE + "/query",
            dict(
                f="geojson",
                geometryType="esriGeometryPolygon",
                geometry=json.dumps(
                    dict(
                        rings=[
                            [[round(t, 7) for t in pt] for pt in ring]
                            for ring in polys[j : j + 5]
                        ]
                    ),
                    separators=(",", ":"),
                ),
                where=wy.WHERE,
                spatialRel="esriSpatialRelIntersects",
                outFields="OBJECTID",
                inSR=4326,
                outSR=4326,
                geometryPrecision=9,
            ),
        )
        assert r
        d = r.json()
        features.extend(d["features"])
        assert not d.get("properties", {}).get("exceededTransferLimit")
    (m.W / "stateLots").write_bytes(
        sh.union_all(
            [
                transform(edge.xy, sh.make_valid(sh.geometry.shape(v["geometry"])))
                for v in features
            ]
        ).wkb
    )
    print(len(features))
