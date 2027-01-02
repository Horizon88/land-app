"""Outcome ledger and the twenty closest complete snow holds."""

import gzip, subprocess
from snowrecon_r174_native import *
from snowrecon_r174_ceiling import key

LANE = "fa8c3557fae1ab67e4903b22ef725224bf72e677"


def overlap():
    blob = subprocess.check_output(
        ["git", "show", LANE + ":docs/snowrecon_b71_r23_census.json.gz"]
    )
    other = set(re.findall(rb"[0-9a-f]{64}", gzip.decompress(blob)))
    lots = data("r174_census")["lots"]
    assert not {k.encode() for k in lots} & other
    return dict(
        head=LANE,
        sha256=hashlib.sha256(blob).hexdigest(),
        checked=len(lots),
        intersection=0,
    )


def outcome(vote, line):
    c = vote["crb"]
    s = vote["snow"]
    if c["measured"] != 16:
        return "unresolved return"
    if c["votes"] < 12:
        return "return votes"
    gaps = [80 - line["gain"], 150 - c["median"], 135 - c["p25"]]
    misses = [v for v in gaps if v > 0]
    if misses and (len(misses) > 1 or misses[0] > 5):
        return "vertical miss"
    if s["live"] != "pass" or not s["strict"]:
        return "snow hold" if not misses else "vertical and snow"
    return "discretion" if misses else "dossier required"


def station(j, trial):
    raw = load("vote" + str(j))
    records = []
    for k, v in raw.items():
        line = max(
            (l for l in trial["validLines"] if l["base"] == k), key=lambda l: l["gain"]
        )
        c = v["crb"]
        row = dict(
            line=line,
            snow=v["snow"],
            crb={k: x for k, x in c.items() if k != "grids"},
            drops=[x.get("drop") for x in c["grids"]],
            status=outcome(v, line),
        )
        assert row["status"] not in ("dossier required", "discretion"), (j, k)
        records.append(row)
    return sorted(
        records,
        key=lambda r: (
            r["status"] != "snow hold",
            r["status"] != "vertical and snow",
            -r["snow"]["lapse"],
            -r["crb"].get("median", 0),
            r["line"]["road"],
        ),
    )


def shortlist(trials):
    stations = {j: station(j, trials[j]) for j in trials if (T / f"vote{j}").exists()}
    eligible = [(v[0], j) for j, v in stations.items() if v[0]["status"] == "snow hold"]
    eligible.sort(key=lambda t: (-t[0]["snow"]["lapse"], t[0]["line"]["road"], t[1]))
    rows = []
    shapes = {}
    for best, j in eligible[:20]:
        indices = f.members(j)
        lots = [b.ids[i] for i in indices]
        shapes.update({b.ids[i]: sh.geometry.mapping(b.arr[i]) for i in indices})
        x = dict(
            **best,
            id=f"R174-{j}",
            index=j,
            town="小樽市",
            members=lots,
            area=f.shape(j).area,
            point=best["snow"]["point"],
        )
        line = x["line"]
        point = sh.Point(line["line"][0])
        ref = b.tree.nearest(point)
        assert abs(point.distance(b.tree.geometries[ref]) - line["road"]) < 1e-7
        x["roadTile"] = b.refs[ref]
        x["lift"] = list(geo(sh.LineString(line["line"])).coords)
        if len(rows) < 10:
            assert f.measure(j) == trials[j]
            z = f.shape(j)
            g, src, holes, _ = f.prev.terrain(z)
            v = f.prev.route(z, g, src, holes, np.array(line["line"][0]))
            assert v == load("vote" + str(j))[line["base"]]["crb"]
            x["replayed"] = True
        rows.append(x)
    assert len(rows) == 20
    travel(rows, [])
    return rows, shapes, stations


def ledger():
    setup()
    f.prepare()
    q = data("r174_census")
    screen, ranked, by = load("rank")
    trials = {}
    for start in range(0, 5000, 250):
        trials.update(load("lift" + str(start)))
    for path in sorted(T.glob("sample[0-9]*")):
        trials.update(load(path.name))
    trials.update(load("otaru"))
    for row in load("ceiling"):
        if row["median"] >= 145:
            for j in row["sets"]:
                trials[j] = load("full" + str(j))
    assert set(trials) == {r[0] for r in ranked}
    ceilings = load("ceiling")
    upper = {j: i for i, x in enumerate(ceilings) for j in x["sets"]}
    assert len(trials) == len(ranked) <= 60000
    rows, shapes, stations = shortlist(trials)
    categories = [
        "prior or excluded",
        "area upper bound",
        "inset rectangle",
        "snow ceiling",
        "uncached DEM1A",
        "native gaps",
        "relief ceiling",
        "pending",
    ]
    state = f.initial.copy()
    details = {}
    for j, (reason, value) in screen.items():
        if reason != "fit":
            if reason not in categories:
                categories.append(reason)
            state[j] = categories.index(reason)
    for j, v in trials.items():
        lines = v["validLines"]
        record = {k: v[k] for k in v if k not in ("validLines", "closest")}
        record["lines"] = len(lines)
        if not lines:
            status = "lift " + v["stage"]
            record["best"] = v["closest"]
        elif j in upper:
            u = ceilings[upper[j]]
            assert u["median"] < 145 and tuple(u["key"]) == key(f.shape(j))
            status = "return ceiling"
            record.update(
                bound=upper[j],
                best=next((l for l in lines if l["gain"] >= 80), lines[0]),
                witnessOnly=v.get("witnessOnly", False),
            )
            if record["witnessOnly"]:
                assert max(x["gain"] for x in lines) >= 80
        else:
            record["stations"] = stations[j]
            status = stations[j][0]["status"]
        if state[j] == 5:
            status = "native gaps"
        if status not in categories:
            categories.append(status)
        state[j] = categories.index(status)
        details[j] = record
    assert not (state == 7).any()
    counts = {categories[i]: int(n) for i, n in enumerate(np.bincount(state)) if n}
    counts.pop(categories[0])
    counts.update(
        {
            "prior records": q["total"]
            - q["counts"]["fresh"]
            - q["counts"]["same union"]
            - q["counts"]["separate components"],
            "same union": q["counts"]["same union"],
            "separate components": q["counts"]["separate components"],
        }
    )
    assert sum(counts.values()) == len(state)
    import snowrecon_r174_native as native

    codes, depths = load("snow167")
    proof = dict(
        categories=categories,
        state=packed(state),
        screen=screen,
        order=ranked,
        views=by,
        native=f.rows,
        pins=native.pins,
        depths=depths,
        codes=codes,
        details=details,
        ceilings=ceilings,
        area=sh.area(b.p).tolist(),
        bounds=sh.bounds(b.p).tolist(),
    )
    raw = json.dumps(
        proof, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()
    (DOC / "snowrecon_r174_ledger.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    report = dict(
        rows=rows,
        shapes=shapes,
        counts=counts,
        scope=overlap(),
        searches=len(trials),
        untestedAtCap=0,
        unavailableTiles=sum(v is None for v in native.pins.values()),
        requests=0,
        restore="not run: gate closed",
        stations=sum(map(len, stations.values())),
        controls=data("r172")["cells"],
    )
    dump("", inp.stamped(inp.R174, report))
    print(counts)


if __name__ == "__main__":
    ledger()
