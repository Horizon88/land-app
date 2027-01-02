from blocks import *
from native import np, rio, a
from pyproj import Geod
from rasterio.features import geometry_mask


def run():
    grid = read(W / "grid")
    z = np.load(W / "wide.npy", mmap_mode="r")
    assert a.digest(z[:, :3462]) == old["native"]["sha256"]
    sw = t.prev.pinned()
    lots, pad = t.masks()
    ce = sh.union_all([pad[k] for k in ["nced", "PAD-US", "wy0", "wy2"]])
    u = Transformer.from_crs(5070, 32613, always_xy=True).transform
    out = []
    for key in ["A", "A+B", "A+N1", "A+B+N1"]:
        part = max(
            sh.get_parts(sh.union_all([lots[k] for k in key.split("+")])),
            key=lambda g: g.area,
        )
        geo = transform(t.c.edge.ll, part)
        if "N1" not in key:
            geo = sh.union_all([t.shapes()[k] for k in key.split("+")])
        assert geo.geom_type == "Polygon"
        f = t.q.scan.gate.site_fit(geo)
        assert f["n"] == 6 and f["floor_m"] == old["replays"][0]["fit"]["floor_m"]
        link = W / (grid["sha256"] + ".npy")
        if not link.exists():
            link.symlink_to(W / "wide.npy")
        with patch.object(t.q, "frame", return_value=grid):
            win = t.q.window(0, geo, sw)
        raw, tr, job, p, inv = win
        mask = geometry_mask([p], raw.shape, tr, invert=True)
        high = np.where(mask, raw, -np.inf).argmax()
        point = inv(
            *tr.__mul__(tuple(i + 0.5 for i in np.unravel_index(high, raw.shape)[::-1]))
        )
        print(key, point, raw.flat[high], flush=True)
        b = t.prev.sweep(sw, key, geo, f, {}, raw, tr)
        v = t.q.mt.terrain(win, b)
        routes = t.q.paths(win, b)
        print(v, routes["exposure"], flush=True)
        if len(out) < 2:
            ref = old["replays"][len(out)]
            assert (
                ref["terrain"] == v
                and ref["routes"]["exposure"] == routes["exposure"]
                and b["sha256"] == ref["sha256"]
            )
        project = t.prev.m.f.n.w.projector(job["lon"])[0]
        end = sh.Point(project(*b["best"]["bottom"]))
        roads = t.prev.m.f.n.roads(geo, job["lon"])
        gap = sh.shortest_line(end, roads)
        lines = {
            k: transform(project, sh.LineString(r["polyline"]))
            for k, r in routes.pop("paths").items()
        }
        lines["connection"] = gap
        if key == "A":
            save(W / "lines", {k: sh.geometry.mapping(g) for k, g in lines.items()})
        result = {
            k: dict(
                length_m=g.length,
                covered_m=g.intersection(transform(u, ce)).length,
                county_gap_m=g.distance(transform(u, pad["roads"])),
                in_A_m=g.intersection(transform(u, lots["A"])).length,
            )
            for k, g in lines.items()
        }
        # Upper bound for any route entirely outside mapped conservation interests.
        free = p.difference(transform(u, ce))
        free_mask = geometry_mask([free], raw.shape, tr, invert=True)
        outside_max = float(raw[free_mask].max())
        out.append(
            dict(
                layout=key,
                terrain=v,
                fit=f,
                start_m=b["best"]["start_m"],
                margin_m=b["best"]["start_m"] - f["floor_m"],
                sha256=b["sha256"],
                routes=routes,
                lines=result,
                high=dict(z=float(raw.flat[high]), point=point),
                outside_max_m=outside_max,
                stop_distance_to_free_m=end.distance(free),
                endpoints=b["endpoints"],
                above_within=b["above_within"],
            )
        )
        save(D / "native.json", out)


if __name__ == "__main__":
    run()
