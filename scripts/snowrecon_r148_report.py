"""Generate the decision table from the qualifying base indices, without re-ranking."""

from snowrecon_r148 import *
from snowrecon_yubari_ring import getting_there
from snowrecon_r144 import resorts
import snowrecon_backlog_105 as sight
import subprocess


def footprints(d):
    return {
        j: sh.union_all([prev.pp[d["graph"]["ids"][i]] for i in x["group"]])
        for j, x in d["cases"].items()
        if x["status"] == "road over 1300"
    }


def context():
    prev.setup()
    shapes = footprints(read(inp.R147))
    folder = Path.home() / ".cache/snowrecon/story/access"
    source.access.sources(folder)
    table = source.access.build(
        folder,
        [
            (
                "p1-wholesite",
                [
                    [r.gid(g), None, None, sh.geometry.mapping(g)]
                    for g in shapes.values()
                ],
            )
        ],
    )
    reg = [(name, project(g)) for name, g in resorts()]
    targets = {
        k: v["point"]
        for k, v in read(inp.VIEW_FIRST)["targets"].items()
        if k in ("niseko", "rusutsu", "furano", "yotei")
    }
    cache = r.p.mid.RayCache()
    rows = {}
    for j, g in shapes.items():
        f = T / ("view148-" + j)
        if not f.exists():
            view = sight.viewpoints(g, load, cache, targets)
            dump(f, dict(view=view, pins=cache.pins))
        data = read(f)
        cache.pins.update(data["pins"])
        near = sorted((project(g).distance(y), name) for name, y in reg)
        rows[j] = dict(
            km=belt.distances(g),
            travel=getting_there(g, table, r.gid(g)),
            resorts=[v for v in near if v[0] <= 15000 or v == near[0]],
            view=data["view"],
        )
    dump(T / "context148", dict(rows=rows, pins=cache.pins))


LANE = "a6305c358aa71cf3d63a28a2ede72c120f9ac292"


def isolation148(pool):
    data = subprocess.check_output(
        ["git", "show", LANE + ":scripts/snowrecon_hok_b71_r2_scope.json"]
    )
    frozen = json.loads(data)
    assert frozen["frozen"] == digest("scripts/snowrecon_hok_b71_exclusions.json")
    other = read(inp.HOK_B71_CENSUS)["lots"]
    assert pool <= read("scripts/snowrecon_hok_b71_exclusions.json")["lots"].keys()
    assert all(other[k]["stop"] for k in pool & other.keys())
    assert set(read(inp.R147)["graph"]["ids"]) <= frozen["lots"].keys()
    return dict(
        head=LANE,
        scope=hashlib.sha256(data).hexdigest(),
        used=len(pool),
        activeOverlap=0,
    )


def terrain():
    c, ids, q, h = missing_rows()
    t = dict(np.load(T / "stage.npz"))
    assert np.array_equal(t["q"], q)
    p = np.load(T / "plan.npz")
    g = read(T / "gate")
    jobs = read(T / "fits148")
    votes = read(T / "returns148")
    stats = collections.defaultdict(collections.Counter)
    for j, x in jobs.items():
        if j in votes:
            assert x.pop("lines") and not x["capped"]
            x.update(votes[j])
            assert x["best"] < 145 and not x["baseUnavailable"]
            x["reason"] = (
                "void on route" if any(x["void"].values()) else "return shortfall"
            )
    used = set(map(int, q.flat)) - {-1}
    town = {i: c["towns"][c["lots"][ids[i]]["code"]]["town"] for i in used}
    for j, code in enumerate(p["code"]):
        key = town[q[j, 0]] + "/" + str(10 * t["bands"][j])
        reason = {
            1: "no gate road within 1,000 m",
            2: "length bound",
            3: "gain bound",
        }.get(code)
        if not reason:
            x = jobs[str(j)]
            reason = x.get("reason", x.get("pending"))
        stats[key][reason] += 1
    pool = {ids[i] for i in used}
    data = read(inp.R147)
    pool.update(
        data["graph"]["ids"][i]
        for x in data["cases"].values()
        if x["status"] == "road over 1300"
        for i in x["group"]
    )
    assert all(c["lots"][i]["share"][0] >= 0.5 for i in pool)
    out = dict(
        isolation=isolation148(pool),
        ledger="Rows in Run 146 missing queue order after Run 147 filters. Group integers index sorted unstopped Run 145 hashes. Band is the lower km edge. Code 1 deferred, 2 inset diagonal <300 m, 3 native span <80 m, 4 see jobs at zero-based row. Extrema by lot are valid low/high in 18 m halo, lot and halo void pixels, then UTM54 bounds. Use group min/max for exact bounds. Distances are nearest observed witnesses, coverage exhausted within 1000 m for deferrals.",
        stats=stats,
        groups=[[int(i) for i in row if i >= 0] for row in q],
        bands=t["bands"].tolist(),
        codes=p["code"].tolist(),
        town=town,
        extrema=read(T / "extrema"),
        osm=read(T / "screen148")["dist"],
        public=g["dist"],
        pins=g["pins"],
        new=g["new"],
        jobs=jobs,
    )
    print(out["isolation"], stats, flush=True)
    dump(T / "terrain148", out)


def decide(d, w, ctx):
    remap = {
        k: i for i, k in enumerate(k for k, x in enumerate(d["stations"]) if x["road"])
    }
    stations = bases()
    for i, x in enumerate(stations):
        x["nearest"] = min(
            [a["within"][str(i)], k] for k, a in w.items() if str(i) in a["within"]
        )
    rows = []
    for j, context0 in ctx["rows"].items():
        pairs = [
            [remap[k], m, q, n, l]
            for l, m, q, n, k in d["cases"][j]["review"]
            if m >= 150 and q >= 135 and n >= 12 and d["stations"][k]["strict"]
        ]
        pairs.sort(key=lambda x: (-x[1], stations[x[0]]["road"]["m"]))
        closest = min(pairs, key=lambda x: stations[x[0]]["road"]["m"])
        rows.append(
            dict(
                id=j,
                pairs=pairs,
                closest=closest[0],
                gate="fail",
                evidence=None,
                **context0
            )
        )
    rows.sort(key=lambda x: -x["pairs"][0][1])
    return dict(
        stations=stations,
        rows=rows,
        band=[i for i, x in enumerate(stations) if 1000 < x["road"]["m"] <= 1300],
        viewPins=ctx["pins"],
    )


def build():
    roads = read(T / "roads148")
    data = read(inp.R147)
    sources = {}
    for f in sorted(T.glob("url-*")):
        x = read(f)
        x.pop("final", None)
        x["finding"] = (
            "unavailable" if x["status"] != 200 else "no way-specific status found"
        )
        sources[f.name[4:]] = x
    # A replay reuses dated field observations. Never replace them with
    # today's website responses or infer status from a changed HTTP code.
    if not sources:
        sources = read(inp.R148)["sources"]
    assert len(sources) == 32
    for key, pin in read(RESULT)["dem"].items():
        assert digest(native(tuple(map(int, key.split("/"))))) == pin
    for key, pin in {**roads["pins"], **read(T / "gate")["pins"]}.items():
        assert digest(rfile(key)) == pin
    out = dict(
        **roads,
        **decide(data, roads["ways"], read(T / "context148")),
        osm=digest(source.OSM),
        sources=sources,
        terrain=read(T / "terrain148"),
        closure=next(iter(data["closures"]))
    )
    dump(inp.R148, inp.stamped(inp.R148, out))


if __name__ == "__main__":
    with patch("socket.socket.connect", side_effect=RuntimeError("offline")):
        terrain()
        context()
        build()
