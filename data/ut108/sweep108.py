"""Enumerate endpoint alternatives on the same grid without changing the original result."""

from site108 import *
from paths100 import sweep


def run():
    p = sh.union_all([sh.from_wkb(h) for h in read(W / "triple").values()])
    g = transform(project(32612, 4326), p)
    folder = W / "grid108"
    x, _, _, y = read(folder / "block.info")["bounds"]
    t = n.from_origin(x, y, 1, 1)
    lines = n.roads(g)
    route = n.nw.a.route
    original = route.descent
    result = {}

    def inspect(edges, z, slope, floor):
        if not result:
            _, audit = sweep(
                edges,
                z,
                slope,
                floor,
                t * route.Affine.scale(3),
                sh.STRtree(sh.get_parts(lines)),
            )
            result.update(audit)
            print(result, flush=True)
            write(D / "endpoints.json", result)
        return original(edges, z, slope, floor)

    with patch.object(route, "descent", inspect):
        n.nw.measure(
            folder,
            folder.name,
            g,
            n.np.load(folder / "block.npy", mmap_mode="r"),
            t,
            lines,
        )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
