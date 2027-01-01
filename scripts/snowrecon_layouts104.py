"""Build one-site Cascades alternatives and run the same calibrated screen."""

from snowrecon_remainder104 import (
    Counter,
    D,
    W,
    b,
    edge,
    f,
    field,
    native,
    patch,
    permitted_footprint,
    read,
    save,
    sh,
    stage,
    sys,
    transform,
)
from snowrecon_close104 import EX
from snowrecon_batch104 import check, roads
from snowrecon_west104 import counties
from snowrecon_strip104 import indexes, load


def layouts():
    folder = stage("cascade")
    blocks = read(W / "west-top")
    layers = {}
    rows = {}
    links = {}
    shapes = {}
    refs = {}
    history = read(D / "citations.json")
    for block in blocks:
        root = block["corner"]
        adj, data = load(folder / root)
        links[root] = adj
        box = (
            sh.box(*sh.total_bounds([x["p"] for x in data.values()]))
            .buffer(10)
            .envelope
        )
        mask = {k: edge.clip(t, box) for k, t in indexes(block["state"])[1].items()}
        raw = {}
        for i, x in data.items():
            raw[i], details = permitted_footprint(x["p"], mask)
            layers[i] = dict(sources=details)
            refs[i] = x["pid"]
        graph = {
            i: {j for j, z in links.items() if j in adj and z["reason"] == "same group"}
            for i, links in adj.items()
        }
        full = transform(edge.ll, box)
        with patch.object(f.n, "county_shapes", counties):
            lines = roads(full)
        project = f.n.w.projector(full.centroid.x)[0]
        for lots in f.gate.same_owner(graph, dict.fromkeys(graph, 1), [root]):
            if len(lots) > 3:
                continue
            k = "+".join(lots)
            if k in rows:
                rows[k]["ranks"].append(block["rank"])
                continue
            v = rows[k] = dict(
                lots=lots,
                ranks=[block["rank"]],
                state=block["state"],
                county=block["county"],
                land="unresolved",
                promote=False,
                claim=False,
                prior=sorted(
                    {y for i in lots for y in history["west"].get(refs[i], [])}
                ),
            )
            parts = sorted(
                sh.get_parts(sh.union_all([raw[i] for i in lots])),
                key=lambda g: -g.area,
            )
            p = next(
                (
                    q
                    for q in parts
                    if all(q.intersection(raw[i]).area > 0 for i in lots)
                ),
                parts[0] if parts else data[root]["p"],
            )
            v["screen_area_m2"] = p.area
            v["parts_m2"] = [q.area for q in parts]
            v["fit"] = b.prev.fit(p)
            ll = transform(edge.ll, p)
            shapes[k] = sh.geometry.mapping(ll)
            v["road_m"] = (
                transform(project, ll).distance(lines) if lines is not None else None
            )
            v["max_overlap_m"] = max(
                max(z["width_m"], z["depth_m"])
                for i in lots
                for z in layers[i]["sources"].values()
            )
            if v["max_overlap_m"] > 5:
                v["reason"] = "boundary review"
                continue
            if not parts or not all(p.intersection(raw[i]).area > 0 for i in lots):
                v["reason"] = "disconnected"
                continue
            trace = folder / (k + ".trace")
            if not trace.exists():
                save(trace, check(p, v["fit"]["floor_m"]))
            t = v["screen"] = read(trace)
            v["reason"] = (
                "below S2-P threshold"
                if not t["starts"]
                else (
                    "no qualifying upper terrain"
                    if not t.get("best")
                    else (
                        v["fit"]["status"]
                        if v["fit"]["status"] != "qualified"
                        else (
                            "road unresolved"
                            if v["road_m"] is None
                            else (
                                "road beyond 1000 m" if v["road_m"] > 1000 else "queued"
                            )
                        )
                    )
                )
            )
        print(
            block["rank"],
            len(rows),
            Counter(x["reason"] for x in rows.values()),
            flush=True,
        )
    save(D / "west-neighbours.json", links)
    save(D / "west-boundary.json", layers)
    save(folder / "shapes", shapes)
    save(folder / "rows", rows)
    save(folder / "refs", refs)
    field.travel()


def evaluate():
    folder = stage("cascade")
    land = read(D / "west-operating.json")
    classes = read(D / "west-classes.json")
    rows = read(folder / "rows")
    refs = read(folder / "refs")
    trips = read(folder / "travel")
    shapes = read(folder / "shapes")
    jobs = {}
    excluded = {i for x in read(D / "citations.json")["controls"] for i in x["lots"]}
    for k, x in rows.items():
        x["travel_km"] = trips[k]
        x["flags"] = {i: classes[i] for i in x["lots"]}
        x["land"] = f.gate.land_status(
            inside=any(
                land[i]["inside"] or land[i]["distance_m"] == 0 or refs[i] in excluded
                for i in x["lots"]
            ),
            near=any(
                land[i]["distance_m"] <= 20000 or classes[i]["operating_signal"]
                for i in x["lots"]
            ),
        )
        if x["land"] == EX:
            x["reason"] = EX
        elif any(classes[i]["recorded_class"] == "government" for i in x["lots"]):
            x["reason"] = "government class"
        if x["reason"] != "queued":
            continue
        if len(jobs) >= 10:
            x["reason"] = "outside native limit"
            continue
        code = x["grid"] = edge.bid(x["state"], x["lots"])
        jobs[code] = f.n.row(code, sh.geometry.shape(shapes[k]))
    save(folder / "layouts", rows)
    save(folder / "jobs", jobs)
    print("jobs", len(jobs), Counter(x["reason"] for x in rows.values()), flush=True)
    if jobs:
        from snowrecon_products104 import select

        select()
        native.D = folder
        save(folder / "boundary.json", read(D / "west-boundary.json"))
        with patch.object(f.n, "county_shapes", counties):
            native.run()
        rows.update(read(folder / "measured"))
    save(
        D / "west-layouts.json",
        dict(sorted(rows.items(), key=lambda kv: kv[1]["land"] == EX)),
    )


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
