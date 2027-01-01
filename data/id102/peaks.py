"""Native 1/3 arcsecond cells. The strip selects parcels, never truncates their heights."""

from strips import *
from rasterio.mask import mask
from functools import lru_cache
import rasterio as rio, pyogrio
import snowrecon_search_gate2 as gate
from shapely.ops import transform
import dem

dem.W = W


@lru_cache(None)
def ds(k):
    file = CACHE / "dem" / f"USGS_13_{k}.tif"
    if not file.exists():
        file = W / (k + ".tif")
    return rio.open(file)


def peak(g, nf):
    peaks = []
    for k in dem.tiles(g):
        z, t = mask(ds(k), [g], crop=True, filled=False, indexes=1)
        if not z.count():
            continue
        for y, x in zip(*np.where(z.filled(-np.inf) == z.max())):
            cell = transform(xy, sh.box(*(t * (x, y + 1)), *(t * (x + 1, y))))
            point = sh.Point(t * (x + 0.5, y + 0.5))
            gap = cell.distance(nf.geometries[nf.nearest(cell)])
            peaks.append((-float(z.max()), gap, point.x, point.y))
    if not peaks:
        return dict(status="no cell center")
    neg, gap, x, y = min(peaks)
    r = dict(high_m=-neg, cell_gap_m=gap, status="outside 5 m")
    if gap <= 5:
        fit = gate.site_fit(sh.Point(x, y))
        r.update(
            status="corner",
            fit={k: fit[k] for k in ("n", "r2", "floor_m", "status")},
            floor_triage=fit["n"] >= 5,
        )
    return r


def benchmark():
    _, _, g, c = pyogrio.raw.read(
        f"/vsizip/{CACHE/'bigbelt-seam/mt.zip'}/PADUS4_0_StateMT.gdb",
        layer="PADUS4_0Fee_State_MT",
        columns=["Mang_Name"],
    )
    nf = tree(sh.from_wkb(g[c[0] == "USFS"]))
    a = read(US / "sweetgrass/sweetgrass.json")["lots"]
    results = {
        a[k]["parcel"]: peak(sh.geometry.shape(a[k]["geometry"]), nf)
        for k in ("base", "north", "west")
    }
    assert results["40111707101010000"]["cell_gap_m"] == 0.9009776540697114
    print(results)
    write(D / "benchmark.json", results)


def prepare(g):
    spans = []
    for k in dem.tiles(g):
        if (CACHE / "dem" / f"USGS_13_{k}.tif").exists():
            continue
        if not (W / (k + ".0-32767")).exists():
            dem.header(k)
        src = ds(k)
        w = src.window(*g.bounds)
        for j in range(
            max(0, int(w.row_off // 512)),
            min(22, int((w.row_off + w.height) // 512) + 1),
        ):
            for i in range(
                max(0, int(w.col_off // 512)),
                min(22, int((w.col_off + w.width) // 512) + 1),
            ):
                a, b = dem.span(src, i, j)
                if not (W / f"{k}.{a}-{b}").exists():
                    spans.append((k, a, b))
    return spans


def nearby():
    _, nf, _ = edge.layers("id")
    # Break long boundaries into short lines for exact distance queries.
    lines = []
    for ring in sh.get_rings(nf.geometries):
        a = sh.get_coordinates(ring)
        lines.extend(sh.LineString(a[i : i + 40]) for i in range(0, len(a) - 1, 39))
    forest = sh.STRtree(lines)
    for p in sorted(W.glob("*.strip")):
        c = p.stem
        dest = W / (c + ".near")
        if dest.exists():
            continue
        # Diagonal of a cell is under 14 m in this area.
        parts = {int(i): sh.from_wkb(v) for i, v in read(p).items()}
        ix = forest.query(list(parts.values()), predicate="dwithin", distance=19)[0]
        ids = set(np.array(list(parts))[ix])
        lots = {i: transform(ll, g) for i, g in rows(c) if i in ids}
        print(c, len(lots), flush=True)
        write(dest, {i: g.wkb_hex for i, g in lots.items()})
    return forest


def run():
    forest = nearby()
    todo = []
    for p in sorted(W.glob("*.near")):
        c = p.stem
        if (W / (c + ".heights")).exists():
            continue
        res = {}
        spans = set()
        for i, h in read(p).items():
            g = sh.from_wkb(h)
            if all((CACHE / "dem" / f"USGS_13_{k}.tif").exists() for k in dem.tiles(g)):
                res[i] = peak(g, forest)
            else:
                todo.append((c, i, g))
        write(W / (c + ".partial"), res)
        print(
            c, len(res), sum(x["status"] == "corner" for x in res.values()), flush=True
        )
    with ThreadPoolExecutor(7) as pool:
        from collections import Counter

        spans = Counter()
        for c, i, g in todo:
            try:
                spans.update(prepare(g))
            except Exception as e:
                print(c, type(e).__name__)
                continue
        print("requested", len(spans), sum(b - a + 1 for k, a, b in spans), flush=True)

        def fetch(t):
            try:
                dem.part(*t)
            except Exception as e:
                print(t[0], type(e).__name__, flush=True)

        selected = []
        left = 760 * 2**20 - int((W / "bytes").read_text())
        for t, count in spans.most_common():
            size = t[2] - t[1] + 1
            if size <= left:
                selected.append(t)
                left -= size
        list(pool.map(fetch, selected))
    for p in sorted(W.glob("*.partial")):
        c = p.stem
        res = read(p)
        if (W / (c + ".heights")).exists():
            continue
        for county, i, g in todo:
            if county != c:
                continue
            try:
                res[i] = dict(status="COG pending") if prepare(g) else peak(g, forest)
            except Exception as e:
                res[i] = dict(status="COG pending", error=type(e).__name__)
        write(W / (c + ".heights"), res)
        print(
            c, len(res), sum(x["status"] == "corner" for x in res.values()), flush=True
        )


if __name__ == "__main__":
    benchmark()
    with patch.object(edges.requests, "request", guard102):
        run()
