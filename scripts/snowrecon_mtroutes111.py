"""Check clear routes and native D8 exposure on the closest single-miss footprints."""

from snowrecon_mtmeasure111 import (
    D,
    read,
    save,
    sh,
    transform,
    edge,
    rt,
    f,
    shapes,
    window,
    loop,
    sweep,
    np,
)
import snowrecon_exposure as ex


def verify(label, i):
    v = read(D / f"stop-{i}.json")
    parcels = shapes(label)
    shape = sh.union_all([parcels[k] for k in v["lots"]])
    job = f.n.row(str(i), transform(edge.ll, shape))
    raw, base, _, p, inv = window(label, i, job)
    project = f.n.w.projector(job["lon"])[0]
    z, t = loop.smaller(raw, base)
    mask = sweep.geometry_mask([p], z.shape, t, invert=True)
    slope = sweep.base_angle(z)
    run, steep = rt.terrain.steep_runs(z, mask & (slope > 35), 3)
    a = v["longest"]

    def index(pt):
        return int(np.ravel_multi_index(loop.rowcol(t, *project(*pt)), z.shape))

    tip, foot = index(a["head"]), index(a["bottom"])
    paths = loop.linework(z, t, p, inv, rt.links(z, mask & ~steep, p, t), tip, foot)
    assert paths["descent"]["vertical_m"] == a["drop_m"]
    assert all(f.n.clear(path, steep, t, p, project) for path in paths.values())
    line = transform(project, sh.LineString(paths["descent"]["polyline"]))
    private = sweep.geometry_mask([p], raw.shape, base, invert=True)
    exposure = ex.exposure(raw, base, private, line)
    print(i, exposure, flush=True)
    if i == 105:
        high = int(np.where(mask, z, -np.inf).argmax())
        ascent = rt.ascent(rt.links(z, mask & ~steep, p, t), z, foot, high, 25)
        summit = rt.describe(ascent, z, t, p, inv)
        if summit:
            assert f.n.clear(summit, steep, t, p, project)
        roads = f.n.roads(sh.geometry.shape(job["geometry"]), job["lon"])
        gap = sh.shortest_line(sh.Point(project(*a["bottom"])), roads)
        assert abs(gap.length - a["road_m"]) < 1e-5
        sections = {}
        for k in v["lots"]:
            parcel = transform(project, transform(edge.ll, parcels[k]))
            m = sweep.geometry_mask([parcel], z.shape, t, invert=True)
            sections[k] = dict(
                return_m=line.intersection(parcel).length,
                connector_m=gap.intersection(parcel).length,
                median_deg=float(np.median(slope[m])),
                gentle_pct=float(100 * (slope[m] < 15).mean()),
                peak=bool(m.flat[high]),
                cat_m=transform(project, sh.LineString(paths["cat"]["polyline"]))
                .intersection(parcel)
                .length,
            )
        print(sections, gap.difference(p).length, bool(summit))
        save(
            D / "site.json",
            dict(
                summit=summit,
                sections=sections,
                connector=list(transform(inv, gap).coords),
                outside_m=gap.difference(p).length,
            ),
        )
    save(D / f"route-{i}.json", dict(paths=paths, exposure=exposure, clear=True))


if __name__ == "__main__":
    for label, i in [("south", 2), ("east", 51), ("extra", 103), ("extra", 105)]:
        verify(label, i)
