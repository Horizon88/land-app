"""Attribute the pinned D8 source population to first-entry chainage."""

from blocks116 import *
import snowrecon_exposure as ex
import rasterio
from shapely.ops import substring


def route():
    folder = W / "grid"
    x, _, _, y = load116("native")["bounds"]
    z = np.load(folder / "block.npy", mmap_mode="r")
    g = transform(s.project(32612, 4326), footprint(triple))
    r = n.nw.measure(
        folder, "+".join(triple), g, z, n.from_origin(x, y, 1, 1), n.roads(g)
    )
    assert (
        r["exposure"] == prior("gates")["exposure"]
        and r["days"] == prior("gates")["days"]
    )
    out = {k: r["routes"][k]["line"]["polyline"] for k in ("return", "cat")}
    put("routes", out)


def evidence():
    lines = {
        k: transform(s.project(4326, 32612), sh.LineString(v))
        for k, v in load116("routes").items()
    }
    lots = {i: sh.from_wkb(read(W / "kept")[i]) for i in triple}
    out = {}
    for k, v in load116("layers").items():
        if "error" in v:
            continue
        layer = sh.from_wkb(read(W / ("layer-" + k)))
        if k == "footprints":
            layer = layer.intersection(sh.union_all(list(lots.values())))
        out[k] = {
            name: dict(
                distance_m=None if layer.is_empty else line.distance(layer),
                overlap_m=line.intersection(layer).length,
            )
            for name, line in lines.items()
        }
    put("distances", out)
    p = footprint(triple)
    x, _, _, y = load116("native")["bounds"]
    l, b, r, h = p.buffer(55).bounds
    left, top = math.floor((l - x) / 3) * 3, math.floor((y - h) / 3) * 3
    z = np.load(W / "grid/block.npy", mmap_mode="r")[
        top : math.ceil((y - b) / 3) * 3, left : math.ceil((r - x) / 3) * 3
    ]
    t = n.from_origin(x + left, y - top, 1, 1)
    mask = geometry_mask([p], z.shape, t, invert=True)
    line = lines["return"]
    target = geometry_mask([line.buffer(50, quad_segs=64)], z.shape, t, invert=True)
    link = ex.flow(z, target)
    slope = ex.slope(z, 1)
    source = mask & ex.band(slope) & target.ravel()[link]
    sy, sx = np.nonzero(source)
    iy, ix = np.divmod(link[source], z.shape[1])
    dist = sh.line_locate_point(line, sh.points(t.c + ix + 0.5, t.f - iy - 0.5))
    touch = sh.line_interpolate_point(line, dist)
    drop = (
        z[source].astype(float)
        - z[(t.f - sh.get_y(touch)).astype(int), (sh.get_x(touch) - t.c).astype(int)]
    )
    ok = drop > 0
    assert int(ok.sum()) == prior("gates")["exposure"]["avalanche_exposure"]["area_m2"]
    gy, gx = np.gradient(z)
    aspect = np.degrees(np.arctan2(-gx[source], gy[source])) % 360
    tree = np.full(len(sy), np.nan)
    if load116("tree").get("available"):
        with rasterio.open(W / "tree.tif") as ds:
            assert ds.crs.to_epsg() == 32612
            tree = np.array(
                [v[0] for v in ds.sample(zip(t.c + sx + 0.5, t.f - sy - 0.5))], float
            )
            tree[tree > 100] = np.nan
    rows = []
    for start in range(0, math.ceil(line.length), 100):
        end = min(start + 100, line.length)
        m = (
            ok
            & (dist >= start)
            & ((dist < end) if end < line.length else (dist <= end))
        )
        row = dict(start_m=start, end_m=end, area_m2=int(m.sum()))
        if m.any():
            a = np.radians(aspect[m])
            row.update(
                slope_min=float(slope[source][m].min()),
                slope_max=float(slope[source][m].max()),
                aspect_deg=float(
                    np.degrees(np.arctan2(np.sin(a).mean(), np.cos(a).mean())) % 360
                ),
                canopy_pct=(
                    float(np.nanmean(tree[m])) if np.isfinite(tree[m]).any() else None
                ),
                canopy_cells=int(np.isfinite(tree[m]).sum()),
                entry_drop_m=float((z[source].astype(float) - z[iy, ix])[m].max()),
                route_drop_m=float(drop[m].max()),
            )
        rows.append(row)
    put("segments", rows)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard):
        if not (D / "routes.json").exists():
            route()
        evidence()
