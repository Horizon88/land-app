from terrain128 import *
from snowrecon_mt121 import road


def overlay():
    raw = geos()
    agencies = {
        i: sh.from_wkb((m.W / ("agency" + i)).read_bytes())
        for i in ("32", "467", "1033", "1057")
    }
    county = [
        transform(edge.xy, sh.geometry.shape(r["geometry"]))
        for r in read(m.W / "rows")
        if r["public"]
    ]
    state = sh.from_wkb((m.W / "stateLots").read_bytes())
    masks = {
        "county": sh.STRtree(county),
        "pad": b.maps()["public"],
        "state": sh.STRtree(sh.get_parts(state)),
        "sma": sh.STRtree([g for p in agencies.values() for g in sh.get_parts(p)]),
    }
    checks = {}
    kept = {}
    for i, g in raw.items():
        box = g.envelope.buffer(10).envelope
        layers = {
            k: sh.union_all(
                [
                    sh.make_valid(v).intersection(box)
                    for v in tree.geometries[tree.query(box)]
                ]
            )
            for k, tree in masks.items()
        }
        p, c = permitted_footprint(g, layers)
        checks[i] = dict(
            layers=c, raw_m2=g.area, kept_m2=p.area, parts=len(sh.get_parts(p))
        )
        kept[i] = p.wkb_hex
    m.save("cuts", checks)
    (m.W / "kept").write_text(json.dumps(kept))


def screen():
    kept = {i: sh.from_wkb(v) for i, v in read(m.W / "kept").items()}
    groups = read(m.W / "groups")
    rings = load("neighbors")
    covered = {k for k, r in read(old.OUT / "prior.json").items() if r["native"]} | set(
        read("data/ut119/wy.json")
    )
    roots = {x["root"] for x in load("batch")}
    for v in load("ends").values():
        roots.update(v["lots"])
    graph = {i: set() for i in kept}
    for i in rings.keys() & kept.keys():
        for j, x in rings[i].items():
            if (
                j in kept
                and x["same"]
                and x["edge_m"] > 0
                and kept[i].boundary.intersection(kept[j].boundary).length > 0
            ):
                graph[i].add(j)
                graph[j].add(i)
    out = {}
    shapes = {}
    for ids in gate.same_owner(graph, groups, roots & kept.keys()):
        k = "+".join(ids)
        v = out[k] = dict(
            lots=ids, roots=sorted(roots.intersection(ids)), measured=False
        )
        if covered.intersection(ids):
            v["status"] = "covered"
            continue
        g = sh.union_all([kept[i] for i in ids])
        if g.geom_type != "Polygon" or g.is_empty:
            v.update(
                status="component review", areas_m2=[x.area for x in sh.get_parts(g)]
            )
            continue
        fit0 = fit(g)
        v.update(pre=fit0, status=gate.floor_status(fit0), road_proxy_m=road(g))
        if v["status"] == "qualified":
            shapes[k] = g.wkb_hex
    m.save("layouts", out)
    (m.W / "qualified").write_text(json.dumps(shapes))
    print(len(out), len(shapes), flush=True)


if __name__ == "__main__":
    overlay()
    screen()


def components():
    out = load("layouts")
    kept = {i: sh.from_wkb(v) for i, v in read(m.W / "kept").items()}
    shapes = read(m.W / "qualified")
    for k, v in list(out.items()):
        if v["status"] != "component review":
            continue
        for j, g in enumerate(sh.get_parts(sh.union_all([kept[i] for i in v["lots"]]))):
            key = k + "#" + str(j + 1)
            used = [i for i in v["lots"] if g.intersection(kept[i]).area > 1e-6]
            item = out[key] = dict(
                parent=k,
                lots=used,
                roots=sorted(set(used) & set(v["roots"])),
                area_m2=g.area,
                measured=False,
            )
            if not item["roots"] or set(used) != set(v["lots"]):
                item.update(
                    status="separate footprint",
                    reason="does not contain all layout lots",
                )
                continue
            assert g.geom_type == "Polygon"
            fit0 = fit(g)
            item.update(pre=fit0, status=gate.floor_status(fit0))
            if item["status"] == "qualified":
                shapes[key] = g.wkb_hex
    m.save("layouts", out)
    (m.W / "qualified").write_text(json.dumps(shapes))
