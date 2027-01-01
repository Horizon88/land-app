"""Conservative #567 upper-terrain bound for the remainder outside named ranges."""

import re, sys, os, math, requests, rasterio as rio
from scipy.spatial import cKDTree
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import snowrecon_review84 as v
from snowrecon_review84 import BASE, DATA84, read, save, a, rb, n, r, np

W = BASE / "region"
target = read(W / "target")["tasks"]
meta = read(DATA84 / "bounds.json")["tiles"]


def limits():
    nodes = read(W / "nodes")
    tree = cKDTree([x[:2] for x in nodes])
    fits = {s: read(a.OUT / (s + ".json"))["fits"] for s in a.STATES}
    floors = np.array([fits[s][i]["floor_m"] for x, y, s, i in nodes])
    out = {}
    for k, val in target.items():
        if (W / "windows" / k).exists():
            continue
        i, j = map(int, k.split("_"))
        pt = ((i + 0.5) * 12000, (j + 0.5) * 12000)
        hits = tree.query_ball_point(
            pt, tree.query(pt)[0] + 2 * math.hypot(9000, 9000) + 1
        )
        out[k] = dict(tiles=val["tiles"], min_node_floor_m=min(floors[hits]))
    save(W / "limits", out)


def tile(t, keys, retain=False):
    path = v.W / (t + ".json")
    if path.exists():
        return
    h = meta[t]
    url = h["url"]
    if "etag" not in h:
        return
    file = v.W / (t + ".part")

    def get(span):
        lo, hi = span
        for count in range(3):
            rb.disk()
            n.locked_reserve(hi - lo)
            try:
                with requests.get(
                    url,
                    headers={
                        "Range": f"bytes={lo}-{hi-1}",
                        "If-Match": meta[t]["etag"],
                    },
                    timeout=70,
                    stream=True,
                ) as resp:
                    assert resp.status_code == 206 and resp.headers[
                        "Content-Range"
                    ].startswith(f"bytes {lo}-{hi-1}/")
                    assert os.pwrite(f.fileno(), resp.content, lo) == hi - lo
                    return int(resp.headers["Content-Range"].split("/")[-1])
            except requests.RequestException:
                if count == 2:
                    raise

    with file.open("wb") as f:
        size = get((0, 524288))
        f.truncate(size)
        with rio.open(file) as ds:
            windows = {}
            for k in keys:
                x, y = map(int, k.split("_"))
                bounds = rio.warp.transform_bounds(
                    5070,
                    ds.crs,
                    x * 12000 - 3100,
                    y * 12000 - 3100,
                    x * 12000 + 15100,
                    y * 12000 + 15100,
                )
                windows[k] = ds.window(*bounds)
            spans = []
            for (y, x), w in ds.block_windows(1):
                if not any(rio.windows.intersect(w, z) for z in windows.values()):
                    continue
                off = int(ds.get_tag_item(f"BLOCK_OFFSET_{x}_{y}", "TIFF", 1) or 0)
                length = int(ds.get_tag_item(f"BLOCK_SIZE_{x}_{y}", "TIFF", 1) or 0)
                if length:
                    spans.append((off, off + length))
        ranges = []
        for l, h in sorted(spans):
            if ranges and l - ranges[-1][1] < 60000 and h - ranges[-1][0] < 10 * 2**20:
                ranges[-1] = (ranges[-1][0], h)
            else:
                ranges.append((l, h))
        need = sum(h - l for l, h in ranges)
        print(t, len(keys), len(ranges), need, flush=True)
        if int((v.W / "bytes").read_text()) + need > 2**31:
            raise RuntimeError("meter")
        with ThreadPoolExecutor(7) as ex:
            list(ex.map(get, ranges))
    extrema = {}
    with rio.open(file) as ds:
        for k, w in windows.items():
            z = ds.read(1, window=w, masked=True)
            extrema[k] = float(z.max()) if z.count() else None
    if retain:
        file.replace(v.W / "dem" / ("USGS_13_" + t + ".tif"))
    else:
        save(path, extrema)
        file.unlink()


def run(label, cols):
    v.setup(label)
    jobs = defaultdict(list)
    for k, x in read(W / "limits").items():
        for t in x["tiles"]:
            if int(t[4:]) not in cols:
                continue
            known = meta[t].get("maximum")
            if (
                not known
                or meta[t].get("approximate")
                or float(known) + 1 >= x["min_node_floor_m"] + 150
            ):
                jobs[t].append(k)
    for t, keys in sorted(jobs.items(), key=lambda pair: -len(pair[1])):
        tile(t, keys)


def assess():
    fits = read(W / "limits")
    extrema = {
        p.stem: read(p)
        for p in BASE.glob("*/n*.json")
        if re.fullmatch(r"n\d+w\d+", p.stem)
    }
    proof = {}
    pending = {}
    needs = defaultdict(list)
    for k, x in fits.items():
        values = {}
        for t in x["tiles"]:
            upper = meta[t].get("maximum")
            if (
                upper
                and not meta[t]["approximate"]
                and float(upper) + 1 < x["min_node_floor_m"] + 150
            ):
                values[t] = float(upper)
            elif k in extrema.get(t, {}):
                values[t] = extrema[t][k]
            else:
                needs[t].append(k)
        actual = [m for m in values.values() if m is not None]
        if (
            len(values) == len(x["tiles"])
            and actual
            and max(actual) + 1 < x["min_node_floor_m"] + 150
        ):
            proof[k] = dict(x, max_terrain_m=max(actual))
        else:
            pending[k] = dict(x, maxima=values)
    print(
        "bounded",
        len(proof),
        "remaining",
        len(pending),
        "unread",
        {k: len(z) for k, z in needs.items()},
    )
    print(
        "scan",
        [k for k, vv in pending.items() if len(vv["maxima"]) == len(vv["tiles"])][:35],
    )
    save(
        DATA84 / "bounds.json",
        dict(tiles=meta, extrema=extrema, windows=proof, pending=pending),
    )


def residual():
    v.setup("residual")
    d = read(DATA84 / "bounds.json")
    todo = {
        k: x for k, x in d["pending"].items() if len(x["tiles"]) == len(x["maxima"])
    }
    jobs = defaultdict(list)
    for k, x in todo.items():
        for t in x["tiles"]:
            jobs[t].append(k)
    for t, keys in jobs.items():
        if not (v.W / "dem" / ("USGS_13_" + t + ".tif")).exists():
            tile(t, keys, retain=True)
    r.W = v.W
    for item in ["scan.so", "nodes", "MT.region", "WY.region"]:
        v.shutil.copy(W / item, v.W / item)
    r.setup()
    for k, x in todo.items():
        r.scan((k, x["tiles"]))
    print(
        "residual paths",
        sum(len(read(p)["paths"]) for p in (v.W / "windows").iterdir()),
    )


if __name__ == "__main__":
    if sys.argv[1] == "limits":
        limits()
    elif sys.argv[1] == "assess":
        assess()
    elif sys.argv[1] == "residual":
        residual()
    else:
        run(sys.argv[1], list(map(int, sys.argv[2:])))
