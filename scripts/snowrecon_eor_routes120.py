"""Replay the best eligible endpoints with #701 capacity and #706 route diagnostics."""

import snowrecon_eor_native120 as native
from snowrecon_eor_native120 import *
import snowrecon_queue113 as q
from snowrecon_mtmeasure111 import terrain, loop


def evaluate(r):
    assert all(not read(D / "comparison.json")[j]["entity_trigger"] for j in r["lots"])
    with patch.object(native, "fetch", side_effect=AssertionError):
        z, t, p, mask = grid(r)
    assert hashlib.sha256(z[mask].tobytes()).hexdigest() == r["sha256"]
    g = transform(inv, p)
    job = n.row(r["id"], g)
    win = z, t, job, p, inv
    a, b = route_grid(z, t, 26911)
    pick = dict(r["stops"]["best"])
    for name, key in [("head", "start_cell"), ("bottom", "stop_cell")]:
        pick[name] = inv(*q.mt.rt.coords(b, pick[key], a.shape))
    sw = dict(best=pick, fit=r["fit"])
    with patch.object(loop, "smaller", return_value=(a, b)):
        v = terrain(win, sw)
        print(r["id"], v, flush=True)
        route = q.paths(win, sw)
    v["above_floor_m"] = pick["margin_m"]
    parts = sorted(sh.get_parts(p), key=lambda x: -x.area)
    part = next(
        j
        for j in parts
        if j.covers(sh.Point(*q.mt.rt.coords(b, pick["stop_cell"], a.shape)))
    )
    component = fit(
        transform(Transformer.from_crs(26911, 5070, always_xy=True).transform, part)
    )
    return dict(
        terrain=v,
        route=route,
        reason=q.reason(v, sw, route),
        parts_m2=[v.area for v in parts],
        stop_component_m2=part.area,
        component_fit=component,
        endpoint=pick,
    )


def run_routes():
    for r in read(D / "native.json"):
        if r["outcome"] != "further gates required":
            continue
        path = D / (r["id"] + ".json")
        if path.exists():
            continue
        result = evaluate(r)
        save(path, result)
        print(result["reason"], flush=True)


def all_stops(r):
    from scipy.sparse.csgraph import connected_components
    from snowrecon_sweep109 import base_angle, highest, rt

    with patch.object(native, "fetch", side_effect=AssertionError):
        raw, t, p, _ = grid(r)
    z, t = route_grid(raw, t, 26911)
    mask = geometry_mask([p], z.shape, t, invert=True)
    roads = n.roads(transform(inv, p), r["fit"]["lon"])
    a, d, length, grade = rt.links(z, mask, p, t)
    slope = base_angle(z)
    band = (slope >= 15) & (slope <= 25)
    ok = band.flat[a] & band.flat[d] & (abs(grade) >= 15) & (abs(grade) <= 25)
    high = np.where(grade[ok] > 0, d[ok], a[ok])
    low = np.where(grade[ok] > 0, a[ok], d[ok])
    start, _ = highest(z, high, low)
    ends = np.unique(low)
    top = start[ends]
    ends = ends[
        (z.flat[top] >= r["fit"]["floor_m"]) & (z.flat[top] - z.flat[ends] >= 150)
    ]
    ends = ends[sh.distance(sh.points(rt.coords(t, ends, z.shape)), roads) <= 1000]
    assert len(ends) == r["stops"]["above_within"]
    ok = abs(grade) <= 25
    graph = rt.csr_matrix((length[ok], (a[ok], d[ok])), shape=(z.size, z.size))
    _, labels = connected_components(graph, directed=False)
    out = []
    for label, count in Counter(map(int, labels[ends])).items():
        reach = mask & (labels.reshape(z.shape) == label)
        acc = us.above_floor((z, reach, slope, 9), r["fit"])
        days = us.capacity(acc["ski_ac_above_floor"], acc["vert_above_floor_m"])[
            "private_tracked"
        ]["days_without_refill"]
        out.append(dict(endpoints=count, days=days, **acc))
    return out


def capacity():
    results = {
        r["id"]: all_stops(r)
        for r in read(D / "native.json")
        if r["outcome"] == "further gates required"
    }
    print(results, flush=True)
    save(D / "capacity.json", results)


if __name__ == "__main__":
    run_routes()
    capacity()
