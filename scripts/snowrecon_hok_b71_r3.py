"""Native continuation of the frozen road-first sample. Never access cadastral services."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/b71r3")
import snowrecon_hok_b71_r2_measure as h
import snowrecon_hok_b71_r2_report as prev
import snowrecon_hok_b71_r3_scope as frozen_scope
from snowrecon_hok_b71_r2 import *
from concurrent.futures import ThreadPoolExecutor
from rasterio.features import geometry_mask

OUT3 = "docs/snowrecon_hok_b71_r3.json"
CACHE = h.cache.parent / "hok-b71-r3"
CACHE.mkdir(exist_ok=True)
previous_location = h.location


@lru_cache(None)
def location(key):
    f = previous_location(key)
    if f.exists() or f.with_suffix(".error").exists():
        return f
    shared = CACHE.parent / "r148" / f.name
    return shared if shared.exists() else CACHE / f.name


def acquire(keys, online):
    keys = list(dict.fromkeys(keys))
    if not keys:
        return True
    dem = keys[0].startswith("17/")
    assert all(k.startswith("17/" if dem else "16/") for k in keys)
    missing = [
        k for k in keys if not location(k).exists() and not location(k).with_suffix(".error").exists()
    ]
    if online and missing:
        remaining = (3000 if dem else 300) - len(list(CACHE.glob("dem1a*" if dem else "16-*")))
        assert remaining >= 0
        with m.r.guard(), ThreadPoolExecutor(2) as pool:
            list(pool.map(h.get, missing[:remaining]))
    return ensure_cached(keys, False)


ensure_cached = h.ensure


def start():
    h.location = location
    h.ensure = acquire
    h.init()
    d = read(prev.LEDGER)
    frozen = read(frozen_scope.FILE)
    for f, digest in frozen["prior"].items():
        assert m.digest(f) == digest
    held = set(frozen["strict"]) | set(frozen["members"]) | set(frozen["contacts"])
    assert not held.intersection(set(eligible(old.d)) - set(isolation(old.d)))
    for key, v in d["pins"].items():
        assert m.digest(location(key)) == v, key
    return d


def order(d):
    def key(j):
        sizes = [len(x) for x in d["covers"][j].get("choices", [])]
        return (*h.rank(d["triples"][j]), min(sizes, default=6), j)

    return sorted((i for i, p in enumerate(d["profiles"]) if "reason" in p), key=key)


def top(d):
    return sorted(order(d), key=lambda j: -d["triples"][j]["drop"])[:20]


def keys(x):
    a, b, _ = h.samples(x)
    return sorted({f"17/{i}/{j}" for i, j in zip(a // 256, b // 256)})


def profiles(online):
    d = start()
    seq = order(d)
    assert len(seq) == 10923
    todo = {}
    for j in seq:
        todo.update(dict.fromkeys(keys(d["triples"][j])))
        if len(todo) >= 160 or j == seq[-1]:
            acquire(todo, online)
            todo.clear()
            n = len(list(CACHE.glob("dem1a*")))
            print(j, n, flush=True)
            if n >= 3000:
                online = False
    results = {}
    for j in seq:
        x = d["triples"][j]
        missing = [k for k in keys(x) if k not in h.pins2]
        if missing:
            profile = dict(missingKeys=missing)
        else:
            profile = h.profile(x)
        results[j] = profile
    dump(T / "profiles", dict(rows=results, pins=h.pins2, errors=h.requests))


def blockers():
    d = read(prev.LEDGER)
    seq = [j for j in order(d) if not d["covers"][j].get("choices")]
    selected = sorted(seq, key=lambda j: -d["triples"][j]["bound"])[:50]
    indexes = sorted(set(selected + top(d)))
    corridors = {}
    for j in indexes:
        x = d["triples"][j]
        corridors[j] = [
            geo(sh.LineString([x["base"], x["end"]]).buffer(10, quad_segs=32)),
            geo(sh.LineString(x["path"])),
        ]
    mask = sh.box(*sh.total_bounds([g for pair in corridors.values() for g in pair])).buffer(0.001)
    print(mask.bounds, flush=True)
    data = {j: {} for j in indexes}
    trees = m.osm_layers()
    hold = {n for _, n in m.few.b.japan.LISTED}
    trees["道有林 hold"] = sh.STRtree([g for (_, name), g in m.municipalities().items() if name in hold])
    for k in ("道有林 hold", "hoan", "kokuyu", "A45", "building", "piste", "lift", "resort", "winter"):
        if k in trees:
            tree = trees[k]
        elif k == "A45":
            tree = sh.STRtree(list(prior.layer(prior.D / "A45shp.zip", mask, code="SectionofUnit")))
        else:
            tree = sh.STRtree(
                prior.load_kind(
                    m.few.b.japan.CACHE / "A13-15_01_GML.zip", k, mask, simplify=False, windowed=True
                )
            )
        for j, (g, t) in corridors.items():

            def cut(p):
                return local(
                    sh.union_all(
                        [
                            p.intersection(tree.geometries[i])
                            for i in tree.query(p, predicate="intersects")
                        ]
                    )
                )

            a = cut(g)
            data[j][k] = dict(
                ha=a.area / 1e4, track_m=cut(t).length, line_m=a.length if not a.area else None
            )
        print(k, sum(v[k]["ha"] for v in data.values()), flush=True)
    for j, v in data.items():
        cover = d["covers"][j]
        assert cover["reason"] == "no clearable cover" and cover["uncovered_m2"] > 0
        v["uncoveredHa"] = cover["uncovered_m2"] / 1e4
        v["outsideInventoryHa"] = cover["unmapped"][0] / 1e4
        v["overFiveHa"] = 0  # No containment in the full eligible inventory even without the cap.
    dump(T / "blockers", dict(top=selected, rows=data))


resample = m.lidar.resample


def masked(g, a, tf, step, off=(0, 0)):
    z, dst, inside = resample(g, a, tf, step, off)
    missing = resample(g, (~np.isfinite(a)).astype(float), tf, step, off)[0]
    z[missing > 0] = np.nan
    return z, dst, inside


def gaps():
    d = start()
    setup()
    h.init()
    results = {}
    for k, v in d["measured"].items():
        if v["stage"] != "void":
            continue
        site = old.shape(v["row"])
        assert m.r.gid(site) == k
        ks = old.dem_keys(site)
        assert set(ks) <= d["pins"].keys() and acquire(ks, False)
        src = old.batch.raw(m.lidar.tile_bounds(site, 17))
        a, tf = src[:2]

        def pixels(g):
            mask = geometry_mask(
                [core.to_metres(geo(g), 3857)], a.shape, tf, invert=True, all_touched=True
            )
            return [int(mask.sum()), int((mask & ~np.isfinite(a)).sum())]

        def witness(x):
            lift = sh.LineString([x["base"], x["end"]])
            return dict(
                base=pixels(sh.Point(x["base"])),
                lift=pixels(lift),
                corridor=pixels(lift.buffer(10)),
                track=pixels(sh.LineString(x["path"])),
            )

        witnesses = {str(j): witness(d["triples"][j]) for j in v["triples"]}
        result = results[k] = dict(
            uncached=0, coverage=v["coverage"], keys=ks, witnesses=witnesses, site=pixels(local(site))
        )
        if v["coverage"] == 0:
            fit = dict(pending="no finite interior DEM1A pixels")
        else:
            with patch.object(m.lidar, "resample", masked), patch.object(m.free, "CAP", 1000):
                fit = m.fit(site, src)
        print(k[:8], v["coverage"], len(fit.get("lines", [])), list(fit), witnesses, flush=True)
        result["fit"] = json.loads(json.dumps(fit).replace("NaN", "null"))
        dump(T / "gapfits", results)


def controls3():
    with patch("socket.socket.connect", side_effect=RuntimeError("offline")):
        c = read(CENSUS)
        assert json.loads(json.dumps(tests(c))) == read(OUT2)["controls"]
        replay()
        with patch.object(prev, "parse", lambda: None), patch.object(
            prev, "osm", lambda: None
        ), patch.object(prev, "lots", lambda: None):
            prev.restore()
        prev.verify()
        assert read(T / "replay") == read(prev.LEDGER)["replay"]
        for v in read(T / "measured").values():
            if v["stage"] == "snow":
                assert (
                    v["station"]["median"] == 193.99702364375156
                    and v["base"]["mesh"]["G02-12"] == 107
                    and v["base"]["required"] == 159.409882813857
                )


def vote(site, fit):
    """Run 148 B2. Omit void graph nodes without bridging holes or filling heights."""
    crb = m.belt.crb
    g = local(site)
    if not g.is_valid:
        g = sh.union_all([p for p in sh.get_parts(sh.make_valid(g)) if p.area])
    bits, xy, a, b, *_ = crb.prepare(g, g.bounds[:2])
    raw, tf, _ = old.batch.raw(m.lidar.tile_bounds(site, 17))

    def pixel_count(shape):
        mask = geometry_mask(
            [core.to_metres(geo(shape), 3857)], raw.shape, tf, invert=True, all_touched=True
        )
        return int((mask & ~np.isfinite(raw)).sum())

    def frame(step, off):
        z, dst, _ = masked(site, raw, tf, step, off)
        u, v = ~dst * tuple(xy.T)
        ok = np.isfinite(map_coordinates(z, [v - 0.5, u - 0.5], order=1, mode="nearest"))
        return z, dst, xy[ok], a[ok], b[ok]

    frames = [frame(step, off) for step in (2, 3, 4, 5) for off in m.lidar.OFFSETS]
    seen = {}
    trials = []
    for idx, line in enumerate(fit["lines"]):
        lift = local(sh.LineString(line["line"]))
        base = sh.Point(lift.coords[0])
        pt = base.coords[0]
        if pt not in seen:
            values = []
            voids = []
            reference = []
            for i, (grid, dst, nodes, aa, bb) in enumerate(frames):
                ds = np.linalg.norm(nodes - pt, axis=1)
                near = np.array(
                    [j for j in np.where(ds <= 10)[0] if g.covers(sh.LineString([nodes[j], pt]))], int
                )
                r = (
                    crb.search((bits, nodes, aa, bb, near, ds[near]), pt, grid, dst)
                    if len(nodes)
                    else None
                )
                values.append(r["m"] if r else 0)
                if r and r["m"]:
                    track = sh.LineString([q[:2] for q in r["path"] + r["runout"]])
                    voids.append(pixel_count(track))
                    if i == 4:
                        reference = list(geo(track).coords)
                else:
                    voids.append(None)
            summary = m.lidar.summary(values)
            votes = m.free.s.crb_station_votes(summary)
            p = line["line"][0]
            snow = m.snow(
                p, line["base_m"], "Kamikawa" if p[0] > 141.6 else "Shiribeshi", old.snow_values()
            )
            seen[pt] = dict(
                median=summary["median"],
                p25=summary["p25"],
                votes=votes,
                drops=values,
                tracks=voids,
                reference=reference,
                base=snow,
                label=old.label(snow),
            )
        t = dict(
            seen[pt],
            index=idx,
            baseVoid=pixel_count(base),
            lineVoid=pixel_count(lift),
            corridorVoid=pixel_count(lift.buffer(10)),
        )
        status = old.check_return(t["median"], t["p25"], t["votes"])
        if (
            t["baseVoid"]
            or t["lineVoid"]
            or t["corridorVoid"]
            or any(t["tracks"])
            or t["tracks"][4] is None
        ):
            status = "unresolved (void on route)"
        elif status != "return":
            status = "snow" if t["base"]["live"] != "pass" else "road pending"
        t["status"] = status
        trials.append(t)
    return trials


def votes3():
    d = start()
    setup()
    h.init()
    data = read(T / "gapfits")
    for k, r in data.items():
        if "lines" not in r["fit"]:
            assert r["coverage"] == 0 and all(
                v["base"][1] and v["track"][1] for v in r["witnesses"].values()
            )
            r.update(status="unresolved (void on route)", tracks=[None] * 16)
        else:
            trials = r["trials"] = vote(old.shape(d["measured"][k]["row"]), r["fit"])
            best = max(
                trials,
                key=lambda t: (
                    ["unresolved (void on route)", "return", "snow", "road pending"].index(t["status"]),
                    min(t["median"] - 150, t["p25"] - 135),
                    t["votes"],
                ),
            )
            r.update(status=best["status"], selected=best["index"])
            print(
                k[:8],
                r["status"],
                best["median"],
                best["p25"],
                best["votes"],
                best["tracks"],
                flush=True,
            )
    dump(T / "gaps", data)


def evidence3():
    from snowrecon_yubari_ring import getting_there
    from snowrecon_r144 import resorts

    d = start()
    setup()
    h.init()
    shapes = {}
    cards = []
    for k, r in read(T / "gaps").items():
        row = d["measured"][k]["row"]
        site = old.shape(row)
        shapes[k] = site
        members = [old.ids[j] for j in row]
        code = old.d["lots"][members[0]]["code"]
        j = d["measured"][k]["triples"][0]
        x = d["triples"][j]
        pt = x["point"]
        card = dict(
            id=k,
            lots=members,
            town=old.d["towns"][code]["town"],
            members=[sh.geometry.mapping(old.g[i]) for i in row],
            area=local(site).area,
            status=r["status"],
            coverage=r["coverage"],
            witnesses=r["witnesses"],
            line=list(geo(sh.LineString([x["base"], x["end"]])).coords),
            track=list(geo(sh.LineString(x["path"])).coords),
            contacts=old.report.contacts(code, site, members),
        )
        if "selected" in r:
            trial = r["trials"][r["selected"]]
            lift = r["fit"]["lines"][r["selected"]]
            pt = trial["base"]["point"]
            site_m = local(site)
            near = sorted((site_m.distance(local(g)), name) for name, g in resorts())[:3]
            card.update(
                line=lift["line"], track=trial["reference"], trial=trial, lift=lift, resorts=near
            )
        card.update(point=pt, osm=osm_info(local(sh.Point(pt))))
        cards.append(card)
        print(k[:8], card["town"], len(card["contacts"]), flush=True)
    for j in top(d):
        x = d["triples"][j]
        shapes[str(j)] = geo(sh.LineString([x["base"], x["end"]]).buffer(10))
    folder = Path.home() / ".cache/snowrecon/story/access"
    access = old.report.prior.access
    access.sources(folder)
    table = access.build(
        folder, [("p1-wholesite", [[k, None, None, sh.geometry.mapping(g)] for k, g in shapes.items()])]
    )
    travel = {k: getting_there(g, table, k) for k, g in shapes.items()}
    for x in cards:
        x["travel"] = travel.pop(x["id"])
    cards.sort(key=lambda x: ("trial" not in x, len(x["lots"]), x["area"]))
    dump(T / "evidence3", dict(cards=cards, travel=travel))


def nearest(pt, online):
    # Expand to a known public-road witness even when the key cap prevents
    # proving the nearest distance. Never treat that upper bound as exact.
    p = local(sh.Point(pt))
    todo = sorted((h.window(k).distance(p), k) for k in m.road_keys(pt, 12000))
    best = math.inf
    gaps = []
    result = dict(osm=osm_info(p))
    for i in range(0, len(todo), 12):
        batch = [(d, k) for d, k in todo[i : i + 12] if d <= best + 2]
        if not batch:
            break
        acquire([k for _, k in batch], online)
        for dist, k in batch:
            if k not in h.pins2:
                gaps.append((dist, k))
                continue
            for g, kind in m.roads(k):
                gap = g.distance(p)
                if gap < best:
                    best = gap
                    result.update(
                        m=gap,
                        kind=kind,
                        key=k,
                        point=list(geo(sh.ops.nearest_points(p, g)[1]).coords[0]),
                    )
    gaps = [(v, k) for v, k in gaps if v <= best + 2]
    assert best < 11990
    result.update(
        exact=not gaps, lower=min(best, gaps[0][0] - 2) if gaps else best, missing=[k for _, k in gaps]
    )
    return result


def roads3(online):
    d = start()
    data = {}
    # Complete shared tile windows together, without changing display order.
    for j in sorted(top(d), key=lambda j: -d["triples"][j]["point"][1]):
        x = d["triples"][j]
        r = nearest(x["point"], online)
        print(j, r.get("m"), r["lower"], len(r["missing"]), flush=True)
        data[j] = r
    # Only newly acquired tiles may reopen an outside cell.
    new = [k for k in h.pins2 if k.startswith("16/") and location(k).parent == CACHE]
    tree = sh.STRtree([g for k in new for g, _ in m.roads(k)])
    deferred = {}
    for k, v in d["zone"]["cells"].items():
        if v["m"] <= 1300:
            continue
        cell = local(m.opp.snow.mesh_cell(k))
        i = tree.nearest(cell)
        deferred[k] = None if i is None else cell.distance(tree.geometries[i])
    print("new roads", len(new), "reopen", sum(x is not None and x <= 1300 for x in deferred.values()))
    dump(T / "roads3", dict(data=data, new=new, deferred=deferred, pins=h.pins2, errors=h.requests))


def repeat_covers():
    d = read(prev.LEDGER)
    seq = order(d)
    dump(T / "triples", [d["triples"][i] for i in seq])
    covers()
    assert read(T / "covers") == [d["covers"][i] for i in seq]
    assert all(d["covers"][i]["reason"] == "no clearable cover" for i in seq)


LEDGER3 = OUT3.replace(".json", "_ledger.json")


def build():
    d = start()
    gaps_data = read(T / "gaps")
    prof = read(T / "profiles")
    road = read(T / "roads3")
    blocks = read(T / "blockers")
    evidence = read(T / "evidence3")
    assert len(gaps_data) == 29 and all(
        v["status"] in ("snow", "unresolved (void on route)") for v in gaps_data.values()
    )
    assert not any(v is not None and v <= 1300 for v in road["deferred"].values())
    seq = order(d)
    assert read(T / "covers") == [d["covers"][i] for i in seq]
    counts = collections.Counter()
    for j in seq:
        v = prof["rows"][str(j)]
        assert d["covers"][j]["reason"] == "no clearable cover"
        v["status"] = (
            "uncached at budget"
            if "missingKeys" in v
            else "void samples" if v["missing"] else "no clearable cover"
        )
        counts[v["status"]] += 1
    tiles = {**prof["pins"], **road["pins"]}
    for key, sha in tiles.items():
        assert m.digest(location(key)) == sha
    errors = {
        k: v
        for src in (prof, road)
        for k, v in src["errors"].items()
        if k not in tiles and v != "uncached"
    }
    output = dict(
        profiles=prof["rows"],
        gaps=gaps_data,
        order=seq,
        pins=dict(sorted(tiles.items())),
        errors=errors,
        deferred=road["deferred"],
        newRoadKeys=road["new"],
        controls=read(OUT2)["controls"],
        replay=read(T / "replay"),
    )
    dump(LEDGER3, m.inp.stamped(LEDGER3, output))
    rows = []
    for j in top(d):
        x = d["triples"][j]
        profile = prof["rows"][str(j)]
        b = m.snow(
            x["point"],
            profile.get("base", x["z"]),
            "Kamikawa" if x["point"][0] > 141.6 else "Shiribeshi",
            old.snow_values(),
        )
        r = road["data"][str(j)]
        rows.append(
            dict(
                id=str(j),
                base=b,
                label=old.label(b),
                road=r,
                point=x["point"],
                drop=x["drop"],
                bound=x["bound"],
                grade=x["grade"],
                view=x["view"],
                band=h.rank(x)[0] * 10,
                km=x["km"],
                profile=profile,
                travel=evidence["travel"][str(j)],
                line=list(geo(sh.LineString([x["base"], x["end"]])).coords),
                track=list(geo(sh.LineString(x["path"])).coords),
                corridor=sh.geometry.mapping(
                    geo(sh.LineString([x["base"], x["end"]]).buffer(10, quad_segs=32))
                ),
            )
        )
    for j in blocks["top"]:
        blocks["rows"][str(j)]["bound"] = d["triples"][j]["bound"]
    from rasterio.features import shapes

    for card in evidence["cards"]:
        site = sh.union_all([sh.geometry.shape(g) for g in card["members"]])
        raw, tf, _ = old.batch.raw(m.lidar.tile_bounds(site, 17))
        missing = (~np.isfinite(raw)).astype("uint8")
        holes = sh.union_all(
            [sh.geometry.shape(g) for g, v in shapes(missing, mask=missing.astype(bool), transform=tf)]
        )
        clipped = site.intersection(core.from_metres(holes, 3857))
        card["voidPolygons"] = [sh.geometry.mapping(g) for g in sh.get_parts(clipped) if g.area]
    summary = dict(
        reopened=sum(v is not None and v <= 1300 for v in road["deferred"].values()),
        cards=evidence["cards"],
        frontier=rows,
        blockers=blocks,
        counts=counts,
        stages=collections.Counter(v["status"] for v in gaps_data.values()),
        newDEM=len(list(CACHE.glob("dem1a*"))),
        newRoad=len(list(CACHE.glob("16-*"))),
    )
    print(counts, summary["stages"], summary["newDEM"], summary["newRoad"])
    dump(OUT3, m.inp.stamped(OUT3, summary))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "step",
        choices=[
            "prepare",
            "controls",
            "gaps",
            "profiles",
            "covers",
            "blockers",
            "roads",
            "evidence",
            "build",
        ],
    )
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.step == "prepare":
        parse()
        osm()
        lots()
    elif args.step == "gaps":
        gaps()
        votes3()
    elif args.step in ("profiles", "roads"):
        (profiles if args.step == "profiles" else roads3)(args.fetch)
    else:
        with patch("socket.socket.connect", side_effect=RuntimeError("offline")):
            dict(
                controls=controls3,
                covers=repeat_covers,
                blockers=blockers,
                evidence=evidence3,
                build=build,
            )[args.step]()
