"""Montana ranks 211–260. Recheck the MT-U09 chain before the R0 screen."""

import sys, itertools, os, subprocess, json, hashlib, requests
from pathlib import Path
from unittest.mock import patch
import snowrecon_rank_mt59 as m
from snowrecon_rank_mt59 import old, n, b, rb, e, sh, transform, save, read

W = e.ROOT / ".west/r63"
OUT = e.D / "snowrecon_us_rank_mt63"
CARD = e.DOC / "rank-mt63.json"
U = "13187104101010000"
PAIR = m.PAIR
RANKS = (
    214,
    215,
    216,
    217,
    218,
    223,
    227,
    228,
    229,
    232,
    233,
    234,
    235,
    238,
    241,
    242,
    247,
    248,
    249,
    250,
    254,
    255,
    258,
)


def init():
    m.W = W
    m.RANKS = RANKS
    m.init()


def contacts():
    geo = rb.collect(dict(id="chain", lots=[U, *PAIR]))
    save(W / "geo", geo)
    print(sorted(geo))
    print(read(W / "chain.ledger")[U])


def floors():
    index = m.decks()
    index.update(
        {r["snowrecon_id"]: r for r in read(e.DOC / "swmt/index.json")["rows"]}
    )
    fits = {}
    for s in m.sites():
        uid = s["id"]
        if uid.startswith("BR-"):
            p = sh.geometry.shape(read(e.ROOT / f"docs/bitterroot/{uid}.json")["plot"])
        elif uid == "MT-U09":
            p = sh.geometry.shape(read(W / "geo")[U])
        else:
            p = sh.geometry.shape(index[uid]["geometry"])
        f = fits[uid] = old.fit(p)
        print(uid, f["n"], f["r2"], f["floor_m"], flush=True)
    save(W / "fits", fits)


def land():
    (W / "chain").mkdir(exist_ok=True)
    save(W / "chain/geo", read(W / "geo"))
    m.lands("chain")
    geo = sh.union_all([sh.geometry.shape(p) for p in read(W / "geo").values()])
    surface = m.sma(geo)
    save(W / "surface", sh.geometry.mapping(surface))
    for i in read(W / "geo"):
        m.compare_sources(W / "chain", i, i + ".sources", surface)


PIN = "7d12026f7a91306067d5f041a2173b19adf1f2a1"


def pinned(name):
    return subprocess.check_output(
        ["git", "show", PIN + ":data/snowrecon_us_club60/" + name]
    )


def maps():
    from concurrent.futures import ThreadPoolExecutor

    def fetch(item):
        k, r = item
        if (W / k).exists():
            return
        assert rb.disk() - r["bytes"] > 5 * 2**30
        with requests.get(r["url"], stream=True, timeout=120) as response:
            response.raise_for_status()
            with (W / (k + ".tmp")).open("wb") as f:
                for buf in response.iter_content(2**20):
                    n.locked_reserve(len(buf))
                    f.write(buf)
        rb.disk()
        (W / (k + ".tmp")).replace(W / k)
        print("done", k, flush=True)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(fetch, json.loads(pinned("checks.json"))["maps"].items()))


def cad():
    import snowrecon_mt59_screen as screen

    screen.W = W
    save(W / "blocks", {"chain": dict(geo=read(W / "geo"))})
    if not (W / "areas").exists():
        screen.polygons()
    screen.run()
    # Redirect the previous flag builder's ledger input only.
    with patch.object(
        m,
        "read",
        lambda p: read(W / "chain.ledger") if p == W / "r135-0.ledger" else read(p),
    ):
        m.flags()


def grid():
    m.require_floor(read(W / "fits")["MT-U09"], m.O["fit"]["floor_m"])
    prior = read(m.OUT / "layouts.json")
    m.D = W / "higher"
    m.prepare()
    m.grid()
    ref = prior["grid"]
    geo = b.geometry()
    area = sh.union_all(
        [*geo.values(), *[sh.geometry.shape(v) for v in read(m.D / "geo").values()]]
    )
    m.require_floor(old.fit(area), m.O["fit"]["floor_m"])
    save(W / "jobs", {"extended": n.row("extended", area)})
    save(W / "extended.json", [w["url"] for w in ref["windows"]])
    rb.disk()
    e.acquire("extended")
    meta = read(W / "extended.info")
    import numpy as np

    z = np.load(W / "extended.npy", mmap_mode="r")
    x, y, X, Y = meta["bounds"]
    l, h, r, t = ref["bounds"]
    assert x <= l and y <= h and X >= r and Y >= t
    part = z[Y - t : Y - h, l - x : r - x]
    print(meta, hashlib.sha256(part.tobytes()).hexdigest(), flush=True)
    assert not meta["missing"]
    # A larger reprojection can select slightly different nearest cells.
    # Record the independent survey replay, then restore #489 in align().
    assert read(W / "higher.info")["sha256"] == ref["sha256"]


def align():
    import numpy as np

    ref = m.pinned(55, "higher")["grid"]
    meta = read(W / "extended.info")
    original = read(W / "original.info")
    assert original["sha256"] == ref["sha256"] and original["bounds"] == ref["bounds"]
    x, y, X, Y = meta["bounds"]
    l, h, r, t = ref["bounds"]
    assert x <= l and y <= h and X >= r and Y >= t and not meta["missing"]
    z = np.load(W / "extended.npy", mmap_mode="r")
    target = W / "chain/block.npy"
    out = np.lib.format.open_memmap(target, mode="w+", dtype=z.dtype, shape=z.shape)
    out[:] = z
    # Preserve the survey replay on the eastern fringe, with #489 taking priority.
    survey = read(W / "higher.info")
    a, c, d, f = survey["bounds"]
    patch_grid = out[Y - f : Y - c, a - x : d - x]
    patch_grid[:] = np.load(W / "higher.npy", mmap_mode="r")
    assert hashlib.sha256(patch_grid.tobytes()).hexdigest() == survey["sha256"]
    part = out[Y - t : Y - h, l - x : r - x]
    source = np.load(W / "original.npy", mmap_mode="r")
    diff = int((~np.isclose(source, part, equal_nan=True, atol=0, rtol=0)).sum())
    part[:] = source
    out.flush()
    assert hashlib.sha256(part.tobytes()).hexdigest() == ref["sha256"]
    save(
        W / "check",
        dict(different=diff, prior=ref["sha256"], extended_sha256=meta["sha256"]),
    )
    meta["sha256"] = hashlib.sha256(out.tobytes()).hexdigest()
    save(W / "chain/block.info", meta)


def rule10():
    # Load UsaD's unmodified screen with its two relative inputs in private scratch.
    os.environ["SG_WORK"] = str(W)
    d = W / "club"
    d.mkdir(exist_ok=True)
    for name in (
        "screen60.py",
        "maps.py",
        "../snowrecon_us_mt_o19_alt/ring.json",
        "../snowrecon_us_mt_o19_alt/rule10.json",
    ):
        path = d / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(
            pinned(name)
            if "/" not in name
            else subprocess.check_output(["git", "show", PIN + ":data/" + name[3:]])
        )
    sys.path[:0] = [
        str(d),
        str(e.D / "snowrecon_us_sweetgrass_rule10"),
        str(e.D / "snowrecon_us_mt_cadastral"),
    ]
    import screen60 as screen

    screen.guarded = rb.checked
    stats, names, features = screen.index()
    ext = {}
    ref = screen.eo("MT", names, ext)
    ids = list(read(W / "geo"))
    geo, owners = screen.parcel("MT", ids)
    checks = screen.measure(geo, features)
    lots = {}
    for i in ids:
        lots[i] = dict(
            irs_eo=screen.match(owners[i], ref) if ref else "not_checked",
            openskimap=checks[i],
        )
    save(W / "rule10", dict(maps=stats, extracts=ext, lots=lots, pin=PIN))
    print(ext, flush=True)


def graph(geo, ledger):
    g = {i: set() for i in geo}
    links = {}
    for i, j in itertools.combinations(sorted(geo), 2):
        c = b.connection([i, j], geo)
        links.update(c["links"])
        if (
            c["connected"]
            and ledger[i]["block"]
            and ledger[i]["block"] == ledger[j]["block"]
        ):
            g[i].add(j)
            g[j].add(i)
    return g, links


def work(args):
    key, p, roads = args
    d = W / "chain"
    z, t = m.raster(d)
    dest = d / (key + ".result")
    if not dest.exists():
        r = m.evaluate(d, key, p, z, t, roads)
        assert r["missing"] == 0 and r["fit"]["floor_m"] == m.O["fit"]["floor_m"]
        save(dest, r)


def screened(ids, screen, match):
    return all(
        not screen["lots"][i]["openskimap"]["inside"]
        and screen["lots"][i]["irs_eo"].startswith("no_match")
        and match["lots"][i] == dict(match="no_match", inside=False)
        for i in ids
    )


def measure():
    align()
    from concurrent.futures import ProcessPoolExecutor

    d = W / "chain"
    screen = read(W / "rule10")
    match = read(W / "match")
    ledger = read(W / "chain.ledger")
    geo = b.geometry()
    layers = {i: read(W / (i + ".sources")) for i in geo}
    z, t = m.raster(d)
    clipped, details = private(d, geo, z, t)
    g, links = graph(geo, ledger)
    assert set(geo) == set(screen["lots"])
    jobs = []
    rows = {}
    travel = []
    roads = n.roads(sh.union_all(list(geo.values())), geo[U].centroid.x)
    for ids in sorted(n.ob.groups(g, [U]), key=lambda ids: (len(ids), ids)):
        key = n.key(ids)
        bad = [i for i in ids if not m.permitted(layers[i])]
        r = rows[key] = dict(lots=ids, held_lots=bad)
        if bad:
            r["status"] = "boundary_review"
            continue
        assert screened(ids, screen, match)
        p = sh.union_all([clipped[i] for i in ids])
        if not b.connection(ids, clipped)["connected"]:
            r["status"] = "disconnected_after_public_clip"
            continue
        m.require_floor(old.fit(p), m.O["fit"]["floor_m"])
        jobs.append((key, p, roads))
        travel.append([key, None, None, sh.geometry.mapping(p)])
    save(
        W / "layout_plan",
        dict(layers=layers, details=details, links=links, layouts=rows),
    )
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(work, jobs))
    access = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", travel)]
    )
    for key, p, _ in jobs:
        r = rows[key]
        r.update(
            read(d / (key + ".result")),
            getting_there_km=n.travel(access, key),
            claim=False,
            promote=False,
        )
        r["forest_m"] = min(details[i]["forest_m"] for i in r["lots"])
        r["corner"] = next(
            (details[i]["high"] for i in r["lots"] if details[i]["high"]), None
        )
    save(W / "layouts", rows)


def triage():
    OUT.mkdir(exist_ok=True)
    fits = read(W / "fits")
    index = m.decks()
    index.update(
        {r["snowrecon_id"]: r for r in read(e.DOC / "swmt/index.json")["rows"]}
    )
    access = read(e.ROOT / "docs/snowrecon_access.json")
    rows = {}
    cards = {}
    assert len(fits) == 23
    for s in m.sites():
        uid = s["id"]
        f = fits[uid]
        travel = n.travel(access, uid)
        row = rows[uid] = dict(**s, fit=f, getting_there_km=travel)
        if uid == "MT-U09":
            m.require_floor(f, m.O["fit"]["floor_m"])
            row.update(outcome="connected", evidence="chain.json")
            continue
        assert f["floor_m"] is None
        if uid.startswith("BR-"):
            r = next(
                r
                for r in read(e.ROOT / "docs/bitterroot/index.json")["rows"]
                if sorted(r["ids"]) == sorted(s["lots"])
            )
            ret = r["return_m"]
            src = "docs/bitterroot/index.json"
        else:
            ret = index[uid]["return_15_25_m"]
            src = (
                "docs/snowrecon_us/"
                + ("swmt" if s["tab"] == "swmt" else "panhandle")
                + "/index.json"
            )
        row.update(
            outcome="no_R0_floor",
            vertical_m=None,
            days=None,
            prior=dict(source=src, lots=s["lots"], return_m=ret),
        )
        reason = "too few stations" if f["n"] < 6 else "r² below 0.4"
        cards[uid] = [
            f"Rank {s['rank']} · unverified, {reason}. R0 has {f['n']} stations and r² {f['r2']}. Requires at least 6 stations and r² ≥ 0.4. Snow floor, vertical and capacity unknown.",
            f"Earlier return {ret} m ({ret-150:+} m against 150 m). No new lidar.",
            m.distances(travel),
        ]
    save(OUT / "ranking.json", dict(sha=read(W / "ranks")["sha"], sites=m.sites()))
    save(OUT / "sites.json", rows)
    save(W / "lines", cards)


def forest():
    area = sh.union_all(list(b.geometry().values()))
    svc = m.top.SMA + "/query"
    ids = m.query(
        svc,
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, area.bounds)),
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        where="ADMIN_AGENCY_CODE='USFS'",
        outFields="ADMIN_AGENCY_CODE",
        returnGeometry="false",
        returnIdsOnly="true",
    )["objectIds"]
    assert ids
    pieces = []
    for oid in ids:
        r = rb.checked(
            svc,
            params=dict(
                f="geojson",
                objectIds=oid,
                returnGeometry="true",
                outFields="ADMIN_AGENCY_CODE",
                outSR=4326,
            ),
            timeout=90,
        )
        r.raise_for_status()
        item = r.json()["features"][0]
        assert item["properties"]["ADMIN_AGENCY_CODE"] == "USFS"
        pieces.append(
            sh.make_valid(
                sh.clip_by_rect(
                    sh.geometry.shape(item["geometry"]), *area.buffer(0.003).bounds
                )
            )
        )
    save(W / "usfs", sh.geometry.mapping(sh.union_all(pieces)))


def private(d, geo, z, t):
    # Keep separate forest distances, clip the union of all public surfaces.
    layers = read(d / "pad")
    extra = [dict(forest=False, geometry=read(W / "surface"))]
    usfs = [dict(forest=True, geometry=read(W / "usfs"))]

    def data(k):
        if k == d / "pad":
            return layers + extra + usfs
        return read(k)

    with patch.object(m.nw, "read", data):
        clipped, details = m.nw.private(d, geo, z, t)
    for label, polys in [
        ("pad", [sh.geometry.shape(r["geometry"]) for r in layers if r["forest"]]),
        ("sma", [sh.geometry.shape(usfs[0]["geometry"])]),
    ]:
        fn = n.w.projector(geo[U].centroid.x)[0]
        forest = transform(fn, sh.union_all(polys))
        for i, p in clipped.items():
            details[i][label + "_nf_m"] = transform(fn, p).distance(forest)
    return clipped, details


def evidence():
    plan = read(W / "layout_plan")
    plan.pop("layouts")
    prior = m.pinned(55, "higher")
    plan["prior_bounds"] = {
        k: v for k, v in prior["groups"].items() if U in k.split("+")
    }
    ring = read(W / "chain.ledger").keys()
    plan["rank_contacts"] = {
        r["id"]: sorted(set(r["lots"]) & ring)
        for r in read(W / "ranks")["sites"]
        if set(r["lots"]) & ring
    }
    plan["prior_source"] = "data/snowrecon_us_rank_mt55/higher.json"
    ref = read(W / "original.info")
    extent = read(W / "chain/block.info")
    import numpy as np

    x, y, X, Y = extent["bounds"]
    l, h, r, t = ref["bounds"]
    tile = np.load(W / "chain/block.npy", mmap_mode="r")[Y - t : Y - h, l - x : r - x]
    replay = hashlib.sha256(tile.tobytes()).hexdigest()
    assert replay == ref["sha256"] == m.pinned(55, "higher")["grid"]["sha256"]
    plan.update(
        survey_grid=read(W / "higher.info"),
        prior_pin=m.PIN,
        identity=dict(**read(W / "check"), replay=replay),
        grid=extent,
        reference_grid=ref,
        ledger=read(W / "chain.ledger"),
        cadastral=read(W / "match"),
        screen=read(W / "rule10"),
        flags=read(W / "flags"),
        affiliation="unresolved",
        survey=read(e.D / "snowrecon_us_rank_mt61/closure.json"),
    )
    save(OUT / "chain.json", plan)
    save(
        OUT / "sources.json",
        dict(
            start_free=read(W / "start"),
            end_free=rb.disk(),
            df_free_bytes=list(map(int, (W / "disk").read_text().split())),
            bytes_reserved=read(W / "bytes"),
            limit=n.LIMIT,
            dnrc=b.URL,
            pad=b.PAD,
            state=b.STATE,
            sma=m.top.SMA,
        ),
    )
    return plan


def describe(key, r):
    exp = r["exposure"]["avalanche_exposure"]
    reason = ", ".join(
        k for k, g in r["gates"].items() if not g["pass"] and k != "steep"
    )
    routes = r["routes"]
    return [
        f"{key} · {r['assessment']} on terrain. Return {r['return_m']} m ({r['margin_m']:+} m), supported vertical {r['vertical_m']} m ({r['vertical_m']-150:+} m), {r['days']} days. Road {r['road_m']} m, base to road {r['base_road_gap_m']} m. Failed gates apart from steepness · {reason or 'none'}.",
        f"Over 35° · {r['steep_pct']:.4f}%, longest {r['steep_max_run_m']} m. Cat {'clear' if routes['cat']['clear'] else 'not clear'}, descent {'clear' if routes['return']['clear'] else 'not clear'}. Exposure above return {exp['area_m2']} m², steepest {exp['steepest_deg'] if exp['steepest_deg'] is not None else 'unknown'}°. Forest distance {r['forest_m']} m.",
        m.distances(r["getting_there_km"]),
    ]


def publish():
    from collections import Counter

    c = evidence()
    rows = read(W / "layouts")
    measured = {k: r for k, r in rows.items() if r["status"] == "measured"}
    counts = Counter(v["assessment"] for v in measured.values())
    print(counts)
    assert len(measured) == 58 and len(rows) == 109
    save(OUT / "layouts.json", rows)
    cards = read(W / "lines")
    link = lambda i, j: c["links"][n.key([i, j])]
    f = read(W / "fits")["MT-U09"]
    lines = cards["MT-U09"] = [
        f"Rank 223 · one recorded block with MT-O19. R0 floor {f['floor_m']} m from {f['n']} stations, r² {f['r2']}. The original triple remains on survey hold.",
        f"{U} touches {PAIR[1]} at a corner only (0 m shared). The gap to {PAIR[0]} is {link(U,PAIR[0])['gap_m']} m.",
    ]
    for bridge in ["13187103101020000", "13187109101020000"]:
        lines.append(
            f"Via {bridge} · {link(U,bridge)['shared_m']} m shared with MT-U09 and {link(bridge,PAIR[1])['shared_m']} m with {PAIR[1]}."
        )
    lines.extend(
        [
            f"{counts['fail']} of 58 lidar layouts failed. Another 51 layouts exceed the public boundary limit.",
            f"Affiliation unresolved. No cadastral match or IRS match among 218 organizations. Nearest mapped operating footprint to MT-U09 is {c['screen']['lots'][U]['openskimap']['nearest_m']} m. No improvement or high-value flags. Permit boundaries, subdivision and developer ties unverified. No promotion.",
            "Recorded type, deed or exchange limits, easements, winter road access and sale status unknown.",
        ]
    )
    for i, v in sorted(c["layers"].items()):
        if not m.permitted(v) or i == U:
            lines.append(
                f"{i} · public depth / width (m) · "
                + ", ".join(
                    f"{k.upper()} {r['depth_m']} / {r['width_m']}" for k, r in v.items()
                )
                + "."
            )
    both = {k: r for k, r in measured.items() if set(PAIR) <= set(r["lots"])}
    best = lambda d: m.best(d) or max(
        d, key=lambda k: (d[k]["return_m"], -len(d[k]["lots"]))
    )
    small = {k: r for k, r in measured.items() if len(r["lots"]) <= 3}
    for key in dict.fromkeys([U, best(small), best(measured), best(both)]):
        lines.extend(describe(key, measured[key]))
    save(CARD, cards)


def original():
    m.require_floor(read(W / "fits")["MT-U09"], m.O["fit"]["floor_m"])
    prior = m.pinned(55, "higher")
    d = W / "original"
    d.mkdir(exist_ok=True)
    if not (d / "geo").exists():
        geo = rb.collect(dict(id="original", lots=list(m.O["details"])))
        assert set(geo) == set(prior["lots"])
        save(d / "geo", geo)
    if not (d / "state").exists():
        m.lands("original")
    with patch.object(b, "W", d):
        geo = b.polygons()
    area = sh.union_all(list(geo.values()))
    m.require_floor(old.fit(area), m.O["fit"]["floor_m"])
    jobs = read(W / "jobs")
    jobs["original"] = n.row("original", area)
    save(W / "jobs", jobs)
    save(W / "original.json", [w["url"] for w in prior["grid"]["windows"]])
    rb.disk()
    e.acquire("original")
    meta = read(W / "original.info")
    assert (
        meta["sha256"] == prior["grid"]["sha256"]
        and meta["windows"] == prior["grid"]["windows"]
    )


if __name__ in ("__main__", "__mp_main__"):
    rb.W = b.W = e.WORK = W
if __name__ == "__main__":
    init()
    for cmd in sys.argv[1:]:
        globals()[cmd]()
