"""One native mosaic for the window only. Each scored subset gets its own mask and R0."""

from check115 import *
from rasterio.features import geometry_mask
import hashlib
from summary76 import meter
from report114 import connected


def limited(*args, **kw):
    if int((W / "bytes").read_text()) > 490 * 2**20:
        raise RuntimeError("meter reserve")
    return guard102(*args, **kw)


def prepare():
    raw = {i: sh.from_wkb(v) for i, v in read(W / "raw").items()}
    p = sh.union_all(list(raw.values()))

    def coverage(u, box, col):
        rows = masks113.filtered(u, box, col)
        return (
            shapes(u, box, col)
            if p.difference(sh.union_all([h for _, h in rows])).area >= 0.1
            else rows
        )

    with patch.object(block112, "shapes", coverage):
        layers = masks(p)
    lots = {}
    out = {}
    for i, g in raw.items():
        q, checks = shared.permitted_footprint(g, layers)
        lots[i] = q
        out[i] = dict(raw_m2=g.area, kept_m2=q.area, checks=checks)
    save("lots", out)
    write(W / "kept", {i: g.wkb_hex for i, g in lots.items()})
    urls = [
        v["url"]
        for v in read("data/ut114/230070012-grid.json")["windows"]
        if v["cells"]
    ]
    with ThreadPoolExecutor(4) as pool:
        n.mosaic.acquire("grid", p, urls, pool, 32612)
    meta = read(W / "grid/block.info")
    save("native", meta)
    print("missing", meta["missing"], flush=True)


def run():
    assert not any(v["outcomes"].get("match") for v in get("runs").values())
    assert "match" not in get("control")["excluded"]
    if not (D / "native.json").exists():
        prepare()
    meta = get("native")
    assert not meta["missing"] and all(v["identical"] for v in meta["windows"])
    x, _, _, y = meta["bounds"]
    t = n.from_origin(x, y, 1, 1)
    z = np.load(W / "grid/block.npy", mmap_mode="r")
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
    lots = {i: sh.from_wkb(g) for i, g in read(W / "kept").items()}
    heights = {}
    for i, p in lots.items():
        vals = z[geometry_mask([p], z.shape, t, invert=True)]
        assert np.isfinite(vals).all()
        heights[i] = dict(low=float(vals.min()), high=float(vals.max()))
    save("heights", heights)
    edgeset = [
        dict(
            a=i,
            b=j,
            edge_m=lots[i].boundary.intersection(lots[j].boundary).length,
            same=get("control")["block"][i] == get("control")["block"][j] == "match",
        )
        for i, j in combinations(ids, 2)
    ]
    save("edges", edgeset)
    prior = next(iter(read("data/ut114/230070012-stops.json").values()))
    end = sh.Point(prior["inside"]["connector"][0])
    order = sorted(
        adds,
        key=lambda i: (
            heights[i]["high"] <= prior["inside"]["start_m"],
            lots[i].distance(end),
            -heights[i]["high"],
        ),
    )
    layouts = [
        pair + list(extra) for size in range(4) for extra in combinations(order, size)
    ]
    out = []
    for subset in layouts:
        row = dict(lots=subset)
        out.append(row)
        if not connected(subset, edgeset):
            row.update(reason="unverified or disconnected")
            continue
        if len(out) > 12:
            row.update(reason="12 replay cap")
            continue
        p = sh.union_all([lots[i] for i in subset])
        g = transform(s.project(32612, 4326), p)
        fit = n.nw.snow(g)
        pix = z[geometry_mask([p], z.shape, t, invert=True)]
        v = stops(a.astype(float), t3, p, n.roads(g), fit["floor_m"])
        v["near_count"] = len(v.pop("near"))
        row.update(fit=fit, stops=v, sha256=hashlib.sha256(pix.tobytes()).hexdigest())
        if subset == pair:
            assert (
                row["sha256"] == prior["sha256"]
                and v["inside"]["return_m"] == prior["inside"]["return_m"]
            )
        print(
            subset,
            v["inside"]["return_m"],
            v["inside"]["start_m"] - fit["floor_m"],
            v["above_within"],
            flush=True,
        )
        save("layouts", out)
    save("layouts", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", limited):
        run()
