"""Survey hold and forest-edge comparison for MT-O19, then R0-first NW ranks."""

import sys, itertools
from unittest.mock import patch
import requests
import numpy as np
import snowrecon_rank_mt55 as prev
from snowrecon_rank_mt55 import rb, b, n, e, sh, transform, read, save, old, nw
from snowrecon_rule10_us34 import classify

W = e.ROOT / ".west/r58"
OUT = e.D / "snowrecon_us_rank_mt58"
CARD = e.DOC / "rank-mt58.json"
H = read(prev.OUT / "higher.json")
BEST = H["context"]["best"]
ROOTS = BEST.split("+")
HIGH = ROOTS[-1]
RANKS = (92, 93, 94, 96, 98, 99, 118, 119, 121, 122, 129)


def init():
    prev.W = W
    prev.RANKS = RANKS
    prev.init()


def block(records):
    return bool(records) and all(records) and len(set(records)) == 1


def verify():
    data = prev.query(
        b.URL + "/query",
        where="PARCELID IN (" + ",".join(map(repr, ROOTS)) + ")",
        outFields="PARCELID,OwnerName",
        returnGeometry="false",
    )
    a = {
        r["attributes"]["PARCELID"]: r["attributes"]["OwnerName"]
        for r in data["features"]
    }
    assert set(a) == set(ROOTS)
    same = block([n.ob.normalize(a[i]) for i in ROOTS])
    save(
        W / "block",
        dict(
            status="same_owner" if same else "multi_owner_assemblage",
            classes={k: classify(v or "") for k, v in a.items()},
        ),
    )
    assert same
    geo = rb.collect(dict(id="selected", lots=ROOTS))
    d = W / "higher"
    d.mkdir(exist_ok=True)
    save(d / "geo", geo)
    print(list(geo), flush=True)
    prev.lands("higher")


def corners():
    d = W / "higher"
    with patch.object(b, "W", d):
        geo = b.polygons()
        full = b.geometry()
    f = old.fit(sh.union_all([geo[i] for i in ROOTS]))
    assert f["floor_m"] == H["measured"][BEST]["fit"]["floor_m"]
    urls = [v["url"] for v in H["grid"]["windows"] if "window" in v]
    z, t, meta = prev.grid("higher", geo, f, urls)
    print(meta["missing"], flush=True)
    assert meta["missing"] == 0
    _, info = nw.private(d, full, z, t)
    save(W / "corners", dict(lots=info, grid=meta))
    print(
        [(i, r["high"] and r["high"]["elevation_m"]) for i, r in info.items()],
        flush=True,
    )


def extend():
    d = W / "higher"
    corners = read(W / "corners")
    lots = corners["lots"]
    meta = corners["grid"]
    x, _, _, y = meta["bounds"]
    z = np.load(d / "block.npy", mmap_mode="r")
    t = b.a.Affine(1, 0, x, 0, -1, y)
    with patch.object(b, "W", d):
        geo = b.polygons()
    area = sh.union_all(list(geo.values()))
    roads = n.roads(area, area.centroid.x)
    assert roads is not None
    ext = {}
    for i, r in lots.items():
        if (
            i in ROOTS
            or not r["high"]
            or r["high"]["elevation_m"] <= lots[HIGH]["high"]["elevation_m"]
        ):
            continue
        key = n.key([*ROOTS, i])
        nw.check_prior([key])
        assert key not in H["measured"] and key not in read(n.OUT / "layouts.json")
        p = sh.union_all([geo[k] for k in key.split("+")])
        assert old.allowed(prev.O, old.fit(p), {})
        rb.disk()
        row = nw.measure(d, key, p, z, t, roads)
        print(
            key,
            row.get("assessment"),
            row.get("return_m"),
            row.get("vertical_m"),
            row.get("days"),
            flush=True,
        )
        row["terrain_assessment"] = row.pop("assessment")
        row.update(status="boundary_review", comparison_only=True)
        ext[key] = row
        save(W / "extensions", ext)


def floors():
    prev.floors()


def clusters():
    new = prev.sites()
    earlier = list(read(prev.OUT / "sites.json").values())
    rows = new + [
        s for s in earlier if s["lots"][0][:5] in {x["lots"][0][:5] for x in new}
    ]
    lots = [s["lots"][0] for s in rows]
    with patch.object(requests, "get", rb.checked):
        rec = {
            r["PARCELID"]: (g, n.ob.normalize(r["OwnerName"]))
            for r, g in n.w.raw(
                b.URL,
                ["PARCELID", "OwnerName"],
                "PARCELID IN (" + ",".join(map(repr, lots)) + ")",
            )
        }
    assert set(rec) == set(lots)
    links = []
    graph = {k: set() for k in lots}
    for a, c in itertools.combinations(rows, 2):
        if a not in new and a["lots"][0][:5] != c["lots"][0][:5]:
            continue
        i, j = a["lots"][0], c["lots"][0]
        p, u = rec[i]
        q, v = rec[j]
        if i[:5] != j[:5] and not p.intersects(q) and not block([u, v]):
            continue
        fn = n.w.projector(p.centroid.x)[0]
        link = b.contact(transform(fn, p), transform(fn, q))
        if link["connected"]:
            graph[i].add(j)
            graph[j].add(i)
        links.append(
            dict(
                ids=[a["id"], c["id"]],
                ranks=[a["rank"], c["rank"]],
                same_block=block([u, v]),
                **link,
            )
        )
        print(links[-1], flush=True)
    groups = {}
    for group in n.ob.groups(graph):
        if len(group) < 2 or not set(group).intersection(s["lots"][0] for s in new):
            continue
        groups[n.key(group)] = dict(
            fit=old.fit(sh.union_all([rec[i][0] for i in group])),
            same_block=block([rec[i][1] for i in group]),
        )
    save(W / "links", dict(links=links, connected=groups))


def layers():
    for i in set(read(W / "higher/geo")) - H["lots"].keys():
        prev.compare_sources(W / "higher", i, i + ".sources")


def boundary(src):
    assert set(src) == {"pad", "sma", "state"}
    within = {k: prev.permitted({k: v}) for k, v in src.items()}
    return dict(
        sources=src,
        within_5m=within,
        status="clear" if all(within.values()) else "boundary_review",
        boundary_verify=(
            "survey" if any(within.values()) and not all(within.values()) else None
        ),
    )


def prior():
    reserve = []
    low = []
    for key, r in H["groups"].items():
        if key in H["measured"]:
            continue
        if r["ceiling_m"] < 145:
            low.append(key)
        else:
            assert len(key.split("+")) > 3
            reserve.append(key)
    assert len(reserve) == 40 and len(low) == 47
    return dict(
        source="data/snowrecon_us_rank_mt55/higher.json",
        reserve=reserve,
        below_145m=low,
    )


def travel():
    from pathlib import Path

    with patch.object(b, "W", W / "higher"):
        geo = b.polygons()
    jobs = [
        [
            k,
            None,
            None,
            sh.geometry.mapping(sh.union_all([geo[i] for i in k.split("+")])),
        ]
        for k in read(W / "extensions")
    ]
    access = n.access.build(
        Path.home() / ".cache/snowrecon/story/access", [("audit", jobs)]
    )
    save(W / "travel", {k: n.travel(access, k) for k, *_ in jobs})


def flags():
    from statistics import median

    ids = read(W / "selected.ledger")
    data = prev.query(
        b.URL + "/query",
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        outFields="PARCELID,TotalValue,TotalBuildingValue,GISAcres,PropType",
        returnGeometry="false",
    )
    rows = {r["attributes"]["PARCELID"]: r["attributes"] for r in data["features"]}
    assert rows.keys() == ids.keys()
    values = {
        i: r["TotalValue"] / r["GISAcres"]
        for i, r in rows.items()
        if r["TotalValue"] and r["GISAcres"]
    }
    threshold = 3 * median(values.values())
    save(
        W / "flags",
        {
            i: dict(
                improved=(r["TotalBuildingValue"] or 0) > 0
                or r["PropType"] == "Improved Property",
                high_value=values[i] >= threshold if i in values else None,
            )
            for i, r in rows.items()
            if ids[i]["block"]
        },
    )


def audit():
    ledger = read(W / "selected.ledger")
    owner = read(W / "block")
    assert owner["status"] == "same_owner"
    assert set(ledger) == set(H["contacts"]["selected"])
    summary = read(W / "corners")
    assert summary["grid"]["missing"] == 0
    assert (
        summary["lots"][HIGH]["high"]["elevation_m"]
        == H["lots"][HIGH]["high"]["elevation_m"]
    )
    overlays = {**H["overlaps"], **{p.stem: read(p) for p in W.glob("*.sources")}}
    decisions = {k: boundary(v) for k, v in overlays.items()}
    extensions = read(W / "extensions")
    travel_by_key = read(W / "travel")
    for k, r in extensions.items():
        r["getting_there_km"] = travel_by_key[k]
        assert set(ROOTS) < set(k.split("+"))
        (added,) = set(k.split("+")) - set(ROOTS)
        assert decisions[added]["status"] == "boundary_review"
    return dict(
        site="MT-O19",
        lots=ROOTS,
        recorded_block=owner,
        flags=read(W / "flags"),
        ledger=ledger,
        prior=prior(),
        boundary=decisions,
        status=decisions[HIGH]["status"],
        boundary_verify=decisions[HIGH]["boundary_verify"],
        source_grid_sha256=H["grid"]["sha256"],
        comparison=H["measured"][BEST],
        forest=summary,
        extensions=extensions,
        getting_there_km=H["context"]["travel"][BEST],
        promote=False,
    )


def corner_lines(a):
    src = a["boundary"][HIGH]["sources"]
    cell = a["forest"]["lots"][HIGH]["high"]
    r = a["comparison"]
    exp = r["exposure"]["avalanche_exposure"]
    lines = [
        f"Boundary review · verify by survey. PAD-US {src['pad']['depth_m']} m deep, BLM SMA {src['sma']['depth_m']} m, Montana public layer {src['state']['depth_m']} m. Only the last two meet 5 m. No governing source selected.",
        f"One recorded block · {BEST}. All three lots checked. {len(a['ledger'])-3} adjoining lots. The 40 larger reserves and 47 height exclusions in #489 contain no better 1–3 lot layout.",
        f"High lot {HIGH} · {cell['elevation_m']} m cell, {cell['distance_m']} m from mapped national forest. Above the return, {exp['area_m2']} m² of exposure reaches {exp['steepest_deg']}°. Terrain comparison only.",
    ]
    for k, v in a["extensions"].items():
        (i,) = set(k.split("+")) - set(ROOTS)
        c = a["forest"]["lots"][i]["high"]
        lines.append(
            f"With {i} · boundary review · forest corner {c['elevation_m']} m at {c['distance_m']} m. Terrain only · {v['terrain_assessment']}, {v['return_m']} m return, {v['vertical_m']} m above floor, {v['days']:.3f} days."
        )
        lines.append(
            f"{v['steep_pct']:.3f}% over 35°, longest section {v['steep_max_run_m']:.3f} m. Cat clear: {v['routes']['cat']['clear']}. Return clear: {v['routes']['return']['clear']}. Exposure above return {v['exposure']['avalanche_exposure']['area_m2']} m²."
        )
        vals = a["boundary"][i]["sources"]
        lines.append(
            f"Added lot public depth · PAD-US {vals['pad']['depth_m']} m, BLM SMA {vals['sma']['depth_m']} m, Montana {vals['state']['depth_m']} m. Survey required."
        )
        lines.append(distances(v["getting_there_km"]))
    return lines


def distances(t):
    return f"Distances in km · airstrip {t['strip']}, public airport {t['public']}, airline {t['airline']}, major {t['major']}, town {t['town']}, 50k city {t['city50k']}, 100k city {t['city100k']}."


def publish():
    OUT.mkdir(exist_ok=True)
    a = audit()
    save(OUT / "alternate.json", a)
    save(
        OUT / "handoff.json",
        dict(
            site="MT-O19",
            lots=ROOTS,
            block=read(W / "block"),
            status=a["status"],
            boundary_verify=a["boundary_verify"],
            promote=False,
            getting_there_km=a["getting_there_km"],
            road=H["road"],
            review=[
                "Resolve governing public boundary by survey",
                "Confirm owner type, title and exchange restrictions, easements, winter road, sale and resort screen. Unknown until verified.",
            ],
        ),
    )
    lines = corner_lines(a)
    cards = {"MT-O19": lines}
    sites = prev.sites()
    save(OUT / "ranking.json", dict(sha=read(W / "ranks")["sha"], sites=sites))
    cross = read(W / "links")
    save(OUT / "cross.json", cross)
    assert all(v["fit"]["floor_m"] is None for v in cross["connected"].values())
    fits = read(W / "fits")
    access = read(e.ROOT / "docs/snowrecon_access.json")
    terrain = {
        r["snowrecon_id"]: r for r in read(e.DOC / "panhandle/index.json")["rows"]
    }
    report = {}
    for s in sites:
        uid = s["id"]
        f = fits[uid]
        assert f["floor_m"] is None and not old.allowed(s, f, {})
        r = terrain[uid]
        t = n.travel(access, uid)
        ret = r["return_15_25_m"]
        report[uid] = dict(
            **s,
            fit=f,
            outcome="no_R0_floor",
            vertical_m=None,
            days=None,
            getting_there_km=t,
            terrain_source="panhandle/index.json",
            return_m=ret,
            relief_m=r["drop"],
            steep_max_run_m=r["steep_max_run_m"],
        )
        lines = cards[uid] = [
            f"R0 unverified · {f['n']} of 6 required stations, r² {f['r2']:.4f}. No new lidar. Floor, snow-supported vertical and capacity unknown.",
            f"Existing terrain only · {ret} m return ({ret-150:+} m against 150 m), {r['drop']} m relief, {r['steep_max_run_m']} m longest steep section.",
        ]
        for link in cross["links"]:
            if uid not in link["ids"]:
                continue
            other = next(i for i in link["ids"] if i != uid)
            if s["lots"][0][:5] != other.split("-")[-1][:5] and link["gap_m"]:
                continue
            relation = (
                "Same recorded block"
                if link["same_block"]
                else "Different or unknown block"
            )
            note = (
                f"{link['gap_m']} m gap. Disconnected."
                if link["gap_m"]
                else (
                    f"{link['shared_m']} m shared edge. Pair and connected triple each have three stations, no R0 floor."
                    if link["connected"]
                    else "Corner only · 0 m shared edge. Disconnected."
                )
            )
            lines.append(f"{other} · {relation}. {note}")
        lines.append(distances(t))
    save(OUT / "sites.json", report)
    save(CARD, cards)
    tiles = read(prev.OUT / "sources.json")["tiles"]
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
            sma=prev.top.SMA,
            tiles={v["url"]: tiles[v["url"]] for v in a["forest"]["grid"]["windows"]},
        ),
    )


if __name__ in ("__main__", "__mp_main__"):
    rb.W = b.W = e.WORK = W
if __name__ == "__main__":
    init()
    for cmd in sys.argv[1:]:
        globals()[cmd]()
