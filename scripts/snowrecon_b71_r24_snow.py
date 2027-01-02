"""Measure the intersected area of G02-22 mesh cells inside each N03 municipality."""

from snowrecon_b71_r24_road import *
from snowrecon_b71_r7_snow import climate, table
import fiona


def snowtown(k):
    p = CACHE / "closed" / ("N03-20260101_" + k[:2] + "_GML.zip")
    with fiona.open("zip://" + str(p)) as f:
        rows = [x for x in f if x["properties"]["N03_007"] == k]
    g = sh.union_all([sh.make_valid(sh.geometry.shape(x["geometry"])) for x in rows])
    name = rows[0]["properties"]["N03_004"]
    a, b, c, d = g.bounds
    codes = [
        climate.mesh_code((j + 0.5) / 120, 100 + (i + 0.5) / 80)
        for i in range(int((a - 100) * 80), int((c - 100) * 80) + 1)
        for j in range(int(b * 120), int(d * 120) + 1)
    ]
    cells = np.array([climate.mesh_cell(u) for u in codes])
    sh.prepare(g)
    ix = np.flatnonzero(sh.intersects(g, cells))
    hectares = sh.area(v.local(sh.intersection(cells[ix], g))) / 10000
    data = {}
    for j, ha in zip(ix, hectares):
        if not ha:
            continue
        u = codes[j]
        cm = table()["G02-22"].get(u)
        data[u] = [cm, float(ha), climate.verdict(cm, 172, 10.709340522994108) or "unknown"]
    passed = [u for u, a0 in data.items() if a0[-1] == "pass"]
    footprint = sh.union_all([climate.mesh_cell(u) for u in passed])
    road = {}
    missing = []
    if passed:
        w, s, e, north = v.geo(v.local(footprint).buffer(1020)).bounds
        x, y = map(int, core.tile_xy(north, w, 16))
        xx, yy = map(int, core.tile_xy(s, e, 16))
        region = v.local(footprint).buffer(1020)
        sh.prepare(region)
        for i in range(x, xx + 1):
            for j in range(y, yy + 1):
                key = f"16/{i}/{j}"
                if not region.intersects(v.local(n.road.bounds(key))):
                    continue
                if locate24(key).is_file():
                    road[key] = hashfile(locate24(key))
                else:
                    missing.append(key)
    out = dict(
        name=name,
        n03=hashfile(p),
        cells=data,
        passing=len(passed),
        hectares=sum(data[u][1] for u in passed),
        unknown=sum(t[2] == "unknown" for t in data.values()),
        road=road,
        missing=missing,
    )
    write(D24 / ("snow" + k), out)
    print(k, name, len(data), len(passed), out["unknown"], len(road), len(missing), flush=True)


if __name__ == "__main__":
    setup24()
    with mp.get_context("fork").Pool(3) as pool:
        list(pool.imap_unordered(snowtown, sorted(read(D24 / "before")["archives"])))
