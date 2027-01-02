"""Join only Run 176 pending indices. Keep missing terrain above line failures."""

import gzip, subprocess
from snowrecon_r177_native import *
from snowrecon_r174_report import station

LANE = "08516901b83f24b42d2d4ff5ed1090b3e2be8e50"


def overlap(q):
    raw = subprocess.check_output(
        ["git", "show", LANE + ":docs/snowrecon_b71_r24_census.json.gz"]
    )
    other = gzip.decompress(raw)
    assert all(not k.startswith("01") for k in json.loads(other)["towns"])
    assert all(k.startswith("01") for k in q["towns"])
    assert not {k.encode() for k in q["lots"]} & set(
        re.findall(rb"[0-9a-f]{64}", other)
    )
    return dict(
        scope=LANE,
        source="lane 24 census including Uonuma",
        sha256=hashlib.sha256(raw).hexdigest(),
        checked=len(q["lots"]),
        intersection=0,
    )


def rows(q, results, trials, upper):
    order = sorted(
        (v["margin"], len(f.members(j)), j)
        for j, v in results.items()
        if v["status"] in ("vertical and snow", "return ceiling")
    )[:20]
    out = []
    shapes = {}
    values = m.depths(set(b.depths))
    f.prev.crb.solver()
    for margin, n, j in order:
        x = results[j]
        t = trials[j]
        line = t["best"]
        point = sh.Point(line["line"][0])
        ref = b.tree.nearest(point)
        road = point.distance(b.tree.geometries[ref])
        assert road == line["road"] <= 1000
        z = f.shape(j)
        g, src, holes, sample = f.prev.terrain(z)
        xy = np.array(line["line"][0])
        c = f.prev.route(z, g, src, holes, xy)
        pt = list(geo(point).coords[0])
        snow = m.snow(
            pt,
            float(sample(xy[None, :])[0]),
            "Shiribeshi" if pt[0] <= 141.6 else "Kamikawa",
            values,
        )
        assert c["measured"] == 16 and c["median"] <= x["actual"] + 1e-7
        if "stations" in x:
            v = load("vote" + str(j))[line["base"]]
            assert c == v["crb"] and v["snow"] == snow and x["actual"] == c["median"]
        if len(out) < 10:
            assert line in f.measure(j)["validLines"]
        paths = [
            sh.LineString([p[:2] for p in grid["path"]])
            for grid in c["grids"]
            if grid.get("path")
        ]
        route = sh.union_all([*paths, sh.LineString(line["line"])])
        indices = f.members(j)
        lots = [b.ids[i] for i in indices]
        rr = ["route" if route.intersection(b.p[i]).length else "none" for i in indices]
        useful = [i for i, role in zip(indices, rr) if role == "route"]
        core = sh.union_all(b.p[useful])
        assert core.buffer(1e-6).covers(route)
        shapes.update({b.ids[i]: sh.geometry.mapping(b.arr[i]) for i in indices})
        out.append(
            dict(
                id=f"R177-{j}",
                index=j,
                members=lots,
                town=" / ".join(
                    sorted({q["towns"][q["lots"][k]["code"]] for k in lots})
                ),
                point=pt,
                road=road,
                roadTile=b.refs[ref],
                snow=snow,
                line=line,
                roles=rr,
                useful=[b.ids[i] for i in useful],
                routeArea=core.area,
                crb={k: v for k, v in c.items() if k != "grids"},
                drops=[v["drop"] for v in c["grids"]],
                status=x["status"],
                reason="return median",
                actual=x["actual"],
                p25=upper[j]["p25"] if "stations" not in x else c["p25"],
                margin=margin,
                limit=150,
                replayed=len(out) < 10,
            )
        )
    travel(out, [])
    return out, shapes


def build():
    _, logs = init(4)
    assert len(logs) == 359 and all(v["match"] for v in logs.values())
    q = data("r174_census")
    plan = ledger("r176_plan")
    trials = {j: v for p in T.glob("search[234]_*") for j, v in load(p.name).items()}
    full = load("full177")
    gaps = load("gap177")
    inherited = {j: v for p in T.glob("held[0-9]*") for j, v in load(p.name).items()}
    native = {}
    results = {}
    ceilings = []
    for batch in range(1, 5):
        n, r = load("bounds" + str(batch))
        assert all(native[k] == n[k] for k in n.keys() & native.keys())
        native.update(n)
        assert not r.keys() & results.keys()
        results.update(r)
        if batch > 1:
            ceilings.extend(
                load("ceiling%d_%d" % (batch, i))
                for i in range(len(load("groups" + str(batch))))
            )
    upper = {j: c for c in ceilings for j in c["sets"]}
    assert (
        set(upper)
        == set(trials)
        == {j for j, x in results.items() if x["status"] == "fit"}
    )
    assert set(full) == {j for j, c in upper.items() if c["median"] >= 145}
    assert len(results) == 79648
    held = load("heldCeil")
    assert all(c["median"] < 145 for c in held)
    assert {j for c in held for j in c["sets"]} == {
        j for j, t in inherited.items() if t["validLines"]
    }
    bands = defaultdict(Counter)
    for j, x in results.items():
        s = x["status"]
        if s == "fit":
            t = trials[j]
            if j in full:
                t = trials[j] = dict(full[j])
                line = next(iter(t["validLines"]), t["closest"])
                t.update(
                    lines=len(t.pop("validLines")), best=line, roles=roles(j, line)
                )
                t.pop("closest")
            if not t["lines"]:
                x.update(
                    status="lift " + t["stage"],
                    actual=t["actual"],
                    margin=t["margin"],
                    limit=t["limit"],
                )
            elif j in full:
                votes = station(j, full[j])
                assert len(votes) == 1 and votes[0]["status"] == "vertical and snow"
                x.update(
                    status="vertical and snow",
                    stations=votes,
                    actual=votes[0]["crb"]["median"],
                    limit=150,
                    margin=votes[0]["crb"]["medianGap"],
                )
            else:
                v = upper[j]["median"]
                assert v < 145
                x.update(status="return ceiling", actual=v, limit=150, margin=150 - v)
        elif s == "relief":
            x.update(actual=x["relief"], limit=140, margin=140 - x["relief"])
        elif s == "native gaps":
            if j not in gaps:
                t = inherited[j]
                line = next(iter(t["validLines"]), t["closest"])
                t.update(
                    lines=len(t.pop("validLines")), roles=roles(j, line), best=line
                )
                t.pop("closest")
        else:
            assert s == "partial"
        band = min(plan["bands"][str(i)] for i in f.members(j))
        bands[band][x["status"]] += 1
    values = m.depths(set(b.depths))
    bases = {}
    for j, t in sorted(trials.items()):
        if not t["lines"]:
            continue
        xy = tuple(t["best"]["line"][0])
        if xy not in bases:
            _, sample, _ = f.window(*m.lidar.tile_bounds(geo(f.shape(j)), 17))
            pt = list(geo(sh.Point(xy)).coords[0])
            bases[xy] = m.snow(
                pt,
                float(sample(np.array([xy]))[0]),
                "Shiribeshi" if pt[0] <= 141.6 else "Kamikawa",
                values,
            )
        t["snow"] = bases[xy]
        assert t["snow"]["mesh"]["G02-12"] >= 159.41
    counts = sum(bands.values(), Counter())
    print(counts, flush=True)
    previous = Counter(data("r174")["counts"])
    del previous["uncached DEM1A"], previous["native gaps"]
    previous.update({"inset": 171802, "union area": 2})
    pool = previous + counts
    assert sum(pool.values()) == q["total"]
    rows177, shapes = rows(q, results, trials, upper)
    record(
        "r177_ledger",
        dict(
            native=native,
            results=results,
            trials=trials,
            ceilings=ceilings,
            gaps=gaps,
            inherited=inherited,
            heldCeil=held,
            defaultRole="none",
        ),
    )
    report = dict(
        rows=rows177,
        shapes=shapes,
        counts=counts,
        pool=pool,
        bands=bands,
        scope=overlap(q),
        log=list(logs.values()),
        downloadBytes=sum(r["bytes"] for r in logs.values()),
        restore="not run: gate closed",
        archiveRequests=0,
        roadRequests=0,
        untestedAtBudget=0,
        unresolved=counts["partial"] + counts["native gaps"],
        passes=0,
        roadReviews=0,
    )
    (DOC / "snowrecon_r177.json").write_text(
        json.dumps(
            inp.stamped(inp.R177, report),
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    )
    print(pool, rows177[0]["town"], rows177[0]["id"])


if __name__ == "__main__":
    build()
