"""Montana 261–327. Exact-footprint comparisons, never claim or tier writes."""

import sys, os, json, itertools, hashlib
from unittest.mock import patch
import snowrecon_rank_mt63 as prev
from snowrecon_rank_mt63 import m, old, n, b, rb, e, sh, transform, save, read, Path

W = e.ROOT / ".west/r65"
OUT = e.D / "snowrecon_us_rank_mt65"
CARD = e.DOC / "rank-mt65.json"
FIRST = (294, 321, 324)
RANKS = (
    261,
    265,
    270,
    271,
    276,
    282,
    283,
    285,
    290,
    294,
    297,
    298,
    299,
    300,
    304,
    305,
    315,
    316,
    319,
    321,
    324,
    326,
    327,
)


def init():
    prev.W = W
    prev.init()
    m.RANKS = RANKS


def decks():
    fs = read(e.DOC / "fs-edge/mt.json")
    index = m.decks()
    for path in ["swmt/index.json", "colorado/montana-index.json"]:
        index.update({r["snowrecon_id"]: r for r in read(e.DOC / path)["rows"]})
    index.update({r["snowrecon_id"]: r for r in fs["rows"] + fs["improvements"]})
    return index


def floors():
    idx = decks()
    fits = {}
    for s in sorted(m.sites(), key=lambda x: x["rank"] not in FIRST):
        k = s["id"]
        f = fits[k] = old.fit(sh.geometry.shape(idx[k]["geometry"]))
        print(s["rank"], k, f["n"], f["r2"], f["floor_m"], flush=True)
    save(W / "fits", fits)


def sites():
    fits = read(W / "fits")
    return [s for s in m.sites() if fits[s["id"]]["floor_m"] is not None]


def collect():
    for s in sites():
        k = str(s["rank"])
        d = W / k
        d.mkdir(exist_ok=True)
        if (d / "geo").exists():
            continue
        geo = rb.collect(dict(id=k, lots=s["lots"]))
        print(k, len(geo), len(read(W / (k + ".ledger"))), flush=True)
        save(d / "geo", geo)


def maps():
    prev.maps()


def grid():
    jobs = {}
    for s in sites():
        k = str(s["rank"])
        geo = read(W / k / "geo")
        area = sh.union_all([sh.geometry.shape(v) for v in geo.values()])
        m.require_floor(old.fit(area))
        jobs[k] = n.row(k, area)
    save(W / "jobs", jobs)
    from concurrent.futures import ThreadPoolExecutor

    def acquire(k):
        rb.disk()
        e.acquire(k)
        for suffix in [".info", ".npy"]:
            dest = W / k / ("block" + suffix)
            if not dest.exists():
                os.link(W / (k + suffix), dest)

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(acquire, jobs))


def land():
    for s in sites():
        k = str(s["rank"])
        d = W / k
        if not (d / "state").exists():
            m.lands(k)
        with patch.object(b, "W", d), patch.object(prev, "W", d):
            geo = b.geometry()
            if not (d / "surface").exists():
                surface = m.sma(sh.union_all(list(geo.values())))
                save(d / "surface", sh.geometry.mapping(surface))
            surface = sh.geometry.shape(read(d / "surface"))
            for i in geo:
                m.compare_sources(d, i, i + ".sources", surface)
            if not (d / "usfs").exists():
                prev.forest()


def cad():
    merged = {}
    for s in sites():
        k = str(s["rank"])
        merged.update(read(W / k / "geo"))
    save(W / "geo", merged)
    import snowrecon_mt59_screen as screen

    screen.W = W
    save(W / "blocks", {"combined": dict(geo=merged)})
    if not (W / "areas").exists():
        screen.polygons()
    screen.run()
    for s in sites():
        k = str(s["rank"])
        with patch.object(
            m,
            "read",
            lambda p: (
                read(W / (k + ".ledger")) if p == W / "r135-0.ledger" else read(p)
            ),
        ):
            m.flags()
        (W / "flags").replace(W / k / "flags")


def rule10():
    prev.rule10()


def clusters():
    import requests

    prefixes = ("07407", "56439", "56406", "07383")
    new = {i for s in m.sites() for i in s["lots"] if i.startswith(prefixes)}
    ids = sorted(
        {
            i
            for s in read(W / "ranks")["sites"]
            if s["rank"] <= 327
            for i in s["lots"]
            if i.startswith(prefixes) and len(i) == 17 and i.isdigit()
        }
    )
    with patch.object(requests, "get", rb.checked):
        rec = {
            r["PARCELID"]: (g, n.ob.normalize(r["OwnerName"]))
            for r, g in n.w.raw(
                b.URL,
                ["PARCELID", "OwnerName"],
                "PARCELID IN (" + ",".join(map(repr, ids)) + ")",
            )
        }
    assert set(rec) == set(ids), set(ids) - set(rec)
    graph = {i: set() for i in ids}
    links = {}
    for i, j in itertools.combinations(ids, 2):
        p, u = rec[i]
        q, v = rec[j]
        if i[:5] != j[:5] and not p.intersects(q):
            continue
        fn = n.w.projector(p.centroid.x)[0]
        c = b.contact(transform(fn, p), transform(fn, q))
        same = m.block([u, v])
        if same and c["connected"]:
            graph[i].add(j)
            graph[j].add(i)
        links[n.key([i, j])] = dict(**c, same_block=same)
    groups = {}
    for group in sorted(n.ob.groups(graph, sorted(new))):
        if len(group) < 2:
            continue
        f = old.fit(sh.union_all([rec[i][0] for i in group]))
        groups[n.key(group)] = f
    print(
        len(ids),
        len(links),
        len(groups),
        [k for k, v in groups.items() if v["floor_m"]],
    )
    save(
        W / "clusters",
        dict(prefixes=prefixes, roots=sorted(new), links=links, groups=groups),
    )


import numpy as np


def work(task):
    k, key, p, roads = task
    d = W / k
    target = d / (key + ".result")
    if target.exists():
        return
    z, t = m.raster(d)
    r = m.evaluate(d, key, p, z, t, roads)
    save(target, r)


def audit(s):
    from concurrent.futures import ProcessPoolExecutor

    k = str(s["rank"])
    d = W / k
    with patch.object(b, "W", d):
        geo = b.geometry()
    ledger = read(W / (k + ".ledger"))
    g, links = prev.graph(geo, ledger)
    layers = {i: read(W / (i + ".sources")) for i in geo}
    screen = read(W / "rule10")
    match = read(W / "match")
    z, t = m.raster(d)
    meta = read(d / "block.info")
    assert hashlib.sha256(z.tobytes()).hexdigest() == meta["sha256"]
    with patch.object(prev, "W", d), patch.object(prev, "U", s["lots"][0]):
        clipped, details = prev.private(d, geo, z, t)
    roads = n.roads(sh.union_all(list(geo.values())), geo[s["lots"][0]].centroid.x)
    jobs = []
    rows = {}
    travel = []
    for ids in sorted(n.ob.groups(g, s["lots"]), key=lambda x: (len(x), x)):
        key = n.key(ids)
        bad = [i for i in ids if not m.permitted(layers[i])]
        r = rows[key] = dict(lots=ids, held_lots=bad, claim=False, promote=False)
        if bad:
            r["status"] = "boundary_review"
            continue
        assert prev.screened(ids, screen, match)
        if not b.connection(ids, clipped)["connected"]:
            r["status"] = "disconnected_after_public_clip"
            continue
        p = sh.union_all([clipped[i] for i in ids])
        f = old.fit(p)
        m.require_floor(f)
        r.update(
            fit=f,
            forest_m=min(details[i]["forest_m"] for i in ids),
            corner=max(
                (details[i]["high"] for i in ids if details[i]["high"]),
                key=lambda v: v["elevation_m"],
                default=None,
            ),
        )
        travel.append([key, None, None, sh.geometry.mapping(p)])
        jobs.append((k, key, p, roads))
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(work, jobs))
    access = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", travel)]
    )
    for _, key, p, _ in jobs:
        r = rows[key]
        result = read(d / (key + ".result"))
        assert result.pop("fit")["floor_m"] == r["fit"]["floor_m"]
        r.update(result, getting_there_km=n.travel(access, key))
    save(
        d / "audit",
        dict(
            id=s["id"],
            roots=s["lots"],
            ledger=ledger,
            layers=layers,
            links=links,
            details=details,
            grid=meta,
            layouts=rows,
            flags=read(d / "flags"),
        ),
    )


def meagher():
    audit(sites()[0])


def deer():
    audit(sites()[1])


def native():
    for s in sites():
        k = str(s["rank"])
        if not (W / (k + ".info")).exists():
            continue
        with patch.object(m, "A", W / k):
            m.native()
        (W / "native").replace(W / k / "native")


def triage():
    OUT.mkdir(exist_ok=True)
    idx = decks()
    fits = read(W / "fits")
    access = read(e.ROOT / "docs/snowrecon_access.json")
    c = read(W / "clusters")
    assert all(not f["floor_m"] for f in c["groups"].values())
    cards = {}
    rows = {}
    for s in m.sites():
        uid = s["id"]
        f = fits[uid]
        r = idx[uid]
        travel = n.travel(access, uid)
        row = rows[uid] = dict(**s, fit=f, getting_there_km=travel)
        if f["floor_m"] is not None:
            row.update(evidence=str(s["rank"]) + ".json")
            continue
        ret = r["return_15_25_m"]
        src = {
            "swmt": "swmt/index.json",
            "central-mt": "colorado/montana-index.json",
            "west-us": "panhandle/index.json",
        }[s["tab"]]
        row.update(
            outcome="no_R0_floor",
            vertical_m=None,
            days=None,
            prior=dict(source="docs/snowrecon_us/" + src, lots=s["lots"], return_m=ret),
        )
        why = "too few stations" if f["n"] < 6 else "r² below 0.4"
        lines = cards[uid] = [
            f"Rank {s['rank']} · unverified, {why}. R0 has {f['n']} stations and r² {f['r2']}. Requires 6 or more stations and r² ≥ 0.4. Floor, vertical and days unknown.",
            f"Prior terrain only · {ret} m return ({ret-150:+} m against 150 m). No new lidar.",
        ]
        if set(s["lots"]) & set(c["roots"]):
            groups = [g for g in c["groups"] if set(g.split("+")) & set(s["lots"])]
            lines.append(
                f"Cluster check · {len(groups)} connected same-block combinations up to five lots. None has a qualifying R0 floor."
            )
            for key, v in c["links"].items():
                if not set(key.split("+")) & set(s["lots"]) or v["gap_m"] > 0:
                    continue
                note = (
                    "corner only"
                    if not v["connected"]
                    else (
                        "same block"
                        if v["same_block"]
                        else "different or unknown block"
                    )
                )
                lines.append(f"{key} · {v['shared_m']} m shared, {note}.")
        lines.append(m.distances(travel))
    assert len(rows) == 23
    save(OUT / "ranking.json", dict(sha=read(W / "ranks")["sha"], sites=m.sites()))
    save(OUT / "clusters.json", c)
    save(W / "rows", rows)
    save(W / "lines", cards)


def citations():
    path = "snowrecon_us_neighbour_lidar_msla_meagher.json"
    site = read(e.D / path)["sites"]["FSE-41-MT-8D1F445629539F15"]
    rows = {}
    for r in site["layouts"]:
        key = n.key([i.split(":")[1] for i in r["lots"]])
        rows[key] = dict(
            id=r["snowrecon_id"],
            tier=r["proposed_tier"],
            floor_m=r["floor_m"],
            **{
                i: r["metrics"][i]
                for i in ("return_m", "vert_above_floor_m", "days", "steep_max_run_m")
            },
        )
    return dict(
        source="data/" + path,
        pr=391,
        parent="FSE-41-MT-8D1F445629539F15",
        ledger_count=len(site["inventory"]["rows"]),
        layouts=rows,
    )


def ql2():
    import snowrecon_rank_mt61 as prior

    c = read(prior.OUT / "deerlodge.json")["msl"]["projects"]
    assert all(not prior.independent(v["controls"]) for v in c.values())
    return dict(
        source="data/snowrecon_us_rank_mt61/deerlodge.json",
        accepted=False,
        controls={k: v["controls"] for k, v in c.items()},
    )


def roles(d, audit):
    with patch.object(b, "W", d):
        geo = b.polygons()
    surface = sh.geometry.shape(read(d / "surface"))
    geo = {i: p.difference(surface) for i, p in geo.items()}
    lon = geo[audit["roots"][0]].centroid.x
    fn = n.w.projector(lon)[0]
    roads = n.roads(sh.union_all(list(geo.values())), lon)
    gaps = {i: transform(fn, p).distance(roads) for i, p in geo.items()}
    for r in audit["layouts"].values():
        lots = r["lots"]
        r["road_gaps_m"] = {i: gaps[i] for i in lots}
        if r["status"] != "measured":
            continue
        endpoints = {}
        for name in ("cat", "return"):
            line = r["routes"][name]["line"]
            if not line:
                continue
            for label, xy in [
                ("start", line["polyline"][0]),
                ("end", line["polyline"][-1]),
            ]:
                endpoints[name + "_" + label] = [
                    i for i in lots if geo[i].covers(sh.Point(xy))
                ]
        r["route_lots"] = endpoints


def publish():
    from collections import Counter

    cards = read(W / "lines")
    rows = read(W / "rows")
    rule = read(W / "rule10")
    cad = read(W / "match")
    for s in sites():
        uid = s["id"]
        k = str(s["rank"])
        d = W / k
        a = read(d / "audit")
        a["native"] = read(d / "native")
        roles(d, a)
        layouts = a["layouts"]
        root = n.key(s["lots"])
        r = layouts[root]
        row = rows[uid]
        f = row["fit"]
        measured = {key: v for key, v in layouts.items() if v["status"] == "measured"}
        counts = Counter(v.get("assessment", v["status"]) for v in layouts.values())
        print(k, counts, flush=True)
        a.update(root=root, counts=dict(counts), affiliation="unresolved")
        lines = cards[uid] = [
            f"Rank {k} · R0 floor {f['floor_m']} m from {f['n']} stations, r² {f['r2']}. {len(a['ledger'])} parcels checked including the original lots. {len(a['layers'])} eligible in the same recorded block."
        ]
        if k == "294":
            prior = a["prior"] = citations()
            before = prior["layouts"][root]
            assert before["id"] == uid
            lines.append(
                f"Earlier #391 pass on these four lots · held the parent floor at {before['floor_m']} m. Return {before['return_m']} m, supported vertical {before['vert_above_floor_m']} m and {before['days']} days. The exact footprint’s R0 floor is {f['floor_m']-before['floor_m']} m higher. Published tier unchanged."
            )
            lines.append(
                "Lidar comparisons · "
                + ", ".join(
                    str(total) + " " + status
                    for status, total in sorted(counts.items())
                )
                + "."
            )

            def comparison_order(key):
                v = measured[key]
                return (
                    -sum(
                        not gate["pass"]
                        for name, gate in v["gates"].items()
                        if name != "steep"
                    ),
                    all(v["routes"][route]["clear"] for route in ("cat", "return")),
                    v["vertical_m"],
                    v["return_m"],
                    -len(v["lots"]),
                    -v["road_m"],
                )

            best = m.best(measured) or max(measured, key=comparison_order)
            road_touch = max(
                (
                    key
                    for key, v in measured.items()
                    if len(v["lots"]) <= 3 and v["road_m"] == 0
                ),
                key=comparison_order,
            )
            a["road_touch"] = road_touch
            a["comparison"] = best
            a["reconciliation"] = dict(
                floor_change_m=f["floor_m"] - before["floor_m"],
                return_change_m=r["return_m"] - before["return_m"],
                vertical_change_m=r["vertical_m"] - before["vert_above_floor_m"],
                days_change=r["days"] - before["days"],
            )
            if max(x["vertical_m"] for x in measured.values()) < 145:
                peak = max(x["vertical_m"] for x in measured.values())
                lines.append(
                    f"Best snow-supported vertical {peak} m, {150-peak} m below 150 m and {145-peak} m outside the 5 m discretion range. Steepness did not decide this result."
                )
            row.update(outcome=r["assessment"], comparison=best, promote=False)
            for key in dict.fromkeys([root, best, road_touch]):
                v = measured[key]
                lines.extend(prev.describe(key, v))
                lines.append(
                    f"Return base · {', '.join(v['route_lots']['return_end']) or 'unresolved'}. Nearest road lot · {min(v['road_gaps_m'],key=v['road_gaps_m'].get)}."
                )
                corner = v["corner"]
                if corner:
                    lines.append(
                        f"Highest private forest-edge cell · {corner['lot']}, {corner['elevation_m']} m elevation, {corner['distance_m']} m from forest."
                    )
                else:
                    lines.append("No private forest-edge cell found within 5 m.")
            lines.append(
                "Improvement flag on 47169809101010000. Corner-only neighbour 47169805101010000 has both improvement and high-value flags and is excluded."
            )
            lines.append(
                "Earlier four-lot PAD-US easement screen · 0.02216754651193381% mapped overlap. Winter evidence covers the MDT segment only. Local access, recorded type, deed limits, land exchange and sale status unknown. Separate layouts have no independent title or winter verification."
            )
        else:
            a["ql2"] = ql2()
            prior = next(
                v
                for v in read(e.D / "snowrecon_us_fs_edge_mt_lidar.json")["rows"]
                if v["snowrecon_id"] == uid
            )
            assert [v.split(":")[1] for v in prior["lots"]] == s["lots"]
            a["prior"] = dict(
                source="data/snowrecon_us_fs_edge_mt_lidar.json",
                lots=s["lots"],
                tier=prior["tier"],
                return_10m=prior["return_10m"],
            )
            assert all(v["missing"] == v["required"] for v in layouts.values())
            row.update(outcome="pending_lidar", promote=False)
            lines.extend(
                [
                    f"Pending lidar · 0 of {r['required']:,} required cells on {root}. All {len(layouts)} layouts lack usable USGS elevations. Neither Montana QL2 project passed both controls in #510. No substitution.",
                    f"Earlier 10 m return {prior['return_10m']} m is context only. Forest gap {r['forest_m']} m. High point, routes, steepness, exposure, supported vertical and capacity on lidar unknown.",
                    "Recorded type, deed limits, land exchange, easements, winter access and sale status unknown.",
                    m.distances(r["getting_there_km"]),
                ]
            )
        for i, layers in sorted(a["layers"].items()):
            if any(v["area_m2"] for v in layers.values()):
                lines.append(
                    i
                    + " · public depth / width (m) · "
                    + ", ".join(
                        f"{name.upper()} {v['depth_m']} / {v['width_m']}"
                        for name, v in layers.items()
                    )
                    + "."
                )
        distance = min(rule["lots"][i]["openskimap"]["nearest_m"] for i in s["lots"])
        lines.append(
            f"Affiliation unresolved. No cadastral match or match among {rule['extracts']['MT']['selected']} IRS organizations. Nearest mapped operating footprint {distance} m from the ranked layout. Official perimeter, subdivision status and developer ties unknown. No promotion."
        )
        if k == "324":
            lines.append(
                "Corner-only neighbour 30137709101010000 cannot connect the site. No improvement or high-value flags."
            )
        save(OUT / (k + ".json"), a)
    save(OUT / "sites.json", rows)
    save(OUT / "screen.json", dict(cadastral=cad, **rule))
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
    save(CARD, cards)


if __name__ in ("__main__", "__mp_main__"):
    rb.W = b.W = e.WORK = W
if __name__ == "__main__":
    init()
    for cmd in sys.argv[1:]:
        globals()[cmd]()
