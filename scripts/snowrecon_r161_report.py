"""Reconcile each parent once and replay the frontier against native samples."""

from snowrecon_r161_measure import *
from snowrecon_r151_report import travel
from snowrecon_r160_report import view, map_coordinates


def report():
    d, s, c, gs, codes = setup()
    a = read(T / "trials161")
    b = read(T / "measured161")
    cc = read("docs/snowrecon_r161_census.json")
    for k in cc["newRoad"] + b["newDEM"]:
        files[k] = D / (k.replace("/", "-") + (".png" if k.startswith("17/") else ""))
    outcomes = {k: i for i, x in enumerate(b["rows"]) for k in x["origins"]}
    groups = {}
    proven = set()
    for i, x in enumerate(a["rows"]):
        ref = "growth/" + str(i)
        if ref in outcomes:
            x["resolution"] = outcomes[ref]
            x["priorStatus"] = x["status"]
            x["status"] = b["rows"][x["resolution"]]["status"]
            continue
        if x.get("bound") is not None:
            groups[ref] = x
    for i, x in enumerate(b["rows"]):
        if "bound" in x:
            groups["hold/" + str(i)] = x
    shapes = {k: sh.union_all([gs[j] for j in x["members"]]) for k, x in groups.items()}
    road = set(k for z in shapes.values() for k in roadkeys(local(z)) if k in files)
    tree, refs = network(road, files)
    trials = {}
    for k, x in groups.items():
        z = local(shapes[k])
        y = x.get("trial") or test(z, x, tree, refs)
        if "actual" in y:
            trials[k] = y
    order = sorted(
        trials,
        key=lambda k: (
            trials[k]["margin"] / (trials[k]["limit"] or 30),
            trials[k]["road"],
            k,
        ),
    )
    print("best", [(k, trials[k]["actual"]) for k in order[:5]], flush=True)
    picks = order[:20] + [
        next(k for k in order if "line" in trials[k] and k not in order[:20])
    ]
    cards = []
    points = []
    towns = read(inp.R159)["towns"]
    pins = set(road)
    for k, x in groups.items():
        for j in x["members"]:
            pins.update(keys(geo(local(gs[j]))))
        if "trial" in x:
            pins.update(keys(geo(local(shapes[k]))))
    for i, k in enumerate(picks):
        x = groups[k]
        r = trials[k]
        base = r["point"]
        geom = shapes[k]
        z = local(geom)
        if i < 10:
            parts = [ceiling(local(gs[j])) for j in x["members"]]
            bound = max(t["hi"] for t in parts) - min(t["lo"] for t in parts)
            check = test(z, dict(bound=bound), tree, refs)
            assert (
                check["status"] == r["status"]
                and abs(check["actual"] - r["actual"]) < 1e-6
                and abs(check["road"] - r["road"]) < 1e-6
            )
        lines = tree.geometries[tree.query(z, predicate="dwithin", distance=1000)]
        clip = z.intersection(sh.union_all(sh.buffer(lines, 1000, quad_segs=128)))
        home = m.belt.distances(geom)
        raw, tf, *_ = m.lidar.surface(geo(z))
        pins.update(keys(geo(z)))
        u, v = ~tf * m.core.transformer(4326, 3857)(*base)
        elevation = float(map_coordinates(raw, [[v - 0.5], [u - 0.5]], order=1)[0])
        points.append(dict(base=list(local(sh.Point(base)).coords[0]), z=elevation))
        parent = a["origins"][x["parents"][0]] if "parents" in x else []
        cards.append(
            dict(
                key=k,
                id=m.r.gid(geom),
                count=len(x["members"]),
                members=x["members"],
                point=base,
                town=towns[codes[x["members"][0]]]["name"],
                band=int(min(home.values()) // 10) * 10,
                area=z.area,
                geometry=sh.geometry.mapping(geom),
                parent=(
                    sh.geometry.mapping(sh.union_all([gs[t] for t in parent]))
                    if parent
                    else None
                ),
                corridor=sh.geometry.mapping(geo(clip)),
            )
        )
    assert len(set(x["id"] for x in cards)) == len(cards)
    travel(cards, [])
    write(T / "triples", points)
    view.views()
    estimates = m.depths({m.opp.snow.mesh_code(*x["point"][::-1]) for x in cards})
    for x, t in zip(cards, read(T / "ranked")):
        x["snow"] = m.snow(x["point"], t["z"], "Shiribeshi", estimates)
        x["view"] = t["view"]
    b["pins"].update(
        {k: sha(files[k].read_bytes()) for k in sorted(pins) if k in files}
    )
    b.update(
        growth=a,
        cards=cards,
        trials={k: trials[k] for k in picks},
        order=order,
        replay=picks[:10],
        disk=(T / "disk").read_text().splitlines(),
    )
    write(T / "report161", b)


if __name__ == "__main__":
    report()


def publish():
    d, s, c, gs, codes = setup()
    out = read(T / "report161")
    census = read("docs/snowrecon_r161_census.json")
    tree, refs = load("network161")
    atlas = {}
    plots = collections.defaultdict(set)
    measured = set()
    for x in out["rows"]:
        if "bases" not in x:
            continue
        for k in x["members"]:
            band = 10 * int(min(m.belt.distances(gs[k]).values()) // 10)
            plots[codes[k] + "/" + str(band)].add(k)
            if "bound" in x:
                measured.add(k)
    cells = {}
    for k in set.union(*plots.values()):
        w, south, e, n = gs[k].bounds
        for i in range(int((w - 100) * 80), int((e - 100) * 80) + 1):
            for j in range(int(south * 120), int(n * 120) + 1):
                code = m.opp.snow.mesh_code((j + 0.5) / 120, 100 + (i + 0.5) / 80)
                cells[code] = sh.box(
                    100 + i / 80, j / 120, 100 + (i + 1) / 80, (j + 1) / 120
                )
    depths = m.depths(set(cells))["G02-12"]
    snow = sh.union_all([v for k, v in cells.items() if (depths.get(k) or 0) >= 159.41])
    towns = read(inp.R159)["towns"]
    for tag, ids in plots.items():

        def area(group):
            if not group:
                return 0
            z = local(sh.union_all([gs[k] for k in group]).intersection(snow))
            seg = tree.geometries[tree.query(z, predicate="dwithin", distance=1000)]
            return z.intersection(
                sh.union_all(sh.buffer(seg, 1000, quad_segs=128))
            ).area

        atlas[tag] = dict(
            census["atlas"][tag],
            name=towns[tag[:5]]["name"],
            snowM2=area(ids),
            measuredM2=area(ids & measured),
        )
    out["atlas"] = atlas
    out["snowCells"] = depths
    print(atlas)
    for i, x in enumerate(out["rows"]):
        if x["status"] == "unresolved (no DEM1A)":
            x["voids"] = {
                k: out["samples"][k]
                for k in x["members"]
                if "lo" not in out["samples"][k]
            }
            if all(y.get("coverage") == 1 for y in x["voids"].values()):
                x["status"] = "unresolved (buffer void)"
    for x in out["growth"]["rows"]:
        if "resolution" in x:
            x["status"] = out["rows"][x["resolution"]]["status"]
    out["roadReviews"] = {
        k: dict(road=v["road"], penalty=v["penalty"], town=v["town"])
        for k, v in d["reviews"].items()
    }
    blocks = read(T / "blocks161")
    out["blockBounds"] = blocks["blocks"]
    out["pins"].update(blocks["pins"])
    out["sourceOutcomes"] = {}
    for k, v in d["results"].items():
        if v["status"] not in ("native coverage unresolved", "snow hold"):
            continue
        if k in out["blockBounds"]:
            tag = out["blockBounds"][k]["status"]
        else:
            tag = next(x["status"] for x in out["rows"] if k in x["origins"])
        out["sourceOutcomes"][k] = dict(
            before=v["status"], after=tag, area=c["rows"][k]["area"]
        )
    write(inp.R161, inp.stamped(inp.R161, out))
