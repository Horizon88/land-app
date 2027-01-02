import os

os.environ["SNOW_NEIGHBOUR_WORK"] = "/tmp/usaA-park126"
from park import *
from snowrecon_idwa110 import grid, sweep
from pyproj import Geod
import rasterio as rio
import csv, io, zipfile


def replay():
    z, t, info = grid(W, "park")
    assert (
        info["sha256"]
        == r["native"]["sweep"]["sha256"]
        == read(E / "native.json")["grid0"]["info"]["sha256"]
    )
    mask = ex.a.geometry_mask([g], z.shape, t, invert=True)
    i, j = map(int, np.unravel_index(np.nanargmax(np.where(mask, z, np.nan)), z.shape))
    high = dict(
        row=i, col=j, point=ll(*(t * (j + 0.5, i + 0.5))), elevation_m=float(z[i, j])
    )
    print(high, flush=True)
    assert g.contains(sh.Point(t * (j + 0.5, i + 0.5)))
    exposure = ex.exposure(z, t, mask, line)
    assert exposure == r["native"]["route"]["exposure"]
    obs = dict(
        date="2027-01-02",
        parcel=lot,
        grid=info,
        identity=read(W / "park.identity"),
        high=high,
        fit=r["governing_fit"],
        start_margin_m=r["start_margin_m"],
        exposure=exposure,
        clear=r["native"]["route"]["clear"],
        travel_km=r["travel"],
        terrain=r["terrain"],
        boundary=read(E / "boundary.json")[lot]["checks"],
    )
    save(D / "reproduction.json", obs)
    import snowrecon_idwa110 as engine

    with patch.object(engine, "W", W):
        sw = sweep(mt.sweep, lot, geo, r["native"]["sweep"]["fit"], r["travel"], z, t)
    assert json.loads(json.dumps(sw["best"])) == r["native"]["sweep"]["best"]
    terrain = mt.terrain((z, t, job, g, inv), sw)
    assert terrain == r["terrain"], terrain
    obs.update(
        reproduced=True,
        stops=sw["endpoints"],
        qualified=sw["above_within"],
        pick=sw["best"],
    )
    save(D / "reproduction.json", obs)


def avalanche():
    z, t, _ = grid(W, "park")
    mask = ex.a.geometry_mask([g], z.shape, t, invert=True)
    target = ex.a.geometry_mask(
        [line.buffer(50, quad_segs=64)], z.shape, t, invert=True
    )
    link = ex.flow(z, target)
    angle = ex.slope(z, 1)
    dy, dx = np.gradient(z)
    cells = []
    tree = None
    if (W / "tree").exists() and (W / "tree").read_bytes()[:2] in [b"II", b"MM"]:
        tree = rio.open(W / "tree")
    for i, j in zip(*np.where(mask & ex.band(angle) & target.ravel()[link])):
        y, x = divmod(int(link[i, j]), z.shape[1])
        touch = line.project(sh.Point(t * (x + 0.5, y + 0.5)))
        point = line.interpolate(touch)
        u, v = map(int, ~t * (point.x, point.y))
        drop = float(z[i, j]) - float(z[v, u])
        if drop <= 0:
            continue
        c = int(next(tree.sample([t * (j + 0.5, i + 0.5)]))[0]) if tree else None
        cells.append(
            dict(
                row=int(i),
                col=int(j),
                slope_deg=float(angle[i, j]),
                aspect_deg=float(np.degrees(np.arctan2(-dx[i, j], dy[i, j])) % 360),
                entry=[y, x],
                entry_drop_m=float(z[i, j] - z[y, x]),
                route_drop_m=drop,
                chain_m=touch,
                segment=int(touch // 50),
                canopy_pct=c if c is not None and c <= 100 else None,
            )
        )
    assert len(cells) == 500
    segments = []
    for i in range(int(line.length // 50) + 1):
        rows = [c for c in cells if c["segment"] == i]
        segments.append(
            dict(
                start_m=i * 50,
                end_m=min(line.length, (i + 1) * 50),
                area_m2=len(rows),
                max_entry_drop_m=max((c["entry_drop_m"] for c in rows), default=None),
            )
        )
    save(
        D / "avalanche.json",
        dict(
            status="avalanche review: unresolved",
            epsg=epsg,
            segments=segments,
            cells=cells,
        ),
    )


def peaks():
    origin = read(D / "reproduction.json")["high"]["point"]
    options = []
    with zipfile.ZipFile(W / "gnis").open("Text/DomesticNames_MT.txt") as f:
        for v in csv.DictReader(io.TextIOWrapper(f, "utf-8-sig"), delimiter="|"):
            if v["feature_class"] != "Summit":
                continue
            pt = [float(v["prim_long_dec"]), float(v["prim_lat_dec"])]
            az, _, d = Geod(ellps="WGS84").inv(*origin, *pt)
            if d < 10000:
                options.append(
                    dict(
                        summit=v["feature_name"],
                        gnis=v["feature_id"],
                        point=pt,
                        bearing_deg=az % 360,
                        distance_m=d,
                    )
                )
    out = sorted(options, key=lambda v: v["distance_m"])
    print(out[:4])
    save(D / "gnis.json", out)


if __name__ == "__main__":
    globals()[sys.argv[1]]()
