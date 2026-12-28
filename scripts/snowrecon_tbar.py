"""Screen straight, uphill surface lifts. Display only, never a scoring input."""
import json
import math

import numpy as np
from scipy.ndimage import map_coordinates
import shapely as sh

if __package__:
    from .snowrecon_inputs import ROOT, stamped
    from .snowrecon_shard import encode, read_routes
    from .snowrecon_terrain import elevation_grid
else:
    from snowrecon_inputs import ROOT, stamped
    from snowrecon_shard import encode, read_routes
    from snowrecon_terrain import elevation_grid

# Planner screening limits in horizontal metres and degrees, not design standards.
TBAR_MIN_LEN, TBAR_MAX_LEN, TBAR_MIN_GAIN = 300, 1200, 80
TBAR_MIN_AVG, TBAR_MAX_AVG, TBAR_MAX_PITCH, TBAR_MAX_CROSS = 8, 27, 30, 8
CLEARANCE, SAMPLE, STEP, MAX_CELLS = 10, 30, 20, 400
PRODUCT = "data/snowrecon_tbar.json"
DOCS = ROOT / "docs"


def lattice(poly):
    x, y, right, bottom = poly.bounds
    step = STEP
    while True:
        axes = []
        for start, end in [(x, right), (y, bottom)]:
            count = int((end-start) / step) + 1
            axes.append((start+end)/2 + (np.arange(count)-(count-1)/2)*step)
        xx, yy = np.meshgrid(*axes)
        mask = sh.intersects_xy(poly, xx, yy)
        points = np.column_stack((xx[mask], yy[mask]))
        if len(points) <= MAX_CELLS:
            return points
        step = max(step+1, math.ceil(step*math.sqrt(len(points)/MAX_CELLS)))


def search(poly, height, access=None, *, fixed_base=False):
    """Local metres. Visit pairs by decreasing rise, then closest access."""
    inner = poly.buffer(-CLEARANCE)
    if inner.is_empty:
        return None
    points = lattice(inner)
    if fixed_base:
        if access is None or not inner.covers(sh.Point(access)):
            return None
        points = np.vstack([access, points])
    z = height(points)
    bottom = z[:1] if fixed_base else z
    i, j = np.nonzero(z[None, :] - bottom[:, None] >= TBAR_MIN_GAIN)
    gain = z[j]-z[i]
    length = np.linalg.norm(points[j]-points[i], axis=1)
    avg = np.degrees(np.arctan2(gain, length))
    distance = np.zeros(len(i)) if access is None else np.linalg.norm(points[i]-access, axis=1)
    valid = ((length >= TBAR_MIN_LEN) & (length <= TBAR_MAX_LEN) &
             (avg >= TBAR_MIN_AVG) & (avg <= TBAR_MAX_AVG))
    order = np.flatnonzero(valid)
    order = order[np.lexsort((distance[order], -gain[order]))]
    sh.prepare(inner)
    for offset in range(0, len(order), 512):
        batch = order[offset:offset+512]
        a, b = points[i[batch]], points[j[batch]]
        n = np.ceil(length[batch]/SAMPLE).astype(int)
        k = np.arange(n.max()+1)
        centres = a[:, None] + (b-a)[:, None] * np.minimum(k/n[:, None], 1)[..., None]
        side = (b-a)[:, ::-1] * [-1, 1] * (CLEARANCE/length[batch, None])
        profile = height(centres)
        pitch = np.degrees(np.arctan(np.diff(profile) * (n/length[batch])[:, None]))
        cross = np.degrees(np.arctan(np.abs(height(centres+side[:, None]) -
                                            height(centres-side[:, None]))/(2*CLEARANCE)))
        good = ((pitch.min(axis=1) >= 0) & (pitch.max(axis=1) <= TBAR_MAX_PITCH) &
                (cross.max(axis=1) <= TBAR_MAX_CROSS))
        for r in np.flatnonzero(good):
            line = sh.LineString([a[r], b[r]])
            if not inner.covers(line) or poly.boundary.distance(line) < CLEARANCE-1e-7:
                continue
            p = batch[r]
            metrics = dict(tbar_len_m=round(float(length[p]), 2), tbar_gain_m=round(float(gain[p]), 2),
                           tbar_avg_deg=round(float(avg[p]), 2), tbar_max_deg=round(float(pitch[r].max()), 2),
                           tbar_cross_deg=round(float(cross[r].max()), 2),
                           tbar_access_m=None if access is None else round(float(distance[p]), 1))
            return metrics, np.array([a[r], b[r]]), z[[i[p], j[p]]]
    return None


def record(model, ok, source=None, **metrics):
    return dict(tbar_ok=ok, tbar_model=model,
                tbar_agree=None if model is None or ok is None else model == ok,
                dem=source, tbar_reason="DEM unavailable" if ok is None else None,
                **{key: metrics.get(key) for key in ("tbar_len_m", "tbar_gain_m", "tbar_avg_deg",
                                                     "tbar_max_deg", "tbar_cross_deg", "tbar_access_m")})


def calculate(poly, point, model, **grid_options):
    grid = elevation_grid(sh.make_valid(poly), **grid_options)
    if grid is None:
        return record(model, None), None
    elev, _, metres, source, pixels, inverse, project = grid
    access = project(np.array([point]))[0]*metres if point else None

    def height(xy):
        return map_coordinates(elev, np.moveaxis(xy[..., ::-1]/metres-.5, -1, 0), order=1)

    result = search(sh.transform(pixels, lambda xy: xy*metres), height, access)
    if result is None:
        return record(model, False), None
    metrics, endpoints, z = result
    # Endpoint altitudes let the offline verifier recompute gain and mean pitch.
    coords = np.column_stack((inverse(endpoints/metres), z)).tolist()
    return record(model, True, source, **metrics), dict(type="LineString", coordinates=coords)


def models():
    v2 = json.loads((DOCS/"snowrecon_v2.json").read_bytes())
    cards = json.loads((ROOT/"data/snowrecon_decks.json").read_bytes())["cards"]
    return {**{pid: row["lift"] for pid, row in v2["matches"].items()},
            **{r["snowrecon_id"]: r["lift"] for r in v2["rows"] + cards if "lift" in r}}


def main():
    routes = read_routes(DOCS)
    context = json.loads((ROOT/"data/snowrecon_context.json").read_bytes())
    model = models()
    folder = DOCS/"snowrecon_tbar"
    folder.mkdir(exist_ok=True)
    rows = {}
    for ft in json.loads((DOCS/"snowrecon_plots.geojson").read_bytes())["features"]:
        if ft["properties"]["deck"] == "resort-belt":
            continue  # Scoped diagnostics are published by snowrecon_scan.
        pid = ft["properties"]["id"]
        cat = (routes.get(pid) or {}).get("cat") or {}
        point = cat["path"][-1] if cat.get("path") else (context.get(pid) or {}).get("lot_pt")
        row, geom = calculate(sh.geometry.shape(ft["geometry"]), point, model.get(pid))
        rows[pid] = row
        if geom:
            feature = dict(type="Feature", properties=dict(id=pid, kind="tbar"), geometry=geom)
            (folder/(pid+".geojson")).write_bytes(encode(feature))
        print(pid, row["tbar_ok"], flush=True)
    for file in folder.glob("*.geojson"):
        if not rows.get(file.stem, {}).get("tbar_ok"):
            file.unlink()
    (ROOT/PRODUCT).write_bytes(encode(stamped(PRODUCT, rows)))


if __name__ == "__main__":
    main()
