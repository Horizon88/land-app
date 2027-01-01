"""Use #675's original native grid and the measured return end, never a lot centroid."""

from summit108 import *
import site101 as s, roads101 as roads
import native102 as n
import sys


def run(stage):
    polys = [sh.from_wkb(h) for h in read(W / "triple").values()]
    p = sh.union_all(polys)
    g = transform(project(32612, 4326), p)
    u = s.u
    u.ID = "+".join(LOTS)
    u.LOTS = s.PAIR = LOTS
    u.W = W / "pair"
    u.W.mkdir(exist_ok=True)
    u.Q = u.W / "queries"
    u.Q.mkdir(exist_ok=True)
    u.best = lambda: dict(
        id=u.ID, lots=LOTS, county="Summit", state="UT", geometry=sh.geometry.mapping(g)
    )
    u.meter = s.d.get
    if not (u.W / "UT.zip").exists():
        (u.W / "UT.zip").symlink_to(Path(".west/close66/UT.zip").resolve())
    s.D = roads.D = D
    if stage == "title":
        return s.title()
    if stage == "native":
        ref = read("data/id105/diff.json")["layouts"][0]["terrain"]["native"]
        folder = W / "grid108"
        with ThreadPoolExecutor(4) as pool:
            n.mosaic.acquire(
                folder.name, p, [r["url"] for r in ref["grid"]["windows"]], pool, 32612
            )
        grid = read(folder / "block.info")
        assert grid == ref["grid"]
        x, _, _, y = grid["bounds"]
        lines = n.roads(g)
        r = n.nw.measure(
            folder,
            folder.name,
            g,
            n.np.load(folder / "block.npy", mmap_mode="r"),
            n.from_origin(x, y, 1, 1),
            lines,
        )
        assert r["return_m"] == 189.287109375
        end = r["routes"]["return"]["line"]["polyline"][-1]
        gap = transform(project(4326, 32612), sh.Point(end)).distance(lines)
        print("endpoint gap", gap, flush=True)
        out = dict(
            routes=r["routes"],
            lidar=dict(inputs=dict(road_m=gap)),
            native_grid_identical=True,
        )
        safe(out)
        write(D / "route.json", out)
    if stage == "road":
        s.pair = read(D / "route.json")
        s.road()
        with patch.object(
            roads,
            "read",
            lambda path: (
                read(u.W / "roads" / (u.ID + ".path"))
                if str(path).endswith(".path")
                else read(path)
            ),
        ):
            roads.run()


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run(sys.argv[1])
