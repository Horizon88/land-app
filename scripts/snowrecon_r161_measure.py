"""Hold replay on proven corridor bases. Never fill missing terrain."""

from snowrecon_r161_corridor import *
from snowrecon_r160_fit import lift, point


def ceiling(g):
    v = bounds(g)
    if "lo" not in v and v.get("coverage") == 1 and v["void"] == 0:
        # Every in-lot native sample exists. Retain the halo void count and
        # include every observed halo pixel. No interpolation across holes.
        from rasterio.features import geometry_mask

        raw, tf, *_ = m.lidar.surface(geo(g))
        halo = geometry_mask(
            [m.core.to_metres(geo(g.buffer(18)), 3857)],
            raw.shape,
            tf,
            invert=True,
            all_touched=True,
        )
        valid = raw[halo & np.isfinite(raw)]
        v.update(lo=float(valid.min()), hi=float(valid.max()), completeInside=True)
    return v


def measure_cases():
    d, s, c, gs, codes = setup()
    census = read("docs/snowrecon_r161_census.json")
    tree, refs = load("network161")
    shapes = load("shapes161")
    queue = set(read(T / "growthKeys"))
    cases = census["cases"]
    for x in cases:
        if x["status"] != "inside":
            continue
        z = shapes[tuple(x["members"])]
        queue.update(k for k in keys(geo(z)) if k not in files)
    assert len(queue) <= 1200
    print("DEM", len(queue), flush=True)
    write(T / "terrain161", sorted(queue))
    acquire(sorted(queue - set(read(T / "growthKeys"))))
    for k in queue:
        files[k] = D / (k.replace("/", "-") + ".png")
    cache = {}
    meshes = {}
    used = set(queue)
    for i, x in enumerate(cases):
        if x["status"] != "inside":
            continue
        z = shapes[tuple(x["members"])]
        pts = sh.points(lift.lattice(z.buffer(-10)))
        near = tree.nearest(pts)
        ds = sh.distance(pts, tree.geometries[near])
        candidates = np.flatnonzero(ds <= 1000)
        if not len(candidates):
            x.update(status="no corridor lattice", bases=0)
            if len(ds):
                x.update(nearest=float(ds.min()), margin=float(ds.min() - 1000))
            continue
        x["bases"] = len(candidates)
        j = int(ds.argmin())
        x["base"] = point(pts[j])
        x["baseRoad"] = float(ds[j])
        x["cells"] = dict(
            collections.Counter(
                m.opp.snow.mesh_code(*point(pts[j])[::-1]) for j in candidates
            )
        )
        meshes.update(x["cells"])
        for k in x["members"]:
            if k not in cache:
                g = local(gs[k])
                used.update(keys(geo(g)))
                cache[k] = ceiling(g)
        parts = [cache[k] for k in x["members"]]
        if any("lo" not in v for v in parts):
            x.update(status="unresolved (no DEM1A)")
            continue
        x["bound"] = max(v["hi"] for v in parts) - min(v["lo"] for v in parts)
        if x["bound"] < 145:
            x.update(status="native relief ceiling", margin=145 - x["bound"])
            continue
        used.update(keys(geo(z)))
        y = test(z, x, tree, refs)
        x.update(status=y["status"], trial=y)
    estimates = m.depths(set(meshes))
    for x in cases:
        if "cells" not in x:
            continue
        x["depths"] = {k: estimates["G02-12"].get(k) for k in x["cells"]}
        x["snowPassBases"] = sum(
            n for k, n in x["cells"].items() if (x["depths"][k] or 0) >= 159.41
        )
    print(collections.Counter(x["status"] for x in cases), flush=True)
    write(
        T / "measured161",
        dict(
            rows=cases,
            samples=cache,
            newDEM=sorted(queue),
            pins={k: sha(files[k].read_bytes()) for k in sorted(used) if k in files},
        ),
    )


if __name__ == "__main__":
    measure_cases()


def block_bounds():
    # Areas above the lot cap are never trial sites. Bound the whole area
    # before deciding whether its subsets can remain unresolved.
    d, s, c, gs, codes = setup()
    census = read("docs/snowrecon_r161_census.json")
    for k in census["newRoad"] + read(T / "terrain161"):
        files[k] = D / (k.replace("/", "-") + (".png" if k.startswith("17/") else ""))
    pending = {}
    pins = set()
    banned = excluded()
    for name, source in census["blocks"].items():
        if name.startswith("H"):
            ids = [c["ids"][j] for j in c["members"][name]]
            prior = d["samples"][name]
        else:
            row = s["outcomes"][name]
            ids = row["members"]
            prior = row.get("terrain", {})
        assert set(ids).isdisjoint(banned)
        z = local(sh.union_all([gs[j] for j in ids]))
        pending[name] = dict(
            count=len(ids), area=z.area, reason=source["reason"], prior=prior
        )
        save("region" + name.replace("/", "-"), z)
        pins.update(roadkeys(z))
    road = set(files) & pins
    tree, refs = network(road, files)
    for name, item in pending.items():
        z = load("region" + name.replace("/", "-"))
        b = z.buffer(-10)
        unseen = [
            k for k in roadkeys(z) if k not in files and b.distance(box(k)) <= 1000
        ]
        near = tree.nearest(b)
        item.update(
            unproven=unseen,
            observed=b.distance(tree.geometries[near]),
            tile=refs[near][0],
        )
        v = item["prior"]
        if name.startswith("H") and v.get("coverage") == 1:
            pins.update(keys(geo(z)))
            v = item["native"] = ceiling(z)
        if "lo" in v:
            item.update(bound=v["hi"] - v["lo"], margin=145 - (v["hi"] - v["lo"]))
        if item.get("margin", 0) > 0:
            item["status"] = "native relief ceiling"
        elif not unseen and item["observed"] > 1000:
            item.update(
                status="outside corridor",
                lowerMargin=min(
                    [1005, item["observed"]]
                    + [b.distance(box(k)) for k in roadkeys(z) if k not in files]
                )
                - 1000,
            )
        else:
            item["status"] = "unresolved · block over five lots"
    print(collections.Counter(x["status"] for x in pending.values()), flush=True)
    write(
        T / "blocks161",
        dict(
            blocks=pending,
            pins={k: sha(files[k].read_bytes()) for k in sorted(pins) if k in files},
        ),
    )
