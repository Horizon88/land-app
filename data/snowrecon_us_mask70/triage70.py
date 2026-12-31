"""Conservative 10 m screen. No path here assigns a terrain tier."""

from surface70 import *
from functools import lru_cache
import numpy as np
from rasterio.features import geometry_mask
from scipy.ndimage import label, minimum, maximum


@lru_cache(None)
def grid(path):
    with rasterio.open(path) as ds:
        return ds.read(1, masked=True).filled(np.nan)


def measure(code, p, floor):
    jobs = list(tiles(code, p))
    a, b = min(x for _, x, y in jobs), max(y for _, x, y in jobs) + 5000
    vals = []
    for t in jobs:
        _, x, y = t
        path = W / ("%s-%s-%s.tif" % t)
        if not path.exists():
            return dict(reason="pending tile")
        z = grid(path).astype(float)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 10))))[2:-2, 2:-2]
        m = geometry_mask(
            [p],
            (500, 500),
            rasterio.transform.from_origin(x, y + 5000, 10, 10),
            invert=True,
        )
        i, j = np.where(m)
        vals.extend(
            zip(i + (b - y - 5000) // 10, j + (x - a) // 10, z[2:-2, 2:-2][m], slope[m])
        )
    if not vals:
        return dict(reason="no pixel center")
    i, j, z, s = map(np.array, zip(*vals))
    if not np.isfinite(z).all() or not np.isfinite(s).all():
        return dict(reason="DEM gap")
    i -= i.min()
    j -= j.min()
    arr = np.full((i.max() + 1, j.max() + 1), np.nan)
    ok = (s >= 15) & (s <= 25) & (z >= floor)
    arr[i[ok], j[ok]] = z[ok]
    lab, num = label(np.isfinite(arr), np.ones((3, 3)))
    ids = np.arange(1, num + 1)
    span = float(max(maximum(arr, lab, ids) - minimum(arr, lab, ids))) if num else 0
    relief = max(0.0, float(z.max() - max(z.min(), floor)))
    return dict(
        low_m=z.min(),
        high_m=z.max(),
        relief_m=relief,
        margin_m=relief - 150,
        return_span_m=span,
        steep_share=float((s > 35).mean()),
        reason=(
            "short relief"
            if relief < 150
            else "short return" if span < 150 else "pending_lidar"
        ),
    )


def run(s):
    import snowrecon_neighbour_evidence as n

    code = 32611 if s == "NV" else 3338
    inv = project(code, 4326)
    blocks = read(W / (s + "-blocks"))
    lots = {k: sh.geometry.shape(g) for k, g in blocks["lots"].items()}
    owners = read(D / "kenai.json") if s == "AK" else {}
    out = {}
    jobs = []
    for ids in blocks["options"]:
        key = "+".join(ids)
        p = sh.union_all([lots[k] for k in ids])
        g = transform(inv, p)
        f = fits(s, g.centroid.x, g.centroid.y)
        b = {owners[k]["block"] for k in ids} if owners else {None}
        row = dict(
            fit=f,
            origin=[g.centroid.x, g.centroid.y],
            basis=(
                "ownership_unverified"
                if None in b
                else "same_owner" if len(b) == 1 else "mixed"
            ),
        )
        if not qualifies(f):
            row.update(reason="own R0")
        else:
            row.update(measure(code, p, f["floor_m"]))
        out[key] = row
        jobs.append([key, None, None, sh.geometry.mapping(sh.make_valid(g))])
    print(
        s,
        Counter(r["reason"] for r in out.values()),
        sorted(
            [(r.get("relief_m", 0), k, r.get("return_span_m")) for k, r in out.items()],
            reverse=True,
        )[:7],
        flush=True,
    )
    save(W / (s + "-results"), out)
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", jobs)]
    )
    for k, r in out.items():
        r["getting_there_km"] = n.travel(data, k)
    save(D / (s + "-triage.json"), out)


if __name__ == "__main__":
    run("NV")
    run("AK")
