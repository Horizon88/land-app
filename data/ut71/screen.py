from lots import *
from dem import tiles, span, rasterio
from rasterio.features import geometry_mask
import re


def raw():
    pieces = defaultdict(list)
    for c, ids in batches71():
        v = load(W / f"{c}.{ids[0]}.geo.gz")
        assert v["ids"] == ids
        for k, h in v["rows"]:
            pieces[c, k].append(sh.geometry.shape(h))
    return pieces


def overview(src, g):
    tops = []
    for k in tiles(g):
        ds = src[k]
        win = ds.window(*g.bounds)
        a = max(0, int(win.col_off) - 1)
        b = max(0, int(win.row_off) - 1)
        h = min(ds.height, int(win.row_off + win.height) + 2)
        w = min(ds.width, int(win.col_off + win.width) + 2)
        window = rasterio.windows.Window(a, b, w - a, h - b)
        z = ds.read(1, window=window, masked=True).filled(np.nan)
        m = geometry_mask(
            [g], z.shape, ds.window_transform(window), all_touched=True, invert=True
        )
        if m.any():
            tops.append(float(np.nanmax(z[m])))
    return max(tops) if tops else None


def run():
    src = {p.stem: rasterio.open(p, OVERVIEW_LEVEL=2) for p in W.glob("n*.tif")}
    prior = load(D / "prior.json.gz")
    m = mask()
    sh.prepare(m)
    lots = {}
    rows = []
    rawrows = raw()
    print(len(rawrows), flush=True)
    for (c, k), parts in sorted(rawrows.items(), key=lambda a: str(a[0])):
        r = dict(county=c, parts=len(parts))
        rows.append(r)
        if (
            not k
            or not re.fullmatch(r"[A-Za-z0-9._ /-]+", k)
            or not any(i.isdigit() for i in k)
        ):
            r.update(reason="unkeyed")
            continue
        r["parcel"] = k
        if k in prior:
            r.update(reason="prior", cite=prior[k])
            continue
        g = sh.union_all(parts)
        r["area_m2"] = g.area
        if not g.area:
            r.update(reason="no area")
            continue
        if not m.covers(g):
            r.update(
                reason="mask edge" if m.intersects(g) else "outside",
                outside_m2=g.difference(m).area,
            )
            continue
        h = transform(inv, g)
        center = h.centroid.coords[0]
        f = local(*center)
        r.update(origin=center, fit=f)
        if not qualifies(f):
            r.update(reason="own R0")
            continue
        top = overview(src, h)
        r.update(overview_max_m=top)
        if top is not None and top < f["floor_m"] - 150:
            r.update(reason="low ground")
            continue
        r.update(reason="check edge")
        lots[c + "|" + k] = sh.geometry.mapping(g)
    dump(W / "inside.gz", lots)
    dump(W / "audit.gz", rows)
    print(Counter(r["reason"] for r in rows), flush=True)


if __name__ == "__main__":
    run()
