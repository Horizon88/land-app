"""Whole-parent diagnostic only. No transfer of a floor to other layouts."""

from measure import *


def diagnose(rank):
    r, g = inputs(rank)
    parent = n.key(r["parents"])
    folder = WORK / str(rank)
    meta = read(folder / "block.info")
    z = np.load(folder / "block.npy", mmap_mode="r")
    x, y, X, Y = meta["bounds"]
    t = a.Affine(1, 0, x, 0, -1, Y)
    geom = sh.union_all([g[i] for i in r["parents"]])
    roads = n.roads(geom, geom.centroid.x)
    if rank == 21:
        old = next(
            x
            for x in read(e.D / "snowrecon_us_lidar_pending_west.json")["rows"]
            if x["site"] == parent
        )
        fit = {
            "floor_m": old["baseline"]["floor_m"],
            "source": "lidar_pending_west baseline",
        }
        with patch.dict(measure.__globals__, snow=lambda _: fit):
            result = measure(folder, parent, geom, z, t, roads)
    else:
        result = measure(folder, parent, geom, z, t, roads)
    save(
        D / f"{rank}.diagnostic.json",
        dict(lots=parent, scope="unclipped terrain comparison only", result=result),
    )
    print(
        rank,
        result["status"],
        result.get("assessment"),
        result.get("return_m"),
        flush=True,
    )


if __name__ == "__main__":
    for rank in [21, 29, 30, 25]:
        diagnose(rank)
