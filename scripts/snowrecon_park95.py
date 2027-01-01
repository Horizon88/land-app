"""Compare public parcel attributes only in memory. Publish decisions and counts."""

import csv, io, re, sys
from snowrecon_result95 import (
    data,
    spatial,
    get,
    c,
    US,
    OUT,
    DAY,
    read,
    save,
    idaho,
    sh,
    transform,
    edge,
    pair,
    sale,
)

D = US / "site93"
road_url = "https://services3.arcgis.com/De8iY1SoM3l4PKku/arcgis/rest/services/ParkCOunty_RoadMaintenance2025PUBLIC/FeatureServer/236"


def winter():
    lines = [
        sh.LineString(x["line"])
        for x in read(D / "roads.json")["chains"]["pair"]["segments"]
    ]
    bounds = sh.union_all(lines).buffer(0.01).bounds
    out = {}
    for key, url, fields in [("agency", road_url, "AGENCY"), ("MDT", *c.maps()["MDT"])]:
        records = spatial("Park " + key, url, fields, bounds)
        assert records is not None
        out[key] = []
        for line in lines:
            road = c.sg.projected(sh.geometry.mapping(line))
            overlap = {}
            for g, z in records:
                clip = (
                    c.sg.projected(sh.geometry.mapping(g)).buffer(12).intersection(road)
                )
                if clip.length:
                    category = z.get("CC_LOS_ID") if key == "MDT" else z.get("AGENCY")
                    if key == "agency" and str(category).lower() not in (
                        "county",
                        "park county",
                        "private",
                        "state",
                        "mdt",
                        "usfs",
                        "federal - usfs",
                        "city",
                        "none",
                    ):
                        category = "other or unverified"
                    overlap.setdefault(str(category), []).append(clip)
            out[key].append({k: sh.union_all(v).length for k, v in overlap.items()})
    save(OUT / "park-winter.json", out)


def excluded(direct, subdivision_m2, linked):
    return direct or (subdivision_m2 > 0 and linked)


def screens():
    controls = read(US / "site91/field.json")["controls"]
    assert set(controls[0]["lots"]) == set(idaho.YC)
    ids = sorted(read(D / "park-land.json")["ledger"])
    query = ids + controls[0]["lots"] + controls[1]["lots"]
    url, *fields = idaho.SOURCE["MT"]
    cols = ",".join(" ".join(fields).split())
    geo = data(
        "Park and reference lots",
        url + "/query",
        dict(
            where="PARCELID IN (" + ",".join(map(repr, query)) + ")",
            outFields="PARCELID," + cols,
            f="geojson",
            outSR=4326,
            geometryPrecision=9,
        ),
    )
    tuples = {
        x["properties"]["PARCELID"]: idaho.identity("MT", x["properties"])
        for x in geo["features"]
    }
    assert set(tuples) == set(query) and all(all(x) for x in tuples.values())
    polys = {
        x["properties"]["PARCELID"]: sh.make_valid(sh.geometry.shape(x["geometry"]))
        for x in geo["features"]
        if x["properties"]["PARCELID"] in ids
    }
    group = sh.union_all(list(polys.values()))
    atlas = read(D / "zoning.json")
    subdivisions = spatial(
        "Park subdivisions",
        atlas["subdivisions"]["source"],
        "Subdivision,Community",
        group.bounds,
    )
    zones = spatial(
        "Park zoning", atlas["zones"]["source"], "ZONENAME,ZONECLASS", group.bounds
    )
    assert subdivisions is not None and zones is not None
    refs = {
        k: {tuples[i] for i in controls[j]["lots"]}
        for j, k in enumerate(["YC", "Madison"])
    }
    refs["operating"] = set()
    areas = {x["area"] for x in read(D / "park-land.json")["references"]}
    counts = []
    for name, p in idaho.maps():
        if name not in areas or not p.area:
            continue
        matches = spatial("Operating parcels", url, cols, transform(edge.ll, p).bounds)
        assert matches is not None
        records = [
            idaho.identity("MT", x)
            for g, x in matches
            if transform(edge.xy, g).intersection(p).area > 0
        ]
        refs["operating"].update(x for x in records if all(x))
        counts.append(
            dict(intersections=len(records), complete=sum(all(x) for x in records))
        )
    assert len(counts) == len(areas)
    raw = get("IRS Montana", read(D / "park-control.json")["irs"], limit=24 * 2**20)
    operators = idaho.old.operating()
    irs = list(csv.DictReader(io.StringIO(raw.decode("latin1"))))
    clubs = [
        (
            idaho.norm(x["NAME"]),
            idaho.unit(x["STREET"], x["CITY"], x["STATE"], x["ZIP"]),
        )
        for x in irs
        if idaho.old.category(x, operators) == "ski_or_club"
    ]
    rows = {}
    for i, p in polys.items():
        hits = [
            (p.intersection(g), z)
            for g, z in subdivisions
            if p.intersection(g).area > 0
        ]
        area = sum(transform(edge.xy, q).area for q, _ in hits)
        linked = any(
            re.search("RESORT|SKI CLUB|SKI AREA|YELLOWSTONE CLUB|BIG SKY", str(x), re.I)
            for _, x in hits
        )
        full = {k: tuples[i] in pairs for k, pairs in refs.items()}
        entity, mail = idaho.match(tuples[i], idaho.index(clubs))
        direct = any(full.values()) or tuples[i][0] in operators
        rows[i] = dict(
            full_matches=full,
            irs_entity=entity,
            irs_mail=mail,
            subdivision_m2=area,
            resort_wording=linked,
            zoning_m2=sum(transform(edge.xy, p.intersection(g)).area for g, z in zones),
            excluded=excluded(direct, area, linked),
        )
    assert not any(x["excluded"] for x in rows.values())
    save(
        OUT / "park-checks.json",
        dict(
            checked=DAY,
            rows=rows,
            groups=len({tuples[i][0] for i in ids}),
            operating=counts,
            complete_unique={k: len(v) for k, v in refs.items()},
            irs_rows=len(irs),
            irs_screened=len(clubs),
            sale=sale({i: polys[i] for i in pair}),
        ),
    )


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
