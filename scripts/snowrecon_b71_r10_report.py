"""Compact ledger and the nearest measured misses, with no private source paths."""

from snowrecon_b71_r10_native import *
import snowrecon_inputs as inp
import snowrecon_access as access


def facilities():
    root = CACHE / "story/access"
    access.sources(root)
    air = [(p, v) for c, p, v in access.airports(root) if c == "JP"]
    places = [(p, v) for c, p, v in access.towns(root) if c == "JP"]
    groups = dict(
        airstrip=air,
        public=[x for x in air if x[1][2] == "public"],
        airline=[x for x in air if x[1][5]],
        major=[x for x in air if x[1][6]],
        centre=places,
    )
    for k in (50, 100):
        groups[str(k) + "k"] = [x for x in places if x[1][1] >= k * 1000]
    return {k: (access.nearest(g), g) for k, g in groups.items()}


def travel(point, pools):
    result = {}
    for k, (find, g) in pools.items():
        km, i = find(point, 1)[0]
        result[k] = [g[i][1][0 if k in ("centre", "50k", "100k") else 1], km]
    return result


def warnings(rows):
    sources = {}
    for pre in sorted({d["k"][:2] for d in rows}):
        group = [d for d in rows if d["k"].startswith(pre)]
        gs = [shape(d["geometry"]) for d in group]
        zone = sh.box(*sh.total_bounds(gs)).buffer(0.001)
        for name, file, end in [
            ("forest plan", f"A13-15_{pre}_GML.zip", "09.shp"),
            ("agriculture", f"A12-15_{pre}_GML.zip", "05.shp"),
            ("farmland", f"A12-15_{pre}_GML.zip", "06.shp"),
            ("urban planning", "A09.zip" if pre == "01" else f"A09-18_{pre}_GML.zip", ".shp"),
            ("urban use", "A29.zip" if pre == "01" else f"A29-19_{pre}_GML.zip", ".shp"),
        ]:
            p = next(
                (
                    root / file
                    for root in [CACHE / "hok-b71-r5", CACHE / "r142", PRESERVED, PRESERVED / "p1"]
                    if (root / file).is_file()
                ),
                None,
            )
            for d in group:
                d["warnings"][name] = None
            if p is None:
                continue
            sources[file] = hashfile(p)
            if file in landpins():
                assert sources[file] == landpins()[file]
            pieces = (
                r.prior.load_kind(p, "private_plan", zone, simplify=False, windowed=True)
                if name == "forest plan"
                else list(r.vector(p, zone, end))
            )
            tree = sh.STRtree(pieces)
            for d, g in zip(group, gs):
                hits = tree.geometries[tree.query(g, predicate="intersects")]
                d["warnings"][name] = core.to_metres(
                    sh.union_all(sh.intersection(hits, g)), core.local_crs(g)
                ).area
    return sources


def cards(top, c, roads):
    pools = facilities()
    rows = []
    for q in top:
        k = q["k"]
        town = c["towns"][k]
        h = q["shape"]
        d = road_input(q)
        rd = roads[h][0]
        vote = d["votes"][rd["index"]] if rd["index"] is not None else None
        lift = d["lines"][rd["index"]] if vote else d.get("fit", {}).get("attempt")
        t = vote["base"] if vote else d["reference"]
        assert list(t["point"]) == rd["base"]
        line = lift["line"] if lift else None
        if not line and "witness" in q:
            line = list(core.from_metres(sh.LineString(q["witness"]), town["crs"]).coords)
        parts = lots(k)[q["group"]]
        rows.append(
            dict(
                id="B71-L-" + h[:16],
                shape=h,
                k=k,
                name=town["name"],
                point=rd["base"],
                geometry=mapping(site(q)),
                members=list(map(mapping, parts)),
                group=q["group"],
                view=q.get("view"),
                basis="lift base" if vote else d["basis"],
                lift=lift,
                line=line,
                vote=vote,
                road=rd,
                snow=t,
                label=label(t) if k.startswith("01") else "G02-22 v2",
                travel=travel(rd["base"], pools),
                warnings={},
                **{
                    j: d[j]
                    for j in ["verdict", "reason", "actual", "limit", "margin", "unit", "relative"]
                    if j in d
                },
            )
        )
    return rows


def pending_gains(queue, ledger):
    """Reclassify first-stop measurements without changing their native fingerprints."""
    pending = []
    towns = collections.defaultdict(collections.Counter)
    for q in queue:
        h = q["shape"]
        t = ledger["results"][h]
        if t["reason"] == "gain" and 0 < t["limit"] - t["actual"] <= 5:
            t["verdict"] = "discretion candidate, pending"
            pending.append(dict(shape=h, k=q["k"], **{j: t[j] for j in ("actual", "margin", "verdict")}))
        towns[q["k"]][t["verdict"]] += 1
    ledger["bytown"] = towns
    return sorted(pending, key=lambda t: (t["margin"], t["shape"]))


def publish():
    setup()
    c = read(CENSUS)
    growth = read(T / "growth")
    queue = c["order"] + growth
    good, top = nearest(queue)
    assert len(good) == 1
    h = good[0]["shape"]
    x = read(T / "routed")[0]
    assert x["id"] == h
    roads = read(T / "roads")
    rows = cards(good + top, c, roads)
    primary = rows[0]
    assert primary["road"]["exact"] and primary["road"]["base"] == x["point"]
    assert not read(T / "rule10")[h]["inside"]
    prim = "pass" if primary["road"]["m"] <= 1000 else "road review"
    a4 = read(T / ("haz-" + h))
    neighbours = read(T / "neighbours")
    assert a4["cat"]["feasible"] and not a4["cat"]["outside"]
    primary.update(
        verdict=prim,
        reason="rule-10 registry check pending",
        travel=x["travel"],
        gate=x["route"]["gate"],
        routes={k: [y.get("metres"), y.get("connectors")] for k, y in x["route"].items()},
        hazard=a4,
        land=neighbours,
        rule10=read(T / "rule10")[h],
    )
    assert (
        primary["vote"]["votes"] >= 12
        and primary["vote"]["median"] >= 150
        and primary["vote"]["p25"] >= 135
    )
    sources = warnings(rows)
    results = {}
    members = {}
    keys = set()
    for k in sorted(set(q["k"] for q in queue)):
        hashes = ids(lots(k))
        members[k] = {}
        for q in queue:
            if q["k"] != k:
                continue
            h = q["shape"]
            for i in q["group"]:
                members[k][i] = hashes[i]
            keys.update(q["keys"])
            d = read(T / ("result" + h))
            assert h == d["id"] and h not in results
            fp = fingerprint(d)
            if d["verdict"] == "road pending":
                assert primary["shape"] == h
                d.update(verdict=prim, reason=primary["reason"])
            record = {
                f: d[f]
                for f in [
                    "verdict",
                    "reason",
                    "margin",
                    "relative",
                    "actual",
                    "limit",
                    "unit",
                    "valid",
                    "pixels",
                    "missing",
                    "votes",
                    "selected",
                    "lines",
                ]
                if f in d
            }
            record["fingerprint"] = fp
            if d.get("fit", {}).get("capped"):
                record["cap"] = dict(
                    tested=len(d["votes"]),
                    available=d["fit"]["fit_count"],
                    bestMedian=max(t["median"] for t in d["votes"]),
                )
            if "votes" in d:
                record["bestReturn"] = max(
                    ([t["median"], t["p25"], t["votes"]] for t in d["votes"]), default=None
                )
            if "votes" in record and h != primary["shape"]:
                record.pop("lines")
                record["votes"] = [
                    {k: t[k] for k in ("index", "median", "p25", "votes", "status")} for t in d["votes"]
                ]
            results[h] = record
    roadkeys = {key for vv in roads.values() for rd in vv for key in rd["tested"]}
    new = dict(native=len(list(STORE.glob("dem1a*"))), roads=len(list(STORE.glob("16-*"))))
    budget = dict(new=new, minimumFreeBytes=min(map(int, (T / "disk").read_text().splitlines())))
    ledger = dict(
        survivorEvidence=read(T / "rule10"),
        results=results,
        members=members,
        growth=growth,
        replay=read(T / "checked"),
        warnings=sources,
        pins={k: hashfile(locate(k)) for k in sorted(keys | roadkeys) if locate(k).exists()},
        budget=budget,
    )
    gains = pending_gains(queue, ledger)
    write(inp.B71_R10_LEDGER, inp.stamped(inp.B71_R10_LEDGER, ledger))
    assert hashfile(T / "fees") == "f5acd1f743201abb033f8192a1ff4452a54ac3808328fe49a579338cf145c069"
    data = dict(
        rows=rows,
        gains=gains,
        caps=[dict(shape=h, **t["cap"]) for h, t in results.items() if "cap" in t],
        counts=collections.Counter(t["verdict"] for t in results.values()),
        budget=budget,
        otari=dict(
            copies=13,
            yen=4680,
            source="https://www1.touki.or.jp/getting-started/",
            sha256=hashfile(T / "fees"),
        ),
    )
    write(inp.B71_R10, inp.stamped(inp.B71_R10, data))
    print(data["counts"], budget)


if __name__ == "__main__":
    publish()
