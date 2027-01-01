"""Road access is proximity only. Report an exact distance within the queried halo."""

from layouts import *


def run():
    items = []
    out = {}
    for path in sorted(W.glob("*.layouts")):
        c = path.stem
        d = read(path)
        ids = set(map(int, d["records"]))
        polys = {i: g for i, g in rows(c) if i in ids}
        bounds = sh.union_all(list(polys.values())).envelope.buffer(5000)
        box = transform(ll, bounds).bounds
        lines = []
        for code, g in measure.county().items():
            if not bounds.intersects(transform(xy, transform(measure.inv, g))):
                continue
            with fiona.open("zip://" + str(measure.roadfile(code).resolve())) as src:
                lines.extend(
                    transform(xy, sh.geometry.shape(v.geometry))
                    for v in src.filter(bbox=box)
                    if v.properties["MTFCC"] in ("S1100", "S1200", "S1400")
                )
        tree = sh.STRtree(lines)
        for j, s in enumerate(d["sites"]):
            key = c + str(j)
            p = sh.union_all([polys[i] for i in s["parts"]])
            gap = p.distance(tree.geometries[tree.nearest(p)])
            out[key] = dict(road_m=gap if gap <= 5000 else None)
            items.append([key, None, None, sh.geometry.mapping(transform(ll, p))])
        print(c, len(items), flush=True)
    travel_data = access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", items)]
    )
    for k in out:
        out[k]["travel"] = travel(travel_data, k)
    write(W / "reach", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
