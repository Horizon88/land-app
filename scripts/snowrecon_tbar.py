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


def first_limit(length, gain, avg, pitch, cross, clear):
    if not TBAR_MIN_LEN <= length <= TBAR_MAX_LEN:
        return "short" if length < TBAR_MIN_LEN else "long"
    if gain < TBAR_MIN_GAIN:
        return "gain"
    if not TBAR_MIN_AVG <= avg <= TBAR_MAX_AVG:
        return "avg"
    if not clear:
        return "clearance"
    if min(pitch) < 0 or max(pitch) > TBAR_MAX_PITCH:
        return "pitch"
    if max(cross) > TBAR_MAX_CROSS:
        return "cross"
    return None


def profile_metrics(length, profile, sides, clear):
    gain = profile[-1] - profile[0]
    avg = math.degrees(math.atan2(gain, length))
    pitch = np.degrees(np.arctan(np.diff(profile) * ((len(profile)-1)/length)))
    cross = np.degrees(np.arctan(np.abs(np.diff(sides, axis=0))/(2*CLEARANCE))).ravel()
    def finite(x):
        return round(float(x), 2) if np.isfinite(x) else None
    return dict(reason=first_limit(length, gain, avg, pitch, cross, clear),
                length_m=finite(length), gain_m=finite(gain), avg_deg=finite(avg),
                max_deg=finite(pitch.max()), cross_deg=finite(cross.max()))


def diagnose_line(poly, height, access, fixed_base, result):
    """First pair in normal gain/access order after as many endpoint filters as possible."""
    inner = poly.buffer(-CLEARANCE)
    if inner.is_empty or (fixed_base and (access is None or not inner.covers(sh.Point(access)))):
        return dict(reason="clearance")
    if result:
        a, b = result[1]
    else:
        points = lattice(inner)
        if fixed_base:
            points = np.vstack([access, points])
        if len(points) < 2:
            return dict(reason="no_pair")
        z = height(points)
        i, j = np.nonzero(z[None, :] >= (z[:1] if fixed_base else z)[:, None])
        length = np.linalg.norm(points[j]-points[i], axis=1)
        gain = z[j]-z[i]
        avg = np.degrees(np.arctan2(gain, length))
        keep = length > 0
        if not keep.any():
            return dict(reason="no_pair")
        for condition in ((length >= TBAR_MIN_LEN) & (length <= TBAR_MAX_LEN),
                          gain >= TBAR_MIN_GAIN, (avg >= TBAR_MIN_AVG) & (avg <= TBAR_MAX_AVG)):
            if not (keep & condition).any():
                break
            keep &= condition
        candidates = np.flatnonzero(keep)
        distance = np.zeros(len(i)) if access is None else np.linalg.norm(points[i]-access, axis=1)
        k = candidates[np.lexsort((distance[candidates], -gain[candidates]))[0]]
        a, b = points[i[k]], points[j[k]]
    length = float(np.linalg.norm(b-a))
    centres = np.linspace(a, b, math.ceil(length/SAMPLE)+1)
    side = (b-a)[::-1] * [-1, 1] * (CLEARANCE/length)
    line = sh.LineString([a, b])
    profile = height(centres)
    sides = np.array([height(centres+side), height(centres-side)])
    if not np.isfinite(profile).all() or not np.isfinite(sides).all():
        return dict(reason="no_pair")
    clear = bool(inner.covers(line) and poly.boundary.distance(line) >= CLEARANCE-1e-7)
    return dict(profile_metrics(length, profile, sides, clear), xy=np.array([a,b]).tolist(),
                clear=clear, profile=profile.tolist(), sides=sides.tolist(), length=length)


def search(poly, height, access=None, *, fixed_base=False, diagnose=False):
    """Use 'pairs' for the full profile field. True keeps the Run 84 wire format."""
    pairs = [] if diagnose == "pairs" else None
    result = _search(poly, height, access, fixed_base=fixed_base, pairs=pairs)
    if diagnose:
        details = diagnose_line(poly, height, access, fixed_base, result)
        if pairs is not None:
            details["pairs"] = pairs
        return result, details
    return result


def _search(poly, height, access=None, *, fixed_base=False, pairs=None):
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
    first = None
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
        if pairs is not None:
            # Preserve gain/access order. Include every profiled pair, even
            # after the first fit, without changing which fit is returned.
            lines = sh.linestrings(np.stack([a, b], axis=1))
            clear = sh.covers(inner, lines) & (sh.distance(poly.boundary, lines) >= CLEARANCE-1e-7)
            for r, p in enumerate(batch):
                reason = first_limit(length[p], gain[p], avg[p], pitch[r], cross[r], clear[r])
                # Clearance precedes pitch and cross. A side sample can be
                # missing precisely because the corridor left the parcel.
                if clear[r] and not (np.isfinite(cross[r]).all() and np.isfinite(pitch[r]).all()):
                    reason = "no_pair"
                pairs.append((int(i[p]), a[r], b[r], reason))
            if first is not None:
                continue
        for r in np.flatnonzero(good):
            line = sh.LineString([a[r], b[r]])
            if not inner.covers(line) or poly.boundary.distance(line) < CLEARANCE-1e-7:
                continue
            p = batch[r]
            metrics = dict(tbar_len_m=round(float(length[p]), 2), tbar_gain_m=round(float(gain[p]), 2),
                           tbar_avg_deg=round(float(avg[p]), 2), tbar_max_deg=round(float(pitch[r].max()), 2),
                           tbar_cross_deg=round(float(cross[r].max()), 2),
                           tbar_access_m=None if access is None else round(float(distance[p]), 1))
            first = metrics, np.array([a[r], b[r]]), z[[i[p], j[p]]]
            if pairs is None:
                return first
            break
    return first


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
