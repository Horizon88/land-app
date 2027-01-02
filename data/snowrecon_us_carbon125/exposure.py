from replay import *
import snowrecon_exposure as ex
from snowrecon_canopy109 import TCC


def exposure():
    grid = read(W / "grid")
    Z = np.load(W / "wide.npy", mmap_mode="r")
    x, y, X, Y = grid["bounds"]
    z = Z[:, :3462]
    tr = rio.Affine(1, 0, x, 0, -1, Y)
    line = sh.geometry.shape(read(W / "lines")["descent"])
    target = geometry_mask([line.buffer(50, quad_segs=64)], z.shape, tr, invert=True)
    links = ex.flow(z, target)
    angle = ex.slope(z, 1)
    u = Transformer.from_crs(4326, 32613, always_xy=True).transform
    A, B = [transform(u, t.shapes()[k]) for k in ["A", "B"]]
    active = ex.band(angle) & target.ravel()[links]
    sets = []
    for poly in [A, A.union(B)]:
        idx = np.flatnonzero(active & geometry_mask([poly], z.shape, tr, invert=True))
        iy, ix = np.divmod(links.flat[idx], z.shape[1])
        pos = sh.line_locate_point(line, sh.points(x + ix + 0.5, Y - iy - 0.5))
        loc = sh.line_interpolate_point(line, pos)
        drop = (
            z.flat[idx].astype(float)
            - z[(Y - sh.get_y(loc)).astype(int), (sh.get_x(loc) - x).astype(int)]
        )
        keep = drop > 0
        sets.append(idx[keep])
    assert np.array_equal(*sets) and len(sets[0]) == 584
    idx = sets[0]
    pos = pos[keep]
    drop = drop[keep]
    gy, gx = np.gradient(z)
    aspect = (
        (np.degrees(np.arctan2(-gx.flat[idx], gy.flat[idx])) + 22.5) % 360 // 45
    ).astype(int)
    rows, cols = np.divmod(idx, z.shape[1])
    a, c, j, h = map(int, (cols.min(), cols.max() + 1, rows.min(), rows.max() + 1))
    box = [x + a, Y - h, x + c, Y - j]
    args = dict(
        bbox=",".join(map(str, box)),
        bboxSR=32613,
        imageSR=32613,
        size=f"{c-a},{h-j}",
        format="tiff",
        pixelType="U8",
        interpolation="RSP_NearestNeighbor",
        time="1719792000000",
        renderingRule=json.dumps(dict(rasterFunction="None")),
        f="image",
    )
    canopy = None
    try:
        raw = get(TCC + "/exportImage", args, "canopy").content
        with rio.MemoryFile(raw) as f, f.open() as ds:
            assert ds.crs.to_epsg() == 32613 and ds.transform.almost_equals(
                tr * rio.Affine.translation(a, j)
            )
            canopy = ds.read(1)[rows - j, cols - a]
    except (requests.RequestException, rio.errors.RasterioIOError):
        pass
    out = []
    for start in range(0, int(line.length) + 1, 50):
        sel = (pos >= start) & (pos < start + 50)
        rec = dict(start=start, end=min(start + 50, line.length), cells=int(sel.sum()))
        if sel.any():
            s = angle.flat[idx[sel]]
            rec.update(
                slope_deg=[float(s.min()), float(s.max())],
                aspect_N_clockwise=np.bincount(aspect[sel], minlength=8).tolist(),
                drop_m=[float(drop[sel].min()), float(drop[sel].max())],
                canopy_pct=(
                    float(canopy[sel].mean())
                    if canopy is not None and canopy[sel].max() <= 100
                    else None
                ),
            )
        out.append(rec)
    save(
        D / "exposure.json",
        dict(layouts=["A", "A+B"], source=TCC, year=2024, segments=out),
    )


if __name__ == "__main__":
    exposure()
