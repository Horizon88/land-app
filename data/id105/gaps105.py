"""Retry #669's pending cells only. Skip UsaC's southern counties before terrain reads."""

from idaho105 import *
from peaks import ds, dem, peak, nearby
from collections import Counter
import gzip
from rasterio.features import geometry_mask
from rasterio.windows import Window
from source102 import state
from datetime import date

C_SCOPE = {
    "Clark",
    "Custer",
    "Butte",
    "Bannock",
    "Bingham",
    "Bonneville",
    "Franklin",
    "Bear Lake",
    "Fremont",
    "Teton",
    "Madison",
    "Caribou",
    "Cassia",
    "Twin Falls",
    "Oneida",
    "Power",
}


def previous():
    a = json.load(gzip.open("data/id102/inventory.json.gz"))["tables"]
    return {
        c: [int(i) for i, r in t.items() if r["status"] == "COG pending"]
        for c, t in a.items()
        if any(r["status"] == "COG pending" for r in t.values())
    }


def windows(g):
    for k in dem.tiles(g):
        cached = (CACHE / "dem" / f"USGS_13_{k}.tif").exists()
        if not cached and not (W / (k + ".0-32767")).exists():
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
                win = Window(i * 512, j * 512, 512, 512).intersection(
                    Window(0, 0, src.width, src.height)
                )
                if g.intersects(sh.box(*src.window_bounds(win))):
                    yield k, i, j, None if cached else dem.span(src, i, j)


def filled(g, forest):
    # Only windows touching the actual lot are necessary, including multipart lots.
    best = []
    for k, i, j, span in windows(g):
        src = ds(k)
        win = Window(i * 512, j * 512, 512, 512).intersection(
            Window(0, 0, src.width, src.height)
        )
        t = src.window_transform(win)
        z = src.read(1, window=win, masked=True).filled(np.nan)
        m = geometry_mask([g], z.shape, t, invert=True)
        if not m.any():
            continue
        if not np.isfinite(z[m]).all():
            return dict(status="no data within parcel")
        high = z[m].max()
        for y, x in zip(*np.where(m & (z == high))):
            cell = transform(xy, sh.box(*(t * (x, y + 1)), *(t * (x + 1, y))))
            pt = t * (x + 0.5, y + 0.5)
            best.append(
                (
                    -float(high),
                    cell.distance(forest.geometries[forest.nearest(cell)]),
                    pt,
                )
            )
    if not best:
        return dict(status="no cell center")
    z, gap, pt = min(best)
    out = dict(high_m=-z, cell_gap_m=gap, status="outside 5 m")
    if gap <= 5:
        from snowrecon_search_gate2 import site_fit

        f = site_fit(sh.Point(pt))
        out.update(
            status="corner",
            fit={k: f[k] for k in ("n", "r2", "floor_m", "status")},
            floor_triage=f["n"] >= 5,
        )
    return out


def run():
    geo = {}
    result = {}
    for c, ids in previous().items():
        if c in C_SCOPE:
            result[c] = {i: dict(status="UsaC scope") for i in ids}
            continue
        path = W / (c + ".gaps")
        if not path.exists():
            polys = fetch(c, ids)
            write(path, {i: p.wkb_hex for i, p in polys.items()})
        geo[c] = {i: transform(ll, sh.from_wkb(h)) for i, h in read(path).items()}
    todo = {}
    for c, ps in geo.items():
        for i, g in ps.items():
            todo[c, i] = {
                (k, a, b)
                for k, x, y, span in windows(g)
                if span
                for a, b in [span]
                if not (W / f"{k}.{a}-{b}").exists()
            }
    spans = set()
    left = 800 * 2**20 - int((W / "bytes").read_text())
    for key in sorted(todo, key=lambda k: len(todo[k])):
        new = todo[key] - spans
        size = sum(b - a + 1 for k, a, b in new)
        if size <= left:
            spans.update(new)
            left -= size
    print("spans", len(spans), len(set.union(*todo.values())), left, flush=True)

    def get(t):
        try:
            dem.part(*t)
        except Exception as e:
            print(t[0], type(e).__name__, flush=True)

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(get, sorted(spans)))
    ds.cache_clear()
    forest = nearby()
    for c, ps in geo.items():
        rows = result[c] = {}
        for i, g in ps.items():
            missing = [
                b - a + 1 for k, a, b in todo[c, i] if not (W / f"{k}.{a}-{b}").exists()
            ]
            rows[i] = (
                dict(
                    status="COG pending",
                    missing_bytes=sum(missing),
                    missing_blocks=len(missing),
                )
                if missing
                else filled(g, forest)
            )
        print(c, Counter(r["status"] for r in rows.values()), flush=True)
    write(D / "windows.json", result)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
