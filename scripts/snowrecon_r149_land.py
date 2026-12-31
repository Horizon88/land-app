"""Offline land overlays for the selected footprints, neighbours and access crossings."""

import snowrecon_r149 as survey
from snowrecon_r149 import *
import snowrecon_r144 as old
from shapely.ops import nearest_points


def layers(mask):
    f = T / "land149"
    if f.exists():
        return pickle.loads(f.read_bytes())
    A = few.b.japan.CACHE
    out = {}
    for name in (
        "hoan",
        "kokuyu",
        "private_plan",
        "agriculture",
        "farmland",
        "A45",
        "A30a5",
        "A3325",
    ):
        if name in ("hoan", "kokuyu", "private_plan"):
            polys = source.load_kind(
                A / "A13-15_01_GML.zip", name, mask, simplify=False, windowed=True
            )
        elif name in ("agriculture", "farmland"):
            polys = source.layer(
                A / "A12-15_01_GML.zip",
                mask,
                "05.shp" if name == "agriculture" else "06.shp",
            )
        else:
            polys = source.layer(
                source.D / ("A45shp.zip" if name == "A45" else name + ".zip"),
                mask,
                code="SectionofUnit" if name == "A45" else None,
            )
        out[name] = project(
            sh.union_all([p.intersection(mask) for p in polys if p.intersects(mask)])
        )
        print(name, out[name].area, flush=True)
    f.write_bytes(pickle.dumps(out))
    return out


def region():
    a, groups, _ = universe()
    return geo(
        project(sh.union_all([survey.pp[k] for k in set(sum(groups.values(), ()))]))
        .envelope.buffer(3200)
        .envelope
    )


if __name__ == "__main__":
    init()
    mask = region()
    with patch.object(old, "area", lambda _: mask):
        old.osm("01409")
    layers(mask)


def audit():
    from snowrecon_r149_a4 import paths, loader
    import csv

    init()
    lidar.load = loader
    d = read(T / "selected")
    mask = region()
    zones = layers(mask)
    with patch.object(old, "area", lambda _: mask):
        ways = old.osm("01409")
    ski = [(name, project(g)) for name, g in old.resorts()]
    roads = sh.union_all([project(g) for _, t, _, g, _ in ways if t["highway"]])
    water = sh.union_all([project(g) for _, t, _, g, _ in ways if t["waterway"]])
    public = sh.union_all(
        [
            g
            for k, j, prop, g in features(read(inp.R147)["roads"])
            if few.b.scan.public_rdcl(prop)
        ]
    )
    buildings = [
        project(sh.make_valid(sh.Polygon(g)))
        for _, t, _, g, _ in ways
        if t["building"] not in (None, "no") and g.is_closed and len(g.coords) > 3
    ]
    structures = sh.union_all(buildings)
    selected = set(d["lots"])
    ids = list(survey.pp)
    parts = project(np.array(list(survey.pp.values())))
    tree = sh.STRtree(parts)
    local = dict(zip(ids, parts))
    site = sh.union_all([local[k] for k in selected])

    def nearby(g, distance):
        return {ids[i] for i in tree.query(g, predicate="dwithin", distance=distance)}

    def contact(g, p):
        gap = g.distance(p)
        ray = sh.shortest_line(g, p)
        strip = (
            "touching"
            if not gap
            else (
                "likely road"
                if roads.intersects(ray)
                else "likely waterway" if water.intersects(ray) else "unknown"
            )
        )
        return dict(
            gap=gap,
            edge=g.boundary.intersection(p.boundary).length,
            overlap=g.intersection(p).area,
            strip=strip,
        )

    universe = set(i for x in d["configurations"].values() for i in x["group"])
    ring = {
        k: {i: contact(local[k], local[i]) for i in sorted(nearby(local[k], 5) - {k})}
        for k in sorted(universe)
    }
    neighbours = {
        i: contact(site, local[i]) for i in sorted(nearby(site, 5) - selected)
    }
    keys = universe.union(*(set(group) for group in ring.values()))
    crossed = {}
    roles = collections.defaultdict(set)
    for label, x in d["choices"].items():
        group = paths(x)
        crossed[label] = {}
        for name, l in group.items():
            hit = nearby(l, 0)
            for i in hit:
                roles[i].add(label + " " + name)
            if name not in ("approach", "road"):
                continue
            keys.update(hit)
            cover = sh.union_all([local[i] for i in sorted(hit)])
            crossed[label][name] = dict(
                length=l.length,
                unmapped=l.difference(cover).length,
                parcels={i: l.intersection(local[i]).length for i in sorted(hit)},
            )
        x["hazards"] = {
            n: {
                k: (bool(z.intersects(l)) if n == "base" else l.intersection(z).length)
                for k, z in zones.items()
                if k in ("A30a5", "A3325")
            }
            for n, l in group.items()
        }
    info = {}
    assert not any(t == "赤井川村" for _, t in few.b.japan.LISTED)
    for i in sorted(keys):
        p = local[i]
        assert project(mask).covers(p)
        g = survey.pp[i]
        raw0 = lidar.surface(g)
        z, tf, inside = lidar.resample(g, *raw0[:2], 3)
        v = z[inside & np.isfinite(z)]
        clips = {k: p.intersection(h) for k, h in zones.items()}
        areas = {k: v.area for k, v in clips.items()}
        areas.update(
            building=p.intersection(structures).area,
            resort=sum(p.intersection(h).area for _, h in ski),
        )
        blocks = [
            k for k in ("hoan", "kokuyu", "A45", "building", "resort") if areas[k] > 0
        ]
        width = float(
            np.linalg.norm(
                np.diff(sh.get_coordinates(sh.oriented_envelope(p)), axis=0), axis=1
            ).min()
        )
        if not v.size and raw0[2]:
            a, _, _, _, _, inside0, _ = lidar.surface(g, masks=True)
            v = a[inside0 & np.isfinite(a)]
        from snowrecon_sweetgrass import overlap

        slivers = {
            k: dict(
                pct=100 * areas[k] / p.area,
                depth=max((x["max_depth_m"] for x in overlap(p, zones[k])), default=0),
            )
            for k in ("hoan", "kokuyu", "A45")
            if areas[k] > 0
        }
        info[i] = dict(
            slivers=slivers,
            area=p.area,
            geometry=sh.geometry.mapping(g),
            width=width,
            band=[float(v.min()), float(v.max())] if v.size else None,
            coverage=raw0[2],
            surface=raw0[4],
            kind="blocked" if blocks else "clearable",
            blocks=blocks,
            m2=areas,
            roadGap=p.distance(roads),
            publicGap=p.distance(public),
            frontage=p.boundary.intersection(roads).length,
            ski=min((p.distance(h), n) for n, h in ski),
            roles=sorted(roles[i]) or ["neighbour"],
            strip=(
                (
                    "likely road"
                    if p.intersects(roads)
                    else "likely waterway" if p.intersects(water) else "unknown"
                )
                if width <= 5
                else None
            ),
        )
    print(
        len(keys),
        len(neighbours),
        [(i[:8], info[i]["blocks"], info[i]["band"]) for i in selected],
        flush=True,
    )
    assert all(info[i]["kind"] == "clearable" for i in selected)

    def density(p):
        return dict(
            count=sum(g.intersects(p) for g in buildings),
            area=p.area,
            built=p.intersection(structures).area,
            pct=100 * p.intersection(structures).area / p.area,
        )

    subdivisions = []
    for w, t, _, g, _ in ways:
        if t["residential"] or t["landuse"] in ("residential", "construction"):
            shape = project(
                sh.make_valid(sh.Polygon(g)) if g.is_closed and len(g.coords) > 3 else g
            )
            if site.distance(shape) <= 500:
                subdivisions.append(
                    [w, site.distance(shape), site.intersection(shape).area]
                )
    resort = dict(
        site=density(site),
        ring=density(site.buffer(500).difference(site)),
        subdivisions=subdivisions,
        areas=sorted(
            (site.distance(g), name, site.intersection(g).area)
            for name, g in ski
            if site.distance(g) <= 15000
        ),
        **{
            tag: sum(
                site.intersection(project(g)).length for _, t, _, g, _ in ways if t[tag]
            )
            for tag in ["aerialway", "piste:type"]
        }
    )
    refs = {
        few.c.digest(g): v for g, v in pickle.loads((T / "whole-01409").read_bytes())
    }
    plan = Path.home() / ".cache/snowrecon/r149/private"
    plan.mkdir(exist_ok=True, parents=True, mode=0o700)
    counts = {}
    for k, v in crossed.items():
        todo = selected | {
            i for part in v.values() for i, m in part["parcels"].items() if m > 0
        }
        entries = sorted({(refs[i]["所在"], refs[i]["地番"]) for i in todo})
        counts[k] = dict(
            lots=len(selected),
            mapped=len(todo),
            lookups=len(entries),
            yen=len(entries) * 330,
        )
        with (plan / (k + "-r149_plan.csv")).open("w") as f:
            csv.writer(f).writerows(entries)
    for x in d["ways"].values():
        l = project(sh.LineString(x["line"]))
        x["crossings"] = {
            i: l.intersection(local[i]).length for i in sorted(nearby(l, 0))
        }
    other = read(inp.HOK_B71_CENSUS)["lots"]
    assert not [i for i in keys & other.keys() if not other[i]["stop"]]
    assert universe <= read("scripts/snowrecon_hok_b71_exclusions.json")["lots"].keys()
    dump(
        T / "audit",
        dict(
            **d,
            counts=counts,
            parcels=info,
            ring=ring,
            neighbours=neighbours,
            crossed=crossed,
            resort=resort,
            area=site.area,
            overlap=0
        ),
    )


if __name__ == "__main__":
    audit()
