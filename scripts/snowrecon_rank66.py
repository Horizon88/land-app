"""Western ranks 331–400 and focused Washington follow-ups."""

import hashlib
import os, time, json, re, itertools
from pathlib import Path
from unittest.mock import patch
import snowrecon_rank64 as old
from snowrecon_rank64 import base, h, n, nw, e, sh, transform, read, save, last

W = Path(os.getenv("INLAND_WORK", "/tmp/sr66"))
OUT = e.D / "snowrecon_us_rank66"
CHELAN = [262, 295, 302, 312, 313]
PIN = read(old.OUT / "sites.json")
K = PIN[old.R[277]["id"]]
URL = "https://atlas.co.chelan.wa.us/arcgis/rest/services/ParcelsWithOwners/MapServer/0"


def config():
    old.W = W
    old.config()


def retry():
    config()
    w = h.folder("chelan")
    if (OUT / "chelan.json").exists():
        raise FileExistsError("retry closed")
    (w / "once").touch(exist_ok=False)
    time.sleep(8)
    try:
        d = nw.fetch(w, URL, dict(f="json"))
        save(w / "fields", [x["name"] for x in d["fields"]])
    except Exception as ex:
        save(
            w / "failure",
            dict(
                status=old.retry(URL, ex),
                attempts=2,
                retries=1,
                dates=[read(old.OUT / "sources.json")["checked_on"], time.strftime("%Y-%m-%d")],
            ),
        )


def refresh():
    config()
    w = h.folder(277)
    old.klick(277, None)
    found = read(w / "ledger")["ledger"]
    assert set(found) == set(K["ledger"])
    for k, r in found.items():
        assert all(v == K["ledger"][k][j] for j, v in r.items() if j not in ("irs", "block"))
    assert set(h.eligible(277)) == set(K["depths"])
    save(w / "review", K["review"])
    terrain_inputs()


def terrain_inputs():
    config()
    for field in ("fit", "footprint"):
        save(h.folder(277) / field, K[field])
    old.acquire(277)


DNR = (
    "https://gis.dnr.wa.gov/site3/rest/services/Public_Boundaries/WADNR_PUBLIC_Managed_Lands/MapServer/1"
)


def state():
    config()
    w = h.folder("state")
    box = sh.union_all(list(h.eligible(277).values())).envelope.buffer(0.001)
    meta = nw.fetch(w, DNR, dict(f="json"))
    key = next(x["name"] for x in meta["fields"] if x["type"] == "esriFieldTypeOID")
    save(
        w / "wa",
        [sh.geometry.mapping(p.intersection(box)) for a, p in nw.query(w, DNR, key, bounds=box.bounds)],
    )


R = {r["rank"]: r for r in read(OUT / "ranking.json")["sites"]}


def parent(i):
    custom = {
        332: "idwy-assemblies-2/index",
        339: "wave2/plots",
        353: "fs-edge/id",
        362: "../nevada/terrain_shadow",
    }
    if i in custom:
        row = next(
            x for x in read(e.DOC / (custom[i] + ".json"))["rows"] if x["snowrecon_id"] == R[i]["id"]
        )
        return sh.geometry.shape(row["geometry"])
    with patch.object(old, "R", R):
        return old.parent(i)


def triage():
    config()
    with patch.object(last, "R", R), patch.object(last, "parent", parent):
        last.triage()
        footprints()


FLOOR = [332, 347, 353, 362, 387]


def state_for(i):
    uid = R[i]["id"]
    if i == 339:
        return "WY"
    if i in [332, 353]:
        return "ID"
    with patch.object(old, "R", R):
        return old.state_for(i)


def metadata():
    config()
    for k, url in [
        ("WY", n.w.URLS["WY"]),
        ("ID", n.w.URLS["ID"]),
        ("Clearwater", n.w.URLS["ID-Clearwater"]),
        ("Yakima", base.YAK),
    ]:
        try:
            print(
                k,
                [r["name"] for r in nw.fetch(h.folder("meta"), url, dict(f="json"))["fields"]][:65],
                flush=True,
            )
        except Exception as ex:
            print(k, type(ex).__name__)


def tnm(ranks=FLOOR):
    config()
    for i in ranks:
        w = h.folder(i)
        d = nw.fetch(
            w,
            nw.TNM,
            dict(
                bbox=",".join(map(str, parent(i).buffer(0.002).bounds)),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
            ),
        )
        save(w / "dem", d)
        print(
            i,
            d["total"],
            [(x["downloadURL"].split("/")[-1], x["sizeInBytes"]) for x in d["items"]],
            flush=True,
        )


def footprints(geo=None):
    areas = {}
    shapes = []
    hashes = {}
    box = sh.box(-126, 38, -104, 51)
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
        assert hashes[key] == last.OLD["rule10"]["stats"][key]["sha256"]
    tree = sh.STRtree([g for g, _ in shapes])
    for i in (geo if geo else R):
        p = geo[i] if geo else parent(i)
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


def klickitat():
    import numpy as np

    config()
    w = h.folder(277)
    h.setup(277)
    geo = h.eligible(277)
    shapes = {
        key: sh.union_all([sh.geometry.shape(x["geometry"]) for x in read(w / key)])
        for key in ("pad", "sma")
    }
    shapes["wa"] = sh.union_all([sh.geometry.shape(x) for x in read(W / "state/wa")])
    proj = n.w.projector(next(iter(geo.values())).centroid.x)[0]
    depths = {}
    for j, p in geo.items():
        depths[j] = {}
        for name, layer in shapes.items():
            cut = transform(proj, p.intersection(layer))
            ov = n.ob.overlap(transform(proj, p), cut)
            depths[j][name] = dict(area_m2=cut.area, depth_m=ov["max_depth_m"] if ov else 0)
            if name != "wa":
                assert depths[j][name] == K["depths"][j][name]
    z, t, grid = nw.grid(w, geo)
    assert grid == K["grid"]
    for item in grid["windows"]:
        key = Path(item["tile"]).stem
        assert (
            read(W / (key + ".proof"))["native"]
            == read(old.OUT / "sources.json")["tiles"][key]["native"]
        )
    public = sh.union_all(list(shapes.values()))
    safe = {j: p for j, p in geo.items() if last.prev.clear(j, depths)}
    groups = {}
    for size in range(1, 6):
        for ids in itertools.combinations(safe, size):
            if nw.connection(ids, safe)["connected"]:
                groups[n.key(ids)] = sh.union_all([safe[j] for j in ids])
    root = n.key(old.R[277]["lots"])
    groups["trimmed"] = sh.union_all([geo[j] for j in root.split("+")]).difference(public)
    travel = base.travel(groups)
    rows = {}
    for key, p in groups.items():
        keep = transform(proj, p.difference(public))
        mask = h.a.geometry_mask([keep.buffer(5)], z.shape, t, invert=True)
        required = int(mask.sum())
        missing = int((mask & ~np.isfinite(z)).sum())
        print(key, required, missing, flush=True)
        rows[key] = dict(
            required=required,
            missing=missing,
            getting_there_km=travel[key],
            status="pending_lidar" if missing else "needs_measurement",
            fit=K["layouts"].get(key, {}).get("fit", K["fit"]),
        )
    trimmed = rows.pop("trimmed")
    trimmed.update(
        basis=root,
        label="trimmed_footprint (requires survey)",
        remaining_m2=transform(proj, groups["trimmed"]).area,
    )
    save(w / "audit", dict(depths=depths, layouts=rows, trimmed=trimmed, grid=grid))


def inputs(i):
    import snowrecon_warners as west, snowrecon_east_or as east

    st = state_for(i)
    if i in (354, 397):
        return n.w.URLS["ID-Bonner"], "pin,owner1,owner2", ("owner1", "owner2"), ()
    if i in (333, 363):
        return n.w.URLS["ID-Shoshone"], "PV_ID,Owner_Full,SUBDIV_NAM,Zoning", ("Owner_Full",), ()
    if i == 332:
        return (
            n.w.URLS["ID-Clearwater"],
            "PARCEL_ID,Owner1,Owner2,OwnerStr,OwnerCity,OwnerSt,OwnerZip",
            ("Owner1", "Owner2"),
            ("OwnerStr", "OwnerCity", "OwnerSt", "OwnerZip"),
        )
    if st == "ID":
        return (
            n.w.URLS["ID"],
            "PARCEL_ID,OWNER1,OWNER2,MAIL_ADD1,MAIL_ADD2,MAIL_CITY,MAIL_STATE,MAIL_ZIP,VAL_IMPVTS,VAL_TOTAL,ASR_ACRES,LGL_DESCR",
            ("OWNER1", "OWNER2"),
            ("MAIL_ADD1", "MAIL_ADD2", "MAIL_CITY", "MAIL_STATE", "MAIL_ZIP"),
        )
    if st == "WY":
        return (
            n.w.URLS["WY"],
            "parcelnb,ownername1,ownername2,mailaddres,mailcity,mailstate,mailzipcod,legal",
            ("ownername1", "ownername2"),
            ("mailaddres", "mailcity", "mailstate", "mailzipcod"),
        )
    if st == "NV":
        return n.w.URLS["NV"], "APN", (), ()
    if st == "WA":
        return n.w.URLS["WA"], "ORIG_PARCEL_ID,VALUE_BLDG,VALUE_LAND", (), ()
    if st == "CA":
        return west.SOURCES["Modoc"][0], "PARCEL_APN", (), ()
    if "41037" in R[i]["id"]:
        return (
            west.SOURCES["Lake"][0],
            "MapTaxlot,OwnerLine1,MailAdd1,MailAdd2,MailCity,MailState,MailZip",
            ("OwnerLine1",),
            ("MailAdd1", "MailAdd2", "MailCity", "MailState", "MailZip"),
        )
    if "41023" in R[i]["id"]:
        return east.SOURCES["Grant"][0], "MapTaxlot,MNAM,MZON,AIMP", ("MNAM",), ()
    return east.SOURCES["Wallowa"][0], "OBJECTID,Taxlot", (), ()


def inspect_lots(i, clubs):
    from statistics import median

    w = h.folder(i)
    ids = R[i]["lots"]
    area = parent(i)
    if i in [347, 382]:
        with patch.object(old, "R", R):
            old.klick(i, clubs)
        return
    url, fields, names, mail = inputs(i)
    raw = {}
    for a, p in nw.query(w, url, fields, bounds=area.buffer(0.00025).bounds):
        k = str(a[fields.split(",")[0]] or "").strip()
        if "Taxlot" in a:
            k += "-" + str(a["Taxlot"])
        if re.fullmatch("[A-Za-z0-9-]+", k):
            raw.setdefault(k, []).append((a, p))
    geo = {k: sh.union_all([p for a, p in parts]) for k, parts in raw.items()}
    missing = sorted(set(ids) - set(geo))
    print(i, len(raw), "missing", missing, flush=True)
    if not missing:
        area = sh.union_all([geo[j] for j in ids])
    led = {}
    blocks = {}
    proj = n.w.projector(area.centroid.x)[0]

    def value(a):
        for field in ("VAL_IMPVTS", "VALUE_BLDG", "AIMP"):
            if a.get(field) != None:
                try:
                    return float(a[field]) > 0
                except ValueError:
                    return None

    def density(k):
        a = raw[k][0][0]
        total = a.get("VAL_TOTAL") or a.get("VALUE_LAND")
        if total and geo[k].area:
            return float(total) / geo[k].area

    prices = [density(k) for k in geo if density(k)]
    for k, p in geo.items():
        if i not in FLOOR and k not in ids:
            continue
        if not area.intersects(p):
            continue
        records = set()
        tokens = set()
        for a, _ in raw[k]:
            addr = (
                base.address(" ".join(str(a[j] or "") for j in mail[:-3]), *[a[j] for j in mail[-3:]])
                if mail
                else None
            )
            for field in names:
                if a.get(field):
                    records.add((base.norm(a[field]), addr))
            tokens.add(tuple(base.norm(a[j]) for j in names + mail))
        token = next(iter(tokens))
        led[k] = dict(
            block=(
                blocks.setdefault(token, len(blocks) + 1)
                if len(tokens) == 1 and token and token[0]
                else None
            ),
            classification=base.classify(str(a[names[0]] or "")) if names else "unknown",
            irs=old.compare(records, clubs),
            improved=value(a),
            high_value=density(k) >= 3 * median(prices) if density(k) else None,
            subdivision=(
                bool(
                    re.search(
                        r"\b(PLAT|SUBDIVISION|SUBDIV)\b", str(a.get("legal") or a.get("LGL_DESCR")), re.I
                    )
                )
                if names
                else None
            ),
            contacts={
                j: nw.contact(transform(proj, p), transform(proj, geo[j]))
                for j in ids
                if i in FLOOR and j != k and j in geo and p.intersects(geo[j])
            },
        )
    zones = "unknown"
    if i in (354, 397):
        with patch.object(h, "parent", parent):
            h.zones(i)
        zones = read(w / "zones")
    save(
        w / "review",
        dict(lots={k: led[k] for k in ids if k in led}, source=url, missing=missing, zoning=zones),
    )
    if i in FLOOR or i == 384:
        save(w / "ledger", dict(ledger=led, parents=ids, source=url))
        save(w / "geo", {k: sh.geometry.mapping(geo[k]) for k in led})


def review(states=("ID", "WA", "NV", "WY", "OR", "CA"), skip_existing=False):
    config()
    for state in states:
        clubs = old.irs(state)
        save(W / ("irs" + state), len(clubs) if clubs is not None else None)
        for i in sorted(R, key=lambda j: (j not in FLOOR, j)):
            w = h.folder(i)
            if state_for(i) != state or (
                i not in FLOOR + [339] and read(w / "footprint")["distance_m"] > 20000
            ):
                continue
            if skip_existing and (w / "review").exists() and not read(w / "review").get("missing"):
                continue
            try:
                inspect_lots(i, clubs)
            except Exception as ex:
                print(i, type(ex).__name__, ex.__traceback__.tb_next.tb_lineno, flush=True)
                save(w / "review", dict(lots={}, error=old.retry(inputs(i)[0], ex)))


def check(i):
    w = h.folder(i)
    if not old.qualified(read(w / "fit")):
        raise ValueError("no_R0_floor")
    review = read(w / "review")
    if set(review["lots"]) != set(R[i]["lots"]) or any("irs" not in a for a in review["lots"].values()):
        raise ValueError("ledger pending")
    if old.verdict(read(w / "footprint"), review) != "unresolved":
        raise ValueError("resort")


def tiles(i):
    config()
    check(i)
    w = h.folder(i)
    area = sh.union_all(list(h.eligible(i).values()))
    if not parent(i).buffer(0.001).covers(area) and not (w / "expanded").exists():
        d = nw.fetch(
            w,
            nw.TNM,
            dict(
                bbox=",".join(map(str, area.envelope.buffer(0.002).bounds)),
                datasets="Digital Elevation Model (DEM) 1 meter",
                max=500,
            ),
        )
        save(w / "expanded", d)
        save(w / "dem", d)
    d = read(w / "dem")
    print(i, [(x["downloadURL"].split("/")[-1], x["sizeInBytes"]) for x in d["items"]], flush=True)
    for x in d["items"]:
        nw.tile(str(i), x)


def layers(i):
    config()
    check(i)
    w = h.folder(i)
    box = sh.union_all(list(h.eligible(i).values())).envelope.buffer(0.001)
    save(w / "floor", read(w / "fit"))
    for name, url, fields, where in [
        ("pad", nw.PAD, "OBJECTID,Mang_Name", "Own_Type <> 'PVT' OR Own_Type IS NULL"),
        ("state_land", h.IDL if state_for(i) == "ID" else DNR, "OBJECTID", "1=1"),
    ]:
        if (w / name).exists() or name == "state_land" and state_for(i) == "NV":
            continue
        rows = []
        for a, p in nw.query(w, url, fields, where, box.bounds):
            q = p.intersection(box)
            if not q.is_empty:
                rows.append(dict(forest=a.get("Mang_Name") == "USFS", geometry=sh.geometry.mapping(q)))
        save(w / name, rows)
        print(i, name, len(rows), flush=True)
    if not (w / "sma").exists():
        base.sma(i)


def finish277():
    import numpy as np

    config()
    w = h.folder(277)
    h.setup(277)
    d = read(w / "audit")
    geo = h.eligible(277)
    grid = d["grid"]
    x, y, X, Y = grid["bounds"]
    z = np.load(w / "block.npy", mmap_mode="r")
    t = h.a.Affine(1, 0, x, 0, -1, Y)
    area = sh.union_all(list(geo.values()))
    with patch.object(n.w, "CACHE", W / "roads"):
        roads = n.roads(area, area.centroid.x)
    assert roads is not None
    for k, r in d["layouts"].items():
        if r["missing"]:
            continue
        p = sh.union_all([geo[j] for j in k.split("+")])
        with patch.object(nw, "snow", lambda _: K["fit"]):
            out = nw.measure(w, k, p, z, t, roads)
        r.update(out)
        print(k, r["status"], r.get("assessment"), r.get("return_m"))
    d["status"] = "no_no_overlap_layout_clears"
    assert not any(
        r.get("assessment") in ("pass", "steep terrain review", "discretion")
        for r in d["layouts"].values()
    )
    d["state_source"] = DNR
    d["parent"] = n.key(old.R[277]["lots"])
    d["trimmed"]["removed_m2"] = sum(d["depths"][j]["pad"]["area_m2"] for j in old.R[277]["lots"])
    save(OUT / "klickitat.json", d)


def zones():
    config()
    for i, county in [
        (332, "Clearwater"),
        (353, "Boise"),
        (339, "Fremont"),
        (348, "Kittitas"),
        (387, "Yakima"),
        (344, "Modoc"),
        (358, "Lake"),
        (340, "Grant"),
        (336, "Wallowa"),
        (362, "Elko"),
    ]:
        w = h.folder("zones" + str(i))
        q = f'"{county} County" AND (zoning OR subdivision) AND type:"Feature Service"'
        try:
            d = nw.fetch(
                w,
                "https://www.arcgis.com/sharing/rest/search",
                dict(f="json", q=q, num=100, bbox=",".join(map(str, parent(i).bounds))),
            )
            items = [
                r
                for r in d["results"]
                if re.search(r"zoning|subdivisions", r["title"], re.I) and "url" in r
            ]
            print(i, [(r["title"][:30], r["url"]) for r in items[:3]], flush=True)
            save(w / "result", dict(query=q, total=d["total"], titles=len(items)))
        except Exception as ex:
            print(i, type(ex).__name__)


def measure(i):
    config()
    check(i)
    h.setup(i)
    w = h.folder(i)
    geo = h.eligible(i)
    led = read(w / "ledger")["ledger"]
    for j in geo:
        if led[j].get("resort_flag"):
            raise ValueError("resort")
        led[j]["footprint"] = read(h.folder(j) / "footprint")
        assert old.verdict(led[j]["footprint"], dict(lots={j: led[j]})) == "unresolved"
    with patch.object(h, "R", R):
        groups = h.combinations(i)
    fits = {k: base.fit(p.centroid.y, p.centroid.x) for k, p in groups.items()}
    fits[n.key(R[i]["lots"])] = read(w / "fit")
    travel = base.travel(groups)
    sources = ["pad", "sma"] + (["state_land"] if (w / "state_land").exists() else [])
    save(w / "state", [r for src in sources[1:] for r in read(w / src)])
    z, t, grid = nw.grid(w, geo)
    print(i, grid, flush=True)
    clipped, info = nw.private(w, geo, z, t)
    area = sh.union_all(list(geo.values()))
    with patch.object(n.w, "CACHE", W / "roads" if i == 277 else n.w.CACHE):
        roads = n.roads(area, area.centroid.x)
    assert roads is not None
    depths = {j: {} for j in geo}
    proj = n.w.projector(area.centroid.x)[0]
    for src in sources:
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
            if not old.qualified(fit):
                r = dict(status="no_R0_floor")
            elif not last.prev.clear(k, depths):
                r = dict(
                    status="boundary_review",
                    depth_m=max(v["depth_m"] for j in ids for v in depths[j].values()),
                )
            elif len(ids) > 3 and k != n.key(R[i]["lots"]):
                r = dict(status="reserve", reason="above preferred 1–3 lots")
            else:
                nw.guard()
                with patch.object(nw, "snow", lambda _: fit):
                    p = sh.union_all([clipped[j] for j in ids])
                    # Slice on the original 3 m grid, retaining the 150 m route halo.
                    proj = n.w.projector(p.centroid.x)[0]
                    x, y, X, Y = transform(proj, p).buffer(150).bounds
                    a, b = max(0, int((x - t.c) // 3) * 3), max(0, int((t.f - Y) // 3) * 3)
                    c, d = int((X - t.c) // 3 + 1) * 3, int((t.f - y) // 3 + 1) * 3
                    r = nw.measure(w, k, p, z[b:d, a:c], t * h.a.Affine.translation(a, b), roads)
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


ZONES = [
    (
        [332],
        "https://services2.arcgis.com/bkAz0G7Qq4dmkYCg/arcgis/rest/services/County_Zoning_view/FeatureServer",
    ),
    (
        [339],
        "https://services1.arcgis.com/gGHDlz6USftL5Pau/arcgis/rest/services/Subdivisions/FeatureServer",
    ),
    (
        [339],
        "https://services8.arcgis.com/rlGvD2ZEQWYJHMZp/arcgis/rest/services/SUBDIVISIONS/FeatureServer",
    ),
    (
        [348, 374, 384, 400],
        "https://gis.co.kittitas.wa.us/kcgis/rest/services/OpenData/LandUse/MapServer/0",
    ),
    (
        [387],
        "https://services3.arcgis.com/9Qz94N8Zml9hnG84/arcgis/rest/services/CountyZoning/FeatureServer/0",
    ),
    (
        [336, 390, 395],
        "https://services.arcgis.com/uUvqNMGPm7axC2dD/arcgis/rest/services/Ind_Com_Zoning/FeatureServer/0",
    ),
]


def zone_hits():
    config()
    w = h.folder("zoning")
    for index, (ids, url) in enumerate(ZONES):
        try:
            d = nw.fetch(w, url, dict(f="json"))
            if "layers" in d:
                url += "/" + str(d["layers"][0]["id"])
                d = nw.fetch(w, url, dict(f="json"))
            fields = [
                r["name"]
                for r in d["fields"]
                if re.search("zone|zonin|subdiv|localZ|descr", r["name"], re.I)
            ]
            if not fields:
                fields = [next(x["name"] for x in d["fields"] if x["type"] == "esriFieldTypeOID")]
            for i in ids:
                p = parent(i)
                rows = [
                    a
                    for a, g in nw.query(w, url, ",".join(fields), bounds=p.bounds)
                    if g.intersection(p).area > 0
                ]
                save(
                    h.folder(i) / ("zone" + str(ids[0]) + str(index)),
                    dict(
                        url=url,
                        hits=len(rows),
                        resort_flag=any(re.search(r"\b(resort|club|ski)\b", str(a), re.I) for a in rows),
                    ),
                )
                print(i, len(rows), fields, flush=True)
        except Exception as ex:
            for i in ids:
                save(h.folder(i) / "zone_failure", dict(url=url, status=old.retry(url, ex)))
            print(ids, type(ex).__name__, flush=True)


def clusters():
    config()
    geom = {i: parent(i) for i in R}
    out = {}
    for i, j in itertools.combinations(geom, 2):
        if state_for(i) != state_for(j):
            assert geom[i].disjoint(geom[j])
            continue
        proj = n.w.projector(geom[i].centroid.x)[0]
        link = nw.contact(transform(proj, geom[i]), transform(proj, geom[j]))
        out[f"{i}+{j}"] = link
        if link["gap_m"] < 1:
            p = geom[i].union(geom[j]).centroid
            link["fit"] = base.fit(p.y, p.x)
            print(i, j, link["shared_m"], link["fit"]["n"], link["fit"]["r2"], flush=True)
    save(W / "pairs", out)


def lake():
    config()
    w = h.folder("lake")
    ids = R[358]["lots"] + R[399]["lots"]
    url, fields, names, mail = inputs(358)
    geo = {}
    blocks = {}
    groups = {}
    for a, p in nw.query(w, url, fields, where="MapTaxlot IN (" + ",".join(map(repr, ids)) + ")"):
        j = a["MapTaxlot"]
        geo[j] = p
        token = tuple(base.norm(a[x]) for x in names + mail)
        groups[j] = blocks.setdefault(token, len(blocks) + 1) if token[0] else None
    assert set(geo) == set(ids)
    layouts = {}
    for size in range(1, 5):
        for group in itertools.combinations(ids, size):
            pt = sh.union_all([geo[j] for j in group]).centroid
            layouts[n.key(group)] = dict(
                same_block=(
                    len({groups[j] for j in group}) == 1 if all(groups[j] for j in group) else None
                ),
                connected=nw.connection(group, geo)["connected"],
                fit=base.fit(pt.y, pt.x),
            )
    save(w / "result", dict(blocks=groups, layouts=layouts))
    print(groups, [r["fit"]["n"] for r in layouts.values()])


def card(i, d):
    fit = d["fit"]
    r2 = fit["r2"] if fit["r2"] is not None else "undefined"
    lines = [
        f"Rank {i} · n={fit['n']} · r² {r2} · "
        + (
            f"R0 floor {fit['floor_m']} m."
            if old.qualified(fit)
            else "no_R0_floor. R0 needs six GHCN SNOTEL stations within 60 km and r² ≥ 0.4."
        )
    ]
    lines.append(
        f"Operating footprint {d['footprint']['distance_m']} m away · {d['rule10']}. "
        + (
            "Both lots intersect the mapped operating area."
            if d["footprint"]["inside"]
            else "No promotion."
        )
    )
    if "review" in d:
        lots = d["review"]["lots"]
        lines.append(
            "IRS club comparison · "
            + ", ".join(sorted({x["irs"] for x in lots.values()}))
            + ". Official permit boundary and development affiliation unknown."
        )
        for lot, x in lots.items():
            if x.get("improved"):
                lines.append(f"{lot} · positive improvement assessment.")
            if x.get("high_value"):
                lines.append(f"{lot} · high assessed value per unit area.")
        for z in d.get("zones", []):
            if z.get("status"):
                lines.append(z["status"])
    if i in (358, 399):
        lines.append(
            "Ranks 358 and 399 share 4426.76589089549 m. The union has one station. None of the 15 subsets qualifies."
        )
    if i in (360, 366):
        lines.append(
            "Chelan County pending_retry (atlas.co.chelan.wa.us). State geometry and improvements only."
        )
    if "layouts" in d:
        root = n.key(R[i]["lots"])
        for j in dict.fromkeys([root, d["best"]]):
            r = d["layouts"][j]
            lines.append(
                ("Original" if j == root else "Best comparison")
                + " · "
                + j
                + " · "
                + r.get("assessment", r["status"])
                + "."
            )
            if r["status"] == "measured":
                lines.append(last.prev.terrain(r))
                lines.append(
                    "Missed gates · "
                    + ", ".join(f"{key} {v['margin']}" for key, v in r["gates"].items() if not v["pass"])
                    + "."
                )
            elif r["status"] == "pending_lidar":
                lines.append(last.prev.terrain(r))
        for k, src in d["depths"].items():
            for name, v in src.items():
                if v["depth_m"] > 0:
                    label = {"pad": "PAD-US", "sma": "BLM SMA", "state_land": "state land"}[name]
                    lines.append(
                        f"{k} · {label} {v['area_m2']} m², depth {v['depth_m']} m. "
                        + ("Boundary review." if v["depth_m"] > 5 else "Strip excluded.")
                    )
        if i == 347:
            lines.append(
                "04103400000800 alone lacks all 450897 required cells. No same-project point cloud."
            )
    return lines


def publish():
    config()
    sites = {}
    cards = {}
    travel = read(e.DOC.parent / "snowrecon_access.json")
    claims = read(e.D / "snowrecon_us_lidar_claims.json")
    for i, x in R.items():
        uid = x["id"]
        w = h.folder(i)
        d = sites[uid] = dict(
            rank=i,
            fit=read(w / "fit"),
            footprint=read(w / "footprint"),
            getting_there_km=n.travel(travel, uid),
        )
        if d["footprint"]["distance_m"] <= 20000 or i in FLOOR + [339]:
            d["review"] = read(w / "review")
            d["zones"] = [read(p) for p in sorted(w.glob("zone*"))]
        d["rule10"] = old.verdict(d["footprint"], d.get("review", {}))
        if i == 384:
            d["lot_footprints"] = {j: read(h.folder(j) / "footprint") for j in x["lots"]}
        if old.qualified(d["fit"]):
            check(i)
            d.update(read(w / "results"))
            if i == 362:
                import snowrecon_rule10_us34 as rules

                d["county_source"] = rules.ELKO[:-2]
                for j in x["lots"]:
                    d["review"]["lots"][j].update(read(w / "county")["lots"][j])
            d["outcome"] = d["layouts"][n.key(x["lots"])]["status"]
            for k, r in d["layouts"].items():
                if k in claims:
                    r["prior_claim"] = claims[k]
                if r["status"] not in ("measured", "pending_lidar"):
                    r.pop("source")
            if (w / "lpc").exists():
                data = read(w / "lpc")
                d["point_clouds"] = dict(
                    count=data["total"], projects=sorted({r["title"].split()[4] for r in data["items"]})
                )
        else:
            d["outcome"] = "no_R0_floor"
        cards[uid] = card(i, d)
    k = read(OUT / "klickitat.json")
    cards[old.R[277]["id"]] = [
        "Rank 277 · no_no_overlap_layout_clears. Eight connected alternatives after PAD-US, BLM SMA and Washington DNR checks. Seven lack complete coverage.",
        "03113011000100 · " + last.prev.terrain(k["layouts"]["03113011000100"]),
        "Trimmed footprint (requires survey) · 1320679 of 1727471 required cells missing. Comparison only.",
    ]
    retry_data = read(W / "chelan/failure")
    for i in CHELAN:
        cards[old.R[i]["id"]] = [
            f"Chelan · {retry_data['status']}. One retry after backoff on 2026-12-31, two attempts total. Closed for this round."
        ]
    save(e.DOC / "rank66.json", cards)
    save(
        OUT / "chelan.json",
        dict(retry_data, source=URL, backoff_seconds=8, sites=[old.R[i]["id"] for i in CHELAN]),
    )
    save(
        OUT / "sites.json",
        dict(sorted(sites.items(), key=lambda x: x[1]["rule10"].startswith("not a lead"))),
    )
    save(OUT / "adjacency.json", dict(same_state=read(W / "pairs"), lake=read(W / "lake/result")))
    runs = {w.name: nw.logs(w) for w in sorted(W.iterdir()) if (w / "log").exists()}
    totals = {str(i): runs[str(i)]["bytes"] for i in FLOOR}
    totals["followups_and_review"] = sum(v["bytes"] for k, v in runs.items() if k not in totals)
    assert max(totals.values()) <= 2**31
    save(
        OUT / "sources.json",
        dict(
            checked_on="2026-12-31",
            runs=runs,
            bytes_per_run=totals,
            free=nw.guard(),
            tiles={p.stem: read(p) for p in W.glob("*.proof")},
            operating=last.OLD["rule10"]["stats"],
            irs_counts={j: read(W / ("irs" + j)) for j in ("ID", "WA", "OR", "CA", "NV", "WY")},
            catalogs=[read(p) for p in sorted(W.glob("zones*/result"))],
        ),
    )


def elko():
    import requests
    from bs4 import BeautifulSoup
    import snowrecon_rule10_us34 as rules

    config()
    w = h.folder(362)
    blocks = {}
    summary = {}
    led = read(w / "ledger")["ledger"]
    for k in sorted(led, key=lambda j: j not in R[362]["lots"]):
        rec = dict(url=rules.ELKO[:-2], before=nw.guard(), bytes=0)
        try:
            with requests.get(rules.ELKO + k, stream=True, timeout=15) as resp:
                rec["http"] = resp.status_code
                if resp.status_code != 200:
                    break
                body = bytearray()
                for chunk in resp.iter_content(65536):
                    rec["bytes"] += len(chunk)
                    assert rec["bytes"] < 2000000
                    body.extend(chunk)
            doc = BeautifulSoup(bytes(body), "html.parser")
            section = doc.select_one(".ownership div")
            if not section:
                break
            name = base.norm(next(section.stripped_strings))
            summary[k] = dict(
                block=blocks.setdefault(name, len(blocks) + 1) if name else None,
                classification=base.classify(name),
                resort_flag=rules.classify(name) in ("resort_operator", "club_or_hoa"),
            )
        except requests.RequestException as ex:
            rec["error"] = type(ex).__name__
            break
        finally:
            rec["after"] = nw.guard()
            with (w / "log").open("a") as log:
                print(json.dumps(rec), file=log)
    save(w / "county", dict(lots=summary, missing=sorted(set(led) - set(summary))))


def expand_nv():
    config()
    w = h.folder(362)
    data = read(w / "ledger")
    for k, a in read(w / "county")["lots"].items():
        data["ledger"][k].update(a)
    save(w / "ledger", data)
    geo = h.eligible(362)
    with patch.object(h, "R", R):
        fits = {k: base.fit(p.centroid.y, p.centroid.x) for k, p in h.combinations(362).items()}
    save(w / "fits", fits)
    assert all(old.qualified(r) for r in fits.values())
    for j in ["pad", "sma", "ids"]:
        if not (w / (j + ".single")).exists():
            (w / j).rename(w / (j + ".single"))
    layers(362)
    tiles(362)


if __name__ == "__main__":
    publish()
