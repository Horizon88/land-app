"""Reuse #805's alignment. Keep the N1 stop fixed when comparing road lots."""

from survey import *
import numpy as np
from rasterio.features import geometry_mask
from unittest.mock import patch
import snowrecon_exposure as ex
from scipy.sparse.csgraph import connected_components
import snowrecon_search_gate2 as gate
import snowrecon_us_gates as us

u = Transformer.from_crs(5070, 32613, always_xy=True).transform
inv = Transformer.from_crs(32613, 4326, always_xy=True).transform


def verdict(inputs, f, public, start, verified, native, clear):
    if not verified:
        return "ownership_unverified"
    if not native:
        return "pending_lidar"
    if gate.floor_status(f) != "qualified":
        return "no qualifying floor"
    if start < f["floor_m"]:
        return "start_below_floor"
    if inputs["road_m"] > 1000:
        return "road_reach_short"
    if not clear:
        return "route unresolved"
    return gate.decision(
        inputs,
        f,
        native_verified=True,
        lots=[public],
        cat_clear=True,
        descent_clear=True,
        land="unresolved",
        discretion_with_steep_review=True,
    )


def paths(sw, raw, base, p, avoid=None):
    z, tr = t.q.mt.loop.smaller(raw, base)
    mask = geometry_mask([p], z.shape, tr, invert=True)
    if avoid is not None:
        mask &= ~geometry_mask([avoid], z.shape, tr, invert=True, all_touched=True)
    angle = sw.base_angle(z)
    edges = sw.rt.links(z, mask, p, tr)
    a, b, _, g = edges
    band = (angle >= 15) & (angle <= 25)
    use = band.flat[a] & band.flat[b] & (abs(g) >= 15) & (abs(g) <= 25)
    high = np.where(g[use] > 0, b[use], a[use])
    low = np.where(g[use] > 0, a[use], b[use])
    top, _ = sw.highest(z, high, low)
    ends = np.unique(low)
    drops = z.flat[top[ends]] - z.flat[ends]
    foot = int(ends[drops.argmax()])
    tip = int(top[foot])
    return z, tr, mask, angle, edges, tip, foot


def window(sw, part):
    assert part.geom_type == "Polygon"
    geo = transform(t.c.edge.ll, part)
    with patch.object(t.q, "frame", return_value=read(W / "grid")):
        raw, base, job, p, _ = t.q.window(0, geo, sw)
    return raw, base, p, t.prev.m.f.n.roads(geo, job["lon"])


def road(sw, kept):
    candidates = [
        r
        for r in read(W / "block")["contacts"]
        if r["anchor"] in ("A", "N1")
        and r["same"]
        and r["edge_m"] > 0
        and r["lot"] not in ["A", "N1"]
    ]
    assert {r["lot"] for r in candidates} == {"B", "N2"}

    def connected(keys):
        parts = sh.get_parts(sh.union_all([kept[k] for k in keys]))
        (part,) = [v for v in parts if v.covers(kept["A"].representative_point())]
        assert all(part.intersection(kept[k]).area > 1 for k in keys)
        return part

    core = connected(["A", "N1"])
    raw, base, p, roads = window(sw, core)
    z, tr, mask, angle, edges, tip, foot = paths(sw, raw, base, p)
    end = sh.Point(sw.rt.coords(tr, foot, z.shape))
    line = sh.shortest_line(end, roads)
    assert (
        z.flat[tip] - z.flat[foot] == 234.4580078125
        and abs(line.length - 1594.9275455761813) < 1e-6
    )
    rows = []
    for add in [[], ["B"], ["N2"], ["B", "N2"]]:
        keys = ["A", "N1"] + add
        part = connected(keys)
        f = fit(part)
        f["floor_m"] = f.pop("floor")
        valid = gate.floor_status(f) == "qualified"
        layout = transform(u, part)
        geo_lon = transform(t.c.edge.ll, part).centroid.x
        gap = sh.shortest_line(
            end, t.prev.m.f.n.roads(transform(t.c.edge.ll, part), geo_lon)
        )
        r = dict(
            layout="+".join(keys),
            fit=f,
            before_m=line.length,
            after_m=gap.length,
            off_site_m=gap.difference(layout).length,
            added_on_gap_m=gap.intersection(
                layout.difference(transform(u, core))
            ).length,
        )
        if valid:
            r["source"] = "689 stop replay"
            if add:
                raw2, tr2, p2, _ = window(sw, part)
                z2, tr2, _, _, _, i, j = paths(sw, raw2, tr2, p2)
                assert (
                    z2.flat[i] - z2.flat[j] == 234.4580078125
                    and end.distance(sh.Point(sw.rt.coords(tr2, j, z2.shape))) < 1e-6
                )
            r["outcome"] = (
                "road_reach_short" if gap.length > 1000 else "road_reach_cleared"
            )
        else:
            r["outcome"] = "no qualifying floor, geometry only"
        rows.append(r)
    assert all(r["added_on_gap_m"] == 0 and r["after_m"] == r["before_m"] for r in rows)
    save(
        E / "road.json",
        dict(edges=candidates, layouts=rows, outcome="no_road_lot_available"),
    )


def b_site(sw, kept, pad, details):
    layers = {k: transform(u, pad[k]) for k in ["PAD-US", "nced", "wy0", "wy2"]}
    ce = sh.union_all(list(layers.values()))
    raw, base, whole, roads = window(sw, kept["B"])
    pieces = list(sh.get_parts(whole.difference(ce)))
    (p,) = pieces
    f = fit(kept["B"])
    f["floor_m"] = f.pop("floor")
    free_fit = gate.site_fit(transform(inv, p))
    assert free_fit["floor_m"] == f["floor_m"] and free_fit["status"] == "qualified"
    z, tr, mask, angle, edges, tip, foot = paths(sw, raw, base, p, ce)
    run, sust = sw.rt.terrain.steep_runs(z, mask & (angle > 35), 3)
    drop = float(z.flat[tip] - z.flat[foot])
    assert drop == 147.265380859375
    tracks = t.q.mt.loop.linework(
        z, tr, p, inv, sw.rt.links(z, mask & ~sust, p, tr), tip, foot
    )
    xy = Transformer.from_crs(4326, 32613, always_xy=True).transform
    lines = {
        k: transform(xy, sh.LineString(v["polyline"])) for k, v in tracks.items() if v
    }
    line = lines["descent"]
    lines["connection"] = sh.shortest_line(
        sh.Point(sw.rt.coords(tr, foot, z.shape)), roads
    )
    assert abs(lines["connection"].length - 437.9801862556429) < 1e-6
    save(W / "lines", {k: sh.geometry.mapping(v) for k, v in lines.items()})
    a, b, L, g = edges
    good = abs(g) <= 25
    graph = sw.rt.csr_matrix((L[good], (a[good], b[good])), shape=(z.size, z.size))
    _, labels = connected_components(graph, directed=False)
    reach = mask & (labels.reshape(z.shape) == labels[foot])
    above = us.above_floor((z, reach, angle, 9), f)
    start = float(z.flat[tip])
    clear = all(tracks.values()) and all(
        p.covers(v) and v.disjoint(ce) for v in lines.values()
    )
    inputs = dict(
        **above,
        models=us.capacity(above["ski_ac_above_floor"], above["vert_above_floor_m"]),
        steep_sustained=bool(sust.any()),
        transport=bool(tracks["cat"]),
        road_m=lines["connection"].length,
        return_15_25_m=drop,
        drop=float(z[mask].max() - z[mask].min())
    )
    result = verdict(
        inputs,
        f,
        details,
        start,
        read(W / "block")["county_same"] and read(W / "block")["state_same"],
        True,
        clear,
    )
    exposure = ex.exposure(
        raw, base, geometry_mask([p], raw.shape, base, invert=True), line
    )
    summary = dict(
        fit=f,
        free_component_fit=free_fit,
        parts_m2=[v.area for v in pieces],
        inputs=inputs,
        evaluation=us.evaluate(inputs),
        result=result,
        clear=clear,
        start_m=start,
        margin_m=start - f["floor_m"],
        steep_pct=float((angle[mask] > 35).mean() * 100),
        sustained_m=float(run),
        exposure=exposure,
        lines={
            k: dict(
                length_m=v.length,
                off_B_m=v.difference(whole).length,
                overlap_m={n: v.intersection(h).length for n, h in layers.items()},
                max_grade_deg=tracks[k]["max_deg"] if k in tracks else None,
                polyline=list(transform(inv, v).coords),
            )
            for k, v in lines.items()
        },
    )
    save(E / "b.json", summary)
    print(inputs, result, clear)


def run():
    sw = t.prev.pinned()
    grid = read(W / "grid")
    assert grid == read(prior / "grid.json")
    link = W / (grid["sha256"] + ".npy")
    if not link.exists():
        link.symlink_to(W / "wide.npy")
    lots, pad = t.masks()
    parts = {
        k: permitted_footprint(g, {j: pad[j] for j in ["fee", "sma"]})
        for k, g in lots.items()
    }
    kept = {k: v[0] for k, v in parts.items()}
    if not (E / "road.json").exists():
        road(sw, kept)
    b_site(sw, kept, pad, parts["B"][1])


if __name__ == "__main__":
    run()
