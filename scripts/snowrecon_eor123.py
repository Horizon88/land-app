"""Follow unmeasured Baker substitutions before ranking new sites."""

import snowrecon_baker_native122 as b
from snowrecon_baker122 import *
from snowrecon_extension119 import replay
from snowrecon_id83 import travel

import snowrecon_eor_dd120 as dd

from collections import Counter, defaultdict
import json, gzip

D = US / "eor123"
W = ROOT / ".west/eor123"
PRE = US / "baker122"


def get(*args, **kwargs):
    with patch.object(county, "D", D):
        return county.get(*args, **kwargs)


def query(c, fields, box):
    url = read(US / "eor100/summary.json")["counties"][c]["source"]
    d = get(
        url + "/query",
        "extent " + c,
        dict(
            f="geojson",
            where="1=1",
            geometry=",".join(map(str, box)),
            geometryType="esriGeometryEnvelope",
            inSR=5070,
            outSR=5070,
            geometryPrecision=2,
            returnZ="false",
            returnM="false",
            outFields=fields,
            returnGeometry="true",
        ),
    )
    assert not d.get("exceededTransferLimit")
    return d["features"]


def start():
    W.mkdir()
    (W / ".lane-extension119").touch()
    save(D / "disk.json", dict(start=df(), requests=[], tiles=[]))
    opts = read(PRE / "alternatives.json")
    loc = read(PRE / "locations.json")
    known = {
        k: transform(fs.xy, sh.geometry.shape(p))
        for j in opts
        for k, p in loc[j]["outlines"].items()
    }
    cand = query(CODE, "FID,MapTaxlot", sh.union_all(list(known.values())).bounds)
    by = {
        v["properties"]["MapTaxlot"]: sh.make_valid(sh.geometry.shape(v["geometry"]))
        for v in cand
        if v.get("geometry")
    }
    keys = {}
    for k, g in known.items():
        hits = [j for j, p in by.items() if g.intersection(p).area / g.area > 0.99]
        assert len(hits) == 1
        keys[k] = hits[0]
    save(W / "keys", keys)
    save(W / "geometry41001", {k: by[v].wkb_hex for k, v in keys.items()})
    save(W / "groups41001.json", [list(keys)])
    with patch.multiple(b, D=D, W=W):
        b.stage()


def prepare():
    keys = read(W / "keys")
    ids = ",".join(repr(j) for j in keys.values())
    check = get(
        county.CUR + "/query",
        "Baker assessment",
        dict(
            f="json",
            where="GISKEY IN (" + ids + ")",
            outFields="GISKEY,OWNER,AVIMP,AVLAND",
            returnGeometry="false",
        ),
    )
    tokens = [
        county.identity(v["attributes"]["OWNER"], None, None)[0]
        for v in check["features"]
    ]
    assert len(tokens) == len(keys) and len(set(tokens)) == 1 and tokens[0]
    trees = masks()
    out = {}
    for k, w in read(W / "geometry41001").items():
        g = sh.from_wkb(w)
        p, cuts = permitted_footprint(
            g, {n: fs.clip(t, g.envelope.buffer(10)) for n, t in trees.items()}
        )
        assert abs(p.area - read(PRE / "contacts.json")[k]["area_m2"]) < 0.01
        out[k] = p.wkb_hex
    save(W / "land41001", out)
    save(
        D / "comparison.json",
        {k: v for k, v in read(PRE / "comparison.json").items() if k in keys},
    )
    save(
        D / "desk.json",
        [
            dict(v, id=k, added=v["lots"][2:], screen="replay")
            for k, v in read(PRE / "alternatives.json").items()
        ],
    )
    with patch.multiple(b, D=D, W=W):
        b.replay()


def acquire():
    url = read(US / "eor100/summary.json")["counties"]["41059"]["source"]
    info = get(url, "Umatilla schema", dict(f="json"))
    print(url, [r["name"] for r in info["fields"]])
    with patch.multiple(county, D=D, W=W):
        for c in ("41063", "41061"):
            if not (W / c).exists():
                a = []
                for v, g in county.pages(
                    county.SOURCES[c],
                    "missing polygons " + c,
                    "OBJECTID," + ("Taxlot" if c == "41063" else "MapTaxlot"),
                    "OBJECTID",
                    True,
                ):
                    k = (
                        str(v["OBJECTID"]) + "-" + str(v["Taxlot"])
                        if c == "41063"
                        else str(v["MapTaxlot"] or "").strip()
                    )
                    if g:
                        a.append([k, sh.make_valid(sh.geometry.shape(g)).wkb_hex])
                assert df()["free"] > 6 * 2**30
                save(W / c, a)
            if not (W / ("compare" + c)).exists():
                if c == "41063":
                    county.wallowa()
                else:
                    save(W / ("compare" + c), county.recorded(c))


def attribution():
    save(D / "precheck.json", read(PRE / "precheck.json"))
    with patch.multiple(b, D=D, W=W):
        b.account()
        ps = b.shapes()
    out = read(D / "attribution.json")
    for k, v in out.items():
        r = read(D / (k + ".json"))
        tracks = [
            transform(fs.xy, sh.LineString(p["polyline"]))
            for p in r["route"]["paths"].values()
        ]
        v["track_m"] = {
            j: sum(p.intersection(ps[j]).length for p in tracks) for j in r["lots"]
        }
        v["route_fit"] = fit(b.union(ps, [j for j, m in v["track_m"].items() if m]))
        assert v["route_fit"]["floor_m"] == r["fit"]["floor_m"]
        print(
            k,
            v["track_m"],
            [(j, a["held_vertical_days"]) for j, a in v["roles"].items()],
        )
    save(D / "attribution.json", out)


def reduced():
    with patch.multiple(b, D=D, W=W):
        ps = b.shapes()
        rows = read(D / "desk.json")[:2]
        lots = ["B02035", "B02031", "B02049", "B02050"]
        rows.append(
            dict(
                lots=lots,
                id="-".join(lots),
                fit=fit(b.union(ps, lots)),
                added=lots[1:],
                screen="replay",
            )
        )
        save(D / "desk.json", rows)
        b.replay()
    attribution()


def ends():
    with gzip.open(ROOT / "data/snowrecon_us_private90/EOR-paths.jsonl.gz") as f:
        for r in map(json.loads, f):
            if r["region"] != "Wallowas" or r["reason"] != "below top 40":
                continue
            i, j = map(int, r["id"].split(".")[0].split("_"))

            def xy(cell):
                a, x = divmod(cell, 1800)
                return i * 12000 - 2995 + 10 * x, (j + 1) * 12000 + 2995 - 10 * a

            line = sh.LineString(list(map(xy, r.pop("line"))))
            assert list(line.coords[-1]) == r["terminal"]
            yield dict(
                r,
                r_median=r["drop_m"] * cal["median"],
                r_p90=r["drop_m"] * cal["p90"],
                length_m=line.length,
            ), line


def crossings(c):
    raw = read(W / c)
    ids = [k for k, _ in raw]
    ps = [sh.from_wkb(v) for _, v in raw]
    counts = Counter(ids)
    polygons = {k: g for k, g in zip(ids, ps) if k and counts[k] == 1}
    with patch.object(county, "W", W):
        records, scores = county.join(c, polygons)
    tree = sh.STRtree(ps)
    prior = {
        k
        for x in read(US / "audit82/audit.json").values()
        if x["names"] and x["names"][0].startswith("EOR-" + c + "-")
        for k in x["lots"]
    }
    corners = [x for x in read(US / "eor100/corners.json") if x["county"] == c]
    banned = {x["lot"] for x in corners if x["status"].startswith("not a lead")}
    labels = {
        k: COUNTIES[c][0] + str(i).zfill(5)
        for i, k in enumerate(sorted(set(ids) | prior | {x["lot"] for x in corners}), 1)
    }

    def label(i):
        k = ids[i]
        return labels[k] if k in polygons else labels[k] + "X" + str(i)

    def status(k):
        token, flags = records.get(k, (None, {}))
        if k in banned:
            return "not a lead: resort or club land"
        if flags.get("public"):
            return "public"
        if flags.get("club_trigger"):
            return "resort review"
        return "comparison" if token else "ownership_unverified"

    rows = []
    graph = {}
    todo = set()
    for r, line in ends():
        if r["county"] != c:
            continue
        hits = sorted(tree.query(line, predicate="intersects"))
        todo.update(hits)
        r["crossings"] = {label(i): line.intersection(ps[i]).length for i in hits}
        r["uncovered_m"] = line.difference(sh.union_all([ps[i] for i in hits])).length
        rows.append(r)
    while todo:
        i = todo.pop()
        k = ids[i]
        l = label(i)
        if l in graph:
            continue
        ns = {}
        for j in sorted(tree.query(ps[i], predicate="intersects")):
            if j == i:
                continue
            v = ids[j]
            edge = ps[i].boundary.intersection(ps[j].boundary).length
            same = (
                status(k) == status(v) == "comparison"
                and records[k][0] == records[v][0]
            )
            ns[label(j)] = dict(
                edge_m=edge,
                status=status(v),
                same=same if status(k) == status(v) == "comparison" else None,
            )
            if same and edge > 0:
                todo.add(j)
        graph[l] = dict(
            status=status(k),
            area_m2=ps[i].area,
            match=scores.get(k),
            flags=records.get(k, (None, {}))[1],
            neighbors=ns,
        )
    save(W / ("ends" + c), rows)
    save(W / ("graph" + c), graph)
    save(
        W / ("geometry" + c),
        {label(i): p.wkb_hex for i, p in enumerate(ps) if label(i) in graph},
    )
    print(
        c,
        Counter(v["status"] for v in graph.values()),
        Counter(graph[j]["status"] for x in rows for j in x["crossings"]),
    )


def station(p):
    f = fit(p)
    if f["n"] == 5:
        f["sixth_km"] = replay(f["lat"], f["lon"])["stations"][5]["km"]
    return f


def groups(c):
    graph = read(W / ("graph" + c))
    rows = read(W / ("ends" + c))
    lines = {r["id"]: line for r, line in ends()}
    trees = masks()
    with patch.object(e, "W", W):
        idx = e.operating_index()
    ps = {}
    for k, w in read(W / ("geometry" + c)).items():
        g = sh.from_wkb(w)
        p, cuts = permitted_footprint(
            g, {n: fs.clip(t, g.envelope.buffer(10)) for n, t in trees.items()}
        )
        ps[k] = p
        graph[k].update(retained_m2=p.area, cuts=cuts, **e.screen(g, idx))
    save(W / ("land" + c), {k: p.wkb_hex for k, p in ps.items()})
    adj = defaultdict(set)
    for k, v in graph.items():
        for j, a in v["neighbors"].items():
            if a["same"] and a["edge_m"] > 0 and ps[k].area and ps[j].area:
                a["retained_m"] = ps[k].boundary.intersection(ps[j].boundary).length
                if a["retained_m"] > 0:
                    adj[k].add(j)
    sets = {}
    for row in rows:
        line = lines[row["id"]]
        row["eligible_m"] = {
            k: line.intersection(ps[k]).length
            for k in row["crossings"]
            if graph[k]["status"] == "comparison" and ps[k].area
        }
        roots = {k for k, m in row["eligible_m"].items() if m > 0}
        row["layouts"] = []
        queue = {(k,) for k in roots}
        while queue:
            lots = queue.pop()
            key = "-".join(lots)
            if key in row["layouts"]:
                continue
            row["layouts"].append(key)
            if len(lots) < 3:
                queue.update(
                    tuple(sorted(lots + (j,)))
                    for j in set.union(*(adj[k] for k in lots)) - set(lots)
                )
            if key not in sets:
                p = b.union(ps, lots)
                f = station(p)
                sets[key] = dict(
                    id=key, lots=lots, code=c, fit=f, ends={}, status=f["status"]
                )
            rolelots = sorted(roots.intersection(lots))
            sets[key]["ends"][str(row["order"])] = dict(
                route=rolelots, centroid_only=sorted(set(lots) - roots)
            )
        row["layouts"].sort()
        row["outcome"] = (
            "layouts"
            if row["layouts"]
            else (
                "missing_geometry"
                if not row["crossings"]
                else ", ".join(
                    sorted(
                        {
                            (
                                graph[j]["status"]
                                if graph[j]["status"] != "comparison"
                                else "no retained crossing"
                            )
                            for j in row["crossings"]
                        }
                    )
                )
            )
        )
    save(D / ("ends" + c + ".json"), rows)
    save(D / ("graph" + c + ".json"), graph)
    print(c, len(sets), Counter(x["status"] for x in sets.values()))
    for k, r in sorted(sets.items()):
        if r["status"] != "qualified":
            continue
        p = b.union(ps, r["lots"])
        tracks = []
        paths = gate.paths

        def trace(z, t, **kwargs):
            for v in paths(z, t, **kwargs):
                tracks.append(
                    sh.LineString(
                        [
                            t * (i % z.shape[1] + 0.5, i // z.shape[1] + 0.5)
                            for i in v["cells"]
                        ]
                    )
                )
                yield v

        with patch.object(gate, "paths", trace):
            a = r["estimate"] = proxy(p)
        r["status"] = a["status"]
        if tracks:
            r["track_m"] = {j: ps[j].intersection(tracks[0]).length for j in r["lots"]}
            r["governing"] = station(
                b.union(ps, [j for j, m in r["track_m"].items() if m])
            )
            r["status"] = r["governing"]["status"]
            if r["status"] == "qualified":
                r["status"] = "shortlist" if a["r_p90"] >= 150 else "p90 below 150"
                if r["status"] == "shortlist":
                    print(k, a)
    save(D / ("sets" + c + ".json"), sets)
    print(Counter(r["status"] for r in sets.values()))


def umatilla():
    u = read(US / "eor100/summary.json")["counties"]["41059"]["source"]
    pools = {}
    rows = []
    with patch.object(county, "D", D):
        for v, g in county.pages(
            u, "Umatilla missing polygons", "FID,map_tax,MAILING_NA,OW", "FID", True
        ):
            if not g:
                continue
            token, flags = county.identity(v["MAILING_NA"], None, None)
            rows.append(
                [
                    v["map_tax"],
                    sh.make_valid(sh.geometry.shape(g)).wkb_hex,
                    pools.setdefault(token, len(pools) + 1) if token else None,
                    flags,
                    bool(v["OW"]),
                ]
            )
    assert df()["free"] >= 6 * 2**30
    save(W / "umatilla", rows)


def corners():
    raw = read(W / "umatilla")
    ps = [sh.from_wkb(x[1]) for x in raw]
    index = sh.STRtree(ps)
    by = defaultdict(list)
    for i, x in enumerate(raw):
        by[x[0]].append(i)
    inputs = {
        "king101": read(US / "king101/fill.json"),
        "eor100": read(US / "eor100/corners.json"),
    }
    rows = []
    edges = {}

    def lab(i):
        return "T" + str(i + 1).zfill(5)

    def visit(i):
        if i in edges:
            return edges[i]
        token = raw[i][2]
        edges[i] = {}
        for j in sorted(index.query(ps[i], predicate="intersects")):
            if i == j:
                continue
            length = ps[i].boundary.intersection(ps[j].boundary).length
            edges[i][int(j)] = dict(
                edge_m=length, mail_only=bool(token and token == raw[j][2])
            )
        return edges[i]

    for v in read(US / "front117/east.json")["rows"]:
        if v["county"] != "41059":
            continue
        s = v["source"].split("/")[0]
        x = inputs[s][v["index"]]
        point = sh.Point(fs.xy(*x["corner"]))
        hits = [i for i in by[x["lot"]] if ps[i].distance(point) < 0.01]
        row = dict(
            id="T" + str(len(rows) + 1).zfill(3),
            source=v["source"],
            index=v["index"],
            corner=x["corner"],
            high_gap_m=x.get("high_gap_m"),
            max_m=x.get("max_m"),
            matches=len(hits),
            status=v["status"],
        )
        rows.append(row)
        if not hits or not all(
            ps[i].equals(ps[hits[0]]) and raw[i][2] == raw[hits[0]][2] for i in hits
        ):
            row["geometry"] = "missing_geometry"
            continue
        i = hits[0]
        g = set()
        queue = [i]
        while queue:
            j = queue.pop()
            if j in g:
                continue
            g.add(j)
            queue.extend(
                k for k, a in visit(j).items() if a["edge_m"] > 0 and a["mail_only"]
            )
        row.update(
            base=lab(i),
            area_m2=ps[i].area,
            mail_present=bool(raw[i][2]),
            mail_group=sorted(map(lab, g)),
            contacts=len(visit(i)),
            ow_nonzero=raw[i][4],
        )
    rows.sort(key=lambda v: v["status"] == "resort or club land")
    save(D / "umatilla.json", rows)
    save(
        D / "mail-edges.json",
        {lab(i): {lab(j): a for j, a in ns.items()} for i, ns in edges.items()},
    )
    print(
        len(rows),
        Counter(x["matches"] for x in rows),
        Counter(x["status"] for x in rows),
        len(edges),
        sum("base" in x for x in rows),
        len({tuple(x["mail_group"]) for x in rows if x.get("mail_present")}),
    )


def roles():
    lines = {str(r["order"]): line for r, line in ends()}
    for c in ("41061", "41063"):
        ps = {k: sh.from_wkb(w) for k, w in read(W / ("land" + c)).items()}
        sets = read(D / ("sets" + c + ".json"))
        roads = {}
        for k, g in ps.items():
            if not g.area:
                continue
            geo = transform(fs.ll, g)
            road = native.n.roads(geo, geo.centroid.x)
            roads[k] = None if road is None else transform(b.utm, g).distance(road)
        for r in sets.values():
            for n, a in r["ends"].items():
                path = lines[n]
                a["upper_contact"] = [
                    k for k in a["route"] if ps[k].covers(sh.Point(path.coords[0]))
                ]
                a["terminal_contact"] = [
                    k for k in a["route"] if ps[k].covers(sh.Point(path.coords[-1]))
                ]
                a["road_gap_m"] = {j: roads[j] for j in r["lots"]}
                # Road proximity alone does not demonstrate a usable stop.
                a["governing_fit"] = station(b.union(ps, a["route"]))
                assert a["governing_fit"]["status"] != "qualified"
        save(D / ("sets" + c + ".json"), sets)


def compare_area():
    with patch.object(e, "W", W):
        tree, raw = e.operating_index()
    p = sh.from_wkb(read(W / "land41001")["B02035"])
    area = min(
        (g for g, x in zip(tree.geometries, raw) if x["kind"] == "ski_areas"),
        key=p.distance,
    )
    lots = query(CODE, "FID,MapTaxlot", area.bounds)
    ids = {
        x["properties"]["MapTaxlot"]
        for x in lots
        if x["geometry"]
        and sh.make_valid(sh.geometry.shape(x["geometry"])).intersection(area).area > 0
    }
    ids.discard(None)
    keys = set(read(W / "keys").values())

    def fields(z):
        if not z:
            return []
        res = get(
            county.CUR + "/query",
            "Baker operating comparison",
            dict(
                f="json",
                where="GISKEY IN (" + ",".join(map(repr, sorted(z))) + ")",
                outFields="GISKEY,OWNER,CONTRACTBU,ADDLINE_1,ADDLINE_2,CITYSTATE,ZIP",
                returnGeometry="false",
            ),
            True,
        )
        assert not res.get("exceededTransferLimit")
        return [r["attributes"] for r in res["features"]]

    def entities(rows):
        return {
            county.normalize(r[k])
            for r in rows
            for k in ("OWNER", "CONTRACTBU")
            if r[k]
        } - {"", None}

    def mails(rows):
        return {
            county.normalize(
                " ".join(
                    str(r[k] or "")
                    for k in ("ADDLINE_1", "ADDLINE_2", "CITYSTATE", "ZIP")
                )
            )
            for r in rows
            if r["ADDLINE_1"]
        }

    a = fields(keys)
    o = fields(ids)
    assert len(a) == len(keys)
    save(
        D / "operating.json",
        dict(
            sites=len(a),
            area_lots=len(ids),
            area_records=len(o),
            area_mail_count=len(mails(o)),
            entity_match=bool(entities(a) & entities(o)) if entities(o) else None,
            mail_match=bool(mails(a) & mails(o)) if mails(o) else None,
            indirect="unknown",
            subdivision="unknown",
        ),
    )


def load123(n):
    return read(D / (n + ".json"))


def finalize():
    attrs = load123("attribution")
    ps = {k: sh.from_wkb(w) for k, w in read(W / "land41001").items()}
    contacts = read(PRE / "contacts.json")
    save(D / "neighbors.json", {k: contacts[k] for k in ps})
    for key, v in attrs.items():
        r = load123(key)
        r["status"] = "terrain checks met, held for review"
        save(D / (key + ".json"), r)
        # A bridge removal also removes capacity accessible only over that bridge.
        for k in r["lots"]:
            if k == "B02035":
                continue
            keep = {"B02035"}
            for _ in r["lots"]:
                keep.update(
                    j
                    for i in list(keep)
                    for j, t in contacts[i]["neighbors"].items()
                    if j != k and j in r["lots"] and t.get("retained_m", 0) > 0
                )
            area = sum(v["reachable_ski_cells"][j] for j in keep) * 9 / us.ACRE
            cap = us.capacity(area, r["components"][0]["vert_above_floor_m"])[
                "private_tracked"
            ]["days_without_refill"]
            v["roles"][k] = dict(
                connected=sorted(keep),
                held_vertical_days=cap,
                without_fit=fit(b.union(ps, keep)),
                role=role(
                    0,
                    load123("precheck")["sites"][BASE[0]]["terrain"]["road_m"],
                    r["terrain"]["road_m"],
                    cap,
                    v["days"],
                ),
            )
        used = ["B02035"] + [
            j for j, a in v["roles"].items() if a["role"] == "capacity"
        ]
        v["governing"] = fit(b.union(ps, used))
        assert (
            v["governing"]["floor_m"]
            == v["route_fit"]["floor_m"]
            == r["fit"]["floor_m"]
        )
    save(D / "attribution.json", attrs)
    save(D / "ranking.json", list(attrs))

    prev = read(ROOT / "data/snowrecon_us_private90/OR-terrain.json")
    excluded = {
        "748": ["-".join(x["lots"]) for x in read(US / "grant118/measured.json")],
        "767": [
            x["id"] for f in ["native", "priority"] for x in read(OLD / (f + ".json"))
        ],
        "787": list(read(PRE / "attribution.json")),
        "private90": [
            x["source_id"]
            for x in prev.values()
            if x["status"] == "cited native evidence"
        ],
        "scope": ["Cascades"],
        "unverified_or_resort": [x["id"] for x in load123("umatilla")]
        + [
            k
            for c in ("41061", "41063")
            for k, x in load123("graph" + c).items()
            if x["status"] != "comparison"
        ],
    }
    save(D / "excluded.json", excluded)
    # This report closes an empty shortlist. Changed inputs need a fresh selection.
    assert all(
        row["fit"]["status"] != "qualified"
        for code in ("41061", "41063")
        for row in load123("sets" + code).values()
    )
    save(
        D / "shortlist.json",
        dict(
            eligible=[],
            measured=[],
            limit=12,
            reason="No eligible floor on matched crossings. Umatilla ownership unresolved.",
        ),
    )
    save(
        D / "measured.json",
        [
            dict(
                id=k,
                **load123(k)["terrain"],
                floor_m=v["governing"]["floor_m"],
                start_m=load123(k)["endpoint"]["start_m"],
                status="terrain checks met, held for review"
            )
            for k, v in attrs.items()
        ],
    )
    save(
        D / "review.json",
        dict(
            record_class="company_or_llc",
            rights="unknown",
            exchange="unknown",
            deed_limits="unknown",
            sale="unknown",
            winter_access="unknown",
            avalanche="unresolved",
            indirect_affiliation="unknown",
            subdivision="unknown",
            resort="unresolved",
            verified_leads=0,
        ),
    )


def locations():
    import snowrecon_dossiers as dossiers

    loc = {}
    geo = {}

    def add(k, ps):
        geo[k] = transform(fs.ll, b.union(ps, k.split("-")))
        loc[k] = dict(
            id="OR · " + k.replace("-", " + "),
            outlines={
                j: sh.geometry.mapping(transform(fs.ll, ps[j].simplify(1)))
                for j in k.split("-")
            },
        )

    for c in ("41001", "41061", "41063"):
        ps = {k: sh.from_wkb(w) for k, w in read(W / ("land" + c)).items()}
        for k in load123("attribution" if c == "41001" else "sets" + c):
            add(k, ps)
    for r, line in ends():
        k = "R" + str(r["order"])
        geo[k] = transform(fs.ll, line)
        loc[k] = dict(id="OR · " + k, outline=sh.geometry.mapping(geo[k]))
    for r in load123("umatilla"):
        k = r["id"]
        geo[k] = sh.Point(r["corner"])
        loc[k] = dict(id="OR · " + k, corner=r["corner"])
    save(D / "locations.json", loc)
    import snowrecon_access as access

    original = access.origin

    def origin(g):
        if g["type"] == "Point":
            return g["coordinates"]
        if g["type"] == "LineString":
            return g["coordinates"][-1]
        return original(g)

    with patch.object(access, "origin", origin):
        save(D / "travel.json", travel(geo))
    dossiers.build_us()


def close():
    from snowrecon_extension119 import remove

    log = load123("disk")
    log.update(
        total_bytes=sum(x["bytes"] for x in log["requests"]),
        freed_bytes=remove(W),
        after_cleanup=df(),
    )
    save(D / "disk.json", log)


def run():
    """Run against an empty output directory so cached measurements cannot skip replay."""
    if any(D.glob("B*.json")):
        raise FileExistsError("Use a clean output directory for native replay")
    start()
    prepare()
    reduced()
    with patch.object(dd.ski, "W", W):
        dd.ski.footprints()
    compare_area()
    overlay_baker()
    acquire()
    for c in ("41063", "41061"):
        crossings(c)
        groups(c)
    roles()
    umatilla()
    corners()
    finalize()
    locations()
    from snowrecon_publish_eor123 import publish

    publish()
    close()


def overlay_baker():
    ps = {k: sh.from_wkb(w) for k, w in read(W / "land41001").items()}
    save(D / "ranking.json", list(load123("attribution")))
    with patch.multiple(dd, D=D, W=W, get=get, landmap=lambda _: ps):
        dd.overlays()
