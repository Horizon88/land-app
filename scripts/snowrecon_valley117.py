"""USGS centre-checked blocks and the endpoint sweep in local UTM zone 11."""

from snowrecon_front117 import (
    D,
    W,
    read,
    save,
    patch,
    stage,
    clean,
    transform,
    sh,
    queue,
    m,
    b,
    edge,
    old,
    r,
    retry,
    sys,
    routes,
)
import re

grid = old.grid


def acquire(label):
    folder = stage(label)
    dest = D / label
    shapes = [sh.geometry.shape(x) for x in read(dest / "retained.json").values()]
    geom = transform(edge.ll, sh.union_all(shapes))
    job = m.f.n.row("grid0", geom)
    epsg, p, inv = m.rt.project(job)
    bounds = transform(inv, p.buffer(500).envelope).bounds
    manifest = folder / "grid0.json"
    if not manifest.exists():
        tnm = retry(
            r.data,
            "TNM Idaho",
            m.rt.TNM,
            dict(
                bbox=",".join(map(str, bounds)),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
                outputFormat="JSON",
            ),
        )
        if not tnm or tnm["total"] != len(tnm["items"]):
            raise ValueError("incomplete TNM")
        products = sorted(
            {
                x["downloadURL"]
                for x in tnm["items"]
                if not re.search(r"Phase[_ ]?6|QL2", x["downloadURL"], re.I)
            }
        )
        save(manifest, products)
    products = read(manifest)
    print(label, p.bounds, products, flush=True)
    assert products and all(
        x.startswith("https://prd-tnm.s3.amazonaws.com/") for x in products
    )
    save(folder / "jobs", dict(grid0=dict(job, preferred=products)))
    with patch.object(grid.requests, "head", grid.native.size), patch.object(
        grid.f.n.audit, "fetch_range", grid.native.chunk
    ), patch.object(grid.f.n.audit, "metadata", lambda job: None), patch.object(
        b.a.e, "reproject", grid.exact
    ):
        if not (folder / "grid0.identity").exists():
            b.window("grid0")
    info = read(folder / "grid0.info")
    tests = read(folder / "grid0.identity")
    assert len(tests) == len(info["windows"])
    empty = [win["url"] for win, t in zip(info["windows"], tests) if not t["valid"]]
    tests = [t for t in tests if t["valid"]]
    save(dest / "native.json", [dict(info=info, tests=tests, noncontributing=empty)])
    assert (
        info["epsg"] == epsg
        and tests
        and all(
            x["resolution_m"] == 1 and x["valid"] and not x["different"] for x in tests
        )
    )


def measure(label):
    with patch.object(queue, "D", D), patch.multiple(
        m, D=D, W=W, stage=stage
    ), patch.object(routes, "D", D):
        m.measure(label)


def paths(label):
    with patch.object(queue, "D", D), patch.multiple(
        m, D=D, W=W, stage=stage
    ), patch.object(routes, "D", D):
        for k in read(D / label / "fits.json"):
            v = D / f"stop-{k}.json"
            if not v.exists():
                continue
            row = read(v)
            row["status"] = (
                "joint_limits_met" if row["within"] else "no_joint_drop_and_road"
            )
            save(v, row)
            assert row["best"] is None and row["longest"]["drop_m"] < 145
            if not (D / f"route-{k}.json").exists():
                routes.verify(label, int(k))


def floors(label):
    import numpy as np

    sw = m.sweep
    with patch.object(queue, "D", D):
        ps = m.shapes(label)
    checks = {}
    for key, row in read(D / label / "fits.json").items():
        r = read(D / f"stop-{key}.json")
        fit = r["fit"]
        if r["longest"]["start_m"] >= fit["floor_m"]:
            continue
        geo = transform(edge.ll, sh.union_all([ps[k] for k in row["lots"]]))
        job = m.f.n.row(key, geo)
        with patch.multiple(m, D=D, W=W):
            raw, tr, _, p, _ = m.window(label, key, job)
        z, t = m.loop.smaller(raw, tr)
        mask = sw.geometry_mask([p], z.shape, t, invert=True)
        angle = sw.base_angle(z)
        # Secondary check on the same #689 endpoint population. No new layout.
        a, b, _, grade = sw.rt.links(z, mask, p, t)
        band = (angle >= 15) & (angle <= 25)
        ok = band.flat[a] & band.flat[b] & (abs(grade) >= 15) & (abs(grade) <= 25)
        high = np.where(grade[ok] > 0, b[ok], a[ok])
        low = np.where(grade[ok] > 0, a[ok], b[ok])
        start, _ = sw.highest(z, high, low)
        ends = np.unique(low)
        assert len(ends) == r["endpoints"]
        drops = z.flat[start[ends]] - z.flat[ends]
        eligible = z.flat[start[ends]] >= fit["floor_m"]
        roads = m.f.n.roads(geo, job["lon"])
        idx, dist = sh.STRtree(sh.get_parts(roads)).query_nearest(
            sh.points(sw.rt.coords(t, ends, z.shape)),
            all_matches=False,
            return_distance=True,
        )
        assert np.array_equal(idx[0], np.arange(len(ends)))

        def pick(ok, drops=drops, z=z, start=start, ends=ends, dist=dist):
            if not ok.any():
                return None
            j = np.flatnonzero(ok)[np.argmax(drops[ok])]
            return {
                "return_m": float(drops[j]),
                "start_m": float(z.flat[start[ends[j]]]),
                "road_m": float(dist[j]),
            }

        assert float(drops.max()) == r["longest"]["drop_m"]
        checks[key] = dict(
            above_floor=pick(eligible), above_in_reach=pick(eligible & (dist <= 1000))
        )
    save(D / label / "starts.json", checks)


if __name__ == "__main__":
    for op in sys.argv[1:]:
        fn, label = op.split(":")
        globals()[fn](label)
