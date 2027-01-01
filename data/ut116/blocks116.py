"""Pinned stop propagation. The control consumes one of twelve native replays."""

from control116 import *
from rasterio.features import geometry_mask
from report114 import connected
from native92 import access, travel
import hashlib, math


def queue():
    rows = [r["lots"] for r in prior("layouts") if "reason" in r]
    return sorted(rows, key=lambda ls: (len(ls), "230070039" not in ls))


def footprint(keys):
    lots = read(W / "kept")
    return sh.union_all([sh.from_wkb(lots[i]) for i in keys])


def replay(keys):
    assert connected(keys, prior("edges"))
    p = footprint(keys)
    g = transform(s.project(32612, 4326), p)
    fit = n.nw.snow(g)
    assert fit["n"] >= 6 and fit["r2"] >= 0.4
    x, _, _, y = load116("native")["bounds"]
    grid = np.load(W / "grid/block.npy", mmap_mode="r")
    l, b, r, h = p.buffer(55).bounds
    left, top = math.floor((l - x) / 3) * 3, math.floor((y - h) / 3) * 3
    z = grid[top : math.ceil((y - b) / 3) * 3, left : math.ceil((r - x) / 3) * 3]
    t = n.from_origin(x + left, y - top, 1, 1)
    t3 = t * rt.Affine.scale(3)
    a = np.empty((z.shape[0] // 3, z.shape[1] // 3), np.float32)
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
    mask = geometry_mask([p], z.shape, t, invert=True)
    pix = z[mask]
    assert np.isfinite(pix).all()
    count = 0
    for lo in range(1, len(z) - 1, 256):
        hi = min(lo + 256, len(z) - 1)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z[lo - 1 : hi + 1]))))[1:-1]
        count += int(((slope > 35) & mask[lo:hi]).sum())
    v = stops(a.astype(float), t3, p, n.roads(g), fit["floor_m"])
    v["near_count"] = len(v.pop("near"))
    row = dict(
        lots=keys,
        fit=fit,
        stops=v,
        steep_m2=count,
        cells=len(pix),
        sha256=hashlib.sha256(pix.tobytes()).hexdigest(),
    )
    if keys == triple:
        old = next(r for r in prior("layouts") if r["lots"] == keys)
        assert row["sha256"] == old["sha256"] and fit == old["fit"]
        for k in ("return_m", "road_m", "start_m"):
            assert v["supported"][k] == old["stops"]["supported"][k]
    print(keys, v["inside"]["return_m"], v["above_within"], flush=True)
    return row


def run():
    assert load116("native") == prior("native") and load116("lots") == prior("lots")
    assert not any(v["outcome"] == "match" for v in load116("references"))
    assert "match" not in load116("screen")["exclusions"]
    rows = load116("layouts") if (D / "layouts.json").exists() else []
    for keys in ([triple] + queue())[len(rows) :]:
        if len(rows) >= 12:
            row = dict(
                lots=keys, reason="pending · twelve-replay cap including control"
            )
        else:
            row = replay(keys)
        rows.append(row)
        put("layouts", rows)
    journeys = [
        [
            "+".join(r["lots"]),
            None,
            None,
            sh.geometry.mapping(
                transform(s.project(32612, 4326), footprint(r["lots"]))
            ),
        ]
        for r in rows
        if "stops" in r
    ]
    tr = access.build(
        Path.home() / ".cache/snowrecon/story/access", [("ut116", journeys)]
    )
    put("travel", {k: travel(tr, k) for k, *_ in journeys})


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard):
        run()
