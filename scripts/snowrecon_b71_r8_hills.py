"""D8 catchments and mapped road stops. Coarse elevation never decides a gate."""

from snowrecon_b71_r8_scope import *
from rasterio.features import shapes, rasterize
from affine import Affine
from scipy.ndimage import binary_dilation
import math
import snowrecon_b71_r7_land as forest
from unittest.mock import patch


def hillside(x, lines):
    ks = keys(x)
    i, j = ks[0]
    end = ks[-1]
    step = 2 * math.pi * 6378137 / (256 * 16384)
    tf = Affine(step, 0, (i - 8192) * 256 * step, 0, -step, (8192 - j) * 256 * step)
    heights = np.full(((end[1] - j + 1) * 256, (end[0] - i + 1) * 256), np.nan)
    for k in ks:
        p = coarse(k)
        if p.stat().st_size:
            y, z = (k[1] - j) * 256, (k[0] - i) * 256
            heights[y : y + 256, z : z + 256] = core.read_tile(p, True)
    clip = circle(x)
    region = rasterize([(core.to_metres(clip, 3857), 1)], out_shape=heights.shape, transform=tf) > 0
    heights[~region] = np.nan
    roads = []
    pins = {}
    for u, w in ks:
        for a, b in product(range(u * 4, u * 4 + 4), range(w * 4, w * 4 + 4)):
            key = f"16/{a}/{b}"
            path = locate(key)
            if not path.is_file():
                continue
            pins[key] = hashfile(path)
            if path.stat().st_size:
                roads.extend(
                    core.to_metres(shape(f["geometry"]), 3857)
                    for f in read(path)["features"]
                    if f["geometry"]["type"] == "LineString"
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
    while True:
        route.append(pos)
        if seen.flat[pos]:
            stop = "mapped road"
            break
        if not np.isfinite(heights.flat[pos]):
            stop = "coarse void"
            break
        if grade.flat[pos] < math.tan(math.radians(5)):
            stop = "slope break"
            break
        pos += int(offsets.flat[pos])
    mask = np.zeros_like(region)
    mask.flat[route] = True
    while True:
        front = np.flatnonzero(binary_dilation(mask, structure=np.ones((3, 3))) & ~mask)
        upstream = front[mask.flat[front + offsets.flat[front]]]
        if not len(upstream):
            break
        mask.flat[upstream] = True
    area = sh.union_all(
        [sh.make_valid(shape(g)) for g, _ in shapes(mask.astype("uint8"), mask=mask, transform=tf)]
    )
    crs = core.local_crs(clip)
    whole = core.to_metres(area, crs, 3857).buffer(50)
    for line in lines:
        whole = whole.union(core.to_metres(shape(line), crs).buffer(50))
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
        lines=len(lines),
    )


def build():
    ski = read(T / "lines")
    rows = {}
    for x in points:
        p = T / ("hill" + x["id"])
        if not p.exists():
            write(p, hillside(x, ski["lines"].get(x["id"], [])))
        rows[x["id"]] = read(p)
    write(
        T / "hills",
        dict(
            rows=rows,
            coarse={
                coarse(k).name: hashfile(coarse(k))
                for k in sorted(set(k for x in points for k in keys(x)))
            },
            ski=ski["pins"],
        ),
    )


def windows():
    rows = read(T / "hills")["rows"]
    return [dict(x, window=rows[x["id"]]["window"]) for x in points]


def masks():
    with patch.object(forest, "seeds", windows):
        forest.all_land()


def publish():
    data = read(T / "hills")
    previous = {d["id"]: d for d in read(R7)["rows"]}
    d = {}
    pins = {}
    for x in windows():
        k = x["id"]
        file = read(T / ("land" + x["pref"]))
        pins.update(file["pins"])
        d[k] = dict(
            data["rows"][k],
            land=file["rows"][k],
            archive=previous[k]["archive"],
            pref=x["pref"],
            band=x["band"],
            view=x["view"],
            vertical=x["vertical"],
        )

    def order8(k):
        x = d[k]
        return (
            x["archive"] != "now usable",
            x["band"] if x["pref"] == "01" else 100,
            -(x["vertical"] or x["relief"] or 0),
            not x["view"].get("clear") if x["view"] else True,
            k,
        )

    data.update(rows={k: d[k] for k in sorted(d, key=order8)}, masks=pins)
    write(C8, data)


if __name__ == "__main__":
    build()
    masks()
    publish()
