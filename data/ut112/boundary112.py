from maps112 import *


def run():
    p = geos(CACHE)
    zone = sh.union_all(list(p.values()))
    county = ROOT + "Planning/Powder_Mountain_KMZ/MapServer/3"
    layer = shapes(county, zone.buffer(12000), "name")
    result = {}
    for a, g in layer:
        name = a["name"] or ""
        if (
            name
            in [
                "Powder Mountain Boundary",
                "S Cache Area",
            ]
            or (name.endswith("Ranch Boundary") and zone.distance(g) < 20)
            or g.intersects(zone)
        ):
            k = (
                name
                if name in ["Powder Mountain Boundary", "S Cache Area"]
                else "ranch boundary" if "Boundary" in name else "unverified exhibit"
            )
            result[k] = dict(
                area_m2=g.area,
                lots={i: distance(v, g) for i, v in p.items()},
                ranch_label=bool(re.search(r"\branch\b", name, re.I)),
                direct_resort_label=bool(
                    re.search("resort|ski|powder mountain", name, re.I)
                ),
                id_hit=any(i in name for i in p),
            )
    for i, q in p.items():
        row = one(
            ROOT + "Planning/Zoning/MapServer/1",
            "tax_id",
            i,
            "zone_primary,conservation_easement_entry,restricted",
        )
        result[i] = (
            dict(
                zone=row["zone_primary"],
                ce_entry=bool(row["conservation_easement_entry"]),
                restricted=bool(row["restricted"]),
            )
            if row
            else None
        )
    return result


def federal(p, terms=None):
    obj = {}
    url = "https://services7.arcgis.com/F4iYwOOvXLYhkPXF/arcgis/rest/services/Ski_Area_Special_Use_Permit_Boundary/FeatureServer/1"
    try:
        obj["permit_index"] = dict(
            url=url, within_60km_box=len(shapes(url, p.buffer(60000), "OBJECTID"))
        )
    except Exception as ex:
        obj["permit_index"] = dict(url=url, error=error(ex))
    for query in terms or [
        '"Uinta" AND "ski" AND "special use permit"',
        '"Powder Mountain" AND "NEPA"',
        '"Nordic Valley" AND "permit"',
        '"Snowbasin" AND "permit"',
    ]:
        try:
            res = fetch(AG, params=dict(q=query, f="json", num=20)).json()
            obj[query] = dict(url=AG, count=res["total"])
        except Exception as e:
            obj[query] = dict(error=error(e))
    return obj


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        write(D / "boundaries.json", run())
        write(D / "permit.json", federal(sh.union_all(list(geos(CACHE).values()))))
