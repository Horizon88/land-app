"""Diagnostic exclusion only. Keep the original fit and full terrain results."""

from replay import *


def examine():
    sw = t.prev.pinned()
    lots, pad = t.masks()
    u = Transformer.from_crs(5070, 32613, always_xy=True).transform
    ce = transform(u, sh.union_all([pad[k] for k in ["nced", "PAD-US", "wy0", "wy2"]]))
    county = transform(u, pad["roads"])
    out = {}
    for key in ["A", "A+B", "A+N1", "A+B+N1"]:
        part = max(
            sh.get_parts(sh.union_all([lots[k] for k in key.split("+")])),
            key=lambda g: g.area,
        )
        geo = transform(t.c.edge.ll, part)
        with patch.object(t.q, "frame", return_value=read(W / "grid")):
            raw, tr, job, p, inv = t.q.window(0, geo, sw)
        z, tr = t.q.mt.loop.smaller(raw, tr)
        mask = geometry_mask([p], z.shape, tr, invert=True)
        angle = sw.base_angle(z)
        ok = (angle >= 15) & (angle <= 25) & mask
        a, b, _, g = sw.rt.links(z, mask, p, tr)
        keep = ok.flat[a] & ok.flat[b] & (abs(g) >= 15) & (abs(g) <= 25)
        high = np.where(g[keep] > 0, b[keep], a[keep])
        low = np.where(g[keep] > 0, a[keep], b[keep])
        floor = old["replays"][0]["fit"]["floor_m"]
        roads = t.prev.m.f.n.roads(geo, job["lon"])

        def trace(high, low):
            top, parents = sw.highest(z, high, low)
            ends = np.unique(low)
            start = top[ends]
            drop = z.flat[start] - z.flat[ends]
            valid = z.flat[start] >= floor
            pts = sh.points(sw.rt.coords(tr, ends[valid & (drop >= 145)], z.shape))
            records = []
            for j in np.flatnonzero(valid & (drop >= 145)):
                point = sh.Point(sw.rt.coords(tr, ends[j], z.shape))
                gap = sh.shortest_line(point, roads)
                detail = {}
                if len(pts) <= 4:
                    path = sw.rt.follow(parents, ends[j])[::-1]
                    line = sh.LineString(sw.rt.coords(tr, np.array(path), z.shape))
                    detail = dict(
                        on_B_m=line.intersection(transform(u, lots["B"])).length,
                        on_A_m=line.intersection(transform(u, lots["A"])).length,
                        covered_m=line.intersection(ce).length,
                        length_m=line.length,
                        max_deg=float(angle.flat[path].max()),
                        gap_on_B_m=gap.intersection(transform(u, lots["B"])).length,
                    )
                records.append(
                    dict(
                        **detail,
                        drop_m=float(drop[j]),
                        start_m=float(z.flat[start[j]]),
                        margin_m=float(z.flat[start[j]] - floor),
                        road_m=gap.length,
                        county_m=point.distance(county),
                        gap_covered_m=gap.intersection(ce).length,
                        gap_off_site_m=gap.difference(p).length
                    )
                )
            records.sort(key=lambda r: -r["drop_m"])
            return dict(
                best=records[:1],
                closest=sorted(records, key=lambda r: r["road_m"])[:1],
                alternatives=records if len(records) <= 4 else [],
                max_return_m=float(drop[valid].max()),
                ends_145=len(pts),
                county_min_m=(
                    float(sh.distance(pts, county).min()) if len(pts) else None
                ),
                stops_outside=int((~sh.intersects(pts, ce)).sum()),
            )

        outside = ~geometry_mask([ce], z.shape, tr, invert=True, all_touched=True)
        use = outside.flat[high] & outside.flat[low]
        out[key] = dict(full=trace(high, low), outside=trace(high[use], low[use]))
        print(key, out[key], flush=True)
    save(D / "avoidance.json", out)


if __name__ == "__main__":
    examine()
