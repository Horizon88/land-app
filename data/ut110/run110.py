"""Native window replay on already adjudicated footprints."""
import hashlib

from controls110 import (
    D,
    W,
    edges,
    guard102,
    patch,
    read,
    write,
    ThreadPoolExecutor,
    Path,
    sh,
    rt,
    n,
    stops,
    np,
    reproject,
    Resampling,
)
from summit97 import get_geo, project
from shapely.ops import transform
from grid import load, inv
import snowrecon_field102 as shared

n.lidar.W = n.mosaic.W = edges.W = W
n.measure.W = Path(".west/ut71")


def replay(k, v):
    c, ids = k.split("|")[1:]
    if "inputs" in v:
        raw = load(Path(".west/ut71/blocks.gz"))
        p = sh.union_all([sh.geometry.shape(raw[c + "|" + i]) for i in ids.split("+")])
        g = transform(inv, p)
        folder = n.measure.W / "115"
        assert (
            read(folder / "block.info") == read("data/ut71/cards.json")[k[3:]]["grid"]
        )
        # Both original source strips were retained in this grid.
        assert all(
            shared.a.m.permitted({s: m}) for lot in v["lots"] for s, m in lot.items()
        )
    else:
        if c == "Cache":
            lots = get_geo(c, ids.split("+"))
            p = sh.union_all(list(lots.values()))
            g = transform(project(32612, 4326), p)
        else:
            g = sh.geometry.shape(v["outline"])
            p = transform(project(4326, 32612), g)
        grid = v["lidar"]["grid"]
        folder = W / ids
        with ThreadPoolExecutor(5) as pool:
            n.mosaic.acquire(ids, p, [w["url"] for w in grid["windows"]], pool, 32612)
        info = read(folder / "block.info")
        assert info == grid, (info["bounds"], grid["bounds"])
    x, _, _, y = read(folder / "block.info")["bounds"]
    t = n.from_origin(x, y, 1, 1)
    z = np.load(folder / "block.npy", mmap_mode="r")
    a = np.empty((z.shape[0] // 3, z.shape[1] // 3), np.float32)
    t3 = t * rt.Affine.scale(3)
    reproject(
        z,
        a,
        src_transform=t,
        dst_transform=t3,
        src_crs=32612,
        dst_crs=32612,
        src_nodata=np.nan,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    floor = v["fit"]["floor_m"]
    assert abs(n.nw.snow(g)["floor_m"] - floor) < 1e-6
    _, p, _ = rt.project(n.nw.n.row(k, g))
    r = stops(a.astype(float), t3, p, n.roads(g), floor)
    r.update(floor_m=floor, sha256=hashlib.sha256(z.tobytes()).hexdigest())
    if folder.parent == W:
        (folder / "block.npy").unlink()
    return r


def jobs():
    for d in ["ut94", "ut100", "ut88", "ut92"]:
        doc = read("data/" + d + "/review.json")
        for k, v in doc["options"].items():
            i = (v.get("lidar") or {}).get("inputs")
            if not i:
                continue
            if (
                d == "ut94"
                and k.endswith("0001+16-012-0004")
                or d == "ut100"
                and k.split("|")[-1]
                in [
                    "CD-728+CD-729",
                    "CD-725",
                    "CD-726",
                    "CD-725+CD-726",
                    "CD-730",
                    "CD-725+CD-726+CD-730",
                ]
                or d in ["ut88", "ut92"]
                and (
                    120 <= i["return_15_25_m"] <= 150
                    or 130 <= i["vert_above_floor_m"] <= 170
                )
            ):
                # Reuse the accepted source footprint only for zero intersections.
                assert all(
                    m["area_m2"] == 0
                    for i in v["parts"]
                    for m in doc["lots"][i]["boundaries"].values()
                )
                yield k, v
    k = "Cache|16-021-0001+16-021-0002"
    yield "UT|" + k, read("data/gate74d/reported.json")["rows"][k]


if __name__ == "__main__":
    f = D / "stops.json"
    out = read(f) if f.exists() else {}
    with patch.object(edges.requests, "request", guard102):
        for k, v in jobs():
            if k in out:
                continue
            print(k, flush=True)
            r = replay(k, v)
            print(r["longest_m"], r["above_within"], flush=True)
            out[k] = r
            write(f, out)
