"""D8 catchments and mapped road stops. Coarse elevation never decides a gate."""

from snowrecon_b71_r9_native import *
from rasterio.features import shapes, rasterize
from affine import Affine
from scipy.ndimage import binary_dilation
import math
import snowrecon_b71_r7_land as forest
from unittest.mock import patch


def hillside(x):
    ks = tilekeys(x)
    i, j = ks[0]
    end = ks[-1]
    step = 2 * math.pi * 6378137 / (256 * 16384)
    tf = Affine(step, 0, (i - 8192) * 256 * step, 0, -step, (8192 - j) * 256 * step)
    heights = np.full(((end[1] - j + 1) * 256, (end[0] - i + 1) * 256), np.nan)
    for k in ks:
        p = path(k)
        if p.stat().st_size:
            y, z = (k[1] - j) * 256, (k[0] - i) * 256
            heights[y : y + 256, z : z + 256] = core.read_tile(p, True)
    clip = radius(x)
    region = rasterize([(core.to_metres(clip, 3857), 1)], out_shape=heights.shape, transform=tf) > 0
    heights[~region] = np.nan
    roads = []
    pins = {}
    for u, w in ks:
        for a, b in product(range(u * 4, u * 4 + 4), range(w * 4, w * 4 + 4)):
            key = f"16/{a}/{b}"
            fpath = n.here(key)
            if not fpath.is_file():
                continue
            pins[key] = hashfile(fpath)
            if fpath.stat().st_size:
                roads.extend(
                    core.to_metres(shape(f["geometry"]), 3857)
                    for f in read(fpath)["features"]
                    if f["geometry"]["type"] == "LineString"
                    and f["properties"].get("rdCtg") in ("国道", "都道府県道")
                )
    seen = (
        rasterize([(t, 1) for t in roads], out_shape=heights.shape, transform=tf, all_touched=True)
        if roads
        else np.zeros_like(region)
    )
    u, w = map(int, ~tf * core.transformer(4326, 3857)(*x["point"]))
    y, z = w, u
    grade = np.zeros_like(heights)
    offsets = np.zeros_like(heights, dtype=np.int32)
    width = heights.shape[1]
    for dy, dx in product(range(-1, 2), repeat=2):
        if dx == dy == 0:
            continue
        slope = (heights - np.roll(heights, (-dy, -dx), (0, 1))) / (
            math.hypot(dx, dy) * step * math.cos(math.radians(x["point"][1]))
        )
        if dy:
            slope[-1 if dy > 0 else 0, :] = np.nan
        if dx:
            slope[:, -1 if dx > 0 else 0] = np.nan
        use = slope > grade
        grade[use] = slope[use]
        offsets[use] = dy * width + dx
    pos = y * width + z
    route = []
    flat = 0
    pixel = step * math.cos(math.radians(x["point"][1]))
    while True:
        route.append(pos)
        if seen.flat[pos]:
            stop = "major mapped road"
            break
        if not np.isfinite(heights.flat[pos]):
            stop = "coarse void"
            break
        delta = int(offsets.flat[pos])
        if not delta:
            stop = "valley floor or radius"
            break
        flat = (
            flat + pixel * (math.sqrt(2) if abs(delta) not in (1, width) else 1)
            if grade.flat[pos] < math.tan(math.radians(5))
            else 0
        )
        pos += delta
        if flat >= 50:
            route.append(pos)
            stop = "50 m sustained valley break"
            break
    mask = np.zeros_like(region)
    mask.flat[route] = True
    idx = np.flatnonzero(offsets)
    for q in idx[np.argsort(heights.flat[idx])]:
        if mask.flat[q + offsets.flat[q]]:
            mask.flat[q] = True
    area = sh.union_all(
        [sh.make_valid(shape(g)) for g, _ in shapes(mask.astype("uint8"), mask=mask, transform=tf)]
    )
    crs = core.local_crs(clip)
    whole = core.to_metres(area, crs, 3857).buffer(50)
    earlier = shape(prior[x["id"]]["window"])
    whole = whole.union(core.to_metres(earlier, crs))
    g = core.from_metres(whole, crs).intersection(clip)
    h = heights[mask & np.isfinite(heights)]
    return dict(
        id=x["id"],
        window=mapping(g),
        roadKeys=pins,
        roadMissing=len(ks) * 16 - len(pins),
        cells=int(mask.sum()),
        stop=stop,
        relief=float(np.ptp(h)) if h.size else None,
        base=float(heights[w, u]) if np.isfinite(heights[w, u]) else None,
        flatM=flat,
        routeCells=len(route),
    )


def build():
    setup()
    out = {}
    for x in sorted(
        expanded,
        key=lambda x: (
            x["pref"] != "01",
            x["band"] if x["pref"] == "01" else 100,
            not (x["view"] or {}).get("clear"),
        ),
    ):
        file = T / ("hill" + x["id"])
        if not file.exists():
            write(file, hillside(x))
        out[x["id"]] = read(file)

    def priority(x):
        d = out[x["id"]]
        if x["pref"] == "01":
            return (0, x["band"], not (x["view"] or {}).get("clear"), x["id"])
        return (1, -(x["vertical"] or d["relief"] or 0) - (d["base"] or 0) * 0.1, x["id"])

    out = {x["id"]: out[x["id"]] for x in sorted(expanded, key=priority)}
    write(T / "hills", out)


def windows():
    return [dict(xs[k], window=t["window"]) for k, t in read(T / "hills").items()]


def masks():
    grouped = defaultdict(list)
    for x in windows():
        grouped[x["pref"]].append(x)
    for pre, g in sorted(grouped.items()):
        print(pre, flush=True)
        forest.land(pre, g)
    data = read(T / "hills")
    pins = {}
    for k, hill in data.items():
        layer = read(T / ("land" + xs[k]["pref"]))
        pins.update(layer["pins"])
        land = layer["rows"][k]
        hill.update(
            land=land,
            gainedHa=land["original"] - prior[k]["land"]["original"],
            netHa=land["ha"] - prior[k]["land"]["ha"],
        )
    write(
        C9,
        dict(
            rows=data,
            coarse={
                path(t).name: hashfile(path(t))
                for t in sorted({t for x in expanded for t in tilekeys(x)})
            },
            layers=pins,
        ),
    )


if __name__ == "__main__":
    build()
