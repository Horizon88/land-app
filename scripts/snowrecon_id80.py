"""Idaho discretion dossiers. Never serialize assessor records or identities.

Rebuild from the SnowRecon caches and public services in the dated snapshot:
python scripts/snowrecon_id80.py geometry footprints affiliations pages layers pad
python scripts/snowrecon_id80.py crossing supplement local listings publish
The two runs share a byte meter. Changed upstream results require a new review.
"""

from pathlib import Path
from collections import Counter
import json, hashlib, subprocess, sys, csv, io, re
import requests
import snowrecon_id79 as b
from snowrecon_id79 import read, save, sh, transform, m, n
import snowrecon_us72 as old

ROOT = b.ROOT
W = ROOT / ".west/id80"
D = ROOT / "docs/snowrecon_us/discretion-id"
H = read(b.DOC / "handoff.json")
R = read(b.DOC / "review.json")["rows"]
L = read(b.DOC / "lots.json")
BEN = read(ROOT / "data/snowrecon_us_exposure/finish.json")["blocks"][
    "FSE-291-ID-49468D04D3066FF9"
]["best"]
SITES = {
    "Shoshone": next(
        k
        for k, v in H.items()
        if len(v["lots"]) == 3
        and R[k]["county"] == "Shoshone"
        and R[k]["outcome"] == "discretion_candidate"
    ),
    "Benewah": BEN,
}


def init():
    for p in (W, D):
        p.mkdir(exist_ok=True, parents=True)
    b.W = W
    b.init()
    old.u.disk_sample = b.disk


def get(url, **kw):
    b.disk()
    with requests.get(url, stream=True, timeout=25, **kw) as r:
        buf = bytearray()
        for block in r.iter_content(65536):
            n.locked_reserve(len(block))
            buf.extend(block)
        r.raise_for_status()
        return bytes(buf)


def status(e):
    return (
        "HTTP " + str(e.response.status_code)
        if isinstance(e, requests.HTTPError)
        else type(e).__name__
    )


def ids(c):
    return H[SITES[c]]["lots"]


def county(c):
    return m.source(c)[0], m.source(c)[1].split(",")[0]


def where(c):
    return county(c)[1] + " IN (" + ",".join(map(repr, ids(c))) + ")"


def audit(k):
    todo = {k}
    for _ in range(5 - len(H[k]["lots"])):
        todo.update(
            {
                b.key(set(j.split("+")) | {i})
                for j in todo
                if j.count("+") < 4
                for p in j.split("+")
                for i, x in L[p]["neighbours"].items()
                if x["same"] and x["connected"]
            }
        )
    assert todo <= R.keys()
    assert all(
        (R[j]["boundary_holds"] or R[j]["native_1m"] and R[j]["return_m"] < 150)
        and R[j]["fit"]["status"] == "qualified"
        for j in todo
    )
    return dict(
        sets=sorted(todo),
        boundary_holds=sum(bool(R[j]["boundary_holds"]) for j in todo),
        max_return_m=max(R[j]["return_m"] for j in todo if R[j]["native_1m"]),
    )


def geometry():
    shapes = {}
    for c, k in SITES.items():
        print(c, len(audit(k)["sets"]), flush=True)
        url, field = county(c)
        v = m.post(
            url,
            where=where(c),
            outFields=field,
            f="geojson",
            outSR=4326,
            geometryPrecision=9,
        )
        shapes[c] = {f["properties"][field]: f["geometry"] for f in v["features"]}
        assert sorted(shapes[c]) == ids(c)
    save(W / "geo", shapes)


def original(c):
    return {
        i: m.edge.polygon(transform(m.edge.xy, sh.make_valid(sh.geometry.shape(g))))
        for i, g in read(W / "geo")[c].items()
    }


def footprints():
    g, o, z = m.edge.pad("id")
    b.a.fee = sh.STRtree(sh.get_parts(g[o != "PVT"]))
    b.a.forest = sh.STRtree(sh.get_parts(g[m.np.isin(z, ["BLM", "USFS"])]))
    items = {}
    for c, k in SITES.items():
        geo = original(c)
        with b.patch.object(m.u.dd.top, "SMA", b.SMA):
            cuts, _ = b.a.layer(sh.union_all(list(geo.values())))
        land = sh.union_all(list(cuts.values()))
        p, ok, _ = b.footprint(
            ids(c), {i: m.edge.polygon(q.difference(land)) for i, q in geo.items()}
        )
        assert ok
        items[k] = sh.geometry.mapping(p)
        f = b.gate.site_fit(p)
        assert all(f[i] == R[k]["fit"][i] for i in ["n", "r2", "stations", "floor_m"])
    data = n.access.build(
        Path.home() / ".cache/snowrecon/story/access",
        [("audit", [[k, None, None, p] for k, p in items.items()])],
    )
    travel = {k: n.travel(data, k) for k in items}
    assert all(travel[k] == R[k]["travel"] for k in items)
    save(W / "travel", travel)
    save(W / "shapes", items)


def maps():
    digest = read(b.OUT / "audit.json")["pins"]["ski_areas"]
    raw = (
        Path.home() / ".cache/snowrecon/openskimap" / (digest + ".geojson")
    ).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    for f in json.loads(raw)["features"]:
        if f["properties"]["status"] == "operating" and f["geometry"]:
            yield f["properties"].get("name"), transform(
                m.edge.xy, sh.make_valid(sh.geometry.shape(f["geometry"]))
            )


MT = "https://gis.dnrc.mt.gov/arcgis/rest/services/DNRALL/Cadastral/FeatureServer/0"


def parallel(fn, items):
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(6) as pool:
        return list(pool.map(fn, items))


IDL = "https://services2.arcgis.com/1cvrwLhZRFh3okEF/arcgis/rest/services/"
SPO = "https://services.arcgis.com/jsIt88o09Q0r1j8h/arcgis/rest/services/Current_Parcels/FeatureServer"
CLR = "https://services2.arcgis.com/bkAz0G7Qq4dmkYCg/arcgis/rest/services/ParcelOwnership_view/FeatureServer"
PAGES = {
    "GLO": "https://glorecords.blm.gov/Api/Patent/Search",
    "IDL exchange": "https://www.idl.idaho.gov/land/endowment-lands/land-exchanges/",
    "working forest": "https://www.idl.idaho.gov/forestry/forest-legacy-program/",
    "land trust": "https://www.inlandnwland.org/",
    "MVUM": "https://data.fs.usda.gov/geodata/edw/edw_resources/shp/S_USA.MVUMRoad.zip",
    "ITD": "https://511.idaho.gov/",
    "Shoshone roads": "https://shoshonecounty.id.gov/public-works/",
    "Benewah roads": "https://benewahcountyid.gov/public-works/",
    "Shoshone clerk": "https://shoshonecounty.id.gov/",
    "Benewah clerk": "https://benewahcountyid.gov/",
    "timberland": "https://www.landwatch.com/idaho-land-for-sale/timberland-property",
    "forest sales": "https://www.landandfarm.com/search/idaho/timberland-for-sale/",
    "forest projects": "https://www.fs.usda.gov/r01/ipnf/projects",
}


def pages():
    from bs4 import BeautifulSoup

    def probe(k):
        url = PAGES[k]
        out = dict(source=url)
        try:
            raw = get(url)
            out.update(status="retrieved", size=len(raw))
            if raw.startswith(b"PK"):
                (W / "mvum.zip").write_bytes(raw)
            else:
                soup = BeautifulSoup(raw, "html.parser")
                if k in ("timberland", "forest sales"):
                    out["lot_mentions"] = {
                        c: sum(i in str(soup) for i in ids(c)) for c in SITES
                    }
                    out["county_mentions"] = {c: c in soup.get_text() for c in SITES}
        except Exception as e:
            out.update(status=status(e))
        print(k, out["status"], flush=True)
        return k, out

    save(W / "pages", dict(parallel(probe, PAGES)))


import snowrecon_top_leads as top
import snowrecon_sale_title as sale

PATHS = {
    "Benewah": "FSE-291-ID-49468D04D3066FF9.access",
    "Shoshone": "OBW-ID-D3FC52A63B4DA93F",
}


def approach(c):
    return read(ROOT / "data/snowrecon_us_due_diligence" / (PATHS[c] + ".json"))


def spatial(url, fields, bounds, where="1=1"):
    data = m.post(
        url,
        where=where,
        geometry=",".join(map(str, bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=4326,
        spatialRel="esriSpatialRelIntersects",
        f="geojson",
        outFields=fields,
        outSR=4326,
        returnGeometry="true",
    )
    if "features" not in data or data.get("properties", {}).get(
        "exceededTransferLimit"
    ):
        raise ValueError("incomplete")
    return data


def query(args):
    c, name, url, fields, expr = args
    p = sh.union_all(list(original(c).values()))
    out = dict(source=url)
    try:
        d = spatial(url, fields, transform(m.edge.ll, p).bounds, expr)
        overlaps = {i: [] for i in ids(c)}
        for g, props in sale.features(d):
            poly = transform(m.edge.xy, g)
            for i, q in original(c).items():
                clip = poly.intersection(q)
                if clip.area > 0:
                    overlaps[i].append(clip)
        area = sum(sh.union_all(x).area for x in overlaps.values())
        out.update(
            status="checked",
            hits={i: len(x) for i, x in overlaps.items()},
            area_m2=area,
            pct=100 * area / p.area,
        )
    except Exception as e:
        out.update(status=status(e))
    print(c, name, out["status"], out.get("area_m2"), flush=True)
    return c, name, out


def layers():
    specs = {
        "NCED": (top.ce.NCED, "unique_id"),
        "MLRS": (sale.MLRS, "OBJECTID"),
        "historic": (sale.HIST, "OBJECTID"),
        "exchange": (sale.FS, "FID"),
        "IDL": (m.u.IDL, "MGMT_AGNCY"),
        "buildings": (
            "https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/services/MSBFP2/FeatureServer/0",
            "OBJECTID",
        ),
    }
    for name, j in [("subdivision", 9), ("plat", 10), ("survey", 11)]:
        specs[name] = (IDL + "Surveys_and_Plats/FeatureServer/" + str(j), "OBJECTID")
    for name, j in [("IDL easement", 16), ("IDL deed", 17), ("IDL activity", 14)]:
        specs[name] = (IDL + "Land_Use_Activities/FeatureServer/" + str(j), "OBJECTID")
    result = {c: {} for c in SITES}
    for c, name, out in parallel(
        query,
        [
            (
                c,
                name,
                url,
                fields,
                "UPPER(Name) LIKE '%EXCHANG%'" if name == "exchange" else "1=1",
            )
            for name, (url, fields) in specs.items()
            for c in SITES
        ],
    ):
        result[c][name] = out
    save(W / "layers", result)


def pad():
    result = {}
    for c in SITES:
        p = sh.union_all(list(original(c).values()))
        raw = transform(m.edge.ll, p)
        clip = sh.union_all(
            [
                p.intersection(transform(m.edge.xy, g))
                for g, _ in top.pad(W, "ID", "Easement", raw)
            ]
        )
        result[c] = dict(
            status="checked",
            area_m2=clip.area,
            pct=100 * clip.area / p.area,
            source=top.dw.PAD_URLS["ID"],
            edition="PAD-US 4.0 Idaho easements",
        )
    save(W / "pad", result)


YC = ["25033610101010000", "25033611101010000", "25033614101010000"]
SOURCE = {
    "Shoshone": (county("Shoshone")[0], "Owner_Full", "", "", "", ""),
    "Benewah": (
        county("Benewah")[0],
        "DisplayNam",
        "MailingAdd AddlAddrLi",
        "MailingC_1",
        "MailingSta",
        "MailingZ_1",
    ),
    "ID": (
        m.adapter.STATE[0],
        "OWNER1",
        "MAIL_ADD1 MAIL_ADD2",
        "MAIL_CITY",
        "MAIL_STATE",
        "MAIL_ZIP",
    ),
    "MT": (
        MT,
        "OwnerName",
        "OwnerAddress1 OwnerAddress2 OwnerAddress3",
        "OwnerCity",
        "OwnerState",
        "OwnerZipCode",
    ),
    "Clearwater": (
        CLR + "/3",
        "Owner1",
        "OwnerStr",
        "OwnerCity",
        "OwnerSt",
        "OwnerZip",
    ),
    "Spokane": (SPO + "/0", "", "", "", "", ""),
}
norm = n.ob.normalize


def unit(street, city, state, postal):
    fields = [norm(str(v or "")) for v in (street, city, state, postal)]
    return tuple(fields) if all(fields) else None


def identity(layer, r):
    _, person, street, city, state, postal = SOURCE[layer]
    addr = " ".join(str(r.get(i) or "") for i in street.split())
    return norm(r.get(person)), unit(addr, r.get(city), r.get(state), r.get(postal))


def match(pair, refs):
    name, mail = pair
    return (bool(name and name in refs[0]), bool(mail and mail in refs[1]))


def index(pairs):
    return tuple({p[i] for p in pairs if p[i]} for i in (0, 1))


def reference(job):
    label, p, layer = job
    url, *cols = SOURCE[layer]
    out = dict(area=label, layer=layer, source=url)
    try:
        data = spatial(
            url,
            ",".join(" ".join(cols).split()) or "OBJECTID",
            transform(m.edge.ll, p).bounds,
        )
        pairs = [
            identity(layer, r)
            for g, r in sale.features(data)
            if transform(m.edge.xy, g).intersection(p).area > 0
        ]
        out.update(
            status="checked",
            parcels=len(pairs),
            names_checked=sum(bool(a) for a, b in pairs),
            tuples_checked=sum(bool(b) for a, b in pairs),
        )
        return out, pairs
    except Exception as e:
        return dict(out, status=status(e)), []


def assessor(c):
    url, field = county(c)
    cols = SOURCE[c][1:]
    fields = ",".join(" ".join(cols).split()) + (
        "," + "Zoning,SUBDIV_NAM"
        if c == "Shoshone"
        else ",MailingZip,DisplayDes,PropClassD,Improvemen"
    )
    data = m.post(
        url, outFields=field + "," + fields, where=where(c), returnGeometry="false"
    )
    out = {}
    for f in data["features"]:
        r = f["attributes"]
        if c == "Benewah":
            r["MailingZ_1"] = r["MailingZ_1"] or r["MailingZip"]
        out[r[field]] = identity(c, r)
    assert sorted(out) == ids(c)
    return out


def irs(state):
    url = old.ut.IRS.replace("_ut.", f"_{state.lower()}.")
    raw = get(url)
    records = list(csv.DictReader(io.StringIO(raw.decode("latin1"))))
    return (dict(source=url, count=len(records)), records)


def affiliations():
    sites = {c: sh.union_all(list(original(c).values())) for c in SITES}
    areas = {
        label: p
        for label, p in maps()
        if p.area > 0 and any(p.distance(q) <= 100000 for q in sites.values())
    }
    layers = {
        "Lookout Pass": ["Shoshone", "ID", "MT"],
        "Silver Mountain Resort": ["Shoshone", "ID"],
        "Bald Mountain Ski Area": ["Clearwater", "ID"],
        "Palouse Divide Nordic Ski Area": ["ID"],
        "Mt. Spokane": ["Spokane"],
    }
    assert areas.keys() == layers.keys()
    refs = parallel(
        reference,
        [(label, p, layer) for label, p in areas.items() for layer in layers[label]],
    )
    assert len(refs) > 0
    control = m.post(
        MT,
        where="PARCELID IN (" + ",".join(map(repr, YC)) + ")",
        outFields=",".join(" ".join(SOURCE["MT"][1:]).split()),
        returnGeometry="false",
    )
    pairs = [identity("MT", v["attributes"]) for v in control["features"]]
    assert len(pairs) == 3 and all(x[0] for x in pairs)
    operators = old.operating()
    banks = {
        "mapped": index([v for _, group in refs for v in group]),
        "control": index(pairs),
        "operating_area": (operators, set()),
    }
    reports = {}
    for state in ["ID", "MT", "WA"]:
        meta, rows = irs(state)
        reports[state] = meta
        for kind in ["ski_or_club", "non_club_exempt"]:
            banks[state + "_" + kind] = index(
                [
                    (
                        norm(v["NAME"]),
                        unit(v["STREET"], v["CITY"], v["STATE"], v["ZIP"]),
                    )
                    for v in rows
                    if old.category(v, operators) == kind
                ]
            )
    results = {}
    for c, k in SITES.items():
        try:
            ass = assessor(c)
        except (requests.RequestException, ValueError) as exc:
            results[c] = dict(
                status="not_checked",
                source=county(c)[0],
                reason=status(exc),
                lots={},
                distances_m={
                    label: p.distance(sites[c])
                    for label, p in areas.items()
                    if p.distance(sites[c]) <= 100000
                },
            )
            continue
        assert (
            all(x[0] for x in ass.values()) and len({x[0] for x in ass.values()}) == 1
        )
        flags = {}
        for i, pair in ass.items():
            flags[i] = dict(
                checked=bool(pair[0]),
                full_tuple=bool(pair[1]),
                matches={
                    name: dict(exact_name=a, full_tuple=t)
                    for name, bank in banks.items()
                    for a, t in [match(pair, bank)]
                },
            )
        gaps = {
            label: p.distance(sites[c])
            for label, p in areas.items()
            if p.distance(sites[c]) <= 100000
        }
        results[c] = dict(lots=flags, distances_m=gaps, source=county(c)[0])
        print(
            c,
            [
                (
                    i,
                    v["full_tuple"],
                    [s for s, x in v["matches"].items() if any(x.values())],
                )
                for i, v in flags.items()
            ],
            flush=True,
        )
    save(
        W / "affiliations",
        dict(
            controls=len(pairs),
            sources=[v for v, _ in refs],
            irs=reports,
            results=results,
        ),
    )


def listings():
    import gzip
    from datetime import date
    from urllib.parse import urlsplit

    sites = {c: sh.union_all(list(original(c).values())) for c in SITES}
    out = []
    for path in sale.listing_sources():
        file = ROOT / path
        if not file.exists():
            continue
        raw = file.read_bytes()
        data = json.loads(gzip.decompress(raw) if path.endswith(".gz") else raw)
        rows = 0
        hits = {c: [] for c in sites}
        for v in data:
            if (
                v.get("cf") != "USA"
                or not urlsplit(v.get("u") or "").netloc
                or "google.com" in v["u"]
            ):
                continue
            rows += 1
            x, y = [sale.number(v.get(i)) for i in ("lon", "lat")]
            if x is None or y is None or not (-118 < x < -114 and 46 < y < 49):
                continue
            point = transform(m.edge.xy, sh.Point(x, y))
            for c, p in sites.items():
                gap = p.distance(point)
                if gap <= 250:
                    hits[c].append(gap)
        out.append(
            dict(
                file=path,
                date=date.fromtimestamp(file.stat().st_mtime).isoformat(),
                rows=rows,
                gaps_m=hits,
                sha256=hashlib.sha256(raw).hexdigest(),
            )
        )
        del data
    save(W / "listings", out)
    print(
        len(out),
        sum(x["rows"] for x in out),
        [x["gaps_m"] for x in out if any(x["gaps_m"].values())],
    )


def crossing():
    """Run #419 on existing approaches without writing raw feature responses."""
    import snowrecon_access_chain as ac
    import fiona

    with fiona.open(
        "zip://" + str(Path.home() / ".cache/snowrecon/us/tl_2025_us_county.zip")
    ) as ds:
        counties = [
            (x["properties"]["NAME"], sh.geometry.shape(x["geometry"]))
            for x in ds.filter(bbox=(-117, 45, -110, 49))
        ]
    for c, k in SITES.items():
        w = approach(c)["winter_road_evidence"]
        path = w["path"]
        lines = [sh.LineString(s["line"]) for s in path["segments"]]
        g = sh.union_all(lines)
        specs = {i: ac.MAPS[i] for i in ("MLRS", "IDL", "IDLline", "IDLpoly")}
        # The #419 classifier uses the Shoshone slot for the Idaho parcel layer.
        # Swap both its URL and parcel field, then restore the county label on output.
        specs.update(SMA=(b.SMA, "ADMIN_AGENCY_CODE"), Shoshone=county(c))
        if c == "Shoshone":
            specs["MT"] = ac.MAPS["MT"]

        class Memory:
            def __truediv__(self, key):
                return self.File(key)

            class File:
                def __init__(self, key):
                    self.key = key.split(".")[-1]

                def exists(self):
                    return self.key in banks

        def fetch(item):
            layer, (url, fields) = item
            features = []
            try:
                for line in (
                    [sh.LineString([g.bounds[:2], g.bounds[2:]])]
                    if layer in ("SMA", "IDL", "MLRS")
                    else lines
                ):
                    coords = list(line.coords)
                    for ix in range(0, len(coords) - 1, 100):
                        p = sh.LineString(coords[ix : ix + 101])
                        data = spatial(url, fields, p.buffer(0.00002).bounds)
                        features.extend(
                            v
                            for v in data["features"]
                            if v.get("geometry")
                            and sh.make_valid(
                                sh.geometry.shape(v["geometry"])
                            ).intersects(g)
                        )
                print(c, layer, len(features), flush=True)
                return layer, [dict(status="checked", source=url), features]
            except Exception as e:
                print(c, layer, status(e), flush=True)
                return layer, None

        banks = dict(parallel(fetch, specs.items()))
        missing = [i for i, v in banks.items() if v is None]
        for i in missing:
            del banks[i]
        for state in (["ID", "MT"] if c == "Shoshone" else ["ID"]):
            banks["PAD" if state == "ID" else "PADMT"] = [
                dict(status="checked"),
                [
                    dict(properties=a, geometry=sh.geometry.mapping(p))
                    for p, a in top.pad(W, state, "Fee", g)
                    if p.intersects(g)
                ],
            ]
        with b.patch.object(
            ac, "context", lambda x: (w, path, lines, c)
        ), b.patch.object(ac, "MAPS", specs), b.patch.object(
            ac.c, "read", lambda file: banks[file.key]
        ):
            result = ac.chain(Memory(), k, counties)
        out = []
        for row in result["crossings"]:
            out.append(
                dict(
                    counties=row["counties"],
                    land=row["land"],
                    length_m=row["length_m"],
                    external_count=len(set(row["parcels"]) - set(ids(c))),
                    site_lots=sorted(set(ids(c)) & set(row["parcels"])),
                    rights=row["rights"],
                    evidence=dict(Counter(i.split(":")[0] for i in row["records"])),
                )
            )
        save(
            W / (c + ".419"),
            dict(
                total_m=result["total_m"],
                missing=missing,
                crossings=out,
                sources={layer: url for layer, (url, _) in specs.items()},
            ),
        )


TRUST_MAP = "https://www.arcgis.com/sharing/rest/content/items/820683d2700442a7abe3d8ba02d99bc0/data?f=json"


def supplement():
    from pyproj import Transformer
    import snowrecon_glo as glo

    public = json.loads(get(TRUST_MAP))
    points = []
    for l in public["operationalLayers"]:
        for group in l.get("featureCollection", {}).get("layers", []):
            features = group["featureSet"]
            assert features["geometryType"] == "esriGeometryPoint"
            for f in features["features"]:
                p = f["geometry"]
                ref = p["spatialReference"]
                crs = ref.get("latestWkid", ref["wkid"])
                xy = Transformer.from_crs(
                    3857 if crs == 102100 else crs, 5070, always_xy=True
                )
                points.append(sh.Point(*xy.transform(p["x"], p["y"])))
    snapshot = glo.snapshot()
    out = {}
    for c in SITES:
        p = sh.union_all(list(original(c).values()))
        bounds = transform(m.edge.ll, p).bounds

        def records(url, fields):
            return [
                r
                for g, r in sale.features(spatial(url, fields, bounds))
                if transform(m.edge.xy, g).intersection(p).area > 0
            ]

        road = records(
            IDL + "Land_Use_Activities/FeatureServer/16", "EasementPurpose,StatusGrp"
        )
        assert all(
            x["EasementPurpose"] == "Easement Purpose:Road"
            and x["StatusGrp"] == "Active"
            for x in road
        )
        mlrs = records(sale.MLRS, "BLM_PROD,CSE_DISP")
        assert all(
            x["BLM_PROD"] == "RIGHT-OF-WAY ROAD RECIPROCAL"
            and x["CSE_DISP"] == "Authorized"
            for x in mlrs
        )
        hist = records(sale.HIST, "BLM_PROD,CSE_NR")
        sections = set()
        for i in ids(c):
            t, r, s = re.search(r"(\d\dN)(\d\dE)(\d\d)", i).groups()
            sections.add(("Boise", "0" + t[:2] + "0N", "0" + r[:2] + "0E", str(int(s))))
        matches = sum(
            bool(sections.intersection(map(tuple, v.get("sections") or [])))
            for v in snapshot["cases"].values()
        )
        out[c] = dict(
            active_road_easements=len(road),
            reciprocal_road_cases=len(mlrs),
            cash_entries=sum(x["BLM_PROD"] == "CASH ENTRY" for x in hist),
            section_matches=matches,
            section_date=snapshot["checked_on"],
            sections=sorted(sections),
            land_trust=dict(
                source=TRUST_MAP,
                point_features=len(points),
                nearest_point_m=min(pt.distance(p) for pt in points),
            ),
        )
    save(W / "supplement", out)


def local():
    from bs4 import BeautifulSoup

    urls = [
        "https://benewahcountyid.gov/auditor/",
        "https://benewahcountyid.gov/building/",
        "https://shoshonecounty.id.gov/clerk/",
        "https://shoshonecounty.id.gov/planning-zoning/",
        "https://benewahcountyid.gov/wp-json/wp/v2/pages?slug=public-works&_fields=content",
    ]

    def check(url):
        try:
            tx = (
                BeautifulSoup(get(url), "html.parser").get_text(" ", strip=True).lower()
            )
            return dict(
                source=url,
                status="retrieved",
                terms=[
                    s
                    for s in [
                        "recording",
                        "recorder",
                        "zoning",
                        "zoned",
                        "subdivision",
                        "plat",
                        "plow",
                        "road district",
                    ]
                    if s in tx
                ],
            )
        except Exception as e:
            return dict(source=url, status=status(e))

    info = parallel(check, urls)
    latah = "https://services6.arcgis.com/MzNRwfxJp71yxjQd/arcgis/rest/services/POL_Parcels/FeatureServer/3"
    poly = next(p for label, p in maps() if label == "Palouse Divide Nordic Ski Area")
    refs = spatial(latah, "PARCEL_ID", transform(m.edge.ll, poly).bounds)
    tally = sum(
        transform(m.edge.xy, g).intersection(poly).area > 0
        for g, _ in sale.features(refs)
    )
    save(
        W / "local",
        dict(
            county=info,
            Palouse=dict(source=latah, parcels=tally, identity_fields_available=False),
        ),
    )


REC = {
    "Shoshone": "https://shoshonecounty.id.gov/clerk/",
    "Benewah": "https://benewahcountyid.gov/auditor/",
}


def gap_audit():
    starts = [k for k, r in R.items() if not r["extension"]]
    union = {j for k in starts for j in audit(k)["sets"]}
    assert union == R.keys()
    assert all(
        r["boundary_holds"] or (r["native_1m"] and r["return_m"] < 150)
        for r in R.values()
    )
    return dict(
        originals=len(starts),
        extensions=len(union) - len(starts),
        measured=sum(r["native_1m"] for r in R.values()),
        held=sum(bool(r["boundary_holds"]) for r in R.values()),
    )


def blob(path):
    return subprocess.check_output(["git", "hash-object", str(path)], text=True).strip()


def flagged(aff):
    return min(aff["distances_m"].values()) <= 5 or any(
        any(x.values())
        for v in aff["lots"].values()
        for s, x in v["matches"].items()
        if not s.endswith("non_club_exempt")
    )


def publish():
    import snowrecon_easement_labels as labels

    b.disk()
    samples = list(map(int, (W / "free").read_text().split()))
    meter = int((W / "bytes").read_text())
    assert min(samples) >= 5 * 2**30 and meter <= 2**31
    assert blob(b.gate.__file__) == "639e9d5b48280e4d83a252400cbc9f5b9386950d"
    assert blob(b.gate.rt.__file__) == "8cd11b5ead68ee5516996305abc4a5a3285002a5"
    aff = read(W / "affiliations")
    report = dict(
        date="2026-12-31",
        source_commit="235af03215a7cbfdd47b3c4e224ea0ea49974167",
        module=blob(b.gate.__file__),
        route=blob(b.gate.rt.__file__),
        meter=meter,
        disk_free=samples,
        audit=gap_audit(),
        pages=read(W / "pages"),
        extra=read(W / "local"),
        listing_inputs=read(W / "listings"),
        operating=aff,
        method=dict(
            parent_screen="exact operating names only",
            company_records="manual review pending",
            edgar="pending Edmund",
            building_source="MSBFP2",
            high_assessment="unknown",
            irs_trigger="07 with N-series or exact operating name",
            proximity_trigger_m=5,
            listing_radius_m=250,
            reference_radius_m=100000,
        ),
        sites={},
    )
    assert len(report["listing_inputs"]) == 4 and not any(
        gaps for src in report["listing_inputs"] for gaps in src["gaps_m"].values()
    )
    for c, k in SITES.items():
        r = R[k]
        assert (
            all(b.criteria(r).values())
            and r["shortfall_m"] == 150 - r["return_m"]
            and 0 < r["shortfall_m"] <= 5
        )
        assert not flagged(aff["results"][c])
        chain = read(W / (c + ".419"))
        if c == "Benewah":
            chain["sources"][c] = chain["sources"].pop("Shoshone")
        assert chain["sources"][c] == county(c)[0] and not chain["missing"]
        save(D / (c.lower() + "-chain.json"), chain)
        cross = chain["crossings"]
        approach_w = approach(c)["winter_road_evidence"]
        assert all(x["winter"] == "unknown" for x in approach_w["segments"])
        p = sh.union_all(list(original(c).values()))
        endpoint = transform(
            m.edge.xy, sh.Point(approach_w["path"]["segments"][0]["line"][0])
        )
        road = dict(
            source=PATHS[c],
            endpoint_gap_m=p.distance(endpoint),
            length_m=chain["total_m"],
            intervals=len(cross),
            private_external_m=sum(
                x["length_m"]
                for x in cross
                if x["land"] == "private" and x["external_count"]
            ),
            unknown_m=sum(x["length_m"] for x in cross if x["land"] == "unknown"),
            winter="unknown",
            legal="unknown",
        )
        layers = read(W / "layers")[c]
        layers["PAD-US"] = read(W / "pad")[c]
        assert all(v["status"] == "checked" for v in layers.values())
        ce = labels.label(
            {
                i: dict(pct=layers[i]["pct"], holder_class="unknown")
                for i in ("NCED", "PAD-US")
            },
            True,
        )
        assert ce["easement_label"] == "none_mapped"
        view = dict(
            key=k,
            lots=ids(c),
            audit=audit(k),
            decision="discretion_final",
            land="unresolved",
            classification=H[k]["recorded_class"],
            fit=r["fit"],
            travel=read(W / "travel")[k],
            roads=road,
            layers=layers,
            conservation=ce,
            details=read(W / "supplement")[c],
            recorder=REC[c],
            **{
                i: r[i]
                for i in [
                    "shortfall_m",
                    "return_m",
                    "vertical_m",
                    "pct_35p",
                    "steep_max_run_m",
                    "cat_clear",
                    "return_line_clear",
                    "base_road_m",
                    "exposure",
                ]
            },
        )
        report["sites"][c] = view
        (D / (c.lower() + ".md")).write_text(dossier(c, view, aff["results"][c]))
        (D / (c.lower() + "-packet.md")).write_text(packet(c, view))
    save(D / "evidence.json", report)


def packet(c, v):
    prior = (
        ROOT / "docs/snowrecon_records_requests" / (c.lower() + "_roads.md")
    ).read_text()
    source = PATHS[c].split(".")[0]
    part = prior.split("## " + source + "\n")[1].split("\n##")[0]
    intervals = [x for x in part.splitlines() if re.match(r"^\| \d+ \|", x)]
    assert intervals
    return (
        f"""# {c} County · unsent draft

To the recorder, road department and planning office

Please use the following parcels for the combined inquiry, including the approach intervals from the earlier {source} road draft. This packet replaces that portion only. No other request is intended.

**{' + '.join(v['lots'])}**

Please identify the recorded deed instruments, reservations, land exchanges, access grants, reciprocal road agreements, gates and third-party travel restrictions affecting these lots. Please identify conservation and working-forest restrictions, applicable plats and subdivision or resort zoning. Please omit personal details.

For the approach below, please mark adopted rights of way, the maintaining agency, public winter use, latest plow endpoint, closure dates and reopening rules. Please identify any gaps between the road and the requested lots. Distances run from the site toward the highway. Please quote any costs before undertaking paid work.

| Segment | Metres | Survey section | Travel rights | Winter |
|---|---|---|---|---|
"""
        + "\n".join(intervals)
        + "\n"
    )


def dossier(c, v, aff):
    a = v["audit"]
    t = v["travel"]
    e = v["exposure"]
    f = v["fit"]
    h = v["roads"]
    s = v["details"]
    lots = v["lots"]
    near = min(aff["distances_m"].values())
    widths = [
        max(max(x["width_m"], x["depth_m"]) for x in L[i]["cuts"].values())
        for i in lots
    ]
    shoshone = c == "Shoshone"
    record = (
        "One active IDL road easement overlaps "
        + str(v["layers"]["IDL easement"]["area_m2"])
        + " m². No MLRS acquisition or historic sale overlap."
        if shoshone
        else "One authorized reciprocal road case intersects both lots. Nine historic cash entries overlap the pair. IDL shows no mapped easement overlap."
    )
    county = (
        "The assessor has zoning and subdivision fields but no full mailing tuple. No state fallback record matched."
        if shoshone
        else "Both full mailing tuples were checked. County zoning remains unknown. The county building page returned HTTP 403."
    )
    if not aff["lots"]:
        county = (
            "Assessor unavailable. Verify every owner and complete mailing tuple manually at "
            + aff["source"]
            + "."
        )
    return f"""# {c} County · Idaho
**discretion review — return {v['return_m']} m, {v['shortfall_m']} m under 150 m**

{' + '.join(lots)} · 31 December 2026

## Terrain and access

- **1–3 · Site.** One verified {v['classification'].replace('_',' ')} block, {len(lots)} lots. [Adjoining parcels](../id79/lots.json) include {sum(len(L[i]['neighbours']) for i in lots)} directed checks. The {len(a['sets'])} combinations through five lots include {a['boundary_holds']} boundary holds. All eligible extensions retain the same maximum return. The base is {v['base_road_m']} m from a mapped road.
- **4 · Steep terrain review.** {v['pct_35p']}% above 35°, longest sustained section {v['steep_max_run_m']} m. Both the cat route and descent avoid sustained steep cells. Above the return, {e['area_m2']} m² of 30–50° source terrain drains toward the line, up to {e['steepest_deg']}° with {e['drop_m']} m source drop. Avalanche exposure remains a concern.
- **5–6 · Measurement.** Maximum public strip width or depth per lot in order is {', '.join(map(str,widths))} m. [USGS 1 m replay](../id79/review.json) on the existing 3 m route grid gives {v['vertical_m']} m above the footprint floor of {f['floor_m']} m, n={f['n']}, r²={f['r2']}. No rounding or waiver applied.
- **8 · Sweet Grass comparison.** The connected upper terrain and gentler return work together, but additions do not extend the limiting descent. Retain the smaller footprint.
- **9 · Getting there, km.** Airstrip {t['strip']}, public airport {t['public']}, airline airport {t['airline']}, major airport {t['major']}, town {t['town']}, city 50k {t['city50k']}, city 100k {t['city100k']}.

## 7 · Due diligence

- [Recorder]({REC[c]}) · deeds `not_available_public`. Restrictions and swaps unknown. GLO returned 401. The limited 30 December snapshot had {s['section_matches']} section matches. {record} No IDL deed or activity overlap or 2020 Forest Service exchange polygon hit. Current Panhandle projects returned 403 and the IDL exchange page timed out.
- NCED and PAD-US each show 0% conservation overlap, maximum 0% · `none_mapped`. The public land-trust map has point features only. Nearest point {s['land_trust']['nearest_point_m']} m. Working-forest coverage and terms remain unverified.
- [Approach]({c.lower()}-chain.json) · {h['length_m']} m across {h['intervals']} intervals, {h['private_external_m']} m on other private lots and {h['unknown_m']} m unclassified. The mapped endpoint gap is {h['endpoint_gap_m']} m. Legal access and winter service unknown throughout. County sources and ITD 511 do not confirm through service. The static MVUM download timed out.
- Sale unknown. No listing within 250 m in the four dated local sources. LandWatch and Land And Farm timberland pages returned 403.

## 10 · Operating land unresolved

Nearest operating polygon {near} m. No exact operating or control match and no triggering Idaho, Montana or Washington IRS code. {county} No state subdivision or lot/block overlay and no mapped building hit. Assessed value unknown. Verify official boundaries, subdivision build-out and corporate links before relying on this review.

[Evidence and sources](evidence.json) · [Unsent county packet]({c.lower()}-packet.md) · [Manual checks](manual.md)
"""


if __name__ == "__main__":
    init()
    for step in sys.argv[1:]:
        globals()[step]()
