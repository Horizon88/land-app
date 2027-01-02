"""Pin an actual interior DEM1A void and replay guard failures without network."""

from snowrecon_r178_return import *


def control(j):
    z = f.shape(j)
    g, src, holes, sample = f.prev.terrain(z)
    tf = src[1]
    interior = rasterize(
        [m.core.to_metres(z.buffer(-10), 3857, 32654)],
        out_shape=src[0].shape,
        transform=tf,
    )
    rc = np.argwhere(interior & src[-1])
    r, c = map(int, rc[len(rc) // 2])
    point = np.array(m.core.transformer(3857, 32654)(*(tf * (c + 0.5, r + 0.5))))
    assert holes.covers(sh.Point(point))
    _, line_sample, guard11 = f.window(*m.lidar.tile_bounds(g, 17))
    # Test probes, never survey endpoints. Derive from the actual pixel centre.
    chord = sh.LineString([point - [1, 0], point + [1, 0]])
    side = sh.LineString([point - [1, 10], point + [1, -10]])
    assert guard11.intersects(chord) and chord.distance(holes) == 0
    assert guard11.intersects(side) and side.distance(holes) <= 10
    assert not verify_track(z, holes, list(chord.coords))
    assert not np.isfinite(line_sample(point[None, :])[0])
    assert not np.isfinite(sample(point[None, :])[0])
    invalid = 0
    for step in (2, 3, 4, 5):
        for off in m.lidar.OFFSETS:
            grid, dst, _ = f.prev.native.r3.masked(g, *src[:2], step, off)
            u, v = ~dst * point
            h = map_coordinates(grid, [[v - 0.5], [u - 0.5]], order=1, mode="nearest")[
                0
            ]
            assert not np.isfinite(h)
            invalid += 1
    left, top, *_ = m.lidar.tile_bounds(g, 17)
    return dict(
        index=j,
        key=f"17/{left+c//256}/{top+r//256}",
        row=r % 256,
        column=c % 256,
        maskSHA=src[4],
        rejected=["base", "line", "corridor", "side", "track"],
        invalidVotes=invalid,
    )


def run():
    guard()
    p = setup178()
    j = min(masks().items(), key=lambda item: (item[1]["share"], item[0]))[0]
    v = control(j)
    f.window.cache_clear()
    m.load.cache_clear()
    assert control(j) == v
    print(v, flush=True)
    save("control178", v)


def corridor(j):
    # Distinguish lack of length on the permitted lattice from a physical
    # segment removed by a void. Check both sides even at valid endpoints.
    z = f.shape(j)
    inner = z.buffer(-10)
    holes, sample, _ = f.window(*m.lidar.tile_bounds(geo(z), 17))
    if z.distance(holes) > 2 or holes.is_empty:
        return "clear footprint"
    pts = f.lift.lattice(inner)
    a, c = np.triu_indices(len(pts), 1)
    lengths = np.linalg.norm(pts[a] - pts[c], axis=1)
    ix = np.where((lengths >= 300) & (lengths <= 1200))[0]
    sh.prepare(inner)
    blocked = 0
    for u in range(0, len(ix), 128):
        chunk = ix[u : u + 128]
        lines = sh.linestrings(np.stack([pts[a[chunk]], pts[c[chunk]]], axis=1))
        keep = sh.covers(inner, lines)
        for k, line in zip(chunk[keep], lines[keep]):
            if z.boundary.distance(line) < 10 - 1e-7:
                continue
            if holes.distance(line) > 10:
                start, end = pts[a[k]], pts[c[k]]
                side = (end - start)[::-1] * [-1, 1] * (10 / lengths[k])
                xy = np.linspace(start, end, int(np.ceil(lengths[k] / 30)) + 1)
                if np.isfinite(sample(np.vstack([xy, xy + side, xy - side]))).all():
                    return "clear segment"
            blocked += 1
    return "blocked by void" if blocked else "no geometric chord"


def chords():
    guard()
    p = setup178()
    trials = {
        j: t.get("outside", t)
        for path in T.glob("lift*_*")
        for j, t in load(path.name).items()
    }
    todo = [
        j for j, t in trials.items() if not t.get("closest") and any(p[j]["haloVoids"])
    ]
    print(len(todo), flush=True)
    with mp.get_context("fork").Pool(4) as pool:
        out = dict(zip(todo, pool.imap(corridor, todo, chunksize=15)))
    print(Counter(out.values()), flush=True)
    save("corridors", out)


if __name__ == "__main__":
    if sys.argv[1:] == ["chords"]:
        chords()
    else:
        run()
