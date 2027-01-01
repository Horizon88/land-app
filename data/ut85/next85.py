from floors85 import *
import audit, leaders, re
from records import status
from intersect import exclude

edges.W = leaders.W = audit.W = W
GROUPS = {
    "Wasatch / Bear River": [
        "Cache",
        "Rich",
        "Weber",
        "Morgan",
        "Davis",
        "Summit",
        "Wasatch",
    ],
    "Uintas": ["Summit", "Duchesne", "Daggett", "Uintah"],
    "Wasatch Plateau / Tushars / Markagunt-Aquarius": [
        "Sanpete",
        "Sevier",
        "Piute",
        "Beaver",
        "Iron",
        "Garfield",
    ],
    "La Sal / Abajo": ["Grand", "San Juan"],
}


def group(r):
    choices = [k for k, v in GROUPS.items() if r["area"] in v]
    if not choices:
        return None
    if len(choices) == 1:
        return choices[0]
    return min(
        choices,
        key=lambda k: min(
            areas()[c].distance(r["line"]) for c in GROUPS[k] if c != "Summit"
        ),
    )


def select(limit=40):
    used = set()
    for base in ["74d/UT"] + [f"76d/{i}" for i in range(12)]:
        for k, v in read(f"data/gate{base}-windows.json.gz").items():
            if "-UT-" in k:
                for a in v.get("probes", []):
                    if a.get("line") and a.get("upper", {}).get("keep"):
                        used.add(
                            (k, round(a["rank_m"], 7), len(a["line"]["coordinates"]))
                        )
    prior = read("data/nv78/UT.json.gz")["leaders"]
    pool = defaultdict(list)
    for r in paths("UT"):
        if (
            r["cited"]
            or r["ref"] in prior
            or (r["tile"], round(r["rank"], 7), len(r["line"].coords)) in used
        ):
            continue
        g = group(r)
        if g:
            pool[g].append(dict(r, group=g))
    return [
        r for g in GROUPS for r in sorted(pool[g], key=lambda v: -v["rank"])[:limit]
    ]


def run():
    rows = select()
    tree = sh.STRtree(edges.pad()[1])
    for r in rows:
        line = r["line"]
        p = local(tree, line.envelope.buffer(100).envelope, 32612)
        r["pad"] = check(line, p)
        r["off"] = eligible(r["pad"])
    print(Counter((v["group"], v["off"]) for v in rows), flush=True)
    write(
        W / "ut.gz",
        {r["ref"]: {k: v for k, v in r.items() if k != "line"} for r in rows},
    )
    areas()
    by = defaultdict(list)
    for r in rows:
        if r["off"]:
            by[r["tile"]].append(r)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(leaders.parcel, [("UT", k, v) for k, v in by.items()]))


def prior():
    return (
        {
            "UT|" + r["county"] + "|" + str(r.get("parcel"))
            for r in read("data/ut71/ledger.json.gz")
        }
        | audit.sources()
        | set(read("data/nv78/lots.json.gz")["lots"])
        | {"UT|" + v["county"] + "|" + i for v in flagged().values() for i in v["lots"]}
        | {
            "UT|Cache|" + i
            for i in read("data/ut81/review.json")["data"]["cache"]["lots"]
        }
    )


def inventory():
    rows, geos = audit.inventory("UT")
    used = prior()
    for k, v in rows.items():
        if v["off"] and "lots" not in v:
            v["land"] = "pending_retry (services1.arcgis.com)"
        v["prior"] = [
            i
            for i in v.get("lots", [])
            if i in used or (i != "unidentified" and i.split("|")[-1] in exclude("UT"))
        ]
    return rows, {
        k: g
        for k, g in geos.items()
        if k not in used and k.split("|")[-1] not in exclude("UT")
    }


if __name__ == "__main__":
    run()
    rows, geom = inventory()
    print(
        Counter(k.split("|")[1] for k in geom), sum("land" in v for v in rows.values())
    )


def narrow():
    rows = read(W / "ut.gz")
    by = defaultdict(list)
    for r in paths("UT"):
        if (
            r["ref"] in rows
            and rows[r["ref"]]["off"]
            and not (W / (r["tile"] + ".hits.gz")).exists()
        ):
            by[r["tile"]].append(r)
    for tile, items in by.items():
        out = {}
        for r in items:
            line = r["line"]
            found = []
            for c, g in areas().items():
                if not g.intersects(line):
                    continue
                d = edges.query(
                    c,
                    where="1=1",
                    geometryType="esriGeometryPolyline",
                    geometry=json.dumps(dict(paths=[list(line.coords)])),
                    inSR=32612,
                    outSR=32612,
                    returnGeometry="true",
                    outFields="PARCEL_ID,OWN_TYPE",
                    spatialRel="esriSpatialRelIntersects",
                    geometryPrecision=4,
                )
                for f in d["features"]:
                    p = sh.make_valid(geometry(f["geometry"]))
                    a = f["attributes"]
                    if p.intersects(line):
                        found.append(
                            [
                                c,
                                str(a["PARCEL_ID"]),
                                a["OWN_TYPE"] == "Private",
                                p.wkb_hex,
                            ]
                        )
            out[r["ref"]] = found
        write(W / (tile + ".hits.gz"), out)
