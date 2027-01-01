"""Read only public county snapshots. No identities are serialized."""

from public94 import *
from flags78 import CACHE
from match81 import match
from records import dd
from aff81 import CONFIRMED, web, pair
from rules97 import same_entity

ROOT = "https://services2.arcgis.com/gyfpgFh2Wj2gglYD/arcgis/rest/services/"
COUNTY = ROOT + "Parcel_Service_2024/FeatureServer/2"
SUB = ROOT + "Subdivisions_for_Parcel_Viewer/FeatureServer/1"
LIR = us72.LIR.replace("Cache", "Summit")
base = read("data/ut94/review.json")
key = "UT|Summit|CD-729"
pid = key.split("|")[-1]
lot = base["lots"][key]
ids = [pid] + [x["parcel"] for x in lot["neighbours"]]
fields = "SERIAL,OWNER,ADDRESS1,ADDRESS2,CITY,STATE,ZIP"


def query(u, **kw):
    d = get(u + "/query", f="json", **kw)
    assert not d.get("error") and not d.get("exceededTransferLimit")
    return d


def person(a):
    t = ut63.tuple_key(
        " ".join(filter(None, [a["ADDRESS1"], a["ADDRESS2"]])),
        " ".join(filter(None, [a["CITY"], a["STATE"]])),
        a["ZIP"],
    )
    n = normalize(a["OWNER"] or "")
    return (
        n if n not in ("UNKNOWN", "REDACTED", "PRIVATE", "WITHHELD", "N A") else "",
        " ".join(t or ()),
    )


def snap():
    q = query(
        COUNTY,
        where="SERIAL IN (" + ",".join(map(repr, ids)) + ")",
        outFields=fields + ",ASSESSYR,MRKTVALIMP",
        returnGeometry="false",
    )
    rec = defaultdict(list)
    for f in q["features"]:
        a = f["attributes"]
        rec[a["SERIAL"]].append(a)
    return {i: row[0] for i, row in rec.items() if len(row) == 1}


def spatial(p):
    return dict(
        where="1=1",
        geometryType="esriGeometryEnvelope",
        geometry=",".join(map(str, p.bounds)),
        inSR=4326,
        outSR=4326,
    )


def refs(p):
    d = query(COUNTY, **spatial(p), returnIdsOnly="true")
    keys = d.get("objectIds") or []
    for j in range(0, len(keys), 200):
        q = query(
            COUNTY,
            objectIds=",".join(map(str, keys[j : j + 200])),
            outFields=fields,
            returnGeometry="true",
            outSR=4326,
        )
        assert len(q["features"]) == len(keys[j : j + 200])
        for f in q["features"]:
            if (
                f.get("geometry")
                and sh.make_valid(geometry(f["geometry"])).intersection(p).area > 0
            ):
                yield person(f["attributes"])


def compare(keys, rows):
    return dict(
        records=len(rows),
        complete=sum(all(v) for v in rows),
        hits={i: match(v, rows) for i, v in keys.items()},
    )


def run():
    raw = snap()
    targets = {i: person(raw[i]) if i in raw else ("", "") for i in ids}
    geo = get_geo("Summit", ids)
    wgs = {i: transform(project(32612, 4326), g) for i, g in geo.items()}
    s = query(
        SUB,
        **spatial(sh.union_all(list(wgs.values()))),
        outFields="Name",
        returnGeometry="true"
    )
    lir = query(
        LIR,
        where=ut63.clause(ids),
        outFields="PARCEL_ID,SUBDIV_NAME,HOUSE_CNT,BLDG_SQFT,TOTAL_MKT_VALUE,LAND_MKT_VALUE,PROP_CLASS,PARCEL_ACRES",
        returnGeometry="false",
    )
    stats = {f["attributes"]["PARCEL_ID"]: f["attributes"] for f in lir["features"]}
    names = us72.operating()
    irs = list(
        csv.DictReader(
            io.StringIO(
                edges.get("https://www.irs.gov/pub/irs-soi/eo_ut.csv").content.decode(
                    "latin1"
                )
            )
        )
    )
    out = dict(county=COUNTY, sub=SUB, irs_rows=len(irs), lots={}, references={})
    for i, (n, t) in targets.items():
        a = stats.get(i, {})
        plats = [
            f["attributes"]["Name"] or ""
            for f in s["features"]
            if f.get("geometry")
            and sh.make_valid(geometry(f["geometry"])).intersection(wgs[i]).area > 0
        ]
        row = raw.get(i, {})
        out["lots"][i] = dict(
            year=row.get("ASSESSYR"),
            entity_available=bool(n),
            complete=bool(n and t),
            same=same_entity((n, t), targets[pid]),
            kind=dd.classify(n) if n else "unknown",
            signal=bool(n and (terms(n) or n in names)),
            subdivisions=len(plats),
            plat=bool(a.get("SUBDIV_NAME") or plats),
            plat_link=any(
                bool(
                    terms(x)
                    or re.search("PARK CITY MOUNTAIN|DEER VALLEY|WOODWARD", x, re.I)
                )
                for x in plats + [a.get("SUBDIV_NAME") or ""]
            ),
            county_improved=(
                None if row.get("MRKTVALIMP") is None else float(row["MRKTVALIMP"]) > 0
            ),
            houses=a.get("HOUSE_CNT"),
            sqft=a.get("BLDG_SQFT"),
            irs=sorted(
                {
                    us72.category(x, names)
                    for x in irs
                    if (n and n == normalize(x["NAME"]))
                    or (t and t == " ".join(us72.postal(x) or ()))
                }
            ),
        )
    safe(out)
    write(W / "summit", out)
    print(
        [
            (i, a["complete"], a["same"], a["year"], a["kind"], a["plat"])
            for i, a in out["lots"].items()
        ],
        flush=True,
    )
    control = county(
        where="tax_id IN ('16-014-0002','160140002')", returnGeometry="false"
    )
    out["references"]["Cache exclusion"] = compare(
        targets, [identity(x["properties"]) for x in control]
    )
    with patch.object(
        web, "get", lambda u, **kw: edges.get(u, params=kw)
    ), ThreadPoolExecutor(4) as pool:
        codes = sorted(
            set.union(*pool.map(web.controls, web.TERMS))
            | CONFIRMED
            | {"230120138", "231530001"}
        )
        out["references"]["Utah controls"] = compare(
            targets, list(pool.map(pair, codes))
        )
    for line in next((CACHE.parent / "openskimap").glob("78b31b*.geojson")).open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        v = json.loads(line.rstrip(b",\n\r"))
        if v["properties"].get("status") != "operating":
            continue
        g = sh.make_valid(sh.force_2d(sh.geometry.shape(v["geometry"])))
        if not g.area or not g.intersects(sh.box(-111.75, 40.5, -110.7, 41.3)):
            continue
        label = v["properties"].get("name") or "unnamed area"
        try:
            values = list(refs(g))
            entry = compare(targets, values)
        except Exception as e:
            entry = dict(error=status(e))
        zone = transform(project(4326, 32612), g)
        entry.update(gap_m={i: p.distance(zone) for i, p in geo.items()})
        out["references"][label] = entry
        print(label, entry.get("records"), entry.get("error"), flush=True)
        safe(out)
        write(W / "summit", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
