"""Weber screening. Compare complete tuples only in process."""

from block114 import *
import land114, summit108, doc112, subprocess
from collections import Counter
from maps112 import SKI
from source111 import identity

D = Path("data/ut115")
pair = ["230070012", "230070013"]
adds = sorted(read("data/ut114/230070012-add.json"))
ids = pair + adds


def get(k):
    return read(D / (k + ".json"))


def save(k, v):
    write(D / (k + ".json"), v)


def geometry():
    fs = edges.query(
        "Weber",
        where=s.ut63.clause(ids),
        outFields="PARCEL_ID",
        returnGeometry="true",
        outSR=32612,
        geometryPrecision=4,
    )["features"]
    raw = {}
    for i in ids:
        pieces = [
            sh.make_valid(s.geometry(f["geometry"]))
            for f in fs
            if f["attributes"]["PARCEL_ID"] == i
        ]
        raw[i] = sh.union_all(
            [
                g
                for g in pieces
                if i in pair
                or any(
                    g.boundary.intersection(raw[j].boundary).length > 0 for j in pair
                )
            ]
        )
        assert not raw[i].is_empty
    write(W / "raw", {i: g.wkb_hex for i, g in raw.items()})
    return raw


def compare(x, y):
    if not (x and y and all(x) and all(y)):
        return "unknown"
    if x == y:
        return "match"
    return (
        "entity only" if x[0] == y[0] else "mail only" if x[1] == y[1] else "different"
    )


def flags(i):
    u = fl.sources("UT", "Weber")[0].removesuffix("/query")
    out = {}
    try:
        v = one(
            u,
            "PARCEL_ID",
            i,
            "PROP_CLASS,BLDG_SQFT,HOUSE_CNT,BUILT_YR,TOTAL_MKT_VALUE,PARCEL_ACRES,SUBDIV_NAME",
        )
        out = dict(
            assessment=v["PROP_CLASS"],
            built=bool(v["BLDG_SQFT"] or v["HOUSE_CNT"] or v["BUILT_YR"]),
            high=fl.valuation(v["TOTAL_MKT_VALUE"], v["PARCEL_ACRES"], None)[
                "high_assessed_value"
            ],
            subdivision=bool(v["SUBDIV_NAME"]),
            resort_term=bool(
                re.search(
                    "resort|ski|club|powder mountain|snowbasin",
                    v["SUBDIV_NAME"] or "",
                    re.I,
                )
            ),
        )
    except Exception as e:
        out["assessment_error"] = error(e)
    try:
        g = raw[i]
        out["building_m2"] = (
            sh.union_all([h for _, h in shapes(fl.MS, g, "OBJECTID")])
            .intersection(g)
            .area
        )
    except Exception as e:
        out["footprint_error"] = error(e)
    return out


def documents():
    urls = [read("data/ut112/weber.json")["url"]] + [
        v["url"]
        for v in read("data/ut113/documents.json")
        if "webercounty" in v["url"] and v.get("status") == 200
    ]
    rows = []
    for j, u in enumerate(urls):
        try:
            r = fetch(u)
            v = doc112.pdf(u, [i[:2] + "-" + i[2:5] + "-" + i[5:] for i in ids], r)
            if r.content.startswith(b"%PDF"):
                v["ocr"] = json.loads(
                    subprocess.check_output([str(W / "scan"), *ids], input=r.content)
                )
        except Exception as e:
            v = dict(url=u, error=error(e))
        rows.append(v)
        save("documents", rows)


def audit():
    refs = load("../ut108/review")["excluded"]["Weber #481/#496"]

    def person(i):
        return identify("Weber", i, None)

    with ThreadPoolExecutor(3) as pool:
        save("flags", dict(zip(ids, pool.map(flags, ids))))
        keys = ids + ["230070009"] + list(refs)
        people = dict(zip(keys, pool.map(person, keys)))
    target = people[pair[0]]
    assert target and all(target)
    screen(people, refs)
    p = sh.union_all(list(raw.values()))
    geometry_checks(p, target, person)


def screen(people, refs):
    keys = list(people)
    target = people[pair[0]]
    terms = s.us72.operating()
    save(
        "control",
        dict(
            block={i: compare(target, people[i]) for i in keys if i not in refs},
            excluded=[compare(target, people[i]) for i in refs],
            operating=target[0] in terms,
            trigger=bool(
                re.search(
                    "SKI|RESORT|CLUB|SNOWBASIN|POWDER MOUNTAIN|NORDIC VALLEY|MOUNTAIN CAPITAL|VAIL|ALTER[R]?A|BOYNE|SUMMIT SERIES|POWDR|SKYLINE MOUNTAIN",
                    target[0],
                    re.I,
                )
            ),
            entity_class=(
                "entity"
                if re.search(r"\b(LLC|INC|CORP|COMPANY|LTD|LP)\b", target[0], re.I)
                else "trust" if re.search(r"\bTRUST\b", target[0], re.I) else "unknown"
            ),
        ),
    )


def geometry_checks(p, target, person):
    out = summit108.maps(raw)
    for k, u, col in [
        (
            "permit",
            "https://services7.arcgis.com/F4iYwOOvXLYhkPXF/arcgis/rest/services/Ski_Area_Special_Use_Permit_Boundary/FeatureServer/1",
            "OBJECTID",
        ),
        ("state", SKI, "NAME"),
    ]:
        try:
            rows = shapes(u, p.buffer(60000), col)
            out[k] = dict(
                count=len(rows),
                distance_m={
                    i: min((g.distance(q) for _, q in rows), default=None)
                    for i, g in raw.items()
                },
            )
        except Exception as e:
            out[k] = dict(error=error(e))
    save("maps", out)
    compare_runs(p, target, person)


def compare_runs(p, target, person, only=None):
    lines = land114.runs(p)
    groups = {}
    for g in sh.get_parts(lines):
        groups.setdefault(
            tuple(int(x // 3000) for x in g.centroid.coords[0]), []
        ).append(g)
    totals = get("runs") if only else {}
    for c in ["Weber", "Cache", "Morgan"]:
        if only and c != only:
            continue
        counts = Counter()
        hits = {}
        for gs in groups.values():
            region = sh.union_all(gs)
            try:
                for a, g in shapes(
                    fl.sources("UT", c)[0].removesuffix("/query"),
                    region.buffer(1),
                    "PARCEL_ID",
                ):
                    if g.intersection(region).length > 0:
                        i = a["PARCEL_ID"]
                        if i and re.fullmatch("[0-9-]+", i):
                            hits[i] = g
                        else:
                            counts["missing key"] += 1
            except Exception as e:
                counts[error(e)] += 1
        print(c, len(hits), counts, flush=True)

        def compare_ref(i):
            try:
                return compare(
                    target,
                    (
                        person(i)
                        if c == "Weber"
                        else identity(c, i) if c == "Cache" else identify(c, i, hits[i])
                    ),
                )
            except Exception:
                return "unknown"

        with ThreadPoolExecutor(3) as pool:
            counts.update(pool.map(compare_ref, sorted(hits)))
        totals[c] = dict(distinct=len(hits), outcomes=counts)
        save("runs", totals)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        if "docs" in sys.argv:
            documents()
        else:
            raw = geometry()
            audit()
