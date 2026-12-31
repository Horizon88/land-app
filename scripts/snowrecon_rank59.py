"""Frozen ranking, centroid snow fits and parcel evidence. No scoring changes."""

from pathlib import Path
import os
import re
from snowrecon_dd_west import classify
import time, subprocess, json, itertools
from unittest.mock import patch
import snowrecon_inland as h
from snowrecon_inland import n, nw, e, sh, read, save, transform

us = nw.us
W = Path(os.environ.get("INLAND_WORK", "/tmp/sr59"))
OUT = e.D / "snowrecon_us_rank59"


def fit(lat, lon):
    with patch.object(us.sl, "fetch", lambda name, url: (us.sl.CACHE / name).read_text()):
        d = us.floor(lat, lon)
    return dict(
        lat=lat,
        lon=lon,
        floor_m=d["floor_m"],
        n=d["n"],
        r2=d["r2"],
        stations=[dict(station=x["id"], ghcn=x["ghcn_id"]) for x in d["stations"]],
    )


R = {x["rank"]: x for x in read(OUT / "ranking.json")["sites"]}


def row(i):
    if i == 164:
        return next(
            x
            for x in read(e.DOC.parent / "nevada/index.json")["rows"]
            if x["snowrecon_id"] == R[i]["id"]
        )
    f = {
        95: "idwy-assemblies-2",
        105: "idwy-assemblies-2",
        157: "mtidwy-assemblies",
        163: "mtidwy-assemblies",
        109: "fs-edge/id-counties",
        124: "lidar-id-south-nv",
    }.get(i, R[i]["tab"])
    if f == "west-us":
        f = "panhandle"
    return next(
        x
        for x in read(e.DOC / (f + (".json" if i in (109, 124) else "/index.json")))["rows"]
        if x["snowrecon_id"] == R[i]["id"]
    )


def polygon(i):
    return sh.geometry.shape(row(i)["geometry"])


def parcels(i):
    w = h.folder(i)
    ids = R[i]["lots"]
    src = (
        "ID-Adams"
        if i == 157
        else "ID-Clearwater" if i in [95, 103, 109] else "WA" if i in (138, 146) else "ID"
    )
    url = n.w.URLS[src]
    field = n.w.KEYS[src]
    fields = {
        "ID-Adams": ["PM_MAIL_NM"],
        "ID-Clearwater": ["Owner1", "Owner2"],
        "ID": ["OWNER1", "OWNER2"],
    }.get(src, [])
    try:
        lots = {}
        for attr, g in nw.query(
            w, url, ",".join([field] + fields), bounds=polygon(i).buffer(0.0002).bounds
        ):
            k = str(attr[field]).strip()
            if not re.fullmatch("[0-9A-Za-z-]+", k):
                raise ValueError("invalid key")
            token = tuple(n.ob.normalize(attr[t] or "") for t in fields)
            if k in lots and not g.equals(lots[k][0]):
                if lots[k][1] != (token if any(token) else None):
                    token = ()
                g = g.union(lots[k][0])
            lots[k] = (g, token if any(token) else None)
        area = sh.union_all([lots[k][0] for k in ids])
        fwd = n.w.projector(area.centroid.x)[0]
        led = {}
        blocks = {}
        geo = {}
        for k, (p, t) in sorted(lots.items()):
            if not p.intersects(area):
                continue
            links = {
                j: nw.contact(transform(fwd, p), transform(fwd, lots[j][0]))
                for j in ids
                if j != k and p.intersects(lots[j][0])
            }
            led[k] = dict(
                block=blocks.setdefault(t, len(blocks) + 1) if t else None,
                classification=classify(" ".join(filter(None, t or []))),
                contacts=links,
            )
            geo[k] = sh.geometry.mapping(p)
        save(w / "geo", geo)
        save(w / "ledger", dict(source=url, parents=ids, ledger=led))
        save(w / "floor", read(w / "fit"))
        print(i, len(geo), len(h.eligible(i)), flush=True)
    except Exception as ex:
        print(i, type(ex).__name__, flush=True)


def layers(i):
    allowed(i)
    w = h.folder(i)
    geo = h.eligible(i)
    box = sh.union_all(list(geo.values())).envelope.buffer(0.001)
    jobs = [
        ("pad", nw.PAD, "OBJECTID,Mang_Name", "Own_Type <> 'PVT' OR Own_Type IS NULL"),
        ("sma", h.SMA, "ADMIN_AGENCY_CODE", "1=1"),
    ]
    if i not in (138, 146, 148, 164):
        jobs.insert(0, ("idl", h.IDL, "OBJECTID", "1=1"))
    for name, url, fields, where in jobs:
        if (w / name).exists():
            continue
        try:
            items = []
            for attrs, p in nw.query(w, url, fields, where, box.bounds):
                if name == "sma" and attrs.get("ADMIN_AGENCY_CODE") not in ("FS", "USFS", "BLM", "ST"):
                    continue
                g = p.intersection(box)
                if not g.is_empty:
                    items.append(
                        dict(
                            forest=attrs.get("Mang_Name") == "USFS"
                            or attrs.get("ADMIN_AGENCY_CODE") in ("FS", "USFS"),
                            geometry=sh.geometry.mapping(g),
                        )
                    )
            save(w / name, items)
            print(i, name, len(items), flush=True)
        except Exception as ex:
            print(i, name, type(ex).__name__, flush=True)


VALLEY = "https://services6.arcgis.com/ikurHvtarxfN6u3u/arcgis/rest/services/Valley_County_Parcels_Open_Data/FeatureServer/0"


def configure():
    h.R = R
    nw.W = h.W = W
    os.environ["INLAND_WORK"] = str(W)


def prior(name="sites"):
    return json.loads(
        subprocess.check_output(
            [
                "git",
                "show",
                "0976fbab33e1aec585330f64183daf5d723eacb1:data/snowrecon_us_floor57/" + name + ".json",
            ]
        )
    )


def retry():
    w = h.folder(100)
    for host in ["gis.co.cowlitz.wa.us", "gis.cowlitzwa.gov"]:
        for delay in [0, 2, 5]:
            time.sleep(delay)
            try:
                nw.fetch(w, "https://" + host + "/arcgis/rest/services", dict(f="json"))
                raise ValueError("County host recovered. Refresh ownership before publishing.")
            except ValueError:
                raise
            except Exception as ex:
                print(host, type(ex).__name__, flush=True)
                if "SSL" in type(ex).__name__ or "403" in str(ex):
                    break


def allowed(i):
    if i in (136, 139, 161, 165):
        raise ValueError("rule10_unresolved")
    f = read(h.folder(i) / "fit")
    if f["floor_m"] is None or f["n"] < 6 or f["r2"] < 0.4:
        raise ValueError("no_R0_floor")


def follow(i):
    save(h.folder(i) / "fit", prior()[R[i]["id"]]["fit"])
    parcels(i)
    layers(i)


def triage():
    for i in R:
        if i < 131:
            continue
        p = polygon(i).centroid
        f = fit(p.y, p.x)
        save(h.folder(i) / "fit", f)
        print(i, f["n"], f["r2"], f["floor_m"], flush=True)


def bonner():
    w = h.folder("cross")
    old = prior("cross")
    new = [R[i]["lots"][0] for i in (136, 161)]
    keys = list(old["lots"]) + new
    geo = {}
    blocks = {}
    ledger = {}
    for a, p in nw.query(
        w, old["source"], "pin,owner1,owner2", where="pin IN (" + ",".join(map(repr, keys)) + ")"
    ):
        k = a["pin"].strip()
        token = tuple(n.ob.normalize(a[t] or "") for t in ["owner1", "owner2"])
        ledger[k] = dict(
            block=blocks.setdefault(token, len(blocks) + 1) if any(token) else None,
            classification=classify(" ".join(filter(None, token))),
        )
        geo[k] = p
    assert set(geo) == set(keys)
    fwd = n.w.projector(geo[new[0]].centroid.x)[0]
    links = {}
    for a in new:
        for b in keys:
            if a == b:
                continue
            c = nw.contact(transform(fwd, geo[a]), transform(fwd, geo[b]))
            same = bool(ledger[a]["block"] and ledger[a]["block"] == ledger[b]["block"])
            links[n.key([a, b])] = dict(
                **c, same_block=same, handoff=b not in new and (same or c["gap_m"] == 0)
            )
    save(w / "result", dict(lots=ledger, links=links, source=old["source"]))


def county(i):
    w = h.folder(i)
    rows = list(
        nw.query(w, VALLEY, "PARCELNO,OwnerName1,OwnerName2", bounds=polygon(i).buffer(0.001).bounds)
    )
    blocks = {}
    lots = []
    for a, p in rows:
        key = str(a["PARCELNO"]).strip()
        if not re.fullmatch("[0-9A-Za-z-]+", key):
            continue
        token = tuple(n.ob.normalize(a[t] or "") for t in ["OwnerName1", "OwnerName2"])
        lots.append(
            dict(
                key=key,
                geometry=sh.geometry.mapping(p),
                block=blocks.setdefault(token, len(blocks) + 1) if any(token) else None,
                classification=classify(" ".join(filter(None, token))),
            )
        )
    save(w / "county", lots)


def reconcile():
    w = h.folder(124)
    county_rows = read(w / "county")
    state = nw.geometry(w)
    fwd = n.w.projector(polygon(124).centroid.x)[0]
    project = lambda p: transform(fwd, p)
    idl = sh.union_all([sh.geometry.shape(x["geometry"]) for x in read(w / "idl")])
    c = {x["key"]: sh.geometry.shape(x["geometry"]) for x in county_rows}
    blocks = {x["key"]: x["block"] for x in county_rows}
    base = sh.union_all([state[k] for k in R[124]["lots"]])
    out = {}
    chosen = set()
    for k in R[124]["lots"]:
        p = state[k]
        hits = {}
        for j, g in c.items():
            area = project(p.intersection(g)).area
            if not area:
                continue
            hits[j] = dict(
                intersection_m2=area,
                county_m2=project(g).area,
                block=blocks[j],
                idl_m2=project(g.intersection(idl)).area,
            )
        top = max(hits, key=lambda j: hits[j]["intersection_m2"])
        chosen.update(
            j
            for j, x in hits.items()
            if blocks[j] and blocks[j] == blocks[top] and x["intersection_m2"] > 0.5 * x["county_m2"]
        )
        out[k] = dict(
            state_m2=project(p).area,
            idl_m2=project(p.intersection(idl)).area,
            exact_id=k in c,
            largest=top,
            intersections=hits,
        )
    geom = {k: c[k] for k in sorted(chosen)}
    union = sh.union_all(list(geom.values()))
    assert len(geom) <= 5 and len({blocks[k] for k in geom}) == 1
    save(w / "replacement", {k: sh.geometry.mapping(p) for k, p in geom.items()})
    save(
        w / "reconciliation",
        dict(
            lots=out,
            county_source=VALLEY,
            county_duplicates=len(county_rows) - len(c),
            comparison=sorted(chosen),
            added_m2=project(union.difference(base)).area,
            removed_m2=project(base.difference(union)).area,
            connected=union.geom_type == "Polygon",
        ),
    )
    print(
        sorted(chosen),
        union.geom_type,
        sh.union_all(list(h.eligible(124).values())).envelope.buffer(0.001).covers(union),
    )


def geo(i):
    if i == 124:
        return {k: sh.geometry.shape(x) for k, x in read(h.folder(i) / "replacement").items()}
    return h.eligible(i)


def depths(i, g):
    w = h.folder(i)
    fwd = n.w.projector(next(iter(g.values())).centroid.x)[0]
    result = {k: {} for k in g}
    for src in ("idl", "sma", "pad"):
        layer = sh.union_all([sh.geometry.shape(x["geometry"]) for x in read(w / src)])
        for k, p in g.items():
            full = transform(fwd, p)
            cut = transform(fwd, p.intersection(layer))
            d = n.ob.overlap(full, cut)
            result[k][src] = dict(area_m2=cut.area, depth_m=d["max_depth_m"] if d else 0)
    return result


def clear(k, d):
    return all(v["depth_m"] <= 5 for j in k.split("+") for v in d[j].values())


def drops():
    old = prior()
    out = {}
    for i in [95, 103, 109, 124]:
        s = old[R[i]["id"]]
        g = h.eligible(i)
        d = depths(i, g)
        rows = {}
        for key, r in s["layouts"].items():
            if r["status"] != "boundary_review":
                continue
            ids = key.split("+")
            options = {}
            for j in ids:
                rest = sorted(set(ids) - {j})
                if not rest:
                    options[j] = dict(status="empty")
                    continue
                k = n.key(rest)
                options[j] = dict(
                    remaining=k,
                    clear=clear(k, d),
                    connected=nw.connection(rest, g)["connected"] if len(rest) > 1 else True,
                    prior=s["layouts"].get(k, {}).get("status"),
                )
            rows[key] = dict(clear=clear(key, d), drops=options)
        out[str(i)] = dict(depths=d, layouts=rows)
    save(W / "drops", out)


def layouts(i):
    g = geo(i)
    if i == 124:
        return {
            n.key(ids): sh.union_all([g[k] for k in ids])
            for size in range(1, 4)
            for ids in itertools.combinations(g, size)
            if size == 1 or nw.connection(list(ids), g)["connected"]
        }
    if i == 109:
        return {**h.combinations(i), **g}
    return h.combinations(i)


def prepare():
    items = {}
    for i in [109, 124, 157, 163]:
        w = h.folder(i)
        groups = layouts(i)
        d = depths(i, geo(i))
        save(w / "depths", d)
        save(w / "groups", list(groups))
        print(i, len(groups), sum(clear(k, d) for k in groups), flush=True)
        items.update({k: sh.geometry.mapping(g) for k, g in groups.items()})
    claims = read(e.D / "snowrecon_us_lidar_claims.json")
    hits = {k: claims[k] for k in items if k in claims}
    print([(k, x["status"]) for k, x in hits.items()], flush=True)
    save(W / "hits", hits)
    d = n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [("audit", [[k, None, None, g] for k, g in items.items()])],
    )
    save(W / "access", {k: n.travel(d, k) for k in items})


def measure(i):
    allowed(i)
    w = h.folder(i)
    h.setup(i)
    g = geo(i)
    d = read(w / "depths")
    grid = read(w / "block.info")
    if i == 109:
        assert grid["sha256"] == prior()[R[i]["id"]]["grid"]["sha256"]
    x, y, X, Y = grid["bounds"]
    t = h.a.Affine(1, 0, x, 0, -1, Y)
    z = h.np.load(w / "block.npy", mmap_mode="r")
    area = sh.union_all(list(g.values()))
    roads = n.roads(area, area.centroid.x)
    assert roads is not None
    save(w / "state", read(w / "idl") + read(w / "sma"))
    clipped, details = nw.private(w, g, z, t)
    travel = read(W / "access")
    rows = {}
    hits = read(W / "hits")
    root = n.key(R[i]["lots"])
    for k in read(w / "groups"):
        ids = k.split("+")
        path = w / (k + ".result")
        if not path.exists():
            if not clear(k, d):
                r = dict(status="boundary_review", over=[j for j in ids if not clear(j, d)])
            elif len(ids) > 3 and k != root:
                r = dict(status="reserve", reason="above preferred 1–3 lots")
            else:
                nw.guard()
                q = sh.union_all([clipped[j] for j in ids])
                r = nw.measure(w, k, q, z, t, roads)
            if k in hits:
                r["existing_claim"] = hits[k]
            save(path, dict(r, getting_there_km=travel[k]))
        rows[k] = read(path)
        if rows[k]["status"] != "boundary_review":
            print(i, k, rows[k]["status"], rows[k].get("return_m"), flush=True)
    result = dict(grid=grid, details=details, layouts=rows, depths=d)
    if i == 109:
        q = sh.union_all([clipped[k] for k in R[i]["lots"]])
        with patch.object(nw, "snow", lambda _: read(w / "fit")):
            trim = nw.measure(w, root, q, z, t, roads)
        trim.pop("assessment", None)
        result["trim"] = dict(
            trim,
            label="trimmed_footprint (requires survey / lot-line adjustment)",
            removed_m2=sum(details[k]["public_m2"] for k in R[i]["lots"]),
            claim=False,
        )
    save(w / "result", result)


def terrain(r):
    if r["status"] != "measured":
        return f"{r['status']} · {r.get('missing')} missing of {r.get('required')} required cells."
    exp = r["exposure"].get("avalanche_exposure")
    extra = (
        f" Terrain exposure above return {exp['area_m2']} m². No avalanche forecast."
        if exp
        else " Exposure unknown."
    )
    return (
        f"Return {r['return_m']} m · margin {r['margin_m']} m against 150 m · vertical above floor {r['vertical_m']} m · road gap {r['road_m']} m · {r['days']} days. "
        f"Above 35° · {r['steep_pct']}% · longest {r['steep_max_run_m']} m. Cat clear {r['routes']['cat']['clear']} · return clear {r['routes']['return']['clear']}."
    ) + extra


def options(d):
    return sum(
        any(v.get("clear") and v["connected"] for v in x["drops"].values())
        for x in d["layouts"].values()
    )


def lines(i, d):
    out = []
    if "boundary" in d:
        b = d["boundary"]
        out.append(
            f"Rank {i} · dropping one lot leaves a connected layout within 5 m on all three public maps for {options(b)} of {len(b['layouts'])} earlier boundary holds. Boundary check only."
        )
    if i == 100:
        return [
            f"31 December 2026 · {d['outcome']}. Three attempts per county host. State parcel comparison retained · {d['return_m']} m return."
        ]
    if i > 130:
        f = d["fit"]
        if f["floor_m"] is None:
            out.append(
                f"Rank {i} · no_R0_floor (n={f['n']}) · r² {f['r2']}. R0 requires six stations within 60 km and r² ≥ 0.4. No new lidar measurement."
            )
            if i == 164:
                out.append(
                    "Elko · the earlier 2442.5921944246443 m floor cannot be applied at this centroid."
                )
            if "rule10" in d:
                out.append("Resort status unresolved. No proximity inference or promotion.")
            for key, c in d.get("links", {}).items():
                other = next(k for k in key.split("+") if k != R[i]["lots"][0])
                out.append(
                    f"{other} · {c['shared_m']} m shared edge · {c['gap_m']} m gap · same block {c['same_block']}. Referred for combined review."
                )
            return out
        out.append(f"Rank {i} · centroid floor {f['floor_m']} m · {f['n']} stations · r² {f['r2']}.")
    if i == 124:
        a = d["reconciliation"]
        out.append(
            f"Valley County · neither state ID matches. Five same-block comparison lots in two disconnected groups. Added {a['added_m2']} m² and removed {a['removed_m2']} m². Parcel identity remains under review."
        )
    if i == 109:
        out.append(
            "Idaho state ownership exceeds the limit on both parent lots. No parent survives the per-lot limit."
        )
        out.append(
            f"Trimmed footprint · survey or lot-line adjustment required · {d['trim']['removed_m2']} m² removed across all public sources. Comparison only. "
            + terrain(d["trim"])
        )
    if "layouts" in d:
        for k in (R[i]["lots"] if i != 124 else d["reconciliation"]["comparison"]):
            p = d["depths"][k]
            out.append(
                f"{k} · overlap depth in metres · PAD-US {p['pad']['depth_m']} · BLM SMA {p['sma']['depth_m']} · Idaho {p['idl']['depth_m']}."
            )
        out.append(
            f"{len(d['layouts'])} layouts · {sum(r['status']=='boundary_review' for r in d['layouts'].values())} boundary holds. Historical 15–25° comparison only."
        )
        if d["best"]:
            high = max(
                (d["details"][j]["high"] for j in d["best"].split("+") if d["details"][j]["high"]),
                key=lambda p: p["elevation_m"],
                default=None,
            )
            if high:
                out.append(
                    f"Forest edge on {high['lot']} · {high['elevation_m']} m elevation at {high['distance_m']} m from mapped forest."
                )
            k = d["best"]
            r = d["layouts"][k]
            out.append(f"{k} · {r.get('assessment',r['status'])}. " + terrain(r))
        if i == 157:
            out.append(
                "County mailing class · company or LLC. Development affiliation unresolved. No mapped winter-sports or resort intersection. No improvement, high-value or subdivision flag on the five comparison lots."
            )
            out.append(
                "The same pair plus RP17N02E090001 · "
                + terrain(d["layouts"][d["best"] + "+RP17N02E090001"])
            )
            out.append(
                "Deed and exchange limits, easement map, winter road access and sale status unknown. No lead pending verification."
            )
        else:
            out.append(
                "No new lead. Title, easements, winter access, sale, resort affiliation, buildings and value require verification."
            )
    return out


def publish():
    configure()
    old = prior()
    boundary = read(W / "drops")
    cross = read(W / "cross/result")
    travel = read(e.DOC.parent / "snowrecon_access.json")
    sites = {}
    cards = {}
    handoff = {}
    for i, x in R.items():
        uid = x["id"]
        w = h.folder(i)
        d = sites[uid] = dict(rank=i, getting_there_km=n.travel(travel, uid))
        if str(i) in boundary:
            d["boundary"] = boundary[str(i)]
        if i == 100:
            prev = old[uid]
            d.update(
                outcome="ownership_unverified (gis.co.cowlitz.wa.us, gis.cowlitzwa.gov)",
                date="2026-12-31",
                return_m=prev["layouts"][prev["root"]]["return_m"],
            )
        if i > 130:
            f = read(w / "fit")
            d.update(fit=f, outcome="no_R0_floor" if f["floor_m"] is None else "terrain comparison")
            if i in (136, 139, 161, 165):
                d.update(
                    rule10="unresolved · no qualifying floor",
                    links={
                        k: c
                        for k, c in cross["links"].items()
                        if x["lots"][0] in k.split("+") and c["handoff"]
                    },
                )
        if i in [109, 124, 157, 163]:
            d.update(read(w / "result"))
            if i == 124:
                d.update(
                    reconciliation=read(w / "reconciliation"),
                    connections=nw.connection(list(geo(i)), geo(i)),
                )
            else:
                d["ledger"] = read(w / "ledger")
            if i == 157:
                d["rule10"] = dict(
                    osm=read(w / "pbf"),
                    county=read(w / "records"),
                    status="unresolved · development affiliation unknown",
                )
                screen = d["rule10"]
                if (
                    screen["osm"]["intersecting_polygons"]
                    or screen["osm"]["piste_members"]
                    or any(any(record.values()) for record in screen["county"]["lots"].values())
                ):
                    raise ValueError("Adams controls changed. Reassess before publishing.")
                d["due_diligence"] = dict(
                    owner_type="unknown",
                    classification="company_or_llc",
                    basis="county mailing record only",
                    deed_limits="unknown",
                    easement_map="unknown",
                    winter_access="unknown",
                    sale="unknown",
                )
                for r in d["layouts"].values():
                    if r.get("assessment") == "pass":
                        r["assessment"] = "terrain only · resort review unresolved"
            if i == 163:
                d["county_check"] = {
                    r["key"]: dict(block=r["block"], classification=r["classification"])
                    for r in read(w / "county")
                    if r["key"] in d["ledger"]["ledger"]
                }
            if i > 130:
                d["before"] = nw.prior(uid)
                if i == 157:
                    d["before"]["parent_lidar"] = read(W / "hits")[n.key(x["lots"])]
            rows = d["layouts"]
            root = n.key(x["lots"])
            done = [k for k, r in rows.items() if r.get("assessment")]
            d["best"] = h.best(rows, root if root in rows else done[0]) if done else None
            if i == 157:
                d["best"] = min(
                    (k for k in done if rows[k]["assessment"].startswith("terrain only")),
                    key=lambda k: (k.count("+"), -rows[k]["return_m"], k),
                )
            for k, r in rows.items():
                if r["status"] not in ("reserve", "boundary_review"):
                    handoff[k] = dict(
                        parent=uid,
                        status=r.get("assessment", r["status"]),
                        getting_there_km=r["getting_there_km"],
                    )
        cards[uid] = lines(i, d)
    runs = {}
    for i in [95, 100, 103, 109, 124, 157, 163, "cross"]:
        w = h.folder(i)
        r = runs[str(i)] = nw.logs(w)
        r["window_bytes"] = int((w / "bytes").read_text()) if (w / "bytes").exists() else 0
        assert r["bytes"] + r["window_bytes"] <= 2**31
    if len(runs["100"]["requests"]) != 6 or any(x.get("http") == 200 for x in runs["100"]["requests"]):
        raise ValueError("Recheck Cowlitz service status")
    save(OUT / "sites.json", sites)
    save(OUT / "cross.json", cross)
    save(
        OUT / "handoff.json",
        dict(UsaD=handoff, Bonner=[k for k, c in cross["links"].items() if c["handoff"]]),
    )
    save(OUT / "sources.json", dict(runs=runs, free=nw.guard()))
    save(e.DOC / "rank59.json", cards)


def adams_check():
    w = h.folder(157)
    rows = read(w / "result")["layouts"]
    ids = sorted({j for k, r in rows.items() if r.get("assessment") == "pass" for j in k.split("+")})
    g = geo(157)
    area = sh.union_all([g[k] for k in ids])
    with patch.object(h, "parent", lambda i: area):
        h.id_osm([157])


def adams_records():
    from statistics import median

    w = h.folder(157)
    ids = sorted(
        {
            j
            for k, r in read(w / "result")["layouts"].items()
            if r.get("assessment") == "pass"
            for j in k.split("+")
        }
    )
    url = n.w.URLS["ID-Adams"]
    names = ["PM_MAIL_NM", "PM_CARE_OF"]
    address = ["PM_MAIL_A1", "PM_MAIL_CT", "PM_MAIL_ST", "PM_MAIL_ZP"]
    fields = ",".join(
        names + address + ["PARCEL_ID", "PM_IMP_VAL", "PM_TOT_VAL", "Acres", "SubDivName", "SubNameLab"]
    )

    def data(**kwargs):
        return [a for a, p in nw.query(w, url, fields, **kwargs)]

    def norm(a, keys):
        return tuple(n.ob.normalize(str(a[k] or "")) for k in keys)

    def density(a):
        if (
            str(a["Acres"] or "").strip()
            and str(a["PM_TOT_VAL"] or "").strip()
            and float(a["Acres"]) > 0
        ):
            return float(a["PM_TOT_VAL"]) / float(a["Acres"])

    area = sh.union_all([geo(157)[k] for k in ids])
    nearby = list(nw.query(w, url, fields, bounds=area.buffer(0.0002).bounds))
    rows = [a for a, p in nearby]
    blocks = {}
    adjacent = {}
    fwd = n.w.projector(area.centroid.x)[0]
    for a, p in nearby:
        j = a["PARCEL_ID"].strip()
        if not p.intersects(area):
            continue
        assert re.fullmatch("[A-Za-z0-9-]+", j)
        token = norm(a, ["PM_MAIL_NM"])[0]
        adjacent.setdefault(j, []).append(
            dict(
                block=blocks.setdefault(token, len(blocks) + 1) if token else None,
                classification=classify(token or ""),
                contacts={
                    k: nw.contact(transform(fwd, p), transform(fwd, g))
                    for k, g in geo(157).items()
                    if k in ids and j != k and p.intersects(g)
                },
            )
        )
    targets = {a["PARCEL_ID"].strip(): a for a in rows if a["PARCEL_ID"].strip() in ids}
    assert set(targets) == set(ids)
    controls = data(
        where="UPPER(PM_MAIL_NM) LIKE '%BRUNDAGE%' OR UPPER(PM_MAIL_NM) LIKE '%TAMARACK%' OR UPPER(PM_MAIL_NM) LIKE '%SKI RESORT%'"
    )
    mail = {norm(a, address) for a in controls if all(norm(a, address))}
    tokens = {v for a in controls for v in norm(a, names[:1]) if v}
    care = {v for a in controls for v in norm(a, names[1:]) if v}
    # A single care-of token shared by every control cannot distinguish affiliations.
    sample = [density(a) for a in rows if density(a)]
    typical = median(sample) if sample else None
    details = {}
    for k, a in targets.items():
        ratio = density(a) / typical if typical and density(a) else None
        details[k] = dict(
            built_flag=float(a["PM_IMP_VAL"]) > 0 if str(a["PM_IMP_VAL"] or "").strip() else None,
            high_value=ratio >= 3 if ratio else None,
            subdivision_field=any(norm(a, ["SubDivName", "SubNameLab"])),
            control_name_match=any(v in tokens for v in norm(a, names[:1])),
            care_match=any(v in care for v in norm(a, names[1:])) if len(care) > 1 else None,
            mail_match=norm(a, address) in mail,
        )
    save(
        w / "records",
        dict(
            source=url,
            controls=len(controls),
            neighbour_sample=len(rows),
            lots=details,
            adjacent=adjacent,
        ),
    )


def replay():
    """Use a new empty INLAND_WORK and local GHCN, roads and travel caches."""
    configure()
    W.mkdir(exist_ok=True, parents=True)
    if any(W.iterdir()):
        raise ValueError("INLAND_WORK must be empty")
    nw.guard()
    retry()
    for i in (109, 124, 95, 103):
        follow(i)
    county(124)
    reconcile()
    drops()
    triage()
    assert [i for i in R if i > 130 and read(h.folder(i) / "fit")["floor_m"] is not None] == [157, 163]
    bonner()
    for i in (157, 163):
        allowed(i)
        parcels(i)
        layers(i)
    county(163)
    prepare()
    for i in (109, 124, 157, 163):
        allowed(i)
        nw.guard()
        h.surface(i, geo(i))
        measure(i)
    adams_check()
    adams_records()
    publish()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "publish", "replay"])
    action = parser.parse_args().action
    if action == "replay":
        replay()
    elif action == "publish":
        publish()
    else:
        sites = read(OUT / "sites.json")
        assert read(e.DOC / "rank59.json") == {x["id"]: lines(i, sites[x["id"]]) for i, x in R.items()}
