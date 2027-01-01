"""Evidence only. Trace first entries on #453's native D8 model."""

from snowrecon_reach109 import (
    np,
    sh,
    f,
    transform,
    D,
    W,
    read,
    save,
    prior,
    key,
    options,
    hashlib,
)
from snowrecon_sweep109 import window, geometry_mask
from snowrecon_canopy109 import TCC
import snowrecon_exposure as ex
import rasterio
from collections import Counter


def evidence():
    z, t, job, p, inv = window(list(options).index(key))
    mask = geometry_mask([p], z.shape, t, invert=True)
    angle = ex.slope(z, 1)
    project = f.n.w.projector(job["lon"])[0]
    with rasterio.open(W / "canopy/tree.tif") as ds:
        assert ds.transform == t and ds.crs.to_epsg() == 32612
        tree = ds.read(1)
    # D8 order and float32 comparisons match the reference including ties.
    gy, gx = np.gradient(z)

    def sample(line, indices):
        y, x = np.divmod(indices, z.shape[1])
        points = sh.points(t.c + x + 0.5, t.f - y - 0.5)
        if line.geom_type == "Point":
            return np.zeros(len(indices)), np.full(
                len(indices), z[int(t.f - line.y), int(line.x - t.c)]
            )
        d = sh.line_locate_point(line, points)
        loc = sh.line_interpolate_point(line, d)
        return (
            d,
            z[(t.f - sh.get_y(loc)).astype(int), (sh.get_x(loc) - t.c).astype(int)],
        )

    def following(i):
        y, x = divmod(i, z.shape[1])
        best = 0
        link = i
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if not (dx or dy) or not (
                    0 <= x + dx < z.shape[1] and 0 <= y + dy < z.shape[0]
                ):
                    continue
                grade = (z[y, x] - z[y + dy, x + dx]) / np.float32(np.hypot(dx, dy))
                if grade > best:
                    best = grade
                    link = i + dy * z.shape[1] + dx
        return link

    summary = {}
    for name, file, mode in [
        ("original", prior / "routes.json", "return_line"),
        ("short", D / "short.json", "descent"),
    ]:
        routes = read(file)
        line, cat = [
            transform(project, sh.LineString(routes[k]["polyline"]))
            for k in [mode, "cat"]
        ]
        targets = {"return": line, "cat": cat, "base": sh.Point(line.coords[-1])}
        zones = {
            k: geometry_mask([v.buffer(50, quad_segs=64)], z.shape, t, invert=True)
            for k, v in targets.items()
        }
        dest = ex.flow(z, zones["return"])
        src = np.flatnonzero(mask & ex.band(angle) & zones["return"].ravel()[dest])
        _, h = sample(line, dest.flat[src])
        src = src[z.flat[src] > h]
        if name == "original":
            assert len(src) == 1938
        cells = []
        memo = {}
        for ix in src:
            i = int(ix)
            y, x = divmod(i, z.shape[1])
            path = [i]
            hits = {}
            while True:
                for k, zone in zones.items():
                    if k not in hits and zone.flat[i]:
                        hits[k] = i
                if len(hits) == 3:
                    break
                if i not in memo:
                    memo[i] = following(i)
                if memo[i] == i:
                    break
                i = memo[i]
                path.append(i)
            assert hits["return"] == dest.flat[ix]
            cells.append(
                dict(
                    x=int(x),
                    y=int(y),
                    slope=float(angle[y, x]),
                    aspect=float(np.degrees(np.arctan2(-gx[y, x], gy[y, x])) % 360),
                    canopy=int(tree[y, x]),
                    path=path,
                    hits=hits,
                )
            )
        stats = {}
        for k, route in targets.items():
            rows = [x for x in cells if k in x["hits"]]
            d, h = sample(route, np.array([x["hits"][k] for x in rows], dtype=int))
            seg = np.r_[
                0,
                np.cumsum(
                    np.linalg.norm(np.diff(np.asarray(route.coords), axis=0), axis=1)
                ),
            ]
            drops = []
            segments = Counter()
            for x, along, alt in zip(rows, d, h):
                drop = float(z.flat[x["path"][0]]) - float(alt)
                j = max(0, min(len(seg) - 2, int(np.searchsorted(seg, along)) - 1))
                x["hits"][k] = dict(
                    entry=x["hits"][k], segment=j, along_m=float(along), drop_m=drop
                )
                if drop > 0:
                    drops.append(drop)
                    segments[j] += 1
            stats[k] = dict(
                above=len(drops),
                max_drop_m=max(drops, default=None),
                segments=dict(sorted(segments.items())),
            )
        values = [v["canopy"] for v in cells]
        assert all(0 <= v <= 100 for v in values)
        summary[name] = dict(
            count=len(cells),
            mean_pct=float(np.mean(values)) if values else None,
            stats=stats,
        )
        print(
            name,
            len(cells),
            summary[name]["mean_pct"],
            [(k, v["above"], v["max_drop_m"]) for k, v in stats.items()],
            flush=True,
        )
        save(D / (name + "-cells.json"), cells)
    save(
        D / "exposure.json",
        dict(
            kind="avalanche_review_evidence",
            status="avalanche review: unresolved",
            width=z.shape[1],
            origin=[t.c, t.f],
            canopy=TCC,
            year=2024,
            canopy_sha256=hashlib.sha256(
                (W / "canopy/tree.tif").read_bytes()
            ).hexdigest(),
            results=summary,
        ),
    )


if __name__ == "__main__":
    evidence()
