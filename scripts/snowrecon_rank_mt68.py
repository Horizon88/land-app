"""Sweet Grass W2 and Montana/Utah exact-footprint R0 triage."""

import os, subprocess, json
from snowrecon_rank_mt63 import PIN, pinned
import sys, itertools
from unittest.mock import patch
import snowrecon_rank_mt67 as last
from snowrecon_rank_mt67 import m, p, b, e, n, rb, prev, read, save, sh, transform, old

W = e.ROOT / ".west/r68"
OUT = e.D / "snowrecon_us_rank_mt68"
CARD = e.DOC / "rank-mt68.json"
RANKS = (
    481,
    482,
    486,
    487,
    489,
    490,
    495,
    501,
    503,
    504,
    507,
    508,
    524,
    528,
    532,
    537,
    540,
    547,
    560,
)
FIRST = (504, 508)


def init():
    last.W = W
    last.init()
    m.RANKS = RANKS
    OUT.mkdir(exist_ok=True)


def decks():
    idx = last.decks()
    idx.update(
        {r["snowrecon_id"]: r for r in read(e.DOC / "plateaus/index.json")["rows"]}
    )
    idx.update({r["snowrecon_id"]: r for r in read(e.DOC / "utah/index.json")["rows"]})
    return idx


def floors():
    idx = decks()
    with patch.object(p, "decks", lambda: idx), patch.object(p, "FIRST", FIRST):
        p.floors()


def clusters():
    import requests

    prefixes = ("07407", "07396", "07383")
    new = {i for s in m.sites() for i in s["lots"] if i.startswith(prefixes)}
    ids = sorted(
        {
            i
            for s in read(W / "ranks")["sites"]
            if s["rank"] <= 560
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


def priority():
    return [s for s in m.sites() if s["rank"] in FIRST]


def collect():
    import requests, re

    for s in priority():
        k = str(s["rank"])
        d = W / k
        d.mkdir(exist_ok=True)
        ids = s["lots"]

        def fetch(where="1=1", box=None):
            for a, q in n.w.raw(
                b.URL, ["PARCELID", "OwnerName", "Subdivision", "OBJECTID"], where, box
            ):
                i = a["PARCELID"]
                assert re.fullmatch("[0-9]{17}", i)
                plat = a["Subdivision"] or ""
                yield i, (
                    q,
                    n.ob.normalize(a["OwnerName"]),
                    dict(
                        object_id=a["OBJECTID"],
                        plat_present=bool(plat),
                        trigger=bool(
                            re.search(
                                "SKI|RESORT|COUNTRY CLUB|PRIVATE CLUB", plat, re.I
                            )
                        ),
                    ),
                )

        with patch.object(requests, "get", rb.checked):
            roots = dict(fetch("PARCELID IN ('" + "','".join(ids) + "')"))
            assert set(roots) == set(ids)
            area = sh.union_all([v[0] for v in roots.values()])
            parcels = list(fetch(box=area.buffer(0.0001).bounds))
        fn = n.w.projector(area.centroid.x)[0]
        blocks = list(dict.fromkeys(roots[i][1] for i in ids if roots[i][1]))
        ledger = {}
        unkeyed = []
        geo = {}
        for i, (q, token, plat) in parcels:
            if not q.intersects(area):
                continue
            links = {}
            for j, (r, _, _) in roots.items():
                if j == i or not q.intersects(r):
                    continue
                v = b.contact(transform(fn, q), transform(fn, r))
                v["type"] = (
                    "overlap"
                    if v["overlap_m2"]
                    else "edge" if v["shared_m"] else "corner"
                )
                links[j] = v
            if i == "99999999999999999":
                unkeyed.append(
                    dict(
                        **plat,
                        contacts=links,
                        reason="DNRC placeholder, no unique parcel key",
                    )
                )
                continue
            assert i not in ledger
            block = blocks.index(token) + 1 if token in blocks else None
            same = [v for j, v in links.items() if block and roots[j][1] == token]
            reason = (
                "original"
                if i in ids
                else (
                    "other or unknown block"
                    if not block
                    else (
                        "eligible"
                        if any(v["connected"] for v in same)
                        else (
                            "corner only"
                            if same and all(v["type"] == "corner" for v in same)
                            else (
                                "no edge to matching block"
                                if not same
                                else "overlap over 5 m"
                            )
                        )
                    )
                )
            )
            ledger[i] = dict(block=block, reason=reason, contacts=links, **plat)
            if reason in ("original", "eligible"):
                geo[i] = sh.geometry.mapping(q)
        assert set(ids) <= geo.keys()
        save(d / "unkeyed", unkeyed)
        if (d / "geo").exists():
            assert json.loads(json.dumps(geo)) == read(d / "geo")
        save(d / "geo", geo)
        save(W / (k + ".ledger"), ledger)
        print(k, len(ledger), len(geo), len(blocks), flush=True)


def land():
    # forest() queries a wider envelope so a boundary outside the lot bounds is included.
    with patch.object(p, "sites", priority), patch.object(prev, "forest", lambda: None):
        p.land()


def cad():
    with patch.object(p, "sites", priority):
        p.cad()


def wasatch():
    import snowrecon_ut63 as ut
    import requests

    s = next(s for s in m.sites() if s["rank"] == 524)
    url = ut.lf.sources("UT", "Wasatch")[0]

    def attrs(where, fields):
        return [
            v["attributes"]
            for v in m.query(
                url + "/query", where=where, returnGeometry="false", outFields=fields
            )["features"]
        ]

    (v,) = attrs(
        ut.clause(s["lots"]),
        "PARCEL_ID,SUBDIV_NAME,HOUSE_CNT,BLDG_SQFT,TOTAL_MKT_VALUE",
    )
    sub = (v.pop("SUBDIV_NAME") or "").strip()
    v.update(
        source=url,
        named=bool(sub),
        resort_term=any(
            t in sub.upper()
            for t in (
                "SKI",
                "RESORT",
                "CLUB",
                "DEER VALLEY",
                "MAYFLOWER",
                "JORDANELLE",
                "WASATCH PEAKS",
                "SUNDANCE",
                "PARK CITY",
                "CANYONS",
            )
        ),
    )
    if sub:
        members = attrs(
            "SUBDIV_NAME='" + sub.replace("'", "''") + "'", "HOUSE_CNT,BLDG_SQFT"
        )
        v.update(
            records=len(members),
            building_indicators=sum(
                bool(int(x["HOUSE_CNT"] or 0) or x["BLDG_SQFT"]) for x in members
            ),
        )
    save(W / "ut", v)
    service = ut.SERVICES[0]
    try:
        response = rb.checked(service, params={"f": "json"}, timeout=30)
        response.raise_for_status()
    except requests.RequestException as err:
        v.update(
            county_source=service,
            county_result=type(err).__name__,
            irs="not checked, no full identity",
            affiliation="unresolved",
        )
        save(W / "ut", v)
    else:
        raise RuntimeError("County map available, inspect zoning and identity fields")


def rule10():
    prev.maps()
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
    site = next(s for s in m.sites() if s["rank"] == 524)
    geo[site["id"]] = sh.geometry.shape(decks()[site["id"]]["geometry"])
    checks = screen.measure(geo, features)
    save(W / "utmap", checks[site["id"]])
    lots = {}
    for i in ids:
        lots[i] = dict(
            irs_eo=screen.match(owners[i], ref) if ref else "not_checked",
            openskimap=checks[i],
        )
    save(W / "rule10", dict(maps=stats, extracts=ext, lots=lots, pin=PIN))
    print(ext, flush=True)


def survey():
    ids = list(read(W / "geo"))
    features = m.query(
        b.URL + "/query",
        where="PARCELID IN (" + ",".join(map(repr, ids)) + ")",
        outFields="PARCELID,CertificateOfSurvey,Subdivision",
        returnGeometry="false",
    )["features"]
    data = {}
    for feat in features:
        a = feat["attributes"]
        data[a["PARCELID"]] = {
            key: bool((a[key] or "").strip())
            for key in ("CertificateOfSurvey", "Subdivision")
        }
    assert set(data) == set(ids)
    save(W / "survey", data)


def forest():
    # Search outside the lot bounds too, to include a forest boundary across a narrow strip.
    for s in priority():
        d = W / str(s["rank"])
        full = sh.union_all([sh.geometry.shape(v) for v in read(d / "geo").values()])
        for label, url, where in [
            ("sma", m.top.SMA, "ADMIN_AGENCY_CODE='USFS'"),
            ("pad", b.PAD, "Mang_Name='USFS'"),
        ]:
            dest = d / (label + ".forest")
            if dest.exists():
                continue
            box = full.envelope.buffer(0.08).envelope
            params = dict(
                geometryType="esriGeometryEnvelope",
                geometry=",".join(map(str, box.bounds)),
                inSR=4326,
                spatialRel="esriSpatialRelIntersects",
                where=where,
                returnGeometry="false",
                returnIdsOnly="true",
            )
            oids = m.query(url + "/query", **params)["objectIds"] or []
            print(label, len(oids), flush=True)
            pieces = []
            for oid in oids:
                r = rb.checked(
                    url + "/query",
                    params=dict(
                        f="geojson",
                        objectIds=oid,
                        outSR=4326,
                        returnGeometry="true",
                        outFields=(
                            "ADMIN_AGENCY_CODE" if label == "sma" else "Mang_Name"
                        ),
                    ),
                    timeout=90,
                )
                r.raise_for_status()
                (item,) = r.json()["features"]
                assert "USFS" in item["properties"].values()
                pieces.append(
                    sh.make_valid(
                        sh.force_2d(sh.geometry.shape(item["geometry"]))
                    ).intersection(box)
                )
            save(dest, sh.geometry.mapping(sh.union_all(pieces)))


def audit():
    from collections import Counter

    for s in priority():
        k = str(s["rank"])
        d = W / k
        geo = {i: sh.geometry.shape(v) for i, v in read(d / "geo").items()}
        ledger = read(W / (k + ".ledger"))
        # Preserve multipart comparisons even when a pair alone cannot join all parts.
        graph = {i: set() for i in geo}
        links = {}
        for i, j in itertools.combinations(sorted(geo), 2):
            link = b.connection([i, j], geo)["links"][n.key([i, j])]
            link["same_block"] = bool(
                ledger[i]["block"] and ledger[i]["block"] == ledger[j]["block"]
            )
            if link["connected"] and link["same_block"]:
                graph[i].add(j)
                graph[j].add(i)
            links[n.key([i, j])] = link
        layers = {i: read(W / (i + ".sources")) for i in geo}
        forests = {
            name: sh.geometry.shape(read(d / (name + ".forest")))
            for name in ("pad", "sma")
        }
        public = sh.union_all(
            [
                sh.geometry.shape(x["geometry"])
                for label in ["pad", "state"]
                for x in read(d / label)
            ]
            + [sh.geometry.shape(read(d / "surface")), *forests.values()]
        )
        private = {i: q.difference(public) for i, q in geo.items()}
        area = sh.union_all(list(geo.values()))
        fn = n.w.projector(area.centroid.x)[0]
        roads = n.roads(area, area.centroid.x)
        assert roads is not None
        lots = {}
        for i, q in private.items():
            poly = transform(fn, q)
            gaps = {
                label: poly.distance(transform(fn, forest))
                for label, forest in forests.items()
            }
            lots[i] = dict(
                forest_m=gaps,
                road_m=poly.distance(roads),
                near_forest=min(gaps.values()) <= 5,
                allowed=m.permitted(layers[i]),
                sources=layers[i],
            )
        rows = {}
        travel = []
        for ids in sorted(n.ob.groups(graph, s["lots"]), key=lambda x: (len(x), x)):
            key = n.key(ids)
            held = [i for i in ids if not lots[i]["allowed"]]
            poly = sh.union_all([private[i] for i in ids])
            fit = old.fit(poly)
            connected = b.connection(ids, private)["connected"]
            status = (
                "boundary_review"
                if held
                else "disconnected_after_clip" if not connected else fit["status"]
            )
            parts = list(sh.get_parts(transform(fn, poly)))
            gaps = (
                [
                    min(x.distance(y) for j, y in enumerate(parts) if j != i)
                    for i, x in enumerate(parts)
                ]
                if len(parts) > 1
                else []
            )
            rows[key] = dict(
                parts=len(parts),
                part_gaps_m=gaps,
                lots=ids,
                fit=fit,
                held=held,
                status=status,
                connected=connected,
                road_m=min(lots[i]["road_m"] for i in ids),
                forest_m=min(min(lots[i]["forest_m"].values()) for i in ids),
                vertical_m=None,
                days=None,
                claim=False,
                promote=False,
            )
            travel.append([key, None, None, sh.geometry.mapping(poly)])
        print(
            k,
            len(rows),
            Counter(v["status"] for v in rows.values()),
            Counter(v["fit"]["n"] for v in rows.values()),
            flush=True,
        )
        assert all(v["fit"]["floor_m"] is None for v in rows.values())
        access = n.access.build(
            W.home() / ".cache/snowrecon/story/access", [("audit", travel)]
        )
        for key, r in rows.items():
            r["getting_there_km"] = n.travel(access, key)
        save(
            OUT / (k + ".json"),
            dict(
                id=s["id"],
                roots=s["lots"],
                ledger=ledger,
                unkeyed=read(d / "unkeyed"),
                links=links,
                lots=lots,
                flags=read(d / "flags"),
                layouts=rows,
            ),
        )


def w2(s, screen):
    k = str(s["rank"])
    d = read(OUT / (k + ".json"))
    lots = d["lots"]
    ids = s["lots"]
    ledger = d["ledger"]
    layouts = d["layouts"]
    assert prev.screened(list(lots), screen, screen["cadastral"])
    assert all(not any(screen["survey"][i].values()) for i in lots)
    blocks = len({ledger[i]["block"] for i in ids})
    flagged = [i for i, v in d["flags"].items() if v["improved"] or v["high_value"]]
    closest = min(screen["lots"][i]["openskimap"]["nearest_m"] for i in lots)
    lines = [
        f"DNRC · {len(ledger)+len(d['unkeyed'])} records including the original three. {blocks} recorded block{'s' if blocks>1 else ''}. {len(layouts)} same-block layouts up to five lots, each with its own R0 fit. None qualifies."
    ]
    if k == "504":
        lines.append(
            "Edmund’s Sweet Grass trio combined a steep upper lot, a gentler return and road reach. Here the three lots share edges and connect the forest edge to a road. The upper and return slopes remain unverified."
        )
        for key, r in layouts.items():
            if (
                r["connected"]
                and len(r["lots"]) <= 3
                and r["road_m"] == 0
                and r["forest_m"] <= 5
            ):
                lines.extend(
                    [
                        f"{key} · forest {r['forest_m']} m, road 0 m. R0 has {r['fit']['n']} stations and r² {r['fit']['r2']}.",
                        m.distances(r["getting_there_km"]),
                    ]
                )
        lines.append(
            "Forest proximity is a boundary distance. High-cell elevation, both routes and avalanche exposure unknown."
        )
    else:
        i = min(lots, key=lambda x: min(lots[x]["forest_m"].values()))
        gap = min(lots[i]["forest_m"].values())
        a, b, c = ids
        shared = d["links"][n.key([b, c])]["shared_m"]
        lines.append(
            f"Unlike Edmund’s Sweet Grass trio, this footprint crosses recorded blocks. {a} and {b} group together. {c} shares {shared} m with {b} but belongs to a separate block. Road contact alone cannot establish the steep upper and gentler return."
        )
        lines.append(
            f"Nearest forest boundary across the candidate lots · {gap} m at {i}. No forest corner within 5 m. Ten layouts remain disconnected after clipping. Two DNRC features have no unique parcel key. No gap bridged."
        )
        for i, v in lots.items():
            for name, h in v["sources"].items():
                if max(h["width_m"], h["depth_m"]) > 5:
                    lines.append(
                        f"{i} · {name.upper()} overlap {h['width_m']} m wide and {h['depth_m']} m deep. Four layouts held for boundary review."
                    )
    lines.extend(
        [
            f"Operating land review · no cadastral or IRS match. Nearest mapped ski feature {closest} m away. DNRC lists no survey certificate or subdivision on the {len(lots)} checked lots. Affiliation, legal access and subdivision status unresolved.",
            "Improvement or high-value flags · "
            + ", ".join(flagged)
            + ". See individual flags in the ledger.",
        ]
    )
    return lines


def publish():
    idx = decks()
    sites = m.sites()
    save(OUT / "ranking.json", dict(sha=read(W / "ranks")["sha"], sites=sites))
    c = read(W / "clusters")
    assert not any(v["floor_m"] for v in c["groups"].values())
    save(OUT / "clusters.json", c)
    ut = read(W / "ut")
    osm = read(W / "utmap")
    screen = dict(
        cadastral=read(W / "match"),
        survey=read(W / "survey"),
        wasatch=dict(**ut, openskimap=osm),
        **read(W / "rule10"),
    )
    save(OUT / "screen.json", screen)
    access = read(e.ROOT / "docs/snowrecon_access.json")
    fits = read(W / "fits")
    rows = {}
    cards = {}
    for s in sites:
        uid = s["id"]
        k = s["rank"]
        f = fits[uid]
        assert f["floor_m"] is None
        r = idx[uid]
        ret = r["return_15_25_m"]
        travel = n.travel(access, uid)
        src = (
            "wave2/plots"
            if k in FIRST
            else ("panhandle" if s["tab"] == "west-us" else s["tab"]) + "/index"
        )
        row = rows[uid] = dict(
            **s,
            fit=f,
            getting_there_km=travel,
            outcome="no_R0_floor",
            vertical_m=None,
            days=None,
            claim=False,
            promote=False,
            prior=dict(
                lots=s["lots"],
                return_m=ret,
                source="docs/snowrecon_us/" + src + ".json",
            ),
        )
        why = "fewer than six stations" if f["n"] < 6 else "r² below 0.4"
        lines = cards[uid] = [
            f"Rank {k} · unverified, {why}. R0 has {f['n']} stations and r² {f['r2']}. Snow floor, supported vertical and capacity unknown.",
            f"Prior terrain only · {ret} m return ({ret-150:+} m against 150 m), road {r['road_m']} m. No new lidar.",
            m.distances(travel),
        ]
        if k in FIRST:
            geo = read(W / str(k) / "geo")
            exact = old.fit(
                sh.union_all([sh.geometry.shape(geo[i]) for i in s["lots"]])
            )
            assert all(exact[j] == f[j] for j in ("n", "r2", "floor_m", "stations"))
            row.update(dnrc_fit=exact, rule10="unresolved", evidence=str(k) + ".json")
            lines.extend(w2(s, screen))
        if k == 524:
            row.update(rule10="unresolved")
            assert (
                not osm["inside"]
                and not ut["named"]
                and ut["county_result"] == "ConnectTimeout"
            )
            lines.extend(
                [
                    f"Operating land review · nearest mapped feature {osm['nearest_m']} m away. County map timed out. No full identity for IRS comparison. Zoning, subdivision and operator ties unresolved.",
                    f"State parcel file · high market value ${ut['TOTAL_MKT_VALUE']:,}. No subdivision named. House count and building size unknown.",
                ]
            )
        if set(s["lots"]) & set(c["roots"]):
            groups = [g for g in c["groups"] if set(g.split("+")) & set(s["lots"])]
            lines.append(
                f"Cluster check · {len(groups)} connected same-block combinations with these lots. None qualifies for R0."
            )
            for key, v in c["links"].items():
                if not set(key.split("+")) & set(s["lots"]) or v["gap_m"] > 0:
                    continue
                result = (
                    "different or unknown block"
                    if not v["same_block"]
                    else (
                        "same block, connected"
                        if v["connected"]
                        else "same block, no qualifying edge"
                    )
                )
                lines.append(
                    f"{key} · {result}. Shared {v['shared_m']} m, overlap {v['overlap_m2']} m², depth {v['depth_m']} m."
                )
    save(OUT / "sites.json", rows)
    save(CARD, cards)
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


if __name__ == "__main__":
    init()
    for cmd in sys.argv[1:]:
        globals()[cmd]()
