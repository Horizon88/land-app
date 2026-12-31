"""Frozen western ranks, with Adams carried forward without new lookups."""

from pathlib import Path
from unittest.mock import patch
import os, json, re, itertools
from urllib.parse import urlparse
import snowrecon_rank63 as last
from snowrecon_rank63 import A, PAIR, TRIPLE, base, h, n, nw, e, sh, transform, read, save

W = Path(os.getenv("INLAND_WORK", "/tmp/sr64"))
OUT = e.D / "snowrecon_us_rank64"
R = {r["rank"]: r for r in read(OUT / "ranking.json")["sites"]}


def config():
    base.W = W
    base.configure()


def parent(i):
    x = R[i]
    if x["tab"] == "nevada":
        return sh.geometry.shape(
            next(
                r
                for r in read(e.DOC.parent / "nevada/index.json")["rows"]
                if r["snowrecon_id"] == x["id"]
            )["geometry"]
        )
    with patch.object(last.prev, "R", R):
        return last.prev.polygon(i)


def closure():
    a = read(last.OUT / "sites.json")[A]
    out = dict(
        id=A,
        status="hold",
        handoff="data/snowrecon_us_rank63/handoff.json",
        open_items=[
            "Idaho SOS challenge",
            "official permit boundary",
            "zoning",
            "development affiliation",
            "legal and winter access unknown",
            "title and sale unknown",
        ],
        layouts={},
    )
    for k in (PAIR, TRIPLE):
        d = a["layouts"][k]["rule7"]
        r = last.OLD["layouts"][k]
        out["layouts"][k] = dict(
            return_m=r["return_m"],
            days=r["days"],
            nced_pct=d["easements"]["nced"]["pct"],
            approach_m=d["approach"]["total_m"],
        )
    save(OUT / "adams.json", out)


def triage():
    config()
    closure()
    with patch.object(last, "R", R), patch.object(last, "parent", parent):
        last.triage()
        last.footprints()


KLICK = "https://services9.arcgis.com/jOyAPi8TFd9XL78l/arcgis/rest/services/KlickitatParcels_2026/FeatureServer/0"
KZONE = "https://services8.arcgis.com/BZwiHsYt8rydnuHu/arcgis/rest/services/Zoning_KlickitatSkamania___Klickitat/FeatureServer/31"


def irs(state):
    with patch.object(base, "IRS", base.IRS.replace("eo_id", "eo_" + state.lower())):
        return base.irs(set())


def zone(i, url, field):
    p = parent(i)
    try:
        hits = [
            a[field]
            for a, g in nw.query(h.folder(i), url, field, bounds=p.bounds)
            if p.intersection(g).area > 0
        ]
        return dict(
            source=url,
            hits=len(hits),
            flag=any(re.search(r"\b(resort|ski|club)\b", str(v), re.I) for v in hits),
        )
    except Exception as ex:
        return dict(source=url, status=retry(url, ex))


def retry(url, ex):
    return f"pending_retry ({urlparse(url).hostname}) · {type(ex).__name__}"


def klick(i, clubs):
    from statistics import median

    w = h.folder(i)
    ids = R[i]["lots"]
    rows = list(
        nw.query(
            w,
            KLICK,
            "PARCEL_NUM,NAME,ADDRESS,ACRES,IMPRV,TOTAL_AV,LEGAL",
            bounds=parent(i).buffer(0.00025).bounds,
        )
    )

    def density(a):
        return (
            float(a["TOTAL_AV"]) / float(a["ACRES"])
            if a["TOTAL_AV"] and float(a["ACRES"] or 0) > 0
            else None
        )

    prices = [density(a) for a, p in rows if density(a)]
    geo = {str(a["PARCEL_NUM"]).strip(): p for a, p in rows}
    print(i, len(geo), len(rows), set(ids) - set(geo), flush=True)
    assert all(j in geo for j in ids)
    area = sh.union_all([geo[j] for j in ids])
    proj = n.w.projector(area.centroid.x)[0]
    led = {}
    blocks = {}
    for a, p in rows:
        if not area.intersects(p):
            continue
        k = str(a["PARCEL_NUM"]).strip()
        assert re.fullmatch("[0-9A-Za-z-]+", k) and k not in led
        name = base.norm(a["NAME"])
        raw = str(a["ADDRESS"] or "")
        m = re.fullmatch(
            r"(.+?)[,\n]+\s*([^,\n]+?)[, ]+([A-Z]{2})\s+(\d{5}(?:-\d{4})?)", raw.strip().upper()
        )
        addr = base.address(*m.groups()) if m else None
        token = (name, base.norm(raw))
        led[k] = dict(
            block=blocks.setdefault(token, len(blocks) + 1) if all(token) else None,
            classification=base.classify(name),
            improved=float(a["IMPRV"]) > 0 if a["IMPRV"] is not None else None,
            high_value=density(a) >= 3 * median(prices) if density(a) else None,
            subdivision=bool(re.search(r"\b(SUBDIVISION|PLAT|SUBDIV)\b", str(a["LEGAL"]), re.I)),
            irs=compare([(name, addr)], clubs),
            contacts={
                j: nw.contact(transform(proj, p), transform(proj, geo[j]))
                for j in ids
                if j != k and p.intersects(geo[j])
            },
        )
    save(w / "ledger", dict(source=KLICK, parents=ids, ledger=led))
    save(w / "geo", {k: sh.geometry.mapping(geo[k]) for k in led})
    save(w / "review", dict(zoning=zone(i, KZONE, "ZoneDesc"), lots={j: led[j] for j in ids}))


def compare(records, clubs):
    return base.match(records, clubs) if clubs is not None else "not_checked (www.irs.gov)"


def check_wa():
    config()
    clubs = irs("WA")
    save(W / "WA", len(clubs) if clubs is not None else None)
    for i in [277, 306, 266, 291, 322]:
        try:
            klick(i, clubs)
        except Exception as ex:
            save(h.folder(i) / "review", dict(error=retry(KLICK, ex), lots={}))
            raise


def verdict(foot, review):
    if foot["inside"] or foot["distance_m"] <= 5:
        return "not a lead: resort or club land"
    if any(
        r.get("irs") in ("exact name", "full mailing tuple") for r in review.get("lots", {}).values()
    ):
        return "not a lead: resort or club land"
    return "unresolved"


def gate(i):
    w = h.folder(i)
    fit = read(w / "fit")
    if not qualified(fit):
        raise ValueError("no_R0_floor")
    review = read(w / "review")
    if set(review["lots"]) != set(R[i]["lots"]) or any("irs" not in x for x in review["lots"].values()):
        raise ValueError("incomplete parcel checks")
    if verdict(read(w / "footprint"), review) != "unresolved":
        raise ValueError("resort")
    assert i in (277, 306)


def acquire(i):
    config()
    gate(i)
    w = h.folder(i)
    save(w / "floor", read(w / "fit"))
    area = sh.union_all(list(h.eligible(i).values()))
    box = area.envelope.buffer(0.001)
    if not (w / "dem").exists():
        save(
            w / "dem",
            nw.fetch(
                w,
                nw.TNM,
                dict(
                    bbox=",".join(map(str, box.bounds)),
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    max=500,
                ),
            ),
        )
    print(
        i,
        [(x["downloadURL"].split("/")[-1], x["sizeInBytes"]) for x in read(w / "dem")["items"]],
        flush=True,
    )
    if not (w / "pad").exists():
        save(
            w / "pad",
            [
                dict(forest=a["Mang_Name"] == "USFS", geometry=sh.geometry.mapping(p.intersection(box)))
                for a, p in nw.query(
                    w, nw.PAD, "OBJECTID,Mang_Name", "Own_Type <> 'PVT' OR Own_Type IS NULL", box.bounds
                )
            ],
        )
    if not (w / "sma").exists():
        base.sma(i)
    with patch.object(base, "R", R), patch.object(base, "WA", [i]):
        base.tiles(i)


WA = (277, 306)


def expanded():
    config()
    geo = {j: p for i in WA for j, p in h.eligible(i).items()}
    with patch.object(last, "R", geo), patch.object(last, "parent", geo.__getitem__):
        last.footprints()


def others():
    import snowrecon_warners as west, snowrecon_east_or as east

    config()
    for state in ["ID", "OR", "CA", "NV"]:
        clubs = irs(state)
        save(W / state, len(clubs) if clubs is not None else None)
        for i, r in R.items():
            if state_for(i) != state or not needs(i) and i not in (273, 296):
                continue
            w = h.folder(i)
            p = parent(i)
            if state == "ID":
                with patch.object(h, "parent", parent):
                    h.zones(i)
                url = n.w.URLS["ID-Bonner"]
                fields = "pin,owner1,owner2"
            elif state == "CA":
                url, _, fields = west.SOURCES["Modoc"]
            elif "41037" in r["id"]:
                url = west.SOURCES["Lake"][0]
                fields = "MapTaxlot,OwnerLine1,MailAdd1,MailAdd2,MailCity,MailState,MailZip,Dwelling"
            elif "41023" in r["id"]:
                url = east.SOURCES["Grant"][0]
                fields = "MapTaxlot,MNAM,MZON,AIMP"
            else:
                url, _, fields = east.SOURCES["Wallowa"]
            out = dict(
                source=url, lots={}, zoning=read(w / "zones") if (w / "zones").exists() else "unknown"
            )
            try:
                parts = {}
                for a, g in nw.query(w, url, fields, bounds=p.bounds):
                    k = str(a[fields.split(",")[0]]).strip()
                    if "Taxlot" in a:
                        k += "-" + str(a["Taxlot"])
                    if k not in r["lots"]:
                        continue
                    parts.setdefault(k, []).append(g)
                    addr = base.address(
                        " ".join(str(a.get(x) or "") for x in ("MailAdd1", "MailAdd2")),
                        a.get("MailCity"),
                        a.get("MailState"),
                        a.get("MailZip"),
                    )
                    records = [
                        (base.norm(a[j]), addr)
                        for j in ("owner1", "owner2", "OwnerLine1", "MNAM")
                        if a.get(j)
                    ]
                    out["lots"][k] = dict(
                        classification=base.classify(records[0][0]) if records else "unknown",
                        irs=compare(records, clubs),
                        zoning_flag=(
                            bool(re.search("resort|club|ski", str(a["MZON"]), re.I))
                            if a.get("MZON")
                            else None
                        ),
                    )
                out["missing"] = sorted(set(r["lots"]) - set(parts))
                if i in (273, 296):
                    save(w / "geo", {k: sh.geometry.mapping(sh.union_all(v)) for k, v in parts.items()})
            except Exception as ex:
                out["error"] = retry(url, ex)
            save(w / "review", out)
            print(i, out.get("missing"), out.get("error"), flush=True)


def state_for(i):
    x = R[i]["id"]
    if x.startswith("NW-ID"):
        return "ID"
    if x.startswith("NV-"):
        return "NV"
    return {"41": "OR", "53": "WA", "06": "CA"}[x.split("-")[1][:2]]


def needs(i):
    return state_for(i) == "ID" or read(h.folder(i) / "footprint")["distance_m"] <= 20000


def qualified(f):
    return f["n"] >= 6 and f["r2"] is not None and f["r2"] >= 0.4 and f["floor_m"] is not None


def measure(i):
    config()
    gate(i)
    h.setup(i)
    w = h.folder(i)
    geo = h.eligible(i)
    led = read(w / "ledger")["ledger"]
    for j in geo:
        led[j]["footprint"] = read(h.folder(j) / "footprint")
        assert verdict(led[j]["footprint"], dict(lots={j: led[j]})) == "unresolved"
    with patch.object(h, "R", R):
        groups = h.combinations(i)
    fits = {k: base.fit(p.centroid.y, p.centroid.x) for k, p in groups.items()}
    travel = base.travel(groups)
    save(w / "state", read(w / "sma"))
    z, t, grid = nw.grid(w, geo)
    print(i, grid, flush=True)
    clipped, info = nw.private(w, geo, z, t)
    area = sh.union_all(list(geo.values()))
    with patch.object(n.w, "CACHE", W / "roads" if i == 277 else n.w.CACHE):
        roads = n.roads(area, area.centroid.x)
    assert roads is not None
    depths = {j: {} for j in geo}
    proj = n.w.projector(area.centroid.x)[0]
    for src in ("pad", "sma"):
        layer = sh.union_all([sh.geometry.shape(x["geometry"]) for x in read(w / src)])
        for j, p in geo.items():
            cut = transform(proj, p.intersection(layer))
            depth = n.ob.overlap(transform(proj, p), cut)
            depths[j][src] = dict(area_m2=cut.area, depth_m=depth["max_depth_m"] if depth else 0)
    rows = {}
    for k in sorted(groups, key=lambda x: (x.count("+"), x)):
        path = w / (k + ".result")
        if not path.exists():
            ids = k.split("+")
            fit = fits[k]
            if not qualified(fit):
                r = dict(status="no_R0_floor")
            elif not last.prev.clear(k, depths):
                r = dict(
                    status="boundary_review",
                    depth_m=max(v["depth_m"] for j in ids for v in depths[j].values()),
                )
            elif len(ids) > 3:
                r = dict(status="reserve", reason="above preferred 1–3 lots")
            else:
                nw.guard()
                with patch.object(nw, "snow", lambda _: fit):
                    r = nw.measure(w, k, sh.union_all([clipped[j] for j in ids]), z, t, roads)
            save(
                path,
                dict(
                    r, fit=fit, getting_there_km=travel[k], source="USGS 1 m · " + k, rule10="unresolved"
                ),
            )
        rows[k] = read(path)
        print(i, k, rows[k]["status"], rows[k].get("missing"), rows[k].get("return_m"), flush=True)
    save(
        w / "results",
        dict(
            ledger=led,
            depths=depths,
            details=info,
            layouts=rows,
            grid=grid,
            best=h.best(rows, n.key(R[i]["lots"])),
        ),
    )
    if any(x["status"] == "pending_lidar" for x in rows.values()):
        nw.survey(str(i))


def roads277():
    import requests

    config()
    w = h.folder(277)
    cache = h.folder("roads")
    county = cache / "tl_2025_us_county.zip"
    if not county.exists():
        county.symlink_to(n.w.CACHE / county.name)
    for code in ["53039", "41027"]:
        path = cache / f"tl_2025_{code}_roads.zip"
        if path.exists():
            continue
        if (n.w.CACHE / path.name).exists():
            path.symlink_to(n.w.CACHE / path.name)
            continue
        url = "https://www2.census.gov/geo/tiger/TIGER2025/ROADS/" + path.name
        rec = dict(url=url, bytes=0, before=nw.guard())
        try:
            with requests.get(url, stream=True, timeout=35) as r:
                rec["http"] = r.status_code
                r.raise_for_status()
                with path.open("wb") as out:
                    for chunk in r.iter_content(65536):
                        rec["bytes"] += len(chunk)
                        assert rec["bytes"] < 30 * 2**20
                        out.write(chunk)
        finally:
            rec["after"] = nw.guard()
            with (w / "log").open("a") as log:
                print(json.dumps(rec), file=log)


def bound(i, d):
    import numpy as np

    w = h.folder(i)
    geo = h.eligible(i)
    data = read(w / "lpc")
    assert len(data["items"]) == data["total"]
    matched = []
    for item in data["items"]:
        if "WA_FEMAHQ_2018_D18" not in item["title"]:
            continue
        matched.append(item["boundingBox"])
    proj = n.w.projector(next(iter(geo.values())).centroid.x)[0]
    boxes = [
        transform(proj, sh.box(b["minX"], b["minY"], b["maxX"], b["maxY"])).envelope.buffer(10)
        for b in matched
    ]
    x, y, X, Y = d["grid"]["bounds"]
    t = h.a.Affine(1, 0, x, 0, -1, Y)
    z = np.load(w / "block.npy", mmap_mode="r")
    # Upper bound only. Treat every same-project envelope plus 10 m as perfect.
    public = sh.union_all(
        [sh.geometry.shape(r["geometry"]) for layer in ["sma", "pad"] for r in read(w / layer)]
    )
    mask = np.isfinite(z)
    if boxes:
        mask |= h.a.geometry_mask(boxes, z.shape, t, invert=True, all_touched=True)
    for key, r in d["layouts"].items():
        if r["status"] != "pending_lidar":
            continue
        shape = sh.union_all([geo[k].difference(public) for k in key.split("+")])
        need = h.a.geometry_mask([transform(proj, shape).buffer(5)], z.shape, t, invert=True)
        assert int(need.sum()) == r["required"]
        r["missing_at_least"] = int((need & ~mask).sum())
        assert r["missing_at_least"] * 100 > r["required"] and r["missing_at_least"] <= r["missing"]
        print(i, key, r["missing_at_least"], int(need.sum()), r["required"])
    d["lpc"] = dict(
        total=data["total"],
        same_project=matched,
        padding_m=10,
        other_project=sorted(
            set(x["title"].split()[4] for x in data["items"] if "WA_FEMAHQ_2018_D18" not in x["title"])
        ),
    )


def cluster():
    config()

    g = {i: parent(i) for i in R}
    pairs = {}
    for i, j in itertools.combinations(g, 2):
        if state_for(i) != state_for(j):
            assert g[i].disjoint(g[j])
            continue
        proj = n.w.projector(g[i].centroid.x)[0]
        p, q = transform(proj, g[i]), transform(proj, g[j])
        pairs[f"{i}+{j}"] = nw.contact(p, q)
        if p.intersects(q):
            print(i, j, p.distance(q))
    save(W / "pairs", pairs)


def grant():
    import snowrecon_east_or as east

    ids = R[273]["lots"] + R[296]["lots"]
    url = east.SOURCES["Grant"][0]
    records = {}
    geo = {}
    for a, p in nw.query(
        h.folder("cluster"),
        url,
        "MapTaxlot,MNAM,MAD1,MAD2,MCST,MZIP",
        where="MapTaxlot IN (" + ",".join(map(repr, ids)) + ")",
    ):
        k = a["MapTaxlot"]
        records[k] = tuple(base.norm(a[j]) for j in ["MNAM", "MAD1", "MAD2", "MCST", "MZIP"])
        geo[k] = p
    assert set(records) == set(ids)
    blocks = {}
    led = {k: blocks.setdefault(v, len(blocks) + 1) if v[0] else None for k, v in records.items()}
    layouts = {}
    for size in range(1, 5):
        for group in itertools.combinations(ids, size):
            area = sh.union_all([geo[j] for j in group])
            pt = area.centroid
            layouts[n.key(group)] = dict(
                same_block=len({led[j] for j in group}) == 1 if all(led[j] for j in group) else None,
                connected=nw.connection(group, geo)["connected"] if size > 1 else True,
                fit=base.fit(pt.y, pt.x),
            )
    save(W / "combined", dict(blocks=led, layouts=layouts))
    print(led, [r["fit"]["n"] for r in layouts.values()])


def catalog():

    config()

    def query(k):
        i, name = k
        w = h.folder("zone" + str(i))
        if (w / "catalog").exists():
            return
        p = parent(i)
        url = "https://www.arcgis.com/sharing/rest/search"
        q = f'"{name} County" AND (zoning OR subdivision) AND type:"Feature Service"'
        data = nw.fetch(w, url, dict(f="json", q=q, num=100, bbox=",".join(map(str, p.bounds))))
        items = [
            r
            for r in data["results"]
            if "url" in r and re.search("zoning|subdivision", r["title"], re.I)
        ]
        save(w / "catalog", dict(query=q, total=data["total"], titles=len(items)))
        print(name, [(r["title"][:40], r["url"]) for r in items[:4]], flush=True)

    for item in [(301, "Lake"), (263, "Wallowa"), (287, "Modoc"), (329, "Grant"), (262, "Chelan")]:
        query(item)


def local_checks():
    config()
    for i in [263, 323]:
        w = h.folder(i)
        d = read(w / "review")
        d["zoning"] = zone(
            i,
            "https://services.arcgis.com/uUvqNMGPm7axC2dD/arcgis/rest/services/Ind_Com_Zoning/FeatureServer/0",
            "localZDesc",
        )
        save(w / "review", d)
    for i in [262, 295, 302, 312, 313]:
        w = h.folder(i)
        d = dict(
            error="pending_retry (atlas.co.chelan.wa.us)",
            source=n.w.URLS["WA"],
            lots={},
            zoning="unknown",
        )
        try:
            for a, p in nw.query(
                w, n.w.URLS["WA"], "ORIG_PARCEL_ID,VALUE_BLDG", bounds=parent(i).bounds
            ):
                k = a["ORIG_PARCEL_ID"]
                if k in R[i]["lots"]:
                    d["lots"][k] = dict(
                        classification="unknown",
                        irs="incomplete",
                        improved=float(a["VALUE_BLDG"]) > 0 if a["VALUE_BLDG"] is not None else None,
                    )
        except Exception as ex:
            d["geometry_status"] = retry(n.w.URLS["WA"], ex)
        save(w / "review", d)


def lines(i, d):
    f = d["fit"]
    review = d.get("review", {})
    text = [
        f"Frozen rank {i} · {d['outcome']} · n={f['n']} · r² {f['r2'] if f['r2'] is not None else 'undefined'}. "
        + (
            f"R0 floor {f['floor_m']} m."
            if qualified(f)
            else "R0 requires six GHCN SNOTEL stations within 60 km and r² ≥ 0.4."
        )
    ]
    text.append(
        f"Operating footprint {d['footprint']['distance_m']} m away. Resort review {d['rule10']}. No promotion."
    )
    if review:
        result = ", ".join(sorted({r["irs"] for r in review["lots"].values()}))
        text.append(f"IRS club comparison · {result}. Official boundary and subdivision status unknown.")
        if "error" in review:
            text.append(review["error"])
        for j, x in review["lots"].items():
            if x.get("improved"):
                text.append(
                    f"{j} · positive improvement value."
                    + (" High assessment per acre." if x.get("high_value") else "")
                )
    if i in (273, 296):
        text.append(
            "Ranks 273 and 296 share 2017.5247899153337 m. All 15 subsets have five stations, including the four-lot union. No R0 floor."
        )
    if i == 277:
        text.extend(
            [
                "03111800000400 + 03111900000100 · boundary review. PAD-US overlaps 03111900000100 by 1084.9089098713002 m² to 19.24278917306373 m depth. Neighbour 03111900000200 overlaps by 1786.5093976883525 m² to 20.97134133099463 m depth.",
                "49 of 52 layouts need boundary review. Three lack lidar coverage. On 03111800000400 alone, 491161 of 606850 required cells are missing. Even the padded same-project point cloud leaves at least 459019 cells uncovered.",
            ]
        )
    if i == 306:
        text.extend(
            [
                "04101400000100 + 04101400000200 · USGS 1 m missing all 2131604 required cells. No matching point-cloud project. Twelve layouts pending lidar and five larger reserves.",
                "Neighbour 04101100001000 · SMA overlap 268.0826974853701 m² to 1.2866736411894295 m depth. Strip excluded.",
            ]
        )
    return text


def publish():
    config()
    sites = {}
    cards = {}
    access = read(e.DOC.parent / "snowrecon_access.json")
    claims = read(e.D / "snowrecon_us_lidar_claims.json")
    for i, x in R.items():
        uid = x["id"]
        w = h.folder(i)
        fit = read(w / "fit")
        d = sites[uid] = dict(
            rank=i,
            fit=fit,
            footprint=read(w / "footprint"),
            getting_there_km=n.travel(access, uid),
            outcome="no_R0_floor",
        )
        if needs(i) or (w / "review").exists():
            d["review"] = read(w / "review")
        d["rule10"] = verdict(d["footprint"], d.get("review", {}))
        if qualified(fit):
            gate(i)
            d.update(read(w / "results"))
            d.pop("best")
            d["parcel_source"] = KLICK
            bound(i, d)
            d["outcome"] = d["layouts"][n.key(x["lots"])]["status"]
            for k, r in d["layouts"].items():
                if k in claims:
                    r["prior_claim"] = claims[k]
                if r["status"] != "pending_lidar":
                    r.pop("source")
        cards[uid] = lines(i, d)
    old = read(last.OUT / "handoff.json")["adjacency"]["links"]
    links = {k: v for k, v in old.items() if v["handoff"]}
    assert not {j for k in links for j in k.split("+")}.intersection(
        j for x in R.values() for j in x["lots"]
    )
    save(
        OUT / "adjacency.json",
        dict(
            same_state=read(W / "pairs"),
            grant=read(W / "combined"),
            outside_scope=dict(lane="Ranks 213 and 257 · #514", links=links),
        ),
    )
    runs = {w.name: nw.logs(w) for w in sorted(W.iterdir()) if (w / "log").exists()}
    total = sum(r["bytes"] for r in runs.values())
    assert total <= 2**31
    save(
        OUT / "sources.json",
        dict(
            checked_on="2026-12-31",
            runs=runs,
            total_bytes=total,
            free=nw.guard(),
            operating=last.OLD["rule10"]["stats"],
            tiles={p.stem: read(p) for p in W.glob("*.proof")},
            irs_counts={j: read(W / j) for j in ("ID", "WA", "OR", "CA", "NV")},
            catalogs=[read(p) for p in sorted(W.glob("zone*/catalog"))],
        ),
    )
    save(
        OUT / "sites.json",
        dict(sorted(sites.items(), key=lambda x: x[1]["rule10"].startswith("not a lead"))),
    )
    save(e.DOC / "rank64.json", cards)


if __name__ == "__main__":
    publish()
