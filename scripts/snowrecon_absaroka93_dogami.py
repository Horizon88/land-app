"""Use the Oregon two-control export method only for incomplete selected layouts."""

from snowrecon_absaroka93 import W, OUT, read, save, sh, gate, p, u, nw
import snowrecon_or3_wa_native as dog
import snowrecon_lidar_complete as lc
from unittest.mock import patch
import numpy as np
import requests, json, hashlib, math

D = W / "dog"


def get(key, url, params, limit):
    dest = D / key
    if dest.exists():
        return
    used = (
        sum(json.loads(l)["bytes"] for l in (D / "log").read_text().splitlines())
        if (D / "log").exists()
        else 0
    )
    assert used + limit < 2**31
    log = dict(before=u.guard(), bytes=0)
    try:
        with requests.get(url, params=params, timeout=55, stream=True) as res:
            log["http"] = res.status_code
            data = bytearray()
            for part in res.iter_content(65536):
                log["bytes"] += len(part)
                assert log["bytes"] <= limit
                data.extend(part)
            res.raise_for_status()
            dest.write_bytes(data)
            print(key, len(data), flush=True)
    finally:
        with (D / "log").open("a") as f:
            print(json.dumps(log), file=f)


def check(k, r, g):
    from scipy.ndimage import distance_transform_edt

    a = nw.a
    job = nw.n.row(k, g)
    epsg, lot, inv = a.route.project(job)
    assert epsg == 32610
    x, y, X, Y = [
        int(fn(v / 3)) * 3
        for fn, v in zip([math.floor, math.floor, math.ceil, math.ceil], lot.buffer(15).bounds)
    ]
    z = np.full(((Y - y) // 3, (X - x) // 3), np.nan, "float32")
    t = dog.rio.transform.from_origin(x, Y, 3, 3)
    proofs = {}
    for i in range(x // 1800 * 1800, X, 1800):
        for j in range(y // 1800 * 1800, Y, 1800):
            if not lot.buffer(12).intersects(sh.box(i, j, i + 1800, j + 1800)):
                continue
            name = f"dog{i}_{j}"
            try:
                tile, _ = dog.export(name, dict(epsg=epsg, bounds=[i - 9, j - 9, i + 1809, j + 1809]))
            except (dog.rio.errors.RasterioIOError, requests.RequestException) as exc:
                proofs[name] = type(exc).__name__
                continue
            proofs[name] = hashlib.sha256((D / name).read_bytes()).hexdigest()
            left, right = max(i, x), min(i + 1800, X)
            bottom, top = max(j, y), min(j + 1800, Y)
            z[(Y - top) // 3 : (Y - bottom) // 3, (left - x) // 3 : (right - x) // 3] = tile[
                (j + 1809 - top) // 3 : (j + 1809 - bottom) // 3,
                (left - i + 9) // 3 : (right - i + 9) // 3,
            ]
    mask = a.geometry_mask([lot.buffer(5)], z.shape, t, invert=True)
    missing = int((mask & ~np.isfinite(z)).sum())
    r["dogami"] = dict(exports=proofs, missing=missing, required=int(mask.sum()), bounds=[x, y, X, Y])
    if missing:
        return
    roads = p.road_lines(g)
    job.update(floor_m=r["fit"]["floor_m"], road_m=lot.distance(roads))
    grid = (z.astype(float), t)
    m = lc.evaluate(job, grid, True)
    assert m["status"] == "measured"
    slope = np.degrees(np.arctan(np.hypot(*np.gradient(grid[0], 3))))
    inside = a.geometry_mask([lot], z.shape, t, invert=True)
    area = None
    if m["descent"]:
        from shapely.ops import transform

        line = transform(nw.n.w.projector(g.centroid.x)[0], sh.LineString(m["descent"]["polyline"]))
        route = a.geometry_mask([line], z.shape, t, invert=True, all_touched=True)
        dist, idx = distance_transform_edt(~route, return_indices=True)
        area = int(np.sum((dist * 3 <= 100) & (slope > 35) & (z > z[tuple(idx)]))) * 9
    m.update(
        steep_pct=100 * float((slope[inside] > 35).mean()),
        missing=0,
        exposure=dict(avalanche_exposure=dict(area_m2=area, method="upslope within 100 m of descent")),
        routes={"cat": dict(clear=m["cat_clear"]), "return": dict(clear=m["return_clear"])},
    )
    gates = m["gates"]
    raw = dict(
        drop=gates["vertical"]["value"],
        steep_sustained=not gates["steep"]["pass"],
        road_m=m["road_m"],
        return_15_25_m=m["return_m"],
        transport=bool(gates["transport"]["value"]),
        vert_above_floor_m=m["vertical_m"],
        ski_ac_above_floor=gates["floor"]["ski_ac"],
        models={gate.us.CFG["active"]: dict(days_without_refill=m["days"])},
    )
    assert gate.us.evaluate(raw)["gates"] == gates
    r["usgs"] = r["measurement"]
    r["measurement"] = m
    r["decision"] = r["status"] = gate.decision(
        raw,
        r["fit"],
        native_verified=True,
        lots=r["layers"],
        cat_clear=m["cat_clear"],
        descent_clear=m["return_clear"],
        land=r["rule10"],
    )


if __name__ == "__main__":
    controls = read(dog.OUT / "sources.json")["controls"]
    assert dog.e.accepted(controls)
    D.mkdir(exist_ok=True)
    save(OUT / "controls.json", controls)
    p.W = W
    rows = read(W / "OR-terrain.json")
    geo = read(W / "geos")
    with patch.object(dog, "W", D), patch.object(dog.e, "get", get):
        for k, r in rows.items():
            if r.get("measurement", {}).get("missing"):
                check(k, r, sh.from_wkb(geo[k]))
                print(k, r["dogami"]["missing"], r["status"], flush=True)
            if "measurement" in r:
                r["handoff"] = dict(
                    winter_and_legal_access="unknown",
                    sale="unknown",
                    exchange="unknown",
                    easements="unknown",
                    subdivision="unknown",
                    official_resort_clearance=False,
                )
    save(OUT / "layouts.json", rows)
