"""Inspect the native D8 cells draining to the chosen O19-A descent."""

from snowrecon_o19_115 import (
    D,
    W,
    read,
    save,
    patch,
    stage,
    clean,
    m,
    base,
    sh,
    transform,
    xy,
    edge,
    json,
    retry,
)
from snowrecon_block115 import shapes
from snowrecon_canopy109 import TCC
import snowrecon_exposure as ex
import numpy as np
import rasterio


def run():
    ps = shapes()
    p = sh.union_all([ps[k] for k in read(D / "stop-2.json")["lots"]])
    job = m.f.n.row("2", transform(edge.ll, p))
    with patch.multiple(m, D=D, W=W):
        z, t, _, poly, _ = m.window("basin", 2, job)
    line = transform(
        xy, sh.LineString(read(D / "route-2.json")["paths"]["descent"]["polyline"])
    )
    mask = m.sweep.geometry_mask([poly], z.shape, t, invert=True)
    target = m.sweep.geometry_mask(
        [line.buffer(50, quad_segs=64)], z.shape, t, invert=True
    )
    angle = ex.slope(z, 1)
    dest = ex.flow(z, target)
    ix = np.flatnonzero(mask & ex.band(angle) & target.ravel()[dest])
    y, x = np.divmod(dest.flat[ix], z.shape[1])
    d = sh.line_locate_point(line, sh.points(t.c + x + 0.5, t.f - y - 0.5))
    loc = sh.line_interpolate_point(line, d)
    drop = (
        z.flat[ix].astype(float)
        - z[(t.f - sh.get_y(loc)).astype(int), (sh.get_x(loc) - t.c).astype(int)]
    )
    ok = drop > 0
    ix = ix[ok]
    assert len(ix) == read(D / "route-2.json")["exposure"]["area_m2"]
    gy, gx = np.gradient(z)
    aspect = np.degrees(np.arctan2(-gx.flat[ix], gy.flat[ix])) % 360
    bands = np.bincount(((aspect + 22.5) % 360 // 45).astype(int), minlength=8)
    rows, cols = np.divmod(ix, z.shape[1])
    a, c = int(cols.min()), int(cols.max()) + 1
    j, h = int(rows.min()), int(rows.max()) + 1
    folder = stage("canopy")
    box = [t.c + a, t.f - h, t.c + c, t.f - j]
    args = dict(
        bbox=",".join(map(str, box)),
        bboxSR=32612,
        imageSR=32612,
        size=f"{c-a},{h-j}",
        format="tiff",
        pixelType="U8",
        interpolation="RSP_NearestNeighbor",
        time="1719792000000",
        renderingRule=json.dumps(dict(rasterFunction="None")),
        f="image",
    )
    raw = retry(base.meter.fetch, "USFS canopy", TCC + "/exportImage", args)
    tree = None
    if raw and raw[:2] in [b"II", b"MM"]:
        with rasterio.MemoryFile(raw) as f, f.open() as ds:
            assert ds.crs.to_epsg() == 32612 and ds.transform.almost_equals(
                t * rasterio.Affine.translation(a, j)
            )
            vals = ds.read(1)[rows - j, cols - a]
            if vals.max() <= 100:
                tree = float(vals.mean())
    out = dict(
        area_m2=len(ix),
        slope_min_deg=float(angle.flat[ix].min()),
        slope_max_deg=float(angle.flat[ix].max()),
        aspect=dict(zip("N NE E SE S SW W NW".split(), bands.tolist())),
        highest_source_drop_m=float(drop[ok][np.argmax(z.flat[ix])]),
        max_drop_m=float(drop[ok].max()),
        min_drop_m=float(drop[ok].min()),
        canopy_pct=tree,
        source=TCC,
        requested_year=2024,
        status="unresolved",
    )
    print(out)
    save(D / "hazard.json", out)
    clean("canopy")


if __name__ == "__main__":
    run()
