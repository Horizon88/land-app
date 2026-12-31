"""R0-first audit of Montana ranks. No mosaic or tier writes."""

import sys, json
from unittest.mock import patch
import requests
import snowrecon_us_gates as us
import snowrecon_rank_broadwater_park as rb
from snowrecon_rank_broadwater_park import e, n, b, read, save, sh, transform

W = e.ROOT / ".west/r53"
OUT = e.D / "snowrecon_us_rank_mt53"
CARD = e.DOC / "rank-mt53.json"
RANKS = (34, 37, 38, 41, 44, 45, 48)


def sites():
    return [s for s in read(W / "ranks")["sites"] if s["rank"] in RANKS]


def fit(g):
    def cached(name, url):
        return (us.sl.CACHE / name).read_text()

    with patch.object(us.sl, "fetch", cached):
        f = us.floor(g.centroid.y, g.centroid.x, 60)
    stations = [dict(id=v["id"], ghcn=v["ghcn_id"]) for v in f["stations"]]
    assert all(v["ghcn"].startswith("USS") for v in stations)
    return dict(
        lat=g.centroid.y,
        lon=g.centroid.x,
        n=f["n"],
        stations=stations,
        r2=f["r2"],
        floor_m=f["floor_m"],
        status="qualified" if f["floor_m"] is not None else "no_R0_floor",
    )


def floors():
    geo = {
        r["properties"]["parcel"]: sh.geometry.shape(r["geometry"])
        for r in read(e.ROOT / "docs/mt_parcels.geojson")["features"]
    }
    cw = {
        r["snowrecon_id"]: sh.geometry.shape(r["geometry"])
        for r in read(e.DOC / "clearwater/index.json")["rows"]
    }
    out = {}
    for s in sites():
        uid = s["id"]
        g = cw[uid] if s["rank"] == 41 else geo[s["lots"][0]]
        out[uid] = fit(g)
        print(uid, out[uid]["n"], out[uid]["r2"], out[uid]["floor_m"], flush=True)
    save(W / "floors", out)


def contacts():
    fits = read(W / "floors")
    for s in sites():
        uid = s["id"]
        assert uid in fits
        if s["rank"] == 41:
            continue  # separate blocks in the rule 10 screen
        target = W / (uid + ".geo")
        if target.exists():
            continue
        try:
            geo = rb.collect(s)
            save(target, geo)
            print(uid, len(geo), flush=True)
        except (requests.RequestException, RuntimeError) as err:
            save(
                W / (uid + ".pending"),
                dict(status="pending_retry", host=b.URL, reason=type(err).__name__),
            )


def init():
    rb.W = b.W = e.WORK = W
    b.init()


def allowed(s, f, screen):
    if s["rank"] == 41 and screen.get("status") != "clear":
        return False
    return f["floor_m"] is not None and f["n"] >= 6 and f["r2"] >= 0.4


def acquire():
    uid = "MT-O19"
    site = next(s for s in sites() if s["id"] == uid)
    f = read(W / "floors")[uid]
    assert allowed(site, f, {})
    save(W / "geo", read(W / (uid + ".geo")))
    with patch.object(b.mt, "metered", rb.checked), patch.object(
        sh, "from_geojson", lambda txt: sh.force_2d(sh.geometry.shape(json.loads(txt)))
    ):
        b.land()
    geo = b.polygons()
    job = n.row("block", sh.union_all(list(geo.values())))
    save(W / "jobs", {"block": job})
    rb.disk()
    e.acquire("block")


def measure():
    import snowrecon_rank_nw as nw
    from functools import partial
    import numpy as np
    from pathlib import Path

    site = next(s for s in sites() if s["rank"] == 45)
    uid = site["id"]
    assert allowed(site, read(W / "floors")[uid], {})
    meta = read(W / "block.info")
    assert meta["missing"] == 0
    for win in meta["windows"]:
        if "window" not in win:
            continue
        rb.disk()
        with requests.get(
            win["url"], headers={"Range": "bytes=0-510"}, stream=True, timeout=30
        ) as resp:
            assert resp.status_code == 206
            n.locked_reserve(511)
            header = resp.raw.read(511)
            assert (
                b"LAYOUT=IFDS_BEFORE_DATA" in header
                and b"KNOWN_INCOMPATIBLE_EDITION=NO" in header
            )
            win["native"] = "USGS COG, original window, no conversion"
    x, _, _, y = meta["bounds"]
    z = np.load(W / "block.npy", mmap_mode="r")
    t = b.a.Affine(1, 0, x, 0, -1, y)
    geo = b.geometry()
    clipped, details = nw.private(W, geo, z, t)
    print(details, flush=True)
    area = sh.union_all(list(geo.values()))
    roads = n.roads(area, area.centroid.x)
    assert roads is not None
    keys = [k for k in rb.groups(site) if site["lots"][0] in k.split("+")]
    nw.check_prior(keys)
    assert not set(keys) & read(n.OUT / "layouts.json").keys()
    polys = {k: sh.union_all([clipped[i] for i in k.split("+")]) for k in keys}
    travel = n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [
            (
                "audit",
                [[k, None, None, sh.geometry.mapping(p)] for k, p in polys.items()],
            )
        ],
    )
    rows = {}
    for k, p in polys.items():
        rb.disk()
        if k.count("+") >= 3:
            rows[k] = dict(
                status="reserve", reason="four lots, beyond primary 1–3 lot comparison"
            )
            continue
        raw = {}
        analyse = b.a.analyse

        def capture(*args):
            raw.update(analyse(*args))
            return raw

        with patch.object(b.a, "road_link", partial(n.road_link, roads)), patch.object(
            b.a, "analyse", capture
        ):
            r = nw.measure(W, k, p, z, t, roads)
        r.update(
            road_link=raw.get("road_link"),
            getting_there_km=n.travel(travel, k),
            depth_m=max(details[i]["depth_m"] for i in k.split("+")),
        )
        rows[k] = r
        print(
            k,
            r["status"],
            r.get("assessment"),
            r.get("return_m"),
            r.get("vertical_m"),
            r.get("days"),
            flush=True,
        )
    save(W / "result", dict(grid=meta, details=details, layouts=rows))


def records():
    from statistics import median
    from snowrecon_rule10_us34 import classify

    result = {}
    for site in sites():
        uid = site["id"]
        ledgers = [read(W / (i + ".ledger")) for i in roots(site)]
        ids = sorted(set().union(*(x.keys() for x in ledgers)))
        fields = [
            "PARCELID",
            "OwnerName",
            "TotalValue",
            "TotalBuildingValue",
            "PropType",
        ]
        ids = [
            k for k in ids if k != "99999999999999999"
        ]  # non-unique DNRC placeholder
        fields.append("GISAcres")
        resp = rb.checked(
            b.URL + "/query",
            params=dict(
                f="json",
                returnGeometry="false",
                outFields=",".join(fields),
                where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
            ),
            timeout=35,
        )
        resp.raise_for_status()
        rows = [x["attributes"] for x in resp.json()["features"]]
        assert {r["PARCELID"] for r in rows} == set(ids)
        selected = set().union(*(read(W / (x + ".geo")).keys() for x in roots(site)))
        totals = {}
        for r in rows:
            area = r["GISAcres"] or 0
            if r["TotalValue"] and area > 0:
                totals[r["PARCELID"]] = r["TotalValue"] / area
        typical = median(totals.values()) if totals else None
        details = {}
        for r in rows:
            k = r["PARCELID"]
            if k not in selected:
                continue
            ratio = totals[k] / typical if typical and k in totals else None
            details[k] = dict(
                classification=classify(r["OwnerName"] or ""),
                built_flag=bool(
                    (r["TotalBuildingValue"] or 0) > 0
                    or r["PropType"] == "Improved Property"
                ),
                density_ratio=ratio,
                high_value=ratio >= 3 if ratio is not None else None,
            )
        assert set(details) == selected
        result[uid] = details
        print(
            uid,
            len(details),
            [k for k, v in details.items() if v["built_flag"] or v["high_value"]],
            flush=True,
        )
    save(W / "flags", result)


def roots(site):
    return (
        [site["id"] + "-" + i for i in site["lots"]]
        if site["rank"] == 41
        else [site["id"]]
    )


def best(rows, root):
    if rows[root].get("assessment") in ("pass", "steep terrain review"):
        return root
    valid = [
        k
        for k, r in rows.items()
        if r["status"] == "measured"
        and r["depth_m"] <= 5
        and r["gates"]["road"]["pass"]
        and all(r["routes"][t]["clear"] for t in ("cat", "return"))
    ]
    return max(
        valid,
        key=lambda k: (
            rows[k]["assessment"] in ("pass", "steep terrain review"),
            rows[k]["return_m"],
            -len(k),
        ),
        default=root,
    )


def terrain_line(k, r):
    if r["status"] == "reserve":
        return k + " · " + r["reason"]
    text = f"{k} · {r['return_m']} m return, {r['vertical_m']} m above floor, {r['days']:.3f} days, road {r['road_m']:.1f} m away. {r['steep_pct']:.2f}% over 35°, longest section {r['steep_max_run_m']:.2f} m, {r['exposure']['avalanche_exposure']['area_m2']} m² above return."
    if r["depth_m"] > 5:
        text += f" Boundary review · {r['depth_m']} m overlap depth."
    return text


def affiliation():
    import re

    site = next(s for s in sites() if s["rank"] == 41)
    ids = site["lots"]
    r = rb.checked(
        b.URL + "/query",
        params=dict(
            f="json",
            returnGeometry="false",
            outFields="PARCELID,OwnerName,Subdivision",
            where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        ),
        timeout=35,
    )
    r.raise_for_status()
    result = {}
    for x in r.json()["features"]:
        a = x["attributes"]
        value = a["OwnerName"] or ""
        result[a["PARCELID"]] = dict(
            association=bool(
                re.search(r"\b(HOA|HOME ?OWNERS|OWNERS ASSOCIATION)\b", value, re.I)
            ),
            club=bool(
                re.search(
                    r"\b(COUNTRY CLUB|GOLF CLUB|SKI CLUB|PRIVATE CLUB)\b", value, re.I
                )
            ),
            resort_brand=bool(
                re.search(
                    r"\b(YELLOWSTONE CLUB|BIG SKY RESORT|BOYNE RESORTS|SPANISH PEAKS MOUNTAIN CLUB|MOONLIGHT BASIN)\b",
                    value,
                    re.I,
                )
            ),
        )
    assert set(result) == set(ids)
    save(W / "terms", result)


def publish():
    OUT.mkdir(exist_ok=True)
    ranks = read(W / "ranks")
    citations = {
        43: "#406/#416 data/snowrecon_us_neighbour_evidence/layouts.json",
        47: "#414 docs/snowrecon_us/broadwater/audit.json",
    }
    save(
        OUT / "ranking.json",
        dict(
            sha=ranks["sha"],
            sites=[s for s in ranks["sites"] if s["rank"] in (*RANKS, *citations)],
            cite_only=citations,
        ),
    )
    terrain = read(e.ROOT / "docs/snowrecon_terrain.json")
    routes = read(e.ROOT / "docs/snowrecon_routes.json")
    access = read(e.ROOT / "docs/snowrecon_access.json")
    report = {}
    cards = {}
    handoff = []
    for site in sites():
        uid = site["id"]
        rank = site["rank"]
        root = site["lots"][0]
        f = read(W / "floors")[uid]
        screen = read(W / "screen") if rank == 41 else {}
        flags = read(W / "flags")[uid]
        r = report[uid] = dict(
            **site,
            fit=f,
            flags=flags,
            getting_there_km=n.travel(access, uid),
            before=dict(
                adjoining="gap",
                layouts="gap",
                forest_edge="gap",
                lidar="gap on exact lot set",
                exposure="gap",
                terrain=(
                    "done docs/snowrecon_terrain.json · legacy only"
                    if rank != 41
                    else "withheld pending rule 10"
                ),
            ),
            blocks=[],
        )
        for lot, block in zip(site["lots"], roots(site)):
            ledger = read(W / (block + ".ledger"))
            geo = {
                k: sh.geometry.shape(p) for k, p in read(W / (block + ".geo")).items()
            }
            graph = {
                i: {j for j in geo if i != j and b.connection([i, j], geo)["connected"]}
                for i in geo
            }
            keys = sorted(n.key(g) for g in n.ob.groups(graph, [lot]))
            r["blocks"].append(dict(root=lot, ledger=ledger, layouts=keys))
        lines = cards[uid] = []
        if rank == 41:
            assert (
                screen["status"] == "rule10_unresolved"
                and screen["distinct_blocks"] == 3
                and not allowed(site, f, screen)
            )
            screen["term_checks"] = read(W / "terms")
            screen["manual"].append(
                "Check the association parcel for resort subdivision and common-area restrictions. Verify improvements on the second lot."
            )
            assert all(
                not v["club"] and not v["resort_brand"]
                for v in screen["term_checks"].values()
            )
            r.update(screen=screen, outcome="pending", reason=screen["status"])
            lines.extend(
                [
                    "Madison · rule 10 unresolved. No new terrain measurement or lead.",
                    "Three distinct recorded blocks. Lot 25042620101010000 has an association flag. No mapped resort overlap or direct brand match. County zoning and corporate affiliations remain unverified.",
                ]
            )
            for k, v in screen["lots"].items():
                areas = (
                    ", ".join(str(x) for x in v["subdivision_intersections_m2"]) or "0"
                )
                lines.append(
                    f"{k} · nearest mapped winter-sports area {v['nearest']['winter_sports']['m']} m away. Subdivision intersections in m² · {areas}."
                )
        elif not allowed(site, f, screen):
            old = terrain[uid]
            ret = old["return_15_25_m"]
            r.update(
                outcome="pending",
                reason=f"no_R0_floor (n={f['n']})",
                vertical_m=None,
                days=None,
                legacy=old,
                route_context=routes[uid],
                return_margin_m=ret - 150,
            )
            lines.extend(
                [
                    f"Unverified · {f['n']} qualifying R0 stations within 60 km. Snow-supported vertical and capacity unknown.",
                    f"Existing {old['dem']} terrain only · {ret} m return ({ret-150:+} m against 150 m), {old['relief_m']} m raw relief. {old['pct_35p']}% above 35°, longest steep section {old['steep_max_run_m']} m. No new lidar, edge elevation or exposure estimate.",
                ]
            )
        else:
            assert rank == 45
            result = read(W / "result")
            rows = result["layouts"]
            key = best(rows, root)
            v = rows[key]
            assert (
                v["assessment"] == "fail"
                and v["margin_m"] >= -5
                and v["gates"]["floor"]["margin"] < -5
            )
            r.update(
                result,
                outcome="block_improvement",
                best=key,
                reason="Return improves but both vertical and return miss. No discretion.",
            )
            lines.extend(
                [
                    f"USGS 1 m · fail. Return improves from {rows[root]['return_m']} to {v['return_m']} m.",
                    f"Return misses by {-v['margin_m']} m. Vertical above floor misses by {-v['gates']['floor']['margin']} m. Two misses rule out discretion.",
                    "Steep terrain review · cat and return avoid sustained steep cells. Exposure is not a hazard rating.",
                    terrain_line(key, v),
                ]
            )
            for lot, d in result["details"].items():
                if d["high"]:
                    h = d["high"]
                    lines.append(
                        f"{lot} · edge cell {h['elevation_m']} m, {h['distance_m']} m from forest. Public overlap depth {d['depth_m']} m exceeds 5 m."
                    )
            lines.extend(terrain_line(k, row) for k, row in rows.items() if k != key)
        if f["floor_m"] is not None:
            lines.append(
                f"R0 floor {f['floor_m']} m · {f['n']} stations, r² {f['r2']:.4f}."
            )
        adjoining = set().union(
            *(block["ledger"].keys() for block in r["blocks"])
        ) - set(site["lots"])
        lines.append(
            f"{len(adjoining)} adjoining parcel records checked · {sum(len(block['layouts']) for block in r['blocks'])} connected layouts including single lots."
        )
        for k, v in flags.items():
            if v["built_flag"]:
                lines.append(k + " · improvements recorded.")
            if v["high_value"]:
                lines.append(k + " · high assessed value per hectare.")
        lines.append(
            "No new lead. Deed limits, easements, winter access and sale status unverified here."
        )
        handoff.append(
            dict(
                site=uid,
                manual=screen.get("manual", []),
                outcome=r["outcome"],
                reason=r["reason"],
                layout=r.get("best"),
                added_lots=(
                    sorted(set(r.get("best", "").split("+")) - set(site["lots"]))
                    if "best" in r
                    else []
                ),
                promote=False,
            )
        )
    save(OUT / "sites.json", report)
    save(OUT / "handoff.json", handoff)
    save(
        OUT / "sources.json",
        dict(
            dnrc=b.URL,
            pad=b.PAD,
            state=b.STATE,
            free_before=read(W / "start"),
            free_after=rb.disk(),
            df_free_bytes=list(map(int, (W / "disk").read_text().split())),
            bytes_reserved=read(W / "bytes"),
            limit=n.LIMIT,
        ),
    )
    save(CARD, cards)


if __name__ in ("__main__", "__mp_main__"):
    rb.W = b.W = e.WORK = W
if __name__ == "__main__":
    init()
    for cmd in sys.argv[1:]:
        globals()[cmd]()
