"""Join Run 178 measurements to the frozen permitted Hokkaido graph."""

from snowrecon_r178_void import control
from snowrecon_r178_native import *
import gzip

LANE = "9e1e5399a8bd80072f099a10684fe08edcddb276"


def overlap(q):
    assert all(k.startswith("01") for k in q["towns"])
    ids = {k.encode() for k in q["lots"]}
    checks = {}
    for suffix in ("_census.json.gz", "_search.json.gz", ".json"):
        path = "docs/snowrecon_b71_r26" + suffix
        blob = subprocess.check_output(["git", "show", LANE + ":" + path])
        raw = gzip.decompress(blob) if suffix.endswith(".gz") else blob
        if "census" in path:
            assert all(not k.startswith("01") for k in json.loads(raw)["towns"])
        assert not ids.intersection(re.findall(rb"[0-9a-f]{64}", raw))
        checks[path] = hashlib.sha256(blob).hexdigest()
    return dict(head=LANE, pins=checks, checked=len(ids), intersection=0)


def fail(x, reason, actual, limit):
    x.update(status=reason, actual=actual, limit=limit, margin=abs(actual - limit))
    assert x["margin"] > 0


def station_result(j, x, t):
    votes = load("vote" + str(j))
    assert set(votes) == {line["base"] for line in t["validLines"]}
    x["stations"] = votes
    assert all(r["status"] != "check dossier" for r in votes.values()), j
    if any(r["status"] == "void on return" for r in votes.values()):
        x["status"] = "void on return"
        return
    best = min(
        votes.values(),
        key=lambda r: (
            r["status"] != "snow hold",
            max(r["misses"], default=0),
            -min(r["snow"]["lapse"], r["snow"]["lower"], r["snow"]["mesh"]["G02-12"]),
            r["line"]["road"],
        ),
    )
    if best["status"] == "snow hold":
        s = best["snow"]
        limits = [s["mesh"]["G02-12"], s["lower"], s["lapse"]]
        if None in limits:
            x["status"] = "unknown snow"
        else:
            fail(
                x,
                "vertical and snow" if best["misses"] else "snow hold",
                min(limits),
                159.41,
            )
    else:
        v, limit = max(
            [(best["median"], 150), (best["p25"], 135), (best["line"]["gain"], 80)],
            key=lambda pair: pair[1] - pair[0],
        )
        fail(x, "return or gain", v, limit)
    x["base"] = best["line"]["base"]


def label(j, x, trial, proof):
    t = trial.get("outside", trial)
    if t["validLines"]:
        station_result(j, x, t)
    elif (
        t["stage"] in ("no void-free route", "valid endpoints")
        or proof == "blocked by void"
    ):
        x["status"] = "no void-free lift corridor"
    else:
        fail(x, "lift " + t["stage"], t["actual"], t["limit"])
    if "outside" in trial:
        t["roles"] = roles(j, t["closest"])
    x["trial"] = trial
    x["chord"] = proof
    t["lines"] = len(t.pop("validLines"))
    if "outside" in trial:
        assert not trial.pop("validLines")


def cards(q, d, values):
    ranking = sorted(
        (x["margin"], x["trial"]["closest"]["road"], j)
        for j, x in d.items()
        if x["status"] in ("lift cross", "lift pitch") and "outside" not in x["trial"]
    )
    holds = sorted(
        (x["margin"], x["stations"][x["base"]]["line"]["road"], j)
        for j, x in d.items()
        if x["status"] == "snow hold"
    )
    out = []
    shapes = {}
    f.prev.crb.solver()
    for margin, road, j in holds[:20] + ranking[:20]:
        x = d[j]
        t = x["trial"]
        held = x["status"] == "snow hold"
        v = x["stations"][x["base"]] if held else None
        line = v["line"] if held else t["closest"]
        z = f.shape(j)
        rr = v["roles"] if held else t["roles"]
        point = sh.Point(line["line"][0])
        ref = b.tree.nearest(point)
        assert point.distance(b.tree.geometries[ref]) == road <= 1000
        holes, sample, _ = f.window(*m.lidar.tile_bounds(geo(z), 17))
        assert holes.is_empty or sh.LineString(line["line"]).distance(holes) > 10
        pt = list(geo(point).coords[0])
        snow = m.snow(
            pt,
            float(sample(np.array(line["line"][:1]))[0]),
            "Shiribeshi" if pt[0] <= 141.6 else "Kamikawa",
            values,
        )
        assert snow["mesh"]["G02-12"] >= 159.41
        if len(out) % 20 < 10:
            replay = f.measure(j)
            if held:
                assert line in replay["validLines"] and snow == v["snow"]
                g, src, h, _ = f.prev.terrain(z)
                route = f.prev.route(z, g, src, h, np.array(line["line"][0]))
                assert [r.get("drop") for r in route["grids"]] == v["drops"]
            else:
                assert replay["closest"] == line and replay["margin"] == margin
            assert all(bound_value == x[k] for k, bound_value in bound(j).items())
        members = f.members(j)
        lots = [b.ids[i] for i in members]
        useful = [i for i, r in zip(members, rr) if r == "route"]
        core = sh.union_all(b.p[useful])
        assert core.buffer(1e-6).covers(sh.LineString(line["line"]))
        shapes.update({b.ids[i]: sh.geometry.mapping(b.arr[i]) for i in members})
        out.append(
            dict(
                id=f"R178-{j}",
                index=j,
                members=lots,
                useful=[b.ids[i] for i in useful],
                routeArea=core.area,
                roles=rr,
                status="snow hold" if held else "lift angle miss",
                crb=(
                    {k: v[k] for k in ("median", "p25", "votes", "drops")}
                    if held
                    else None
                ),
                town=" / ".join(
                    sorted({q["towns"][q["lots"][k]["code"]] for k in lots})
                ),
                point=pt,
                road=road,
                roadTile=b.refs[ref],
                snow=snow,
                line=line,
                reason="station snow" if held else t["stage"],
                replayed=len(out) % 20 < 10,
                **{
                    k: x[k]
                    for k in ("actual", "limit", "margin", "total", "void", "share")
                },
            )
        )
    assert len(out) == 40
    travel(out, [])
    return out, shapes


def build():
    guard()
    p = setup178()
    d = masks()
    assert p.keys() == d.keys()
    q = data("r174_census")
    scope = overlap(q)
    proof = load("corridors")
    trials = {
        j: x for path in sorted(T.glob("lift*_*")) for j, x in load(path.name).items()
    }
    order = [
        j
        for band in sorted({x["band"] for x in p.values()})
        for j in ranked(p, d, band)
    ]
    bands = defaultdict(Counter)
    sources = defaultdict(Counter)
    for j in order:
        x = d[j]
        row = p[j]
        assert any(
            (b.depths.get(k) or 0) >= 159.41
            for i in f.members(j)
            for k, a in f.cells[i].items()
            if a <= 1000.1
        )
        if x["span"] < 300:
            fail(x, "valid inset", x["span"], 300)
        elif row["relief"] < 140:
            fail(x, "native relief", row["relief"], 140)
        else:
            label(j, x, trials.pop(j), proof.get(j))
        bands[row["band"]][x["status"]] += 1
        sources[row["cause"]][x["status"]] += 1
    assert not trials
    counts = sum(bands.values(), Counter())
    print(counts, flush=True)
    pool = Counter(data("r177")["pool"])
    assert pool.pop("partial") == 29738 and pool.pop("native gaps") == 22323
    pool.update(counts)
    assert sum(pool.values()) == q["total"] == 1371845
    rows, shapes = cards(q, d, m.depths(set(b.depths)))
    probe = load("control178")
    assert control(probe["index"]) == probe
    record("r178_ledger", dict(results={j: d[j] for j in order}, defaultRole="none"))
    report = dict(
        rows=rows,
        shapes=shapes,
        scope=scope,
        control=probe,
        counts=counts,
        bands=bands,
        sources=sources,
        pool=pool,
        unresolved=sum(
            counts[k]
            for k in ["no void-free lift corridor", "void on return", "unknown snow"]
        ),
        passes=0,
        roadReviews=0,
        archiveRequests=0,
        demRequests=0,
        roadRequests=0,
        downloadBytes=0,
        restore="not run: gate closed",
        untestedAtBudget={k: 0 for k in bands},
    )
    (DOC / "snowrecon_r178.json").write_text(
        json.dumps(
            inp.stamped(inp.R178, report),
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )
        + "\n"
    )
    print(rows[0]["id"], rows[0]["town"], rows[0]["margin"], scope, flush=True)


if __name__ == "__main__":
    build()
