"""Audit actual stop paths and measure a second, easement-free bound without modifying the site."""

from snowrecon_ravalli_blocks112 import (
    m,
    queue,
    stage,
    clean,
    D,
    W,
    read,
    save,
    sh,
    patch,
    edge,
    transform,
    shapes,
    prior,
    sys,
)
from snowrecon_ravalli112 import xy, inv, county, r, get, p, json
from snowrecon_canopy109 import TCC
import snowrecon_exposure as ex
import rasterio

np = m.np
rt = m.rt
s = m.sweep


def window(i):
    with patch.object(queue, "D", D), patch.multiple(m, D=D, W=W):
        polys = shapes("basin")
        lots = read(D / "basin/fits.json")[str(i)]["lots"]
        job = m.f.n.row(
            str(i), transform(edge.ll, sh.union_all([polys[k] for k in lots]))
        )
        return m.window("basin", i, job)


def county_check():
    stage("county")
    url = county + "Conservation_Easements/FeatureServer/0"
    raw = get("County metadata", url, dict(f="json"))
    if raw:
        v = json.loads(raw)
        print(v.get("name"), [x["name"] for x in v.get("fields", [])])
    hits = r.spatial("County easements", url, "*", transform(edge.ll, p).bounds)
    if hits is not None:
        area = sh.union_all([transform(edge.xy, g) for g, _ in hits]).intersection(p)
        save(D / "county.json", dict(area_m2=area.area, url=url))
        print(area.area)
    for q in [
        '"Lake Como" AND "boat" type:"Feature Service"',
        '"boat ramps" Montana type:"Feature Service"',
    ]:
        from snowrecon_ravalli112 import search

        print(search(q)[:2])
    clean("county")


def canopy():
    folder = stage("canopy")
    z, t, job, poly, _ = window(105)
    y, x = z.shape
    bbox = ",".join(map(str, [t.c, t.f - y, t.c + x, t.f]))
    args = dict(
        bbox=bbox,
        bboxSR=32611,
        imageSR=32611,
        size=f"{x},{y}",
        format="tiff",
        pixelType="U8",
        interpolation="RSP_NearestNeighbor",
        time="1719792000000",
        renderingRule=json.dumps(dict(rasterFunction="None")),
        f="image",
    )
    raw = get("USFS canopy", TCC + "/exportImage", args)
    if raw and raw[:2] in [b"II", b"MM"]:
        (folder / "tree.tif").write_bytes(raw)
    else:
        print(str(raw)[:200])
    data = get(
        "USFS vintage",
        TCC + "/query",
        dict(
            f="json",
            time=args["time"],
            geometry=",".join(map(str, poly.centroid.coords[0])),
            geometryType="esriGeometryPoint",
            inSR=32611,
            returnGeometry="false",
            outFields="beginyear,endyear",
        ),
    )
    if data:
        save(D / "years.json", [v["attributes"] for v in json.loads(data)["features"]])


def flow():
    z, t, job, poly, _ = window(105)
    line = transform(
        xy,
        sh.LineString(read(prior / "route-105.json")["paths"]["descent"]["polyline"]),
    )
    mask = s.geometry_mask([poly], z.shape, t, invert=True)
    target = s.geometry_mask([line.buffer(50, quad_segs=64)], z.shape, t, invert=True)
    angle = ex.slope(z, 1)
    dest = ex.flow(z, target)
    ix = np.flatnonzero(mask & ex.band(angle) & target.ravel()[dest])
    y, x = np.divmod(dest.flat[ix], z.shape[1])
    d = sh.line_locate_point(line, sh.points(t.c + x + 0.5, t.f - y - 0.5))
    loc = sh.line_interpolate_point(line, d)
    drop = (
        z.flat[ix]
        - z[(t.f - sh.get_y(loc)).astype(int), (sh.get_x(loc) - t.c).astype(int)]
    )
    ok = drop > 0
    ix = ix[ok]
    assert len(ix) == 16941
    gy, gx = np.gradient(z)
    aspect = np.degrees(np.arctan2(-gx.flat[ix], gy.flat[ix])) % 360
    slope = angle.flat[ix]
    tree = None
    if (W / "canopy/tree.tif").exists():
        with rasterio.open(W / "canopy/tree.tif") as ds:
            assert ds.transform == t and ds.crs.to_epsg() == 32611
            tree = ds.read(1).flat[ix]
            assert tree.max() <= 100
    out = []
    for j in range(0, 450, 50):
        take = (d[ok] >= j) & (d[ok] < j + 50)
        out.append(
            dict(
                start_m=j,
                end_m=min(j + 50, line.length),
                cells=int(take.sum()),
                max_drop_m=float(drop[ok][take].max()) if take.any() else None,
            )
        )
    stats = dict(
        min_deg=float(slope.min()),
        mean_deg=float(slope.mean()),
        max_deg=float(slope.max()),
        compass=dict(
            zip(
                "N NE E SE S SW W NW".split(),
                np.bincount(
                    ((aspect + 22.5) % 360 // 45).astype(int), minlength=8
                ).tolist(),
            )
        ),
        canopy_pct=float(tree.mean()) if tree is not None else None,
        segments=out,
        status="avalanche review: unresolved",
    )
    print(stats)
    save(D / "avalanche.json", stats)
    clean("canopy")


def avoidance():
    raw, t, job, poly, _ = window(105)
    z, t = m.loop.smaller(raw, t)
    mask = s.geometry_mask([poly], z.shape, t, invert=True)
    roads = m.f.n.roads(sh.geometry.shape(job["geometry"]), job["lon"])
    tree = sh.STRtree(sh.get_parts(roads))
    easement = transform(
        xy, sh.geometry.shape(read(prior / "title.json")["MT"]["geometry"])
    )
    slope = s.base_angle(z)
    a, b, _, g = rt.links(z, mask, poly, t)
    band = (slope >= 15) & (slope <= 25)
    ok = band.flat[a] & band.flat[b] & (abs(g) >= 15) & (abs(g) <= 25)
    high = np.where(g[ok] > 0, b[ok], a[ok])
    low = np.where(g[ok] > 0, a[ok], b[ok])
    del a, b, g

    def scan(h, l):
        start, parent = s.highest(z, h, l)
        ends = np.unique(l)
        top = start[ends]
        drop = z.flat[top] - z.flat[ends]
        _, dist = tree.query_nearest(
            sh.points(rt.coords(t, ends, z.shape)),
            return_distance=True,
            all_matches=False,
        )

        def row(j):
            line = sh.LineString(
                rt.coords(t, rt.follow(parent, ends[j])[::-1], z.shape)
            )
            return dict(
                drop_m=float(drop[j]),
                road_m=float(dist[j]),
                overlap_m=line.intersection(easement).length,
                end=int(ends[j]),
                start_m=float(z.flat[top[j]]),
            )

        eligible = s.gate(drop, dist)
        return [row(j) for j in np.flatnonzero(eligible)], row(
            np.argmax(np.where(dist <= 1000, drop, -1))
        )

    rows, best = scan(high, low)
    assert len(rows) == 45 and best["drop_m"] == 163.6060791015625
    sh.prepare(easement)
    keep = ~sh.intersects(
        easement, sh.linestrings(rt.coords(t, np.column_stack([high, low]), z.shape))
    )
    clear, other = scan(high[keep], low[keep])
    print(len(rows), min(x["overlap_m"] for x in rows), len(clear), other)
    save(
        D / "alternatives.json",
        dict(all_stops=rows, best=best, avoiding=clear, best_avoiding_within_km=other),
    )


def bound():
    """Union only bounds what any subset can do. No floor or capacity on this union."""
    meta = read(D / "basin/native.json")[0]["info"]
    x, y, X, Y = meta["bounds"]
    raw = np.load(W / "basin/grid0.npy", mmap_mode="r")
    z, t = m.loop.smaller(raw, rt.Affine(1, 0, x, 0, -1, Y))
    parcels = [
        transform(xy, transform(edge.ll, sh.geometry.shape(g)))
        for g in read(D / "basin/retained.json").values()
    ]
    poly = sh.union_all(parcels)
    mask = s.geometry_mask([poly], z.shape, t, invert=True)
    slope = s.base_angle(z)
    band = (slope >= 15) & (slope <= 25)
    # Keep the two orthogonal support cells for every possible diagonal.
    from scipy.ndimage import binary_dilation

    a, b, _, g = rt.links(z, mask & binary_dilation(band), poly, t)
    ok = band.flat[a] & band.flat[b] & (abs(g) >= 15) & (abs(g) <= 25)
    high = np.where(g[ok] > 0, b[ok], a[ok])
    low = np.where(g[ok] > 0, a[ok], b[ok])
    del a, b, g, ok
    roads = m.f.n.roads(
        transform(inv, poly), read(prior / "stop-105.json")["fit"]["lon"]
    )
    tree = sh.STRtree(sh.get_parts(roads))
    easement = sh.union_all(
        [
            transform(xy, sh.geometry.shape(v["geometry"]))
            for v in read(D / "extended.json")
        ]
    )
    sh.prepare(easement)

    def scan(h, l):
        start, parent = s.highest(z, h, l)
        ends = np.unique(l)
        drop = z.flat[start[ends]] - z.flat[ends]
        best = int(drop.argmax())
        idx = np.union1d(np.flatnonzero(drop >= 150), [best])
        _, dist = tree.query_nearest(
            sh.points(rt.coords(t, ends[idx], z.shape)),
            return_distance=True,
            all_matches=False,
        )
        return dict(
            max_m=float(drop[best]),
            road_m=float(dist[np.argmax(drop[idx])]),
            eligible=int(s.gate(drop[idx], dist).sum()),
            closest_m=(
                float(dist[drop[idx] >= 150].min()) if (drop >= 150).any() else None
            ),
        )

    all_routes = scan(high, low)
    keep = ~sh.intersects(
        easement, sh.linestrings(rt.coords(t, np.column_stack([high, low]), z.shape))
    )
    out = dict(unrestricted=all_routes, avoiding=scan(high[keep], low[keep]))
    print(out)
    save(D / "bound.json", out)


def pair_check():
    import snowrecon_mtroutes111 as checks

    with patch.object(queue, "D", D), patch.multiple(m, D=D, W=W), patch.object(
        checks, "D", D
    ):
        checks.verify("basin", 100)
    props = read(D / "basin/retained.json")
    pair = sh.union_all(
        [sh.geometry.shape(props[k]) for k in read(D / "stop-100.json")["lots"]]
    )
    overlap = sh.union_all(
        [
            transform(edge.xy, sh.geometry.shape(v["geometry"]))
            for v in read(D / "extended.json")
        ]
    ).intersection(pair)
    save(
        D / "pair-overlay.json",
        dict(area_m2=overlap.area, pct=100 * overlap.area / pair.area),
    )


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
