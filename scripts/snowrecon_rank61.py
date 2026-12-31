"""Frozen non-Montana ranks. Keep reference identities in memory only."""

import csv, hashlib, io, json, os, re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from unittest.mock import patch
import snowrecon_rank59 as prev
from snowrecon_rank59 import h, n, nw, e, read, save, sh, transform, fit, classify
from snowrecon_us34_follow import postal

W = Path(os.environ.get("INLAND_WORK", "/tmp/sr61"))
OUT = e.D / "snowrecon_us_rank61"
OLD = read(prev.OUT / "sites.json")
A = "ASM-ID-B64B7BA1A6FFC3E4"
PAIR = "RP17N02E030800+RP17N02E040001"
TRIPLE = PAIR + "+RP17N02E090001"
ADAMS = n.w.URLS["ID-Adams"]
IRS = "https://www.irs.gov/pub/irs-soi/eo_id.csv"
CACHE = Path.home() / ".cache/snowrecon"


def configure():
    W.mkdir(exist_ok=True, parents=True)
    h.W = nw.W = prev.W = W
    os.environ["INLAND_WORK"] = str(W)


def norm(s):
    return " ".join(re.findall("[A-Z0-9]+", str(s or "").upper()))


def address(street, city, state, z):
    z = str(z or "").strip()
    if all(norm(x) for x in (street, city, state)) and re.fullmatch(r"\d{5}(?:-?\d{4})?", z):
        return (postal(street.replace("#", " UNIT ")), postal(city), postal(state), z[:5])


def match(records, ref):
    names = {x for x, _ in ref if x}
    mail = {y for _, y in ref if y}
    if any(x and x in names for x, y in records):
        return "exact name"
    if any(y and y in mail for x, y in records):
        return "full mailing tuple"
    return "no match" if all(x and y for x, y in records) and records else "incomplete"


def footprints():
    import fiona, osmium

    with fiona.open("zip://" + str(CACHE / "us/tl_2025_us_county.zip")) as src:
        counties = {
            r["properties"]["NAME"]: sh.geometry.shape(r["geometry"])
            for r in src
            if r["properties"]["GEOID"] in ("16003", "16085")
        }
    assert set(counties) == {"Adams", "Valley"}
    region = sh.union_all(list(counties.values()))
    project, inv, _ = n.w.projector(region.centroid.x)
    areas = {}
    features = []
    stats = {}
    names = set()
    for key in ("ski_areas", "runs", "lifts"):
        path = (
            next((CACHE / "openskimap").glob("78b31b*.geojson"))
            if key == "ski_areas"
            else CACHE / "honshu-retry" / (key + ".geojson")
        )
        sha = hashlib.sha256()
        count = 0
        with path.open("rb") as stream:
            for line in stream:
                sha.update(line)
                if not line.startswith(b'{"geometry"'):
                    continue
                f = json.loads(line.strip().rstrip(b","))
                p = f["properties"]
                if p["status"] != "operating":
                    continue
                if p.get("operator"):
                    names.add(norm(p["operator"]))
                if key == "ski_areas":
                    if p.get("name"):
                        names.add(norm(p["name"]))
                    areas[p["id"]] = f["geometry"]["type"] in ("Polygon", "MultiPolygon")
                    if not areas[p["id"]]:
                        continue
                else:
                    links = [a["properties"]["id"] for a in p["skiAreas"]]
                    if links and not any(areas.get(i) is False for i in links):
                        continue
                g = sh.make_valid(sh.force_2d(sh.geometry.shape(f["geometry"])))
                if not region.intersects(g):
                    continue
                if key != "ski_areas":
                    g = transform(inv, transform(project, g).buffer(25))
                features.append(g)
                count += 1
        stats[key] = dict(
            features=count,
            sha256=sha.hexdigest(),
            url="https://tiles.openskimap.org/geojson/" + key + ".geojson",
        )
    osm = []
    factory = osmium.geom.WKBFactory()

    class Handler(osmium.SimpleHandler):
        def area(self, r):
            if (
                r.tags.get("landuse") != "winter_sports"
                and r.tags.get("site") != "piste"
                and r.tags.get("leisure") != "resort"
            ):
                return
            p = sh.make_valid(sh.from_wkb(factory.create_multipolygon(r)))
            if region.intersects(p) and any(p.intersects(x) for x in features):
                osm.append(p)

    Handler().apply_file(str(CACHE / "us-controls/idaho.pbf"), locations=True)
    merged = sh.union_all(features + osm)
    save(
        W / "footprints",
        dict(
            stats=stats,
            osm_linked=len(osm),
            geometries={k: sh.geometry.mapping(p.intersection(merged)) for k, p in counties.items()},
        ),
    )
    return names


def countyrows(w, url, fields, bounds, level=0):
    try:
        return list(nw.query(w, url, fields, bounds=bounds))
    except RuntimeError as exc:
        if str(exc) != "transfer limit" or level >= 6:
            raise
        x, y, X, Y = bounds
        m = (x + X) / 2
        b = (y + Y) / 2
        return sum(
            [
                countyrows(w, url, fields, box, level + 1)
                for box in [(x, y, m, b), (x, b, m, Y), (m, y, X, b), (m, b, X, Y)]
            ],
            [],
        )


FIELDS = "PARCEL_ID,PM_MAIL_NM,PM_MAIL_A1,PM_MAIL_A2,PM_MAIL_CT,PM_MAIL_ST,PM_MAIL_ZP,SubDivName,SubNameLab,PM_IMP_VAL,PM_TOT_VAL,Acres"


def record(a):
    if "PM_MAIL_NM" in a:
        fields = "PM_MAIL_NM PM_MAIL_A1 PM_MAIL_A2 PM_MAIL_CT PM_MAIL_ST PM_MAIL_ZP"
    else:
        fields = "OWNER1 MAIL_ADD1 MAIL_ADD2 MAIL_CITY MAIL_STATE MAIL_ZIP"
    name, l1, l2, city, state, z = [str(a[k] or "").strip() for k in fields.split()]
    return norm(name), address(" ".join([l1, l2]), city, state, z)


def references(county):
    w = h.folder("ref" + county)
    d = read(W / "footprints")
    shape = sh.geometry.shape(d["geometries"][county])
    refs = set()
    seen = set()
    url, fields = (
        (ADAMS, FIELDS)
        if county == "Adams"
        else (n.w.URLS["ID"], "PARCEL_ID,OWNER1,MAIL_ADD1,MAIL_ADD2,MAIL_CITY,MAIL_STATE,MAIL_ZIP")
    )
    for part in sh.get_parts(shape.buffer(0.0001)):
        for a, p in countyrows(w, url, fields, part.bounds):
            if p.intersection(shape).area > 0:
                seen.add(a["PARCEL_ID"])
                refs.add(record(a))
    print(county, len(seen), len(refs), flush=True)
    return refs, dict(
        source=url, intersecting=len(seen), records=len(refs), full=sum(bool(y) for x, y in refs)
    )


def irs(names):
    import requests

    w = h.folder("irs")
    rec = dict(url=IRS, before=nw.guard(), bytes=0)
    try:
        with requests.get(IRS, timeout=55, stream=True) as r:
            rec["http"] = r.status_code
            r.raise_for_status()
            data = bytearray()
            for part in r.iter_content(65536):
                rec["bytes"] += len(part)
                if len(data) > 100000000:
                    raise ValueError("budget")
                data.extend(part)
            rows = csv.DictReader(io.StringIO(data.decode("latin1")))
            return [
                (norm(x["NAME"]), address(x["STREET"], x["CITY"], x["STATE"], x["ZIP"]))
                for x in rows
                if x["SUBSECTION"].zfill(2) == "07"
                or x["NTEE_CD"].startswith("N68")
                or norm(x["NAME"]) in names
            ]
    except requests.RequestException:
        return None
    finally:
        rec["after"] = nw.guard()
        with (w / "log").open("a") as stream:
            print(json.dumps(rec), file=stream)


def zoning():
    w = h.folder("zoning")
    result = {}
    for topic in ("zoning", "planned unit development", "subdivision"):
        data = nw.fetch(
            w,
            "https://www.arcgis.com/sharing/rest/search",
            dict(
                f="json",
                q=f'"Adams County" AND "Idaho" AND "{topic}" AND type:"Feature Service"',
                num=100,
            ),
        )
        result[topic] = [
            x["url"] for x in data["results"] if x.get("url") and "adams" in x["title"].lower()
        ]
    save(w / "layers", result)


def check_adams(names):
    w = h.folder(157)
    with ThreadPoolExecutor(4) as pool:
        ref = [pool.submit(references, c) for c in ["Adams", "Valley"]]
        eo = pool.submit(irs, names)
        z = pool.submit(zoning)
        ids = set(OLD[A]["depths"])
        parts = {}
        for a, p in nw.query(
            w, ADAMS, FIELDS, where="PARCEL_ID IN (" + ",".join(map(repr, sorted(ids))) + ")"
        ):
            k = a["PARCEL_ID"].strip()
            parts.setdefault(k, []).append((a, p))
        assert set(parts) == ids
        geo = {k: sh.union_all([p for a, p in items]) for k, items in parts.items()}
        save(w / "geo", {k: sh.geometry.mapping(g) for k, g in geo.items()})
        refs = [j.result() for j in ref]
        clubs = eo.result()
        try:
            z.result()
        except Exception as ex:
            print("zoning", type(ex).__name__)
        src = read(W / "footprints")
        foot = sh.union_all([sh.geometry.shape(g) for g in src.pop("geometries").values()])
        project = n.w.projector(foot.centroid.x)[0]
        mapped = transform(project, foot)
        out = {}
        blocks = {}
        for k, items in parts.items():
            records = {record(a) for a, p in items}
            p = transform(project, geo[k])
            block = (
                blocks.setdefault(tuple(sorted(records)), len(blocks) + 1)
                if len(records) == 1 and all(next(iter(records)))
                else None
            )
            out[k] = dict(
                block=block,
                classification=classify(items[0][0]["PM_MAIL_NM"] or ""),
                subdivision=any(norm(a["SubDivName"]) or norm(a["SubNameLab"]) for a, g in items),
                inside=p.intersection(mapped).area > 0,
                nearest_m=p.distance(mapped),
                reference=match(records, refs[0][0] | refs[1][0]),
                irs=match(records, clubs) if clubs is not None else "not_checked (www.irs.gov)",
            )
        save(
            w / "screen",
            dict(
                **src,
                buffer_m=25,
                references=[r[1] for r in refs],
                irs_selected=len(clubs) if clubs is not None else None,
                lots=out,
            ),
        )


R = {x["rank"]: x for x in read(OUT / "ranking.json")["sites"]}


def parent(i):
    if i == 171:
        r = next(
            x
            for x in read(e.DOC.parent / "nevada/terrain_shadow.json")["rows"]
            if x["snowrecon_id"] == R[i]["id"]
        )
        return sh.geometry.shape(r["geometry"])
    with patch.object(prev, "R", R):
        return prev.polygon(i)


def triage():
    for i in R:
        if i <= 170:
            continue
        p = parent(i).centroid
        f = fit(p.y, p.x)
        save(h.folder(i) / "fit", f)
        print(i, f["n"], f["r2"], f["floor_m"], flush=True)


def reference(i):
    return OLD[A] if i == 157 else prev.prior()[R[i]["id"]]


def screen_result(r):
    if r["inside"] or any(
        r.get(x) in ("exact name", "full mailing tuple") for x in ("reference", "irs")
    ):
        return "not a lead: resort or club land"
    return "unresolved · official boundary and development affiliation unverified"


def adams_gate():
    d = read(h.folder(157) / "screen")
    for k in TRIPLE.split("+") + ["RP17N02E102400"]:
        if screen_result(d["lots"][k]).startswith("not a lead"):
            raise ValueError("resort or club")


def acquire(i):
    adams_gate()
    h.R = R
    if i == 124:
        prev.follow(i)
    else:
        w = h.folder(i)
        save(w / "fit", OLD[A]["fit"])
        prev.parcels(i)
        prev.layers(i)
    assert set(h.eligible(i)) == set(reference(i)["details"])
    nw.guard()
    h.surface(i, h.eligible(i))


def ledger():
    from statistics import median

    w = h.folder(157)
    g = nw.geometry(w)
    roots = TRIPLE.split("+") + ["RP17N02E102400"]
    base = sh.union_all([g[k] for k in roots])
    records = countyrows(w, ADAMS, FIELDS, base.buffer(0.0002).bounds)

    def density(a):
        area = float(str(a["Acres"] or "").strip() or 0)
        value = float(str(a["PM_TOT_VAL"] or "").strip() or 0)
        return value / area if area and value else None

    typical = median(density(a) for a, p in records if density(a))
    fwd = n.w.projector(base.centroid.x)[0]
    blocks = {}
    out = {}
    for a, p in records:
        if not p.intersects(base):
            continue
        k = a["PARCEL_ID"].strip()
        assert re.fullmatch("[A-Za-z0-9-]+", k)
        t = record(a)
        val = str(a["PM_IMP_VAL"] or "").strip()
        out.setdefault(k, []).append(
            dict(
                block=blocks.setdefault(t, len(blocks) + 1) if all(t) else None,
                classification=classify(t[0]),
                improved=float(val) > 0 if val else None,
                high_value=density(a) >= 3 * typical if density(a) else None,
                contacts={
                    j: nw.contact(transform(fwd, p), transform(fwd, g[j]))
                    for j in roots
                    if k != j and p.intersects(g[j])
                },
            )
        )
    save(w / "expanded", out)
    print(
        len(out),
        [(j, out[j][0]["block"], out[j][0]["improved"], out[j][0]["high_value"]) for j in roots],
    )


WA = [178, 183, 196]
YAK = "https://services3.arcgis.com/9Qz94N8Zml9hnG84/arcgis/rest/services/Parcels/FeatureServer/1"
COW = "https://services8.arcgis.com/UzhZJGK6vTdDwKdX/arcgis/rest/services/Tax_Parcels_Cowlitz/FeatureServer/0"


def gate(i):
    f = read(h.folder(i) / "fit")
    if f["n"] < 6 or f["floor_m"] is None or f["r2"] < 0.4:
        raise ValueError("no_R0_floor")
    if i not in WA:
        raise ValueError("rule10_unresolved")


def tiles(i):
    gate(i)
    w = h.folder(i)
    if not (w / "dem").exists():
        save(
            w / "dem",
            nw.fetch(
                w,
                nw.TNM,
                dict(
                    bbox=",".join(map(str, parent(i).buffer(0.0015).bounds)),
                    datasets="Digital Elevation Model (DEM) 1 meter",
                    max=500,
                ),
            ),
        )
    for x in read(w / "dem")["items"]:
        nw.tile(str(i), x)


def wa_ledger(i):
    gate(i)
    w = h.folder(i)
    ids = R[i]["lots"]
    if i == 183:
        url = n.w.URLS["WA"]
        field = n.w.KEYS["WA"]
    else:
        url = YAK
        field = "AssessorNumber"
    rows = list(nw.query(w, url, field, bounds=parent(i).buffer(0.00025).bounds))
    g = {}
    for a, p in rows:
        k = str(a[field]).strip()
        if not k or not re.fullmatch("[A-Za-z0-9-]+", k):
            continue
        g[k] = p if k not in g else g[k].union(p)
    area = sh.union_all([g[k] for k in ids])
    fwd = n.w.projector(area.centroid.x)[0]
    geo = {k: p for k, p in g.items() if p.intersects(area)}
    led = {
        k: dict(
            block=None,
            classification="unknown",
            contacts={
                j: nw.contact(transform(fwd, p), transform(fwd, g[j]))
                for j in ids
                if j != k and p.intersects(g[j])
            },
        )
        for k, p in geo.items()
    }
    save(
        w / "ledger",
        dict(
            ledger=led,
            source=url,
            parents=ids,
            reason=(
                "Cowlitz ArcGIS service 499 · WA geometry only"
                if i == 183
                else "County Name repeats assessor number. No ownership field."
            ),
        ),
    )
    save(w / "geo", {k: sh.geometry.mapping(p) for k, p in geo.items()})
    save(w / "floor", read(w / "fit"))
    for name, url, fields, where in [
        ("pad", nw.PAD, "OBJECTID,Mang_Name", "Own_Type <> 'PVT' OR Own_Type IS NULL")
    ]:
        items = []
        box = area.envelope.buffer(0.001)
        for a, p in nw.query(w, url, fields, where, box.bounds):
            q = p.intersection(box)
            if not q.is_empty:
                items.append(
                    dict(
                        forest=a.get("Mang_Name") == "USFS"
                        or a.get("ADMIN_AGENCY_CODE") in ("FS", "USFS"),
                        geometry=sh.geometry.mapping(q),
                    )
                )
        save(w / name, items)
        print(i, name, len(items), flush=True)


def same_block(lots, ledger):
    values = {ledger[j]["block"] for j in lots}
    return len(values) == 1 and None not in values


def removals(i):
    if i != 157:
        result = {}
        for k, r in OLD[R[i]["id"]]["boundary"]["layouts"].items():
            for v in r["drops"].values():
                if v.get("clear") and v["connected"]:
                    assert k not in result
                    result[k] = dict(key=v["remaining"], status="connected")
        return result
    adams_gate()
    d = OLD[A]
    g = h.eligible(i)
    result = {}
    for key, row in d["layouts"].items():
        if row["status"] != "boundary_review":
            continue
        keep = [j for j in key.split("+") if prev.clear(j, d["depths"])]
        c = nw.connection(keep, g) if len(keep) > 1 else dict(connected=bool(keep))
        result[key] = dict(
            key=n.key(keep) if keep else None,
            status="empty" if not keep else "connected" if c["connected"] else "disconnected",
            adjacency=c,
        )
    return result


def travel(groups):
    d = n.access.build(
        CACHE / "story/access",
        [("compare", [[k, None, None, sh.geometry.mapping(g)] for k, g in groups.items()])],
    )
    return {k: n.travel(d, k) for k in groups}


def evaluate(i):
    w = h.folder(i)
    h.setup(i)
    if i in WA:
        gate(i)
        g = h.eligible(i)
        nw.grid(w, g)
        save(w / "state", read(w / "sma"))
        keys = {n.key(R[i]["lots"])}
        d = None
    else:
        adams_gate()
        g = h.eligible(i)
        d = reference(i)
        save(w / "state", read(w / "sma") + read(w / "idl"))
        keys = {x["key"] for x in removals(i).values() if x["status"] == "connected"}
        keys = {k for k in keys if d["layouts"].get(k, {}).get("status") != "measured"}
        if i == 157:
            screen = read(w / "screen")["lots"]
            assert all(
                same_block(k.split("+"), screen)
                and not any(screen_result(screen[j]).startswith("not a lead") for j in k.split("+"))
                for k in keys
            )
    grid = read(w / "block.info")
    if d:
        assert grid["sha256"] == d["grid"]["sha256"]
    x, y, X, Y = grid["bounds"]
    t = h.a.Affine(1, 0, x, 0, -1, Y)
    z = h.np.load(w / "block.npy", mmap_mode="r")
    clipped, info = nw.private(w, g, z, t)
    base = sh.union_all(list(g.values()))
    roads = n.roads(base, base.centroid.x)
    assert roads is not None
    groups = {
        k: sh.union_all([g[j] for j in k.split("+")])
        for k in keys | ({PAIR, TRIPLE} if i == 157 else set())
    }
    access = travel(groups)
    rows = {}
    for k in sorted(keys):
        path = w / (k + ".result")
        if not path.exists():
            nw.guard()
            if d:
                assert prev.clear(k, d["depths"] if i == 157 else OLD[R[i]["id"]]["boundary"]["depths"])
            if not d and any(info[j]["depth_m"] > 5 for j in k.split("+")):
                r = dict(status="boundary_review", depth_m=max(info[j]["depth_m"] for j in k.split("+")))
            else:
                p = sh.union_all([clipped[j] for j in k.split("+")])
                with patch.object(nw, "snow", lambda _: read(w / "fit")):
                    r = nw.measure(w, k, p, z, t, roads)
                if r.get("assessment") == "pass":
                    r["assessment"] = "terrain only · unresolved"
            save(path, dict(r, getting_there_km=access[k]))
        rows[k] = read(path)
        print(i, k, rows[k]["status"], rows[k].get("return_m"), flush=True)
    save(w / "measured", dict(grid=grid, details=info, layouts=rows, travel=access))


def sma(i):
    w = h.folder(i)
    box = sh.union_all(list(h.eligible(i).values())).envelope.buffer(0.001)
    if not (w / "ids").exists():
        d = nw.fetch(
            w,
            h.SMA + "/query",
            dict(
                f="json",
                where="1=1",
                geometry=",".join(map(str, box.bounds)),
                geometryType="esriGeometryEnvelope",
                inSR=4326,
                returnGeometry="false",
                outFields="OBJECTID,ADMIN_AGENCY_CODE",
            ),
        )
        assert not d.get("exceededTransferLimit")
        save(w / "ids", [r["attributes"] for r in d["features"]])
    records = []
    for item in read(w / "ids"):
        if item["ADMIN_AGENCY_CODE"] == "PVT":
            continue
        data = nw.fetch(
            w,
            h.SMA + "/query",
            dict(
                f="geojson",
                returnZ="false",
                returnM="false",
                where="OBJECTID=" + str(item["OBJECTID"]),
                outFields="ADMIN_AGENCY_CODE",
                outSR=4326,
            ),
            120000000,
        )
        assert len(data["features"]) == 1
        p = sh.make_valid(
            sh.clip_by_rect(sh.geometry.shape(data["features"][0]["geometry"]), *box.bounds)
        )
        if not p.is_empty:
            records.append(
                dict(forest=item["ADMIN_AGENCY_CODE"] == "USFS", geometry=sh.geometry.mapping(p))
            )
    save(w / "sma", records)


def extension():
    w = h.folder(157)
    adams_gate()
    old = h.eligible(157)
    ext = read(w / "expanded")
    g = nw.geometry(w)
    block = ext[PAIR.split("+")[0]][0]["block"]
    keys = [k for k in ext if k not in old and block and ext[k][0]["block"] == block]
    box = sh.union_all(list(old.values())).envelope.buffer(0.001)
    for a, p in nw.query(
        w, ADAMS, "PARCEL_ID", where="PARCEL_ID IN (" + ",".join(map(repr, keys)) + ")"
    ):
        k = a["PARCEL_ID"].strip()
        print(k, box.covers(p), p.bounds, box.bounds, flush=True)
        save(w / "extension", dict(key=k, geometry=sh.geometry.mapping(p)))


def corner():
    w = h.folder("edge")
    a = read(h.folder(157) / "extension")
    save(w / "fit", OLD[A]["fit"])
    save(w / "geo", {a["key"]: a["geometry"]})
    save(w / "ledger", dict(parents=[a["key"]], ledger={}))
    prev.layers("edge")
    g = h.eligible("edge")
    d = prev.depths("edge", g)
    project = n.w.projector(next(iter(g.values())).centroid.x)[0]
    forest = sh.union_all(
        [
            transform(project, sh.geometry.shape(x["geometry"]))
            for src in ["pad", "sma"]
            for x in read(w / src)
            if x["forest"]
        ]
    )
    dist = transform(project, g[a["key"]]).distance(forest) if not forest.is_empty else None
    save(w / "result", dict(depths=d, forest_m=dist, search_envelope_degrees=0.001))
    print(dist, d)


def newrow(i):
    w = h.folder(i)
    uid = R[i]["id"]
    f = read(w / "fit")
    d = dict(rank=i, fit=f, outcome="no_R0_floor")
    if i in [171, 173, 180, 184, 188, 192, 197, 198, 199, 202, 209, 210]:
        d["rule10"] = "unresolved · no qualifying floor, no terrain claim"
    if f["floor_m"] is not None:
        gate(i)
        d.update(read(w / "measured"))
        d["ledger"] = read(w / "ledger")
        d["before"] = nw.prior(uid)
        d["outcome"] = next(iter(d["layouts"].values()))["assessment"]
    return d


def newlines(i, d):
    f = d["fit"]
    if d["outcome"] == "no_R0_floor":
        out = [
            f"Frozen rank {i} · no_R0_floor (n={f['n']}) · r² {f['r2'] if f['r2'] is not None else 'unavailable'}. R0 needs six stations within 60 km and r² ≥ 0.4. No new terrain measurement."
        ]
        if "rule10" in d:
            out.append("Resort review unresolved. No promotion.")
        return out
    k, r = next(iter(d["layouts"].items()))
    return [
        f"Rank {i} · {k} · historical 15–25° comparison · {r['assessment']}.",
        f"R0 floor {f['floor_m']} m · {f['n']} stations · r² {f['r2']}.",
        prev.terrain(r),
        f"Floor margin {r['gates']['floor']['margin']} m · capacity margin {r['gates']['capacity']['margin']} days.",
        d["ledger"]["reason"] + " Neighbour grouping unverified.",
    ]


def plan_links(url):
    import requests
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin

    w = h.folder("zoning")
    rec = dict(url=url, before=nw.guard(), bytes=0)
    try:
        with requests.get(url, timeout=20, stream=True) as r:
            rec["http"] = r.status_code
            r.raise_for_status()
            data = bytearray()
            for part in r.iter_content(65536):
                rec["bytes"] += len(part)
                data.extend(part)
                if len(data) > 5000000:
                    raise ValueError("page too large")
            links = [
                urljoin(r.url, x["href"])
                for x in BeautifulSoup(bytes(data), "html.parser").select("a[href]")
                if re.search(
                    r"zon(ing|e map)|planning|parcel map|gis map|planned unit|subdivision",
                    x.get_text(" ", strip=True),
                    re.I,
                )
            ]
            return sorted({x for x in links if x.startswith("https://")})
    except requests.RequestException:
        return []
    finally:
        rec["after"] = nw.guard()
        with (w / "log").open("a") as stream:
            print(json.dumps(rec), file=stream)


def previous(i):
    w = h.folder(i)
    d = reference(i)
    links = removals(i)
    data = read(w / "measured") if i in (124, 157) else {}
    needed = {x["key"] for x in links.values() if x["status"] == "connected"}
    if i == 157:
        needed.update([PAIR, TRIPLE])
    rows = {}
    for k in sorted(needed):
        if k in data.get("layouts", {}):
            r = data["layouts"][k]
            source = "new measurement"
        else:
            source = "#503" if i in (109, 157) else "#491"
            s = OLD[R[i]["id"]] if i == 109 else d
            r = s["layouts"][k]
        assert r["status"] == "measured" and r["fit"]["floor_m"] == d["fit"]["floor_m"]
        rows[k] = dict(r, source=source + " · " + k)
    result = dict(
        rank=i,
        fit=d["fit"],
        removals=links,
        layouts=rows,
        sha256=d["grid"]["sha256"],
        depths=d["depths"] if i == 157 else OLD[R[i]["id"]]["boundary"]["depths"],
    )
    if i == 157:
        screen = read(w / "screen")
        assert all(screen_result(x).startswith("unresolved") for x in screen["lots"].values())
        assert all(x["reference"] == x["irs"] == "no match" for x in screen["lots"].values())
        assert same_block(TRIPLE.split("+"), screen["lots"])
        assert all(
            not screen["lots"][k]["subdivision"]
            and not any(r["improved"] or r["high_value"] for r in read(w / "expanded")[k])
            for k in TRIPLE.split("+")
        )
        screen.update(
            status=screen_result(screen["lots"][PAIR.split("+")[0]]),
            irs_source=IRS,
            subdivision_review="County parcel fields and ArcGIS catalogue checked. No applicable zoning or PUD polygon identified.",
            catalogue=read(W / "zoning/layers"),
        )
        result.update(
            rule10=screen,
            state_overlay=read(w / "state_overlay"),
            ledger=read(w / "expanded"),
            edge=read(W / "edge/result"),
            details=data["details"],
            travel_check={k: data["travel"][k] for k in [PAIR, TRIPLE]},
        )
        for k in (PAIR, TRIPLE):
            assert rows[k]["getting_there_km"] == data["travel"][k]
    return result


def priorlines(i, d):
    if i != 157:
        best = h.best(d["layouts"], next(iter(d["layouts"])))
        r = d["layouts"][best]
        return [
            f"Rank {i} · {len(d['removals'])} earlier boundary holds · {len(d['layouts'])} distinct connected remainders within 5 m on all three maps.",
            f"Comparison {best} · {r['assessment']}. " + prev.terrain(r),
        ] + (["State parcel geometry only. County identity review remains open."] if i == 124 else [])
    r = d["rule10"]
    nearest = min(r["lots"][j]["nearest_m"] for j in TRIPLE.split("+"))
    highest = max(
        [x["high"] for x in d["details"].values() if x["high"]], key=lambda x: x["elevation_m"]
    )
    return [
        "Adams · resort review unresolved. No verified permit boundary or zoning clearance. No lead.",
        f"One county mailing block for the pair and triple. No exact match in the reference parcels or {r['irs_selected']} selected IRS organizations. No subdivision, improvement or high-value flag.",
        f"Nearest mapped operating footprint to the triple · {nearest} m. OpenSkiMap is not a permit boundary.",
        "Pair · " + PAIR + " · " + prev.terrain(d["layouts"][PAIR]),
        "Triple · " + TRIPLE + " · " + prev.terrain(d["layouts"][TRIPLE]),
        f"Highest mapped forest corner · {highest['lot']} · {highest['elevation_m']} m elevation at {highest['distance_m']} m from forest. Boundary hold.",
        "80 boundary holds · 70 connected remainders, eight disconnected and two empty. Seven additional layouts measured. No change to the preferred pair or triple.",
    ]


def publish():
    configure()
    cards = {}
    sites = {}
    travel_data = read(e.DOC.parent / "snowrecon_access.json")
    claims = read(e.D / "snowrecon_us_lidar_claims.json")
    for i, x in R.items():
        uid = x["id"]
        d = sites[uid] = newrow(i) if i > 170 else previous(i)
        d["getting_there_km"] = n.travel(travel_data, uid)
        for k, r in d.get("layouts", {}).items():
            if k in claims:
                r["prior_claim"] = claims[k]
        cards[uid] = (newlines if i > 170 else priorlines)(i, d)
    runs = {}
    for w in sorted(W.iterdir()):
        if w.is_dir() and (w / "log").exists():
            r = runs[w.name] = nw.logs(w)
            r["windows"] = int((w / "bytes").read_text()) if (w / "bytes").exists() else 0
            assert r["bytes"] + r["windows"] <= 2**31
    save(
        OUT / "sources.json",
        dict(runs=runs, tiles={p.stem: read(p) for p in W.glob("*.proof")}, free=nw.guard()),
    )
    save(OUT / "sites.json", sites)
    save(
        OUT / "handoff.json",
        dict(
            UsaD=[],
            reason="Rule 10 unresolved. Hold for official boundary, development affiliation, zoning and title.",
            comparison_only={k: sites[A]["layouts"][k]["getting_there_km"] for k in [PAIR, TRIPLE]},
        ),
    )
    save(e.DOC / "rank61.json", cards)


def state_overlay():
    w = h.folder(157)
    rows = read(w / "expanded")
    geo = {}
    for a, p in nw.query(
        w, ADAMS, "PARCEL_ID", where="PARCEL_ID IN (" + ",".join(map(repr, sorted(rows))) + ")"
    ):
        k = a["PARCEL_ID"].strip()
        geo[k] = geo[k].union(p) if k in geo else p
    assert set(geo) == set(rows)
    box = sh.union_all(list(geo.values())).envelope.buffer(0.001)
    idl = sh.union_all([p for a, p in nw.query(w, h.IDL, "OBJECTID", bounds=box.bounds)])
    fwd = n.w.projector(box.centroid.x)[0]
    out = {}
    for k, p in geo.items():
        cut = transform(fwd, p.intersection(idl))
        m = n.ob.overlap(transform(fwd, p), cut)
        out[k] = dict(area_m2=cut.area, depth_m=m["max_depth_m"] if m else 0)
    save(w / "state_overlay", out)


def replay():
    """Rebuild the dated comparison in fresh scratch, stopping on source drift."""
    configure()
    if any(W.iterdir()):
        raise ValueError("Set INLAND_WORK to an empty directory")
    nw.guard()
    check_adams(footprints())
    ledger()
    state_overlay()
    for page in ["department/assessor/gis-maps", "departments/planning-zoning"]:
        plan_links("https://www.co.adams.id.us/" + page)
    adams_gate()
    acquire(157)
    extension()
    corner()
    evaluate(157)
    acquire(124)
    evaluate(124)
    triage()
    assert [i for i in R if i > 170 and read(h.folder(i) / "fit")["floor_m"] is not None] == WA
    for i in WA:
        wa_ledger(i)
        sma(i)
        tiles(i)
        evaluate(i)
    publish()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "replay", "publish"])
    action = parser.parse_args().action
    if action == "replay":
        replay()
    elif action == "publish":
        publish()
    else:
        sites = read(OUT / "sites.json")
        assert read(e.DOC / "rank61.json") == {
            x["id"]: (newlines if i > 170 else priorlines)(i, sites[x["id"]]) for i, x in R.items()
        }
