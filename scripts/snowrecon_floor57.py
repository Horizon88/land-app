"""Frozen ranking, centroid snow fits and parcel evidence. No scoring changes."""

from pathlib import Path
import os
import re
from snowrecon_dd_west import classify
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import snowrecon_inland as h
from snowrecon_inland import n, nw, e, sh, read, save, transform

us = nw.us
W = Path(os.getenv("FLOOR57_WORK", "/tmp/a57"))
OUT = e.D / "snowrecon_us_floor57"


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


def koot():
    r = next(
        x
        for x in read(e.DOC / "mtidwy-assemblies/index.json")["rows"]
        if x["snowrecon_id"] == "ASM-ID-EE6E217113BBA2B7"
    )
    s = next(x for x in read(e.DOC / "id-sweep/index.json")["rows"] if x["snowrecon_id"] == r["seed"])
    p = sh.geometry.shape(r["geometry"]).centroid
    a = fit(s["lat"], s["lon"])
    b = fit(p.y, p.x)
    print(a, b, flush=True)
    assert a["floor_m"] == r["floor_m"] and a["r2"] == r["calibration"]["r2"]
    save(
        W / "koot",
        dict(
            seed=r["seed"],
            published=a,
            centroid=b,
            source="#221 id-sweep/index.json, #240 snowrecon_mtidwy_assemblies.py route and mtidwy-assemblies/index.json",
        ),
    )


R = {x["rank"]: x for x in read(OUT / "ranking.json")["sites"]}


def row(i):
    f = {
        95: "idwy-assemblies-2",
        105: "idwy-assemblies-2",
        107: "swmt",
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


def triage():
    for i in R:
        if i == 21:
            continue
        p = polygon(i).centroid
        d = fit(p.y, p.x)
        save(h.folder(i) / "fit", d)
        print(i, d["n"], d["floor_m"], flush=True)


def configure():
    os.environ["INLAND_WORK"] = str(W)
    h.R = R
    nw.W = h.W = W


BONNER = {91, 104, 106, 110, 115, 116, 117, 126}
TARGET = [95, 100, 103, 105, 109, 124]


def allowed(i):
    w = h.folder(i)
    if i in BONNER:
        raise ValueError("rule10_unresolved")
    f = read(w / "fit")
    if f["n"] < 6 or f["r2"] is None or f["r2"] < 0.4 or f["floor_m"] is None:
        raise ValueError("no_R0_floor")
    if i not in TARGET:
        raise ValueError("outside scope")


def parcels(i):
    w = h.folder(i)
    ids = R[i]["lots"]
    src = "ID-Clearwater" if i in [95, 103, 109] else "WA" if i == 100 else "ID"
    url = n.w.URLS[src]
    field = n.w.KEYS[src]
    fields = {"ID-Clearwater": ["Owner1", "Owner2"], "ID": ["OWNER1", "OWNER2"]}.get(src, [])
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
                raise ValueError("duplicate")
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


def triaged():
    assert [i for i in R if i != 21 and read(h.folder(i) / "fit")["floor_m"] is not None] == TARGET
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(parcels, TARGET))


def acquire(i):
    allowed(i)
    w = h.folder(i)
    if not (w / "ledger").exists():
        parcels(i)
    if not (w / "ledger").exists():
        return
    if i == 100:
        h.wa(i)
    else:
        h.surface(i, h.eligible(i))


def layers(i):
    allowed(i)
    w = h.folder(i)
    geo = h.eligible(i)
    box = sh.union_all(list(geo.values())).envelope.buffer(0.001)
    jobs = [
        ("pad", nw.PAD, "OBJECTID,Mang_Name", "Own_Type <> 'PVT' OR Own_Type IS NULL"),
        ("sma", h.SMA, "ADMIN_AGENCY_CODE", "1=1"),
    ]
    if i != 100:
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


def cross():
    ids = [R[i]["lots"][0] for i in (104, 115, 117, 126)] + [
        "RP59N02W190001A",
        "RP59N02W070001A",
        "RP59N02W080002A",
        "RP59N02W040001A",
    ]
    w = h.folder("cross")
    url = n.w.URLS["ID-Bonner"]
    field = "pin"
    blocks = {}
    geo = {}
    led = {}
    for a, p in nw.query(w, url, "pin,owner1,owner2", where="pin IN (" + ",".join(map(repr, ids)) + ")"):
        k = a[field].strip()
        t = tuple(n.ob.normalize(a[f] or "") for f in ["owner1", "owner2"])
        led[k] = dict(
            block=blocks.setdefault(t, len(blocks) + 1) if any(t) else None,
            classification=classify(" ".join(filter(None, t))),
        )
        geo[k] = p
    assert set(geo) == set(ids)
    fwd = n.w.projector(geo[ids[0]].centroid.x)[0]
    import itertools

    links = {}
    for k, j in itertools.combinations(ids, 2):
        c = nw.contact(transform(fwd, geo[k]), transform(fwd, geo[j]))
        same = bool(led[k]["block"] and led[k]["block"] == led[j]["block"])
        links[n.key([k, j])] = dict(
            **c, same_block=same, handoff=bool((same or c["gap_m"] == 0) and j in ids[-2:])
        )
    save(w / "result", dict(source=url, lots=led, links=links))


VALLEY = "https://services6.arcgis.com/ikurHvtarxfN6u3u/arcgis/rest/services/Valley_County_Parcels_Open_Data/FeatureServer/0"


def valley(i):
    w = h.folder(i)
    base = polygon(i)
    county = {
        str(a["PARCELNO"]).strip(): (
            p,
            tuple(n.ob.normalize(a[k] or "") for k in ["OwnerName1", "OwnerName2"]),
        )
        for a, p in nw.query(
            w, VALLEY, "PARCELNO,OwnerName1,OwnerName2", bounds=base.buffer(0.001).bounds
        )
    }
    p = sh.union_all([county[k][0] for k in R[i]["lots"]])
    blocks = {}
    table = {}
    for k, (g, t) in sorted(county.items()):
        if g.intersects(p) and re.fullmatch("[A-Za-z0-9-]+", k):
            table[k] = dict(
                block=blocks.setdefault(t, len(blocks) + 1) if any(t) else None,
                classification=classify(" ".join(filter(None, t))),
            )
    save(w / "county", dict(source=VALLEY, lots=table))
    print(i, len(table), len(set(table) ^ set(read(w / "ledger")["ledger"])))


def cross_groups():
    import itertools

    w = h.folder("cross")
    d = read(w / "result")
    ids = list(d["lots"])[:]
    own = [k for k in ids if k not in ["RP59N02W080002A", "RP59N02W040001A"]]
    geo = {
        a["pin"].strip(): p
        for a, p in nw.query(w, d["source"], "pin", where="pin IN (" + ",".join(map(repr, own)) + ")")
    }
    out = {}
    for k, j in itertools.combinations(own, 2):
        link = d["links"][n.key([k, j])]
        if link["same_block"] or link["gap_m"] == 0:
            g = geo[k].union(geo[j])
            out[n.key([k, j])] = dict(
                fit=fit(g.centroid.y, g.centroid.x),
                connected=link["connected"],
                same_block=link["same_block"],
            )
    save(w / "groups", out)
    print([(k, x["fit"]["n"]) for k, x in out.items()])


def valley_change():
    w = h.folder(124)
    geo = nw.geometry(w)
    county = list(
        nw.query(w, VALLEY, "PARCELNO,OwnerName1,OwnerName2", bounds=polygon(124).buffer(0.001).bounds)
    )
    groups = {}
    out = {}
    for k in R[124]["lots"]:
        p = geo[k]
        attr, g = max(county, key=lambda item: p.intersection(item[1]).area)
        t = tuple(n.ob.normalize(attr[j] or "") for j in ("OwnerName1", "OwnerName2"))
        fwd = n.w.projector(p.centroid.x)[0]
        fraction = transform(fwd, p.intersection(g)).area / transform(fwd, p).area
        out[k] = dict(
            exact_id=any(a["PARCELNO"] == k for a, _ in county),
            largest_intersection_pct=100 * fraction,
            block=groups.setdefault(t, len(groups) + 1) if any(t) else None,
            classification=classify(" ".join(filter(None, t))),
        )
    save(
        w / "county",
        dict(
            source=VALLEY,
            comparison=out,
            reason="Current county footprint differs. State parcel identifiers retained for comparison only.",
        ),
    )


def cowlitz():
    w = h.folder(100)
    d = nw.fetch(
        w,
        h.SMA + "/query",
        dict(
            f="geojson",
            returnZ="false",
            returnM="false",
            where="OBJECTID=465",
            outFields="ADMIN_AGENCY_CODE",
            outSR=4326,
        ),
        90000000,
    )
    assert d["features"][0]["properties"]["ADMIN_AGENCY_CODE"] == "USFS"
    p = polygon(100)
    save(
        w / "sma",
        [
            dict(
                forest=True,
                geometry=sh.geometry.mapping(
                    sh.make_valid(
                        sh.clip_by_rect(sh.geometry.shape(x["geometry"]), *p.buffer(0.001).bounds)
                    )
                ),
            )
            for x in d["features"]
        ],
    )


def provenance():
    d = read(W / "koot")
    with patch.object(us.sl, "fetch", lambda name, url: (us.sl.CACHE / name).read_text()):
        pt = us.inventory()["752:ID:SNTL"][2]
        for f in ["published", "centroid"]:
            r = d[f]
            r["station_752_km"] = us.sl.distance((r["lat"], r["lon"]), pt)
    old = read(h.OUT / "sites.json")[R[21]["id"]]
    prior = old["layouts"][old["root"]]
    d.update(
        outcome="floor_provenance_review",
        reason="no_R0_floor (n=5)",
        return_m=prior["return_m"],
        margin_m=prior["margin_m"],
        prior="data/snowrecon_us_inland/sites.json",
    )
    return d


def prepare(i):
    allowed(i)
    w = h.folder(i)
    for layer in (["pad", "sma"] if i == 100 else ["pad", "sma", "idl"]):
        if not (w / layer).is_file():
            raise RuntimeError(f"{i} pending_retry {layer}")
    groups = h.combinations(i)
    prior = {
        k: r
        for d in read(h.OUT / "sites.json").values()
        for k, r in d.get("layouts", {}).items()
        if r["status"] == "measured"
    }
    known = nw.check_prior(set(groups) - set(prior))
    print(i, len(groups), len(set(groups) & set(prior)), flush=True)
    for key in set(groups) & set(prior):
        save(
            w / (key + ".result"),
            dict(prior[key], source="#484 · data/snowrecon_us_inland/sites.json · " + key),
        )
    save(w / "prior", known)
    save(w / "groups", {k: sh.geometry.mapping(g) for k, g in groups.items()})


def access():
    items = {k: g for i in TARGET for k, g in read(h.folder(i) / "groups").items()}
    d = n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [("audit", [[k, None, None, g] for k, g in items.items()])],
    )
    save(W / "access", {k: n.travel(d, k) for k in items})


def measure(i):
    allowed(i)
    h.setup(i)
    w = h.folder(i)
    nw.guard()
    geo = h.eligible(i)
    meta = read(w / "block.info")
    z = h.np.load(w / "block.npy", mmap_mode="r")
    x, y, X, Y = meta["bounds"]
    t = h.a.Affine(1, 0, x, 0, -1, Y)
    area = sh.union_all(list(geo.values()))
    roads = n.roads(area, area.centroid.x)
    assert roads is not None
    state = read(w / "idl") if i != 100 else []
    if (w / "sma").exists():
        state += read(w / "sma")
    save(w / "state", state)
    clipped, info = nw.private(w, geo, z, t)
    save(w / "details", info)
    root = n.key(R[i]["lots"])
    rows = {}
    travel = read(W / "access")
    for k in sorted(read(w / "groups"), key=lambda k: (k != root, k.count("+"), k)):
        ids = k.split("+")
        assert set(ids) & set(R[i]["lots"]) and set(ids) <= set(geo)
        path = w / (k + ".result")
        if not path.exists():
            depth = max(info[j]["depth_m"] for j in ids)
            if depth > 5:
                r = dict(status="boundary_review", depth_m=depth)
            elif len(ids) > 3 and k != root:
                r = dict(status="reserve", reason="above preferred 1–3 lots")
            else:
                nw.guard()
                g = sh.union_all([clipped[j] for j in ids])
                if g.is_empty:
                    raise ValueError("empty")
                r = nw.measure(w, k, g, z, t, roads)
            save(path, dict(r, getting_there_km=travel[k]))
        rows[k] = read(path)
        print(i, k, rows[k]["status"], rows[k].get("return_m"), flush=True)
    save(w / "result", dict(grid=meta, details=info, layouts=rows))


def summary(i, crosslinks):
    x = R[i]
    root = n.key(x["lots"])
    if i == 21:
        return dict(provenance(), root=root)
    w = h.folder(i)
    fitrow = read(w / "fit")
    d = dict(root=root, fit=fitrow, parents=x["lots"])
    if i not in TARGET:
        assert fitrow["floor_m"] is None
        d.update(
            outcome="no_R0_floor",
            reason=f"no_R0_floor (n={fitrow['n']})",
            terrain="existing evidence only",
        )
        if i in BONNER:
            d["rule10"] = "not measured · no R0 floor"
        links = {
            k: v
            for k, v in crosslinks["links"].items()
            if root in k.split("+") and (v["same_block"] or v["gap_m"] == 0)
        }
        if links:
            d["links"] = links
        return d
    data = read(w / "result")
    led = read(w / "ledger")
    eligible = set(data["details"])
    for k, v in led["ledger"].items():
        edges = [j for j, c in v["contacts"].items() if c["connected"]]
        v["reason"] = (
            "parent"
            if k in x["lots"]
            else (
                "same block edge"
                if k in eligible
                else (
                    "ownership unverified"
                    if edges and not v["block"]
                    else (
                        "different block"
                        if edges
                        else (
                            "corner only"
                            if all(c["overlap_m2"] == 0 for c in v["contacts"].values())
                            else "boundary review"
                        )
                    )
                )
            )
        )
    prior = nw.prior(x["id"])
    if read(w / "prior").get(root):
        prior["parent_lidar"] = (
            "gap · " + read(w / "prior")[root]["source"] + " · " + read(w / "prior")[root]["status"]
        )
    d.update(data, contacts=led["ledger"], parcel_source=led["source"], before=prior)
    if (w / "county").exists():
        d["county"] = read(w / "county")
    best = h.best(data["layouts"], root)
    r = data["layouts"][best]
    d.update(best=best, outcome=r.get("assessment", r["status"]))
    if i == 124:
        d["outcome"] = "parcel_identity_review"
    if i == 100:
        d["ownership"] = "pending_retry (gis.co.cowlitz.wa.us, gis.cowlitzwa.gov) · state geometry only"
    return d


def lines(i, d):
    if i == 21:
        a, b = d["published"], d["centroid"]
        return [
            "Floor provenance review · no_R0_floor (n=5) at the four-lot centroid.",
            f"Published floor {a['floor_m']} m · {a['n']} stations · r² {a['r2']}. #240 reused the #221 seed {d['seed']}.",
            f"Centroid · {b['n']} stations · r² {b['r2']}. Station 752 moves from {a['station_752_km']:.6f} km to {b['station_752_km']:.6f} km, beyond 60 km.",
            f"Return {d['return_m']} m, {-d['margin_m']} m short. Discretion applies only on the seed floor. The site itself has no qualifying R0 floor. Published tier unchanged.",
        ]
    f = d["fit"]
    if d["outcome"] == "no_R0_floor":
        out = [
            f"Frozen rank {i} · no_R0_floor (n={f['n']}) · r² {f['r2']}. R0 needs six stations within 60 km and r² ≥ 0.4. No new terrain measurement."
        ]
        for key, c in d.get("links", {}).items():
            other = next(k for k in key.split("+") if k != d["root"])
            link = (
                f"{c['overlap_m2']} m² overlap at {c['depth_m']} m depth"
                if c["overlap_m2"]
                else (
                    f"{c['shared_m']} m shared edge"
                    if c["shared_m"]
                    else "corner only" if c["gap_m"] == 0 else f"{c['gap_m']} m gap"
                )
            )
            out.append(
                f"{other} · {link} · "
                + ("same recorded block" if c["same_block"] else "different recorded block")
                + (". Referred to UsaC." if c["handoff"] else ".")
            )
        return out
    out = h.lines(i, d)
    if i == 100:
        out.insert(
            1,
            "County parcel endpoints unavailable. State geometry only. Neighbour ownership unverified.",
        )
    if i == 124:
        out.insert(
            1,
            "Parcel identity review. Neither state ID matched Valley County. Largest county overlaps cover "
            + " and ".join(
                str(x["largest_intersection_pct"]) + "%" for x in d["county"]["comparison"].values()
            )
            + " of the state lots.",
        )
    for k, v in d["details"].items():
        if v["depth_m"] > 0:
            out.append(
                f"{k} · {v['public_m2']} m² public overlap, {v['depth_m']} m depth. "
                + ("Boundary review." if v["depth_m"] > 5 else "Strip removed.")
            )
    return out


def publish():
    configure()
    crosslinks = read(W / "cross/result")
    crosslinks.update(
        input_crs="EPSG:4326",
        geometryPrecision=9,
        measurement_crs="EPSG:32611",
        comparison=dict(
            source=crosslinks["source"],
            measurement_crs="EPSG:5070",
            geometryPrecision=9,
            revision="#487 3b450942fae177b6793c9631797e8581d5687c45 · docs/snowrecon_us/weber-blocks/",
            shared_edge=dict(
                file="NW-ID-RP59N02W080002A.json", other="RP59N02W090001A", shared_m=1607.0596356005353
            ),
            sliver=dict(
                file="NW-ID-RP59N02W040001A.json",
                other="RP59N02W090001A",
                overlap_m2=2.234863225621724,
                depth_m=0.002841518212079164,
            ),
        ),
    )
    crosslinks["combined"] = read(W / "cross/groups")
    travel = read(e.DOC.parent / "snowrecon_access.json")
    sites = {}
    handoff = {}
    cards = {}
    runs = {}
    for i, x in R.items():
        uid = x["id"]
        d = sites[uid] = summary(i, crosslinks)
        d["getting_there_km"] = n.travel(travel, uid)
        cards[uid] = lines(i, d)
        for key, r in d.get("layouts", {}).items():
            added = sorted(set(key.split("+")) - set(x["lots"]))
            if added:
                handoff[key] = dict(
                    parent=uid, added=added, status=r["status"], getting_there_km=r["getting_there_km"]
                )
    for key in TARGET + ["cross"]:
        w = h.folder(key)
        run = nw.logs(w)
        run["window_reservation"] = int((w / "bytes").read_text()) if (w / "bytes").exists() else 0
        assert run["bytes"] + run["window_reservation"] <= 2**31
        runs[str(key)] = run
    save(OUT / "sites.json", sites)
    save(OUT / "cross.json", crosslinks)
    save(
        OUT / "handoff.json",
        dict(UsaD=handoff, UsaC=[k for k, v in crosslinks["links"].items() if v["handoff"]]),
    )
    save(
        OUT / "sources.json",
        dict(runs=runs, tiles={p.stem + ".tif": read(p) for p in W.glob("*.proof")}, free=nw.guard()),
    )
    save(e.DOC / "floor57.json", cards)


def replay():
    """Re-run the dated acquisition with local snow, travel and road caches."""
    configure()
    W.mkdir(parents=True, exist_ok=True)
    if any(W.iterdir()):
        raise ValueError("Set FLOOR57_WORK to an empty directory")
    nw.guard()
    koot()
    triage()
    triaged()
    cross()
    cross_groups()
    valley(105)
    valley_change()
    for i in TARGET:
        w = h.folder(i)
        if not (w / "ledger").exists():
            raise RuntimeError(f"{i} pending_retry parcel source")
        layers(i)
        if i == 100 and not (w / "sma").exists():
            cowlitz()
        prepare(i)
    access()
    for i in TARGET:
        nw.guard()
        acquire(i)
        measure(i)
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
        assert read(e.DOC / "floor57.json") == {r["id"]: lines(i, sites[r["id"]]) for i, r in R.items()}
