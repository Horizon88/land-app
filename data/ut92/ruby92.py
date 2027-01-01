"""Use the exact #634 grid and footprint. All comparisons are in memory."""

from native91 import *
import rasterio.features as rf
from shapely.ops import nearest_points

D = Path("data/ut92")
prev = read("data/nv91/review.json")
key = "NV|Elko|6510019"
site = prev["options"][key]
lot = prev["lots"][key]
p = transform(project(4326, 32611), sh.geometry.shape(site["outline"]))


def high():
    grid = site["lidar"]["grid"]
    urls = [x["url"] for x in grid["windows"]]
    with ThreadPoolExecutor(3) as pool:
        mosaic.acquire("ruby", p, urls, pool, epsg=32611)
    f = W / "ruby"
    assert read(f / "block.info") == grid
    z = np.load(f / "block.npy", mmap_mode="r")
    x, _, _, y = grid["bounds"]
    t = rasterio.transform.from_origin(x, y, 1, 1)
    rect = p.envelope.buffer(50).envelope
    nf = local(padtrees()[1], rect)
    nv.W = W
    pieces = [nv.piece(i) for i in nv.safeids(rect.bounds)]
    forest = sh.union_all([g for tag, g in pieces if tag == "USFS"])

    def cell(mask):
        if not mask.any():
            return None
        i, j = np.unravel_index(np.argmax(np.where(mask, z, -np.inf)), z.shape)
        point = sh.Point(t * (j + 0.5, i + 0.5))
        return dict(
            x=point.x,
            y=point.y,
            z=float(z[i, j]),
            pad_m=point.distance(nf),
            sma_m=point.distance(forest),
        )

    mask = rf.geometry_mask([p], z.shape, t, invert=True) & np.isfinite(z)
    out = {"top": cell(mask)}
    for k, g in [("pad", nf), ("sma", forest)]:
        print(k, g.distance(p), flush=True)
        band = sh.clip_by_rect(g, *rect.bounds).buffer(5)
        mask2 = mask & rf.geometry_mask([band], z.shape, t, invert=True)
        out[k] = cell(mask2)
        mask = mask2 if k == "pad" else mask
    print(out)
    write(W / "corner", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        high()
