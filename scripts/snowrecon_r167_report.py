"""Assemble survey evidence, replay native stations and verify the frontier."""

import snowrecon_r167_fit as f
from snowrecon_r167_fit import *
from snowrecon_r151_report import travel
import base64, zlib

LEDGER = "docs/snowrecon_r167_bounds.json.gz"


def lifts():
    return {
        int(k): v
        for j in range(0, len(read(T / "order167")["queue"]), 500)
        for k, v in read(T / f"chunk{j}").items()
    }


def returns_one(k):
    guard()
    dest = T / f"ret{k}"
    if dest.exists():
        return
    z = shape(k)
    g, src, holes, sample = prev.terrain(z)
    out = {}
    for v in lines[k]["validLines"]:
        base = v["base"]
        if base in out:
            continue
        xy = np.array(v["line"][0])
        ret = prev.route(z, g, src, holes, xy)
        pt = list(geo(sh.Point(xy)).coords[0])
        snow = m.snow(
            pt,
            float(sample(xy[None, :])[0]),
            "Shiribeshi" if pt[0] < 141.6 else "Kamikawa",
            values,
        )
        assert snow["mesh"]["G02-12"] >= 159.41 and v["road"] <= 1000
        out[base] = dict(crb=ret, snow=snow)
    write(dest, out)
    print(
        k, len(out), max(v["crb"].get("median", -1) for v in out.values()), flush=True
    )


def returns():
    global lines, values
    prepare()
    lines = lifts()
    prev.crb.solver()
    values = m.depths(set(b.depths))
    todo = [k for k, v in lines.items() if v["validLines"]]
    with mp.get_context("fork").Pool(4) as pool:
        pool.map(returns_one, todo, chunksize=1)


def best(v, ret):
    def key(line):
        r = ret[str(line["base"])]["crb"]
        return (r["median"], r["p25"], line["gain"])

    return max(v["validLines"], key=key)


def frontier(lines, stations):
    complete = [k for k in lines if f.initial[k] == 7]
    back = sorted(
        stations,
        key=lambda k: -stations[k][str(best(lines[k], stations[k])["base"])]["crb"][
            "median"
        ],
    )
    other = sorted(
        (k for k in complete if lines[k]["closest"] and k not in stations),
        key=lambda k: (lines[k]["margin"], k),
    )
    return (back + other)[:20]


def replay():
    prepare()
    lines = lifts()
    stations = {k: read(T / f"ret{k}") for k, v in lines.items() if v["validLines"]}
    results = {}
    for k in frontier(lines, stations):
        v = lines[k]
        assert measure(k) == v
        line = best(v, stations[k]) if k in stations else v["closest"]
        z = shape(k)
        g, src, holes, sample = prev.terrain(z)
        xy = np.array(line["line"])
        assert (
            np.isfinite(sample(xy)).all()
            and abs(float(np.diff(sample(xy))[0]) - line["gain"]) < 1e-7
        )
        if k in stations:
            r = prev.route(z, g, src, holes, xy[0])
            assert json.loads(json.dumps(r)) == stations[k][str(line["base"])]["crb"]
        results[k] = src[4]
    write(T / "replay167", results)


def card(k, q, v, ret, digest):
    indices = members(k)
    line = best(v, ret) if ret else v["closest"]
    point = sh.Point(line["line"][0])
    j = b.tree.nearest(point)
    road = b.tree.geometries[j]
    assert abs(point.distance(road) - line["road"]) < 1e-7
    xy = geo(point).coords[0]
    crb = None
    if ret:
        vote = ret[str(line["base"])]
        crb = {key: x for key, x in vote["crb"].items() if key != "grids"}
        snow = vote["snow"]
    else:
        code = m.opp.snow.mesh_code(*xy[::-1])
        snow = m.snow(
            xy,
            float(
                window(*m.lidar.tile_bounds(geo(shape(k)), 17))[1](
                    np.array(line["line"])
                )[0]
            ),
            "Shiribeshi",
            m.depths({code}),
        )
    vals = [f.rows[str(i)] for i in indices]
    relief = max(x["hi"] for x in vals) - min(x["lo"] for x in vals)
    return dict(
        id=f"R167-{k}",
        index=k,
        area=v["area"],
        town=q["towns"][q["codes"][q["town"][indices[0] + 1]]]["town"],
        members=[b.ids[i] for i in indices],
        point=xy,
        base=line,
        snow=snow,
        crb=crb,
        reliefBound=relief,
        stage=v["stage"],
        margin=v["margin"],
        status="fail",
        digest=digest,
        shape=[sh.geometry.mapping(b.arr[i]) for i in indices],
        lift=sh.geometry.mapping(geo(sh.LineString(line["line"]))),
        road=sh.geometry.mapping(geo(road)),
        corridor=sh.geometry.mapping(geo(road.buffer(1000))),
        source=b.refs[j],
    )


def publish():
    guard()
    prepare()
    q = read(CENSUS)
    lines = lifts()
    stations = {k: read(T / f"ret{k}") for k, v in lines.items() if v["validLines"]}
    for k, ret in stations.items():
        assert all(
            v["crb"]["measured"] == 16 and v["crb"]["median"] < 145
            for v in ret.values()
        )
        line = best(lines[k], ret)
        actual = ret[str(line["base"])]["crb"]["median"]
        lines[k].update(actual=actual, limit=150, margin=150 - actual)
    replay = read(T / "replay167")
    cards = [
        card(k, q, lines[k], stations.get(k), replay[str(k)])
        for k in frontier(lines, stations)
    ]
    travel(cards, [])
    reason = np.fromfile(T / "initial", "u1")
    labels = [
        "excluded",
        "area upper",
        "span upper",
        "snow upper",
        "pending",
        "corridor snow",
        "inset",
        "relief upper",
        "unresolved range",
        "unresolved line",
        "lift",
        "return",
    ]
    screen = load("screen167")
    for k, (tag, value) in screen.items():
        if tag != "fit":
            reason[k] = labels.index(tag)
        elif f.initial[k] == 5:
            reason[k] = 9 if k in lines else 8
        elif f.initial[k] == 6:
            reason[k] = 7
        elif k in lines:
            reason[k] = 11 if k in stations else 10
    assert not (reason == 4).any()
    for k, v in lines.items():
        v["status"] = "unresolved" if reason[k] == 9 else "fail"
    counts = dict(zip(labels, np.bincount(reason).tolist()))
    codes, depths = load("snow167")
    assert all(depths[k] != None for c in codes for k in c)
    pins = {
        k: sha(files[k].read_bytes())
        for k in sorted(set(itertools.chain(*b.keys.values())))
    }
    report = dict(
        encoding="Recreate sets.bin from the census adjacency and seed lists with snowrecon_r167_sets.cpp. Zero-based record offset. Each record is five LE uint16 one-based parcel indices padded with zeros. Census tags and outcome bytes are base64 zlib. Lot tables use zero-based indices. First proofs are summed areas in m², diagonal of the union envelope reduced by 20 m on both axes (negative axis means empty), then maximum live mesh cm. Screen entries override for exact corridor snow or component hull span. Native bound is maximum hi minus minimum lo over member halos in m. Lowest observed corridor point is minimum z among member lowest entries. Halo gaps never close a terrain verdict. Coordinates in lines are UTM 54N.",
        labels=labels,
        outcomes=base64.b64encode(zlib.compress(reason.tobytes(), 9)).decode(),
        areas=sh.area(b.p).tolist(),
        boxes=sh.bounds(b.p).tolist(),
        codes=codes,
        depths=depths,
        screen=screen,
        native=f.rows,
        keys=b.keys,
        meshRoad=f.cells,
        order=read(T / "order167"),
        lines=lines,
        stations=stations,
    )
    Path(LEDGER).write_bytes(
        gzip.compress(
            json.dumps(report, separators=(",", ":"), allow_nan=False).encode(), mtime=0
        )
    )
    summary = []
    for code, arr in zip(q["codes"], q["counts"]):
        table = np.array(arr)
        summary.append(
            dict(
                town=q["towns"][code]["town"],
                total=int(table.sum()),
                fresh=int(table[:, :, 0].sum()),
                bands=table[:, :, 0].tolist(),
            )
        )
    data = dict(
        towns=summary,
        archives={
            k: [v["town"], v["status"], v["whole"] - v["outside"]]
            for k, v in q["towns"].items()
        },
        counts=counts,
        raw=q["total"],
        sources=q["counted"],
        scope=q["nonOverlap"],
        queue=read(T / "queue167"),
        disk=(T / "disk").read_text().splitlines(),
        pins=pins,
        roads=len(q["roadPins"]),
        roadNew=0,
        keysPending=[],
        frontier=cards,
        measured=len(lines),
        bases=sum(map(len, stations.values())),
        stages=Counter(v["stage"] for v in lines.values()),
        passes=0,
        discretion=0,
        roadReview=0,
    )
    print(counts, data["stages"], data["bases"], cards[0]["crb"], flush=True)
    write(inp.R167, inp.stamped(inp.R167, data))


if __name__ == "__main__":
    import sys

    globals()[sys.argv[1]]()
