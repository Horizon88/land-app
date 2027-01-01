"""Screen every Cache contact. Retain both originals when testing a third lot."""

from maps112 import *
from layers import SERVICES
import pyogrio
import snowrecon_field102 as shared
from run110 import n, np, stops, rt, Resampling, reproject
from catalog78 import products
from rules111 import classify
from rules97 import EXCLUDED

n.lidar.W = n.mosaic.W = edges.W = W
n.measure.W = Path(".west/ut71")
ids = CACHE.split("|")[-1].split("+")


def masks(p):
    box = p.envelope.buffer(40)
    path = (
        "/vsizip/"
        + str(Path(".west/close66/UT.zip").resolve())
        + "/PADUS4_0_StateUT.gdb"
    )
    _, _, g, attr = pyogrio.raw.read(
        path,
        layer="PADUS4_0Fee_State_UT",
        columns=["Own_Type"],
        bbox=transform(s.project(32612, 5070), box).bounds,
    )
    public = {
        "PAD-US": sh.union_all(
            [
                transform(
                    s.project(5070, 32612), sh.make_valid(sh.from_wkb(h))
                ).intersection(box)
                for h, t in zip(g, attr[0])
                if t != "PVT"
            ]
        )
    }
    for name, (url, col) in SERVICES.items():
        rows = shapes(url, box, col)
        assert p.difference(sh.union_all([a for _, a in rows])).area < 0.1
        public[name] = sh.union_all(
            [g.intersection(box) for a, g in rows if a[col] not in ("PVT", "Private")]
        )
    return public


def measure(i, p):
    g = transform(s.project(32612, 4326), p)
    fit = n.nw.snow(g)
    urls = sorted(set(products("UT", p)))
    print(i, p.geom_type, fit["floor_m"], len(urls), flush=True)
    with ThreadPoolExecutor(5) as pool:
        n.mosaic.acquire(i, p, urls, pool, 32612)
    folder = W / i
    meta = read(folder / "block.info")
    if meta["missing"]:
        return dict(grid=meta, status="pending_lidar")
    x, _, _, y = meta["bounds"]
    t = n.from_origin(x, y, 1, 1)
    z = np.load(folder / "block.npy", mmap_mode="r")
    road = n.roads(g)
    r = n.nw.measure(folder, i, g, z, t, road)
    a = np.empty((z.shape[0] // 3, z.shape[1] // 3), np.float32)
    t3 = t * rt.Affine.scale(3)
    reproject(
        z,
        a,
        src_transform=t,
        dst_transform=t3,
        src_crs=32612,
        dst_crs=32612,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    _, p, _ = rt.project(n.nw.n.row(i, g))
    v = stops(a.astype(float), t3, p, road, fit["floor_m"])
    (folder / "block.npy").unlink()
    return dict(
        grid=meta,
        fit=fit,
        days=r.get("days"),
        vertical_m=r["gates"]["floor"]["value"],
        steep_pct=r["steep_pct"],
        longest_m=r["steep_max_run_m"],
        exposure=r["exposure"],
        clear={k: a["clear"] for k, a in r["routes"].items()},
        stops={
            k: v[k]
            for k in ["longest", "closest", "supported", "above_within", "endpoints"]
        },
    )


def run():
    prior = read("data/ut92/review.json")
    neighbours = {i: prior["lots"]["UT|Cache|" + i]["neighbours"] for i in ids}
    keys = sorted({r["parcel"] for rows in neighbours.values() for r in rows})
    fs = edges.query(
        "Cache",
        where=s.ut63.clause(keys),
        outFields="PARCEL_ID",
        returnGeometry="true",
        outSR=32612,
        geometryPrecision=4,
    )["features"]
    raw = {
        i: sh.union_all(
            [
                sh.make_valid(s.geometry(f["geometry"]))
                for f in fs
                if f["attributes"]["PARCEL_ID"] == i
            ]
        )
        for i in keys
    }
    assert all(not g.is_empty for g in raw.values())
    t = targets(CACHE)
    base = sh.union_all([raw[i] for i in ids])
    table = {}
    out = {}
    for i in keys:
        edges_m = {
            j: raw[j].boundary.intersection(raw[i].boundary).length
            for j in ids
            if i != j
        }
        status = classify(t, identity("Cache", i))
        table[i] = dict(shared_m=edges_m, identity=status, member=i in ids)
        if i in ids or not max(edges_m.values()) or status != "same_block":
            continue
        p, checks = shared.permitted_footprint(raw[i], masks(raw[i]))
        table[i].update(
            checks=checks,
            kept_m2=p.area,
            retained_edge_m=p.boundary.intersection(base.boundary).length,
        )
        if table[i]["retained_edge_m"] > 0:
            out[i] = base.union(p)
        write(D / "contacts.json", table)
    write(D / "contacts.json", table)
    for i, p in out.items():
        f = D / (i + ".json")
        if not f.exists():
            write(f, measure(i, p))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
