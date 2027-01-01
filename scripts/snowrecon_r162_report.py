"""Publish direct evidence at the measured base. No road or registry promotion."""

from snowrecon_r162_fit import *

LEDGER = "docs/snowrecon_r162_ledger.json"


def collect():
    scope = load("scope")
    graph = load("graph")
    gs = load("permitted")
    evidence = load("evidence")
    proof = read(T / "proven")
    trials = {}
    subs = {}
    ranking = []
    for k, b, arr in trial_blocks():
        if len(b) > 400:
            continue
        key = k.replace("/", "-")
        data = read(T / ("sub" + key))
        subs[k] = data
        for g, h in data.pop("todo"):
            ref = key + "-" + "-".join(map(str, g))
            x = read(T / ("fit-" + ref))
            assert x["bound"] == h
            x["block"] = k
            x["members"] = [b[j] for j in g]
            x["areaGap"] = max(0, 30000 - x["area"])
            x["vertical"] = {}
            for label, actual, limit in [
                ("relief", h, 145),
                ("gain", x.get("actual") if x["status"] == "gain" else None, 80),
                ("median", x.get("return", {}).get("median"), 150),
                ("p25", x.get("return", {}).get("p25"), 135),
            ]:
                if actual is not None and 0 < limit - actual <= 5:
                    x["vertical"][label] = [actual, limit, limit - actual]
            if x["vertical"]:
                assert (
                    x["status"] not in ("gain", "return")
                    or x.get("return", {}).get("median", 0) < 145
                )
                x["discretion"] = "not eligible · additional gate misses"
            trials[ref] = x
            if "line" in x and "margin" in x:
                score = x["margin"] / (
                    {"pitch": 30, "cross": 8}.get(x["status"], x["limit"]) or 1
                )
                ranking.append((score, len(g), ref))
    print(
        "profiles",
        Counter(x["status"] for x in trials.values()),
        "vertical",
        Counter(y for x in trials.values() for y in x["vertical"]),
        flush=True,
    )
    estimates = m.depths(
        {
            m.opp.snow.mesh_code(*x["point"][::-1])
            for x in trials.values()
            if "point" in x
        }
    )
    for x in trials.values():
        if "point" not in x:
            continue
        code = m.opp.snow.mesh_code(*x["point"][::-1])
        x["G02-12"] = estimates["G02-12"].get(code)
        if x["vertical"] or x["status"] == "return":
            x["snow"] = m.snow(x["point"], x["z"], "Shiribeshi", estimates)
    save("profiles", (trials, subs, sorted(ranking)))
    proof.update(
        scope=scope,
        graph=graph,
        evidence=evidence,
        holds=read(T / "holds"),
        continued=read(T / "continued"),
        trials=trials,
        subsets=subs,
        ordering=sorted(ranking),
    )
    proof["disk"] = (T / "disk").read_text().splitlines()
    proof["mapPins"] = dict(osm=m.digest(CACHE / "hokkaido.osm.pbf"), ski=land.SKI.stem)
    proof["archives"] = {
        name: v
        for name, v in read(inp.R159)["pins"].items()
        if name[:5] in set(load("codes").values()) and name.endswith(".zip")
    }
    write(LEDGER, proof)


def frontier():
    trials, subs, ranking = load("profiles")
    files.update(load("native"))
    gs = load("permitted")
    codes = load("codes")
    towns = read(inp.R159)["towns"]
    tree, refs = load("roads")
    seen = set()
    cards = []
    for score, count, ref in ranking:
        if len(cards) == 20:
            break
        x = trials[ref]
        z = sh.union_all([gs[k] for k in x["members"]])
        site = geo(z)
        identity = m.few.c.digest(site)
        if identity in seen:
            continue
        seen.add(identity)
        y = detail(z, tree, refs)
        assert (
            y["status"] == x["status"]
            and abs(y["actual"] - x["actual"]) < 1e-6
            and abs(y["road"] - x["road"]) < 1e-6
        )
        seg = tree.geometries[tree.query(z, predicate="dwithin", distance=1000)]
        clip = z.intersection(sh.union_all(sh.buffer(seg, 1000, quad_segs=64)))
        raw = m.lidar.surface(site)
        grid, tf, inside = native.r3.masked(site, *raw[:2], 3)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(grid, 3))))
        mask = inside & (slope > 35)
        km = min(m.belt.distances(site).values())
        cards.append(
            dict(
                key=ref,
                id=identity,
                members=x["members"],
                count=count,
                area=z.area,
                town=towns[codes[x["members"][0]]]["name"],
                point=y["point"],
                z=y["z"],
                geometry=sh.geometry.mapping(site),
                corridor=sh.geometry.mapping(geo(clip)),
                km=km,
                band=10 * int(km // 10),
                bound=x["bound"],
                steepShare=int(mask.sum()) / int((inside & np.isfinite(slope)).sum()),
                longestM=float(m.lidar.terrain.steep_runs(grid, mask, 3)[0]),
                trial=y,
                vertical=x["vertical"],
            )
        )
        print(len(cards), ref, y["status"], y["margin"], flush=True)
    write(
        T / "triples",
        [dict(base=local(sh.Point(x["point"])).coords[0], z=x["z"]) for x in cards],
    )
    view.views()
    travel(cards, [])
    est = m.depths({m.opp.snow.mesh_code(*x["point"][::-1]) for x in cards})
    for x, v in zip(cards, read(T / "ranked")):
        x["view"] = v["view"]
        x["snow"] = m.snow(x["point"], x["z"], "Shiribeshi", est)
    write(T / "frontier", cards)


def enrich():
    d = read(LEDGER)
    cards = read(T / "frontier")
    maps = load("mapdata")
    trees = {
        k: sh.STRtree(v)
        for k, v in maps.items()
        if k in ("building", "development", "winter", "lift", "piste", "strip")
    }
    gs = {}
    for f in T.glob("01???"):
        gs.update(load(f.name))
    ids = sorted(gs)
    idx = sh.STRtree([gs[k] for k in ids])
    for x in cards:
        z = local(sh.geometry.shape(x["geometry"]))
        g = geo(z)
        ring = {}
        for i in idx.query(geo(z.buffer(6)), predicate="intersects"):
            k = ids[i]
            p = local(gs[k])
            if k in x["members"] or z.distance(p) > 5:
                continue
            cut = z.intersection(p)
            v = d["evidence"].get(k)
            ring[k] = dict(
                gap=z.distance(p),
                edge=z.boundary.intersection(p.boundary).length,
                overlap=cut.area,
                stripContacts=len(trees["strip"].query(gs[k], predicate="intersects")),
                reason=(
                    "outside frozen census"
                    if not v
                    else (
                        v["stops"] or "eligible"
                        if k in d["graph"]["membership"]
                        else "outside current component"
                    )
                ),
            )
        x["ring"] = ring
        proxy = {}
        for tag, t in trees.items():
            if tag == "strip":
                continue
            hits = t.query(geo(z.buffer(501)), predicate="intersects")
            dist = (
                sh.distance(local(t.geometries.take(hits)), z)
                if len(hits)
                else np.array([])
            )
            proxy[tag] = dict(
                on=int((dist == 0).sum()), ring=int(((dist > 0) & (dist <= 500)).sum())
            )
        x["mapped"] = proxy
        x["ski"] = [
            [name, z.distance(local(area))]
            for name, area in maps["ski"]
            if z.distance(local(area)) <= 15000
        ]
        assert not any(t == 0 for n, t in x["ski"])
    records = []
    for k, v in d["trials"].items():
        if "point" in v:
            records.append(dict(id=k, point=v["point"]))
    travel(records, [])
    for x in records:
        d["trials"][x["id"]]["travel"] = x["travel"]
    write(LEDGER, d)
    write(T / "enriched", cards)


def publish162():
    d = read(LEDGER)
    cards = read(T / "enriched")
    prior = read(inp.R161)
    subs = Counter()
    for v in d["subsets"].values():
        subs.update(v["counts"])
    rows = d["rows"]
    vertical = {
        k: dict(
            vertical=v["vertical"],
            status=v["status"],
            area=v["area"],
            road=v.get("road"),
            snow=v.get("G02-12"),
            median=v.get("return", {}).get("median"),
            p25=v.get("return", {}).get("p25"),
            votes=v.get("return", {}).get("votes"),
        )
        for k, v in d["trials"].items()
        if v["vertical"]
    }
    data = dict(
        cards=cards,
        controls=read(T / "controls"),
        atlas=read(T / "atlas"),
        log=d["log"],
        blocks=rows,
        vertical=vertical,
        subsetCounts=subs,
        trialCounts=Counter(x["status"] for x in d["trials"].values()),
        roadReviews=prior["roadReviews"],
        native=d["holds"]["plan"],
        continuation={
            k: {i: v for i, v in x.items() if i not in ("pairs", "bases", "members")}
            for k, x in d["continued"].items()
        },
    )
    write(OUT162, inp.stamped(OUT162, data))


def seal():
    """Freeze the exact post-trim edges and both sets of referral links."""
    d = read(LEDGER)
    graph = d["graph"]
    s = d["scope"]
    for k, b, arr in trial_blocks():
        if k in d["subsets"]:
            d["subsets"][k]["edges"] = [g for g in connected(arr) if len(g) == 2]
    s["proofBlocks"] = {
        k: sorted({graph["membership"][i] for i in group})
        for k, group in s["proofs"].items()
    }
    s["noRemainder"] = [k for k in s["seed"] if k not in graph["membership"]]
    s["ringFields"] = [
        "original gap m",
        "shared edge m",
        "intersection m²",
        "in scope before trimming",
    ]
    s["laneIntersection"] = len(lanes()[0].intersection(d["evidence"]))
    assert not s["laneIntersection"]
    d["sources"] = {
        k: v
        for k, v in read(inp.HOK_B71_CENSUS)["sources"].items()
        if k in ("A45shp.zip", "A13-15_01_GML.zip")
    }
    from snowrecon_candidate_book import PIN

    d["coarsePins"] = {
        k: v
        for k, v in PIN.items()
        if any(
            "N" + str(j) + "_00_E" + str(i) + "_00" in k
            for j in (42, 43)
            for i in (140, 141, 142)
        )
    }
    write(LEDGER, d)
    publish162()
