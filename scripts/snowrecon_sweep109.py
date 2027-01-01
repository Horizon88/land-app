"""Every downhill arc and every stopping cell, including intermediate stops."""

from snowrecon_reach109 import (
    D,
    W,
    options,
    site,
    key,
    f,
    read,
    save,
    stage,
    np,
    sh,
    hashlib,
)
import rasterio
from rasterio.features import geometry_mask
from rasterio.warp import reproject, Resampling

rt = f.gate.rt


def gate(drop, distance):
    return (drop >= 150) & (distance <= 1000)


def highest(z, high, low):
    # Every edge strictly descends. At a common endpoint only the highest
    # reachable start can improve the vertical or the upper snow-floor test.
    start = np.arange(z.size)
    parent = np.full(z.size, -1, dtype=np.int32)
    for j in np.argsort(-z.flat[high], kind="stable"):
        h, l = high[j], low[j]
        if z.flat[start[h]] > z.flat[start[l]]:
            start[l] = start[h]
            parent[l] = h
    return start, parent


def window(i):
    folder = W / "native"
    job = read(folder / "jobs")[str(i)]
    epsg, p, inv = rt.project(job)
    X0, _, _, Y0 = read(folder / "full.info")["bounds"]
    x, y, X, Y = [
        int(fn(v / 3)) * 3
        for v, fn in zip(p.buffer(60).bounds, [np.floor, np.floor, np.ceil, np.ceil])
    ]
    z = np.load(folder / "full.npy", mmap_mode="r")[Y0 - Y : Y0 - y, x - X0 : X - X0]
    assert z.shape == (Y - y, X - x)
    t = f.n.audit.Affine(1, 0, x, 0, -1, Y)
    k = list(options)[i]
    prev = site if k == key else options[k]
    if (
        "native" in prev
        and hashlib.sha256(z.tobytes()).hexdigest() != prev["native"]["sha256"]
    ):
        # Smaller windows stopped as soon as the 5 m buffer was complete.
        # Replay the contributing windows exactly, including exterior nodata.
        clip = np.full_like(z, np.nan)
        for w in prev["native"]["windows"]:
            if "window" not in w:
                continue
            with rasterio.open(folder / "tiles-full" / w["url"].split("/")[-1]) as ds:
                win = rasterio.windows.Window(*w["window"])
                src = ds.read(1, window=win, masked=True).filled(np.nan)
                tmp = np.empty_like(clip)
                reproject(
                    src,
                    tmp,
                    src_transform=ds.window_transform(win),
                    src_crs=ds.crs,
                    dst_transform=t,
                    dst_crs=epsg,
                    src_nodata=np.nan,
                    dst_nodata=np.nan,
                    resampling=Resampling.nearest,
                )
                np.copyto(clip, tmp, where=np.isnan(clip))
        need = geometry_mask([p.buffer(5)], z.shape, t, invert=True)
        assert np.array_equal(clip[need], z[need])
        assert hashlib.sha256(clip.tobytes()).hexdigest() == prev["native"]["sha256"]
        z = clip
    return z, t, job, p, inv


def screen(i, k):
    data = options[k]
    z, t, job, p, inv = window(i)
    floor = data["fit"]["floor_m"]
    sig = hashlib.sha256(z.tobytes()).hexdigest()
    prev = site if k == key else data
    if "native" in prev:
        assert sig == prev["native"]["sha256"], (k, sig, prev["native"]["sha256"])
    z3 = np.empty((z.shape[0] // 3, z.shape[1] // 3), np.float32)
    reproject(
        z,
        z3,
        src_transform=t,
        dst_transform=t * rt.Affine.scale(3),
        src_crs=32612,
        dst_crs=32612,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    z = z3.astype(float)
    t = t * rt.Affine.scale(3)
    mask = geometry_mask([p], z.shape, t, invert=True)
    assert np.isfinite(z[mask]).all()
    roads = f.n.roads(sh.geometry.shape(job["geometry"]), job["lon"])
    angle = base_angle(z)
    a, d, _, grade = rt.links(z, mask, p, t)
    band = (angle >= 15) & (angle <= 25)
    ok = band.flat[a] & band.flat[d] & (abs(grade) >= 15) & (abs(grade) <= 25)
    high = np.where(grade[ok] > 0, d[ok], a[ok])
    low = np.where(grade[ok] > 0, a[ok], d[ok])
    del a, d, grade, _
    start, parent = highest(z, high, low)
    ends = np.unique(low)
    top = start[ends]
    drops = z.flat[top] - z.flat[ends]
    xy = rt.coords(t, ends, z.shape)
    tree = sh.STRtree(sh.get_parts(roads))
    idx, dist = tree.query_nearest(
        sh.points(xy), all_matches=False, return_distance=True
    )
    assert np.array_equal(idx[0], np.arange(len(ends)))
    qualified = drops >= 150
    inside = dist <= 1000

    def best(allowed, sort):
        if not allowed.any():
            return None
        j = np.flatnonzero(allowed)[np.argmin(sort[allowed])]
        path = rt.follow(parent, ends[j])[::-1]
        return dict(
            drop_m=float(drops[j]),
            road_m=float(dist[j]),
            start_m=float(z.flat[top[j]]),
            head=inv(*rt.coords(t, top[j], z.shape)),
            bottom=inv(*xy[j]),
            cells=len(path),
        )

    eligible = gate(drops, dist)
    out = dict(
        lots=data["lots"],
        travel=data["travel_km"],
        fit=data["fit"],
        sha256=sig,
        arcs=len(low),
        endpoints=len(ends),
        qualifying=int(qualified.sum()),
        within=int(eligible.sum()),
        above_within=int((qualified & inside & (z.flat[top] >= floor)).sum()),
        longest=best(drops > 0, -drops),
        closest=best(qualified, dist),
        inside=best(inside, -drops),
        best=best(eligible, -drops),
        status="road_gate_clears" if eligible.any() else "road_gate_fails",
    )
    if k == site["lots"][-1]:
        rows = [
            dict(
                bottom=inv(*xy[j]),
                head=inv(*rt.coords(t, top[j], z.shape)),
                drop_m=float(drops[j]),
                road_m=float(dist[j]),
                short_m=float(150 - drops[j]),
                eligible=bool(gate(drops[j], dist[j])),
            )
            for j in np.flatnonzero(inside & (drops >= 145))
        ]
        save(D / "stops.json", sorted(rows, key=lambda r: -r["drop_m"]))
    if out["best"]:
        save(W / "native" / ("clears" + str(i)), dict(ends=ends[eligible].tolist()))
    return out


def base_angle(z):
    return np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))


def run():
    folder = stage("native")
    info = read(folder / "full.info")
    checks = read(folder / "full.identity")
    assert not info["missing"] and all(
        v["different"] == 0 and v["resolution_m"] == 1 for v in checks
    )
    save(D / "native.json", dict(grid=info, identity=checks))
    rows = read(D / "layouts.json") if (D / "layouts.json").exists() else {}
    for i, k in sorted(enumerate(options), key=lambda pair: pair[1] != key):
        if k in rows:
            continue
        v = rows[k] = screen(i, k)
        print(
            i,
            v["qualifying"],
            v["within"],
            (v["closest"] or {}).get("road_m"),
            (v["inside"] or {}).get("drop_m"),
            flush=True,
        )
        save(D / "layouts.json", rows)


if __name__ == "__main__":
    run()
