"""Montana S2-P. Source geometries stay in metered scratch."""

import json, sys, hashlib, gzip
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import numpy as np
import snowrecon_search_gate2_private as sp
from snowrecon_site91 import OUT, BASE, read, save, sh, edge, l, gate, transform
import snowrecon_union90 as u

a = l.v.a


def setup(key):
    l.BASE = BASE
    l.setup(key)
    u.W = l.W
    u.guard = l.guard
    return l.W


def cad():
    w = setup("cad")
    if not (w / "ids").exists():
        d = a.post(
            "MT",
            where="PropType IN ('Improved Property','Vacant Land')",
            returnIdsOnly="true",
        )
        save(w / "ids", sorted(d["objectIds"]))
    ids = read(w / "ids")
    print(len(ids), flush=True)
    assert ids

    def page(i):
        p = w / str(i)
        if p.exists():
            return
        batch = ids[i : i + 1000]
        res = a.post(
            "MT",
            objectIds=",".join(map(str, batch)),
            outFields="OBJECTID",
            outSR=5070,
            geometryPrecision=2,
            returnM="false",
            returnZ="false",
            f="geojson",
        )
        assert sorted(x["properties"]["OBJECTID"] for x in res["features"]) == batch
        geom = sh.from_geojson(
            [
                json.dumps(x["geometry"]) if x["geometry"] else None
                for x in res["features"]
            ]
        )
        if i == 0:
            print(sh.total_bounds(geom), flush=True)
        with p.open("wb") as f:
            np.save(f, sh.to_wkb(geom))
        if i % 20000 == 0:
            print(i, flush=True)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(page, range(0, len(ids), 1000)))


def sma():
    w = setup("sma")
    url = u.SMA + "/query"

    def query(**params):
        r = l.rb.checked(url, params={"f": "json", **params}, timeout=100)
        r.raise_for_status()
        return r.json()

    if not (w / "ids").exists():
        bounds = a.state("MT").bounds
        d = query(
            where="ADMIN_AGENCY_CODE NOT IN ('PVT','UNK','UND')",
            geometry=",".join(map(str, bounds)),
            geometryType="esriGeometryEnvelope",
            inSR=5070,
            returnIdsOnly="true",
        )
        save(w / "ids", d["objectIds"])
    ids = read(w / "ids")
    print(len(ids), flush=True)

    def item(i):
        if (w / str(i)).exists():
            return
        d = query(
            f="geojson",
            where=f"OBJECTID={i}",
            outFields="ADMIN_AGENCY_CODE",
            outSR=5070,
            returnZ="false",
            returnM="false",
        )
        (f,) = d["features"]
        assert f["properties"]["ADMIN_AGENCY_CODE"] not in ("PVT", "UND", "UNK", None)
        (w / str(i)).write_bytes(sh.from_geojson(json.dumps(f["geometry"])).wkb)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(item, ids))


def box(k):
    x, y = map(int, k.split("_"))
    return sh.box(12000 * x, 12000 * y, 12000 * (x + 1), 12000 * (y + 1))


def inventory():
    import fiona

    w = setup("inventory")
    with fiona.open("zip://" + str(edge.mt.CACHE / "tl_2025_us_county.zip")) as src:
        counties = {
            x.properties["NAME"]: transform(edge.xy, sh.geometry.shape(x.geometry))
            for x in src
            if x.properties["STATEFP"] == "30"
        }
    groups = {
        "Crazies": ["Sweet Grass", "Park", "Meagher"],
        "Castles": ["Judith Basin", "Fergus", "Wheatland", "Cascade", "Chouteau"],
        "Absaroka-Beartooth": ["Stillwater", "Carbon"],
        "SW": [
            "Gallatin",
            "Madison",
            "Beaverhead",
            "Deer Lodge",
            "Granite",
            "Silver Bow",
            "Jefferson",
        ],
        "Front": ["Lewis and Clark", "Teton", "Pondera", "Glacier"],
        "Ravalli": ["Ravalli"],
    }
    rows = read(l.US / "pending89/windows.json")
    counts = Counter()
    for file in [
        a.edge.ROOT / "data" / ("snowrecon_us_" + s) / "paths.jsonl.gz"
        for s in ["gate74", "audit82", "review84", "review84/residual"]
    ] + [l.US / "pending89/paths.jsonl.gz"]:
        with gzip.open(file) as stream:
            for line in stream:
                x = json.loads(line)
                if x["state"] == "MT":
                    counts[x["id"].split(".")[0]] += 1
    for g in counties.values():
        sh.prepare(g)
    for k, x in rows.items():
        p = box(k)
        candidates = [i for i, t in counties.items() if t.intersects(p)]
        county = max(candidates, key=lambda i: counties[i].intersection(p).area)
        group = next(
            (n for n, ll in groups.items() if county in ll),
            "west MT" if p.centroid.x < edge.xy(-111, 47)[0] else "Other MT",
        )
        x.update(
            group=group,
            county=county,
            prior=counts[k],
            tiles=list(edge.terrain_files(transform(edge.ll, p.buffer(3000).envelope))),
        )
    save(w / "rows", rows)
    print(Counter(x["group"] for x in rows.values() if x["prior"]))
    print(
        Counter(
            t
            for x in rows.values()
            if x["prior"]
            for t in x["tiles"]
            if not (edge.mt.CACHE / "dem" / ("USGS_13_" + t + ".tif")).exists()
        )
    )


def union():
    w = setup("union")
    src = BASE / "cad"
    gs = np.concatenate(
        [
            np.load(src / str(i), allow_pickle=True)
            for i in range(0, len(read(src / "ids")), 1000)
        ]
    )
    lots = u.index(sh.from_wkb(gs))
    del gs
    print("parcel index", len(lots.geometries), flush=True)
    fees, _, mask = a.fee("MT")
    public = u.index(fees[mask])
    del fees
    src = BASE / "sma"
    govt = u.index(
        [sh.from_wkb((src / str(i)).read_bytes()) for i in read(src / "ids")]
    )
    state = a.state("MT")
    sh.prepare(state)

    def cut(k):
        dest = w / k
        if dest.exists():
            return
        p = box(k)
        if not state.contains(p):
            p = p.intersection(state)
        g, count = u.clipped(lots, p)
        for tree in (public, govt):
            if g.is_empty:
                break
            pub, _ = u.clipped(tree, p)
            if not pub.is_empty:
                g = sh.difference(g, pub)
        if not g.is_valid:
            g = sh.make_valid(g)
        if g.geom_type not in ("Polygon", "MultiPolygon"):
            g = sh.union_all(u.polygons(g))
        if g.is_empty:
            g = sh.Polygon()
        sp.source_hash(g)
        dest.write_bytes(g.wkb)

    rows = read(BASE / "inventory/rows")
    keys = sorted(
        rows, key=lambda k: (rows[k]["group"] != "Crazies", -rows[k]["prior"])
    )
    with ThreadPoolExecutor(5) as ex:
        for i, _ in enumerate(ex.map(cut, keys)):
            if i % 100 == 0:
                print(i, flush=True)
    for k, x in rows.items():
        g = sh.from_wkb((w / k).read_bytes())
        x.update(sha256=sp.source_hash(g), area_m2=g.area)
    digest = hashlib.sha256(
        "".join(k + " " + rows[k]["sha256"] + "\n" for k in sorted(rows)).encode()
    ).hexdigest()
    save(
        OUT / "union.json",
        dict(
            sha256=digest,
            windows=rows,
            rows=len(read(BASE / "cad/ids")),
            parcel_source=a.URL["MT"],
            sma=u.SMA,
        ),
    )


def getdem():
    w = setup(sys.argv[2])
    l.v.r.W = w
    with l.patch.object(sys, "argv", ["v", "dem", *sys.argv[3:]]):
        l.v.dem()


if __name__ == "__main__":
    globals()[sys.argv[1]]()
