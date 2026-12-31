"""Adams evidence and frozen regional floor triage. Never retain identity data."""

import os

import json, re, hashlib, requests
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from unittest.mock import patch
import snowrecon_rank61 as base
from snowrecon_rank61 import A, PAIR, TRIPLE, prev, h, n, nw, e, sh, transform, read, save
import snowrecon_sale_title as t

W = Path(os.getenv("INLAND_WORK", "/tmp/sr63"))
OUT = e.D / "snowrecon_us_rank63"
OLD = read(base.OUT / "sites.json")[A]
SOS = "https://sosbiz.idaho.gov/search/business"
COUNTY = "https://www.co.adams.id.us/"
MVUM = "https://data.fs.usda.gov/geodata/edw/edw_resources/shp/S_USA.MVUMRoad.zip"


def probe(url):
    w = h.folder("pages")
    rec = dict(url=url, before=nw.guard(), bytes=0)
    if url == SOS:
        if (OUT / "sources.json").exists():
            raise FileExistsError("SOS already probed")
        (w / "once").touch(exist_ok=False)
    try:
        with requests.get(url, stream=True, timeout=25, allow_redirects=url != SOS) as r:
            rec["http"] = r.status_code
            if r.status_code != 200:
                return
            data = bytearray()
            for chunk in r.iter_content(65536):
                rec["bytes"] += len(chunk)
                if len(data) > 500000000:
                    raise ValueError("budget")
                data.extend(chunk)
            if url == MVUM and data.startswith(b"PK"):
                (w / "mvum.zip").write_bytes(data)
                return
            soup = BeautifulSoup(bytes(data), "html.parser")
            if url == SOS:
                rec["challenge"] = bool(
                    re.search("captcha|cloudflare|access denied|sign in|challenge", str(soup), re.I)
                )
                rec["search_form"] = bool(soup.select("form input"))
            if url.startswith(COUNTY):
                links = [
                    urljoin(url, a["href"])
                    for a in soup.select("a[href]")
                    if re.search(
                        "clerk|recorder|roads?|winter|snow|gis map|planning|zoning|subdivision|plow",
                        a.get_text(strip=True),
                        re.I,
                    )
                ]
                rec["county_links"] = len({x for x in links if x.startswith(COUNTY)})
                rec["winter_terms"] = bool(
                    re.search("snow removal|winter maintenance|snow plow", soup.get_text(), re.I)
                )
    except requests.RequestException as ex:
        rec["error"] = type(ex).__name__
    finally:
        rec["after"] = nw.guard()
        with (w / "log").open("a") as out:
            print(json.dumps(rec), file=out)


def start():
    base.W = W
    base.configure()
    with ThreadPoolExecutor(4) as p:
        list(
            p.map(
                probe,
                [
                    SOS,
                    COUNTY,
                    COUNTY + "department/assessor/gis-maps",
                    COUNTY + "departments/planning-zoning",
                    "https://511.idaho.gov/",
                    t.GLO,
                    "https://www.idl.idaho.gov/",
                    MVUM,
                ],
            )
        )


R = {x["rank"]: x for x in read(OUT / "ranking.json")["sites"]}
REC = COUNTY + "departments/clerk-auditor-recorder"
ROAD = COUNTY + "departments/road-bridge"


def catalog():
    w = h.folder("catalog")
    searches = [
        '"Adams County" AND Idaho AND (zoning OR "planned unit" OR subdivision)',
        '"ski" AND ("permit boundary" OR "special use permit")',
        '"USFS" AND "special uses" AND "permit"',
        "orgid:1cvrwLhZRFh3okEF AND title:easements",
    ]
    for q in searches:
        d = nw.fetch(
            w,
            "https://www.arcgis.com/sharing/rest/search",
            dict(f="json", q=q + ' AND type:"Feature Service"', num=100),
        )
        print(
            q,
            d["total"],
            [
                r["title"]
                for r in d["results"]
                if re.search("ski|adams|permit|forest service|easement", r["title"], re.I)
            ][:14],
            flush=True,
        )
        save(w / str(searches.index(q)), dict(query=q, total=d["total"]))


def lots():
    w = h.folder("adams")
    rows = list(
        nw.query(
            w,
            base.ADAMS,
            "PARCEL_ID,SubDivName,SubNameLab",
            where="PARCEL_ID IN (" + ",".join(map(repr, TRIPLE.split("+"))) + ")",
        )
    )
    g = {a["PARCEL_ID"].strip(): sh.geometry.mapping(p) for a, p in rows}
    assert set(g) == set(TRIPLE.split("+")) and len(rows) == 3
    save(w / "geo", g)
    save(
        w / "subdivision",
        {
            a["PARCEL_ID"].strip(): any(base.norm(a[j]) for j in ["SubDivName", "SubNameLab"])
            for a, p in rows
        },
    )


def layouts():
    geo = nw.geometry(h.folder("adams"))
    return {k: sh.union_all([geo[j] for j in k.split("+")]) for k in [PAIR, TRIPLE]}


def routes():
    import snowrecon_county_roads as roads

    root = h.folder("roads")
    for k, p in layouts().items():
        roads.route((root, k, "ID", sh.geometry.mapping(p)))


def sales():
    sources, items = t.sales(
        [
            dict(id=k, geometry=sh.geometry.mapping(p), state="ID", lots=k.split("+"))
            for k, p in layouts().items()
        ]
    )
    save(
        W / "sale",
        dict(
            sources=[
                {k: s[k] for k in ("sha256", "file", "checked_on") if k in s}
                for s in sources
            ],
            lots={
                k: dict(
                    result=r["result"],
                    checked_on=r["checked_on"],
                    within_250m=len(r["matches"]),
                    inside=r["listed_count"],
                )
                for k, r in items.items()
            },
        ),
    )


def permit():
    w = h.folder("catalog")
    q = read(w / "1")["query"]
    d = nw.fetch(
        w,
        "https://www.arcgis.com/sharing/rest/search",
        dict(f="json", q=q + ' AND type:"Feature Service"', num=100),
    )
    for r in d["results"]:
        print(r["title"][:55], r.get("extent"), r.get("url", "")[:112], flush=True)


def chains():
    import snowrecon_top_leads as top, snowrecon_handoff_dd as hand, snowrecon_county_roads as roads

    work = h.folder("queries")
    for k in layouts():
        r = dict(id=k, state="ID", lots=k.split("+"), county="Adams")
        with patch.object(top, "route", lambda key: hand.approach(W, key)), patch.object(
            top, "parcel", lambda r: (base.ADAMS, "PARCEL_ID")
        ), patch.object(top, "dd", lambda key: dict(legal_access=dict(status="unknown"))):
            todo = [args for _, args in top.corridor(r)]
            print("jobs", len(todo), flush=True)
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(lambda args: t.query(work, *args), todo))
            a = top.chain(work, r)
            a.pop("source")
            for x in a["crossings"]:
                x["case_count"] = len(x.pop("cases"))
            a["gap_m"] = hand.approach(W, k)[1]["boundary_gap_m"]
            save(W / (k + ".chain"), a)
            print(a["total_m"], len(a["crossings"]), a["pending_retry"], flush=True)


def title():
    import snowrecon_top_leads as top

    work = h.folder("title")
    geo = nw.geometry(h.folder("adams"))
    area = layouts()[TRIPLE]
    jobs = [
        ("mlrs_acquisitions", t.MLRS, "OBJECTID", "1=1"),
        ("mlrs_historic", t.HIST, "OBJECTID", "1=1"),
        ("payette_exchange_archive", t.FS, "FID", "UPPER(Name) LIKE '%EXCHANG%'"),
        ("idl", h.IDL, "OBJECTID", "1=1"),
        ("nced", top.ce.NCED, "unique_id,eholdtype", "1=1"),
    ]
    out = {}
    for key, url, fields, where in jobs:
        data = t.query(work, url, fields, area.bounds, where)
        print(key, data.get("error"), len(data.get("features", [])), flush=True)
        out[key] = dict(
            source=url,
            status=data.get("error", "checked"),
            lots=(
                {}
                if data.get("error")
                else {
                    k: sum(p.intersection(g).area > 0 for g, a in t.features(data))
                    for k, p in geo.items()
                }
            ),
        )
        if key == "nced":
            for k, p in layouts().items():
                layers = top.easements(work, dict(id=k, state="ID"), p, {(k, "nced"): data})
                for layer in layers.values():
                    layer.pop("holder_class", None)
                layers["pad"][
                    "url"
                ] = "https://www.sciencebase.gov/catalog/item/652d4f80d34e44db0e2ee45c"
                save(W / (k + ".easements"), layers)
    save(W / "title-data", out)


def parent(i):
    with patch.object(prev, "R", R):
        return prev.polygon(i)


def triage():
    for i in R:
        if i == 157:
            continue
        p = parent(i).centroid
        f = base.fit(p.y, p.x)
        save(h.folder(i) / "fit", f)
        print(i, f["n"], f["r2"], f["floor_m"], flush=True)


def footprints():
    areas = {}
    shapes = []
    hashes = {}
    box = sh.box(-126, 38, -113, 51)
    for key in ("ski_areas", "runs", "lifts"):
        path = (
            next((base.CACHE / "openskimap").glob("78b31b*.geojson"))
            if key == "ski_areas"
            else base.CACHE / "honshu-retry" / (key + ".geojson")
        )
        sha = hashlib.sha256()
        with path.open("rb") as stream:
            for line in stream:
                sha.update(line)
                if not line.startswith(b'{"geometry"'):
                    continue
                f = json.loads(line.strip().rstrip(b","))
                p = f["properties"]
                if p["status"] != "operating":
                    continue
                if key == "ski_areas":
                    areas[p["id"]] = f["geometry"]["type"] in ("Polygon", "MultiPolygon")
                    if not areas[p["id"]]:
                        continue
                else:
                    links = [a["properties"]["id"] for a in p["skiAreas"]]
                    if links and not any(areas.get(j) is False for j in links):
                        continue
                g = sh.make_valid(sh.force_2d(sh.geometry.shape(f["geometry"])))
                if box.intersects(g):
                    shapes.append((g, key != "ski_areas"))
        hashes[key] = sha.hexdigest()
        assert hashes[key] == OLD["rule10"]["stats"][key]["sha256"]
    tree = sh.STRtree([g for g, _ in shapes])
    for i in R:
        if i == 157:
            continue
        p = parent(i)
        proj = n.w.projector(p.centroid.x)[0]
        q = transform(proj, p)
        gs = []
        for j in tree.query(p.buffer(3).envelope):
            g, line = shapes[j]
            g = transform(proj, g)
            gs.append(g.buffer(25) if line else g)
        dist = min(q.distance(x) for x in gs)
        save(
            h.folder(i) / "footprint",
            dict(distance_m=dist, inside=any(q.intersection(x).area > 0 for x in gs)),
        )
        print(i, dist, flush=True)


def outcome(foot):
    return (
        "not a lead: resort or club land"
        if foot["inside"]
        else "unresolved · official boundary and affiliation unknown"
    )


def gate(i):
    w = h.folder(i)
    f = read(w / "fit")
    if f["n"] < 6 or f["r2"] is None or f["r2"] < 0.4 or f["floor_m"] is None:
        raise ValueError("no_R0_floor")
    foot = read(w / "footprint")
    if foot["inside"]:
        raise ValueError("resort or club")
    if i != 259:
        raise ValueError("unplanned qualifying site")


def cowlitz():
    i = 259
    gate(i)
    w = h.folder(i)
    try:
        nw.fetch(w, base.COW.rsplit("/", 1)[0], dict(f="json"))
    except RuntimeError as ex:
        if str(ex) != "service 499":
            raise
    else:
        raise ValueError("Recheck county service")
    with patch.object(base, "R", R), patch.object(base, "WA", [i]):
        rows = list(nw.query(w, n.w.URLS["WA"], n.w.KEYS["WA"], bounds=parent(i).buffer(0.00025).bounds))
        geo = {str(a[n.w.KEYS["WA"]]).strip(): p for a, p in rows}
        ids = R[i]["lots"]
        area = sh.union_all([geo[k] for k in ids])
        fwd = n.w.projector(area.centroid.x)[0]
        g = {k: p for k, p in geo.items() if p.intersects(area)}
        assert all(re.fullmatch("[A-Za-z0-9-]+", k) for k in g)
        led = {
            k: dict(
                block=None,
                classification="unknown",
                contacts={
                    j: nw.contact(transform(fwd, p), transform(fwd, geo[j]))
                    for j in ids
                    if k != j and p.intersects(geo[j])
                },
            )
            for k, p in g.items()
        }
        save(
            w / "ledger",
            dict(
                source=n.w.URLS["WA"],
                parents=ids,
                ledger=led,
                reason="County ArcGIS service 499. Ownership unknown.",
            ),
        )
        save(w / "geo", {k: sh.geometry.mapping(p) for k, p in g.items()})
        save(w / "floor", read(w / "fit"))
        box = area.envelope.buffer(0.001)
        save(
            w / "pad",
            [
                dict(forest=a["Mang_Name"] == "USFS", geometry=sh.geometry.mapping(p.intersection(box)))
                for a, p in nw.query(
                    w, nw.PAD, "OBJECTID,Mang_Name", "Own_Type <> 'PVT' OR Own_Type IS NULL", box.bounds
                )
            ],
        )
        base.sma(i)
        base.tiles(i)
        base.evaluate(i)


def cross():
    w = h.folder("cross")
    old = {k for r in prev.R.values() for k in r["lots"] if k.startswith(("RP59N02W", "RP61N0"))}
    old.update(k for r in base.R.values() for k in r["lots"] if k.startswith(("RP59N02W", "RP61N0")))
    new = {k for r in R.values() for k in r["lots"] if k.startswith(("RP59N02W", "RP61N0"))}
    ids = old | new
    g = {}
    blocks = {}
    sources = {}
    for src in ["ID-Bonner", "ID-Boundary", "ID"]:
        want = {
            k
            for k in ids
            if k not in g and (src == "ID" or k.startswith("RP59") == (src == "ID-Bonner"))
        }
        if not want:
            continue
        field = n.w.KEYS[src]
        fields = (
            ["owner1", "owner2"] if src == "ID-Bonner" else ["OWNER1", "OWNER2"] if src == "ID" else []
        )
        try:
            for a, p in nw.query(
                w,
                n.w.URLS[src],
                ",".join([field] + fields),
                where=field + " IN (" + ",".join(map(repr, sorted(want))) + ")",
            ):
                k = a[field].strip()
                if k not in want:
                    continue
                g[k] = p
                sources[k] = src
                token = tuple(base.norm(a[x]) for x in fields)
                if any(token):
                    blocks[k] = token
        except Exception as ex:
            print(src, type(ex).__name__)
    links = {}
    proj = n.w.projector(parent(226).centroid.x)[0]
    for k in sorted(new):
        for j in sorted(old):
            if k not in g or j not in g:
                continue
            c = nw.contact(transform(proj, g[k]), transform(proj, g[j]))
            equal = blocks[k] == blocks[j] if k in blocks and j in blocks else None
            links[n.key([k, j])] = dict(**c, same_block=equal, handoff=bool(equal or c["gap_m"] == 0))
    save(
        w / "result",
        dict(
            previous=sorted(old),
            current=sorted(new),
            missing=sorted(ids - set(g)),
            sources=sources,
            links=links,
        ),
    )


def roads_check():
    import snowrecon_county_roads as roads

    path = read(W / "roads" / (PAIR + ".path"))
    line = sh.union_all([sh.LineString(s["line"]) for s in path["segments"]])
    out = {}
    for name in ("ITD", "itd_local"):
        url, fields = roads.EXTRA[name]
        data = t.query(h.folder("queries"), url, fields, line.buffer(0.0001).bounds)
        out[name] = dict(
            source=url,
            status=data.get("error", "checked"),
            intersecting=(
                None if data.get("error") else sum(p.intersects(line) for p, a in t.features(data))
            ),
        )
    save(W / "winter", out)


def adams():
    travel = base.travel(layouts())
    assert travel == OLD["travel_check"]
    sub = read(W / "adams/subdivision")
    status = "unresolved (boundary, zoning and development affiliation)"
    assert not any(sub.values())
    sale = read(W / "sale")
    title_data = read(W / "title-data")
    pages = nw.logs(W / "pages")["requests"]
    assert [x.get("challenge") for x in pages if x["url"] == SOS] == [True]
    assert any(x["url"] == t.GLO and x.get("http") == 401 for x in pages)
    assert any(x["url"] == MVUM and x.get("error") == "ConnectTimeout" for x in pages)
    for layer in ("mlrs_acquisitions", "payette_exchange_archive"):
        assert title_data[layer]["status"] == "checked" and not any(title_data[layer]["lots"].values())
    paths = list(t.listing_sources())
    assert len(paths) == len(sale["sources"])
    for path, source in zip(paths, sale["sources"]):
        assert hashlib.sha256((t.ROOT / path).read_bytes()).hexdigest() == source["sha256"]
    rows = {}
    lines = [
        f"Adams 157 · Resort review {status}. No promotion. One county company/LLC mailing block, recorded title unknown.",
        "No subdivision label on the three lots. County zoning and planned-unit status unknown. Idaho SOS not_checked (sosbiz.idaho.gov challenge). No applicable official permit polygon found.",
        "Deeds not_available_public · Adams Clerk, Auditor and Recorder. GLO HTTP 401. No mapped MLRS acquisition or USFS exchange in the 2020 archive. Deed limits and sale status unknown.",
        "Both approaches · 13,108.094 m to highway, mapped gap 0 m. No mapped MLRS right of way found. Legal access and winter maintenance unknown. ITD and county sources do not confirm through access. MVUM timed out.",
    ]
    for k, distances in travel.items():
        ids = k.split("+")
        lots = {j: OLD["rule10"]["lots"][j] for j in ids}
        assert base.same_block(ids, lots) and all(
            base.screen_result(x).startswith("unresolved") for x in lots.values()
        )
        nearest = min(x["nearest_m"] for x in lots.values())
        chain = read(W / (k + ".chain"))
        layers = read(W / (k + ".easements"))
        maximum = max(x["pct"] for x in layers.values() if x["pct"] is not None)
        assert layers["state"]["pct"] is None and sale["lots"][k]["within_250m"] == 0
        assert chain["gap_m"] == 0 and not any(x["case_count"] for x in chain["crossings"])
        hist = [title_data["mlrs_historic"]["lots"][j] for j in ids]
        r = OLD["layouts"][k]
        rows[k] = dict(
            rule10=status,
            nearest_m=nearest,
            rule7=dict(
                status="checked",
                classification="company_or_llc",
                mailing_blocks=1,
                recorded_title="unknown",
                deeds="not_available_public",
                recorder=REC,
                deed_limits="unknown",
                historic_intersections=hist,
                easements=layers,
                max_pct=maximum,
                label="not_verifiable",
                approach=chain,
                sale=sale["lots"][k],
                sale_status="unknown",
            ),
            getting_there_km=distances,
            exposure=r["exposure"],
            steep_max_run_m=r["steep_max_run_m"],
            source="#508 · " + k,
        )
        lines.extend(
            [
                f"{k} · operating footprint {nearest} m away. MLRS historic sales intersections in lot order {' / '.join(map(str,hist))}. No listing within 250 m in the 2026-12-31 snapshot.",
                f"Conservation map · NCED {layers['nced']['pct']}% (maximum), PAD-US {layers['pad']['pct']}%. Idaho statewide coverage not_verifiable.",
                "Getting there (km) · "
                + " · ".join(
                    f"{name} {distances[j]}"
                    for j, name in zip(
                        ["strip", "public", "airline", "major", "town", "city50k", "city100k"],
                        ["strip", "public", "airline", "major", "town", "50k", "100k"],
                    )
                ),
            ]
        )
    lines.append(
        "Triple only · IDL state ownership overlap on RP17N02E090001, 115.951 m² at 0.185 m depth. Trust restrictions unknown."
    )
    return (
        dict(
            rank=157,
            layouts=rows,
            subdivision_label=sub,
            rule10=status,
            sos="not_checked (sosbiz.idaho.gov)",
            catalog=[read(W / "catalog" / str(j)) for j in range(4)],
            title_layers=title_data,
            winter=read(W / "winter"),
            sale_sources=[
                dict(sha256=s["sha256"], checked_on=s["checked_on"], path=path)
                for s, path in zip(sale["sources"], t.listing_sources())
            ],
        ),
        lines,
    )


def regional(i, links):
    w = h.folder(i)
    foot = read(w / "footprint")
    d = dict(rank=i, fit=read(w / "fit"), footprint=foot, rule10=outcome(foot), outcome="no_R0_floor")
    if d["fit"]["floor_m"] is not None:
        gate(i)
        k = n.key(R[i]["lots"])
        d.update(read(w / "measured"))
        assert set(d["layouts"]) == {k}
        d["ledger"] = read(w / "ledger")
        d["prior_claim"] = read(e.D / "snowrecon_us_lidar_claims.json")[k]
        r = d["layouts"][k]
        d["outcome"] = r.get("assessment", r["status"])
        geo = nw.geometry(w)
        proj = n.w.projector(geo[R[i]["lots"][0]].centroid.x)[0]
        d["depths"] = {j: {} for j in k.split("+")}
        for src in ("sma", "pad"):
            layer = sh.union_all([sh.geometry.shape(x["geometry"]) for x in read(w / src)])
            for j in d["depths"]:
                cut = transform(proj, geo[j].intersection(layer))
                depth = n.ob.overlap(transform(proj, geo[j]), cut)
                d["depths"][j][src] = dict(
                    area_m2=cut.area, depth_m=depth["max_depth_m"] if depth else 0
                )
        if not prev.clear(k, d["depths"]):
            assert r["status"] == "boundary_review"
    lines = (
        base.newlines(i, d)
        if d["outcome"] == "no_R0_floor" or r["status"] == "measured"
        else [
            f"Rank {i} · {k} · {d['outcome']} · {r.get('depth_m')} m. R0 n={d['fit']['n']}, r² {d['fit']['r2']}."
        ]
    )
    lines = [s for s in lines if not s.startswith("Resort review unresolved.")]
    lines.append(f"Operating footprint {foot['distance_m']} m away · {d['rule10']}. No promotion.")
    for key, x in links.items():
        if x["handoff"] and set(key.split("+")).intersection(R[i]["lots"]):
            lines.append(
                f"Adjacent rank handoff · {key} · {x['shared_m']} m shared edge. "
                + ("Connected." if x["connected"] else "Corner only.")
                + " Same owner unknown."
            )
    return d, lines


def publish():
    base.W = W
    base.configure()
    sites = {}
    cards = {}
    sites[A], cards[A] = adams()
    cross_data = read(W / "cross/result")
    access = read(e.DOC.parent / "snowrecon_access.json")
    for i, x in R.items():
        uid = x["id"]
        if i != 157:
            sites[uid], cards[uid] = regional(i, cross_data["links"])
        sites[uid]["getting_there_km"] = n.travel(access, uid)
    runs = {w.name: nw.logs(w) for w in W.iterdir() if (w / "log").exists()}
    extra = {p.parent.name: int(p.read_text()) for p in W.glob("*/meter")}
    total = sum(r["bytes"] for r in runs.values()) + sum(extra.values())
    assert total <= 2**31
    save(
        OUT / "sources.json",
        dict(
            checked_on="2026-12-31",
            runs=runs,
            additional_bytes=extra,
            total_bytes=total,
            tiles={p.stem: read(p) for p in W.glob("*.proof")},
            free=nw.guard(),
            operating=OLD["rule10"]["stats"],
        ),
    )
    save(OUT / "sites.json", sites)
    save(
        OUT / "handoff.json",
        dict(
            UsaD=dict(
                site=A,
                layouts=[PAIR, TRIPLE],
                status="hold",
                batch=[
                    "Idaho SOS exact entity, parent and full mailing tuple (challenge at sosbiz.idaho.gov).",
                    "Obtain the official Payette permit polygon and confirm resort or club affiliation.",
                    "Check Adams zoning, PUD and recorded plats with the unsent county packet.",
                ],
            ),
            adjacency=cross_data,
        ),
    )
    save(e.DOC / "rank63.json", cards)


if __name__ == "__main__":
    # Rebuild from the acquisition directory only. Never repeat the business search.
    publish()
