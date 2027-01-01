"""Preserve the complete parcels touching each one-kilometre forest strip."""

from snowrecon_remainder104 import (
    D,
    ThreadPoolExecutor,
    W,
    a,
    c,
    edge,
    hashlib,
    json,
    np,
    query,
    r,
    read,
    save,
    sh,
    stage,
    sys,
    transform,
    u,
)
from snowrecon_pnw_sweep import counties, SOURCES, south
from snowrecon_or_gaps import DOUGLAS_URL
import snowrecon_terrain102 as terrain

UNITS = {
    "OR": [
        "Mt. Hood",
        "Willamette",
        "Deschutes",
        "Umpqua",
        "Rogue River",
        "Siskiyou",
        "Fremont",
        "Winema",
    ],
    "WA": ["Gifford Pinchot", "Mt. Baker", "Snoqualmie", "Okanogan", "Wenatchee"],
}


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def forests(st):
    folder = stage(st)
    path = edge.mt.CACHE / f"wa-west/{st}.zip"
    meta, _, geo, vals = edge.pyogrio.raw.read(
        f"/vsizip/{path}/PADUS4_0_State{st}.gdb",
        layer=f"PADUS4_0Fee_State_{st}",
        columns=["Mang_Name", "Own_Type", "Unit_Nm"],
    )
    z = dict(zip(meta["fields"], vals))
    np.save(folder / "pad", geo[z["Own_Type"] != "PVT"])
    with edge.fiona.open(
        "zip://" + str(edge.mt.CACHE / "tl_2025_us_aiannh.zip")
    ) as src:
        np.save(
            folder / "tribal",
            sh.to_wkb(
                [
                    transform(edge.xy, sh.geometry.shape(x.geometry))
                    for x in src.filter(bbox=(-126, 41, -116, 50))
                ]
            ),
        )
    masks = {}
    units = {}
    for name in UNITS[st]:
        mask = (z["Mang_Name"] == "USFS") & (z["Unit_Nm"] == name + " National Forest")
        poly = sh.union_all(sh.make_valid(sh.from_wkb(geo[mask])))
        assert poly.area
        masks[name] = poly
        units[name] = dict(
            features=int(mask.sum()),
            boundary_sha256=digest(poly.boundary.wkb),
            length_m=poly.length,
        )
    line = sh.union_all(list(masks.values())).boundary
    (folder / "edge").write_bytes(line.wkb)
    groups = {}
    for code, (name, g) in counties().items():
        if code.startswith("41") != (st == "OR"):
            continue
        part = line.intersection(transform(edge.xy, g).buffer(1010))
        if not part.length:
            continue
        (folder / code).write_bytes(part.wkb)
        groups[code] = dict(county=name, edge_m=part.length, sha256=digest(part.wkb))
    save(D / (st + "-strips.json"), dict(width_m=1000, units=units, counties=groups))
    print(st, groups.keys(), flush=True)


def agency(st):
    folder = stage(st + "-sma")
    area = sh.from_wkb((W / st / "edge").read_bytes()).envelope.buffer(5000)
    url = u.SMA + "/query"
    nums = query(
        "SMA inventory",
        url,
        geometry=",".join(map(str, area.bounds)),
        geometryType="esriGeometryEnvelope",
        inSR=5070,
        returnIdsOnly="true",
        where="ADMIN_AGENCY_CODE NOT IN ('PVT','UNK','UND')",
    )["objectIds"]
    save(folder / "ids", nums)

    def one(i):
        dst = folder / str(i)
        if dst.exists():
            return
        data = query(
            "SMA geometry",
            url,
            f="geojson",
            where=f"OBJECTID={i}",
            outFields="ADMIN_AGENCY_CODE",
            outSR=5070,
            returnZ="false",
            returnM="false",
        )
        (v,) = data["features"]
        dst.write_bytes(sh.from_geojson(json.dumps(v["geometry"])).wkb)

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(one, nums))
    print(st, len(nums), r.log["reserved"], flush=True)


WA = {
    "Snohomish": (
        "https://services6.arcgis.com/z6WYi9VRHfgwgtyW/arcgis/rest/services/Parcels/FeatureServer/0",
        "PARCEL_ID",
        "OWNERNAME",
        "MKTTL",
        "MKIMP",
    ),
    "Pierce": (
        "https://services2.arcgis.com/1UvBaQ5y1ubjUPmd/arcgis/rest/services/Tax_Parcels/FeatureServer/0",
        "TaxParcelNumber",
        "",
        "Taxable_Value",
        "Improvement_Value",
    ),
    "Skagit": (
        "https://services7.arcgis.com/XXjVYS79YSu2RDpt/arcgis/rest/services/SkagitCounty_EAST_ParcelsTaxrollJoined/FeatureServer/0",
        "Parcel_Number",
        "Owner_Name",
        "Total_Market_Value",
        "Building_Value",
    ),
    "Yakima": (
        "https://services1.arcgis.com/y3YDrZ7YIj6QCKR0/arcgis/rest/services/Yakima_County_Parcels_2024/FeatureServer/0",
        "ASSESSOR_N",
        "",
        "",
        "",
    ),
    "Klickitat": (
        "https://services9.arcgis.com/jOyAPi8TFd9XL78l/arcgis/rest/services/KlickitatParcels_2026/FeatureServer/0",
        "PARCEL_NUM",
        "NAME",
        "TOTAL_AV",
        "IMPRV",
    ),
    "Cowlitz": (
        "https://services8.arcgis.com/UzhZJGK6vTdDwKdX/arcgis/rest/services/Tax_Parcels_Cowlitz/FeatureServer/0",
        "",
        "",
        "",
        "",
    ),
    "Lewis": ("https://maps.lewiscountywa.gov/", "", "", "", ""),
    "Kittitas": (
        "https://gis.co.kittitas.wa.us/kcgis/rest/services/OpenData/Parcels/MapServer/1",
        "",
        "",
        "",
        "",
    ),
    "Chelan": (
        "https://atlas.co.chelan.wa.us/arcgis/rest/services/ParcelsWithOwners/MapServer/0",
        "",
        "",
        "",
        "",
    ),
}
import pickle

OR_ATTR = {
    "41019": "NAME",
    "41031": "OWNER",
    "41039": "reference_owner_name",
    "41047": "OWNERNAME",
    "41027": "OWNER",
    "41029": "FEEOWNER",
}


def source(code):
    name = counties()[code][0]
    if code.startswith("41"):
        if code == "41019":
            return DOUGLAS_URL, "TAXID", "NAME", "1=1"
        if name not in SOURCES:
            raise ValueError("no verified county service")
        url, fields = SOURCES[name]
        return url, fields.split(",")[-1], OR_ATTR.get(code), "1=1"
    if name in WA and WA[name][1]:
        url, field, key, *_ = WA[name]
        return url, field, key, "1=1"
    return south.WA[0], "ORIG_PARCEL_ID", None, f"COUNTY_NM='{int(code[2:])}'"


def collect(code):
    st = "WA" if code.startswith("53") else "OR"
    dst = stage(code)
    out = D / (code + "-coverage.json")
    report = dict(county=counties()[code][0], state=st, status="unresolved")
    try:
        url, pid, key, where = source(code)
        report["source"] = url
        meta = query("county fields", url)
        fields = {x["name"].upper(): x["name"] for x in meta["fields"]}
        oid = next(x["name"] for x in meta["fields"] if x["type"] == "esriFieldTypeOID")
        pid = fields[pid.upper()]
        key = fields.get((key or "").upper())
        report["grouping"] = (
            "contact_only"
            if code == "53033"
            else "comparison available" if key else "ownership_unverified"
        )
        url += "/query"
        line = sh.from_wkb((W / st / code).read_bytes())
        pieces = list(edge.batches(line.simplify(10), 1800))

        def ids(pair):
            j, paths = pair
            file = dst / (str(j) + ".ids")
            if file.exists():
                return read(file)
            geom = json.dumps(
                dict(paths=paths, spatialReference=dict(wkid=5070)),
                separators=(",", ":"),
            )
            data = query(
                "county strip inventory",
                url,
                "POST",
                geometry=geom,
                geometryType="esriGeometryPolyline",
                inSR=5070,
                distance=1012,
                units="esriSRUnit_Meter",
                spatialRel="esriSpatialRelIntersects",
                returnIdsOnly="true",
                where=where,
            )
            nums = data["objectIds"] or []
            save(file, nums)
            return nums

        with ThreadPoolExecutor(3) as pool:
            numbers = sorted(
                {i for page in pool.map(ids, enumerate(pieces)) for i in page}
            )
        report.update(
            inventory=len(numbers),
            inventory_sha256=digest(json.dumps(numbers).encode()),
            queries=len(pieces),
        )
        print(code, len(numbers), len(pieces), flush=True)
        if not numbers:
            raise ValueError("empty response")
        groups = {}

        def geometry(batch):
            data = query(
                "county parcel geometry",
                url,
                "POST",
                f="geojson",
                objectIds=",".join(map(str, batch)),
                outFields=",".join(filter(None, [oid, pid, key])),
                outSR=4326,
                geometryPrecision=9,
                returnM="false",
                returnZ="false",
            )
            rows = {}
            for v in data["features"]:
                z = v["properties"]
                value = c.comparable(z.get(key)) if key and z.get(key) else None
                grp = groups.setdefault(value, len(groups) + 1) if value else None
                rows[z[oid]] = (str(z[pid] or "").strip(), grp, v["geometry"])
            assert set(rows) == set(batch)
            return rows

        with ThreadPoolExecutor(3) as pool:
            data = {
                i: x
                for batch in pool.map(
                    geometry, a.chunks(numbers, min(400, meta["maxRecordCount"]))
                )
                for i, x in batch.items()
            }
        report["missing"] = sum(not x[2] for x in data.values())
        if report["missing"]:
            raise ValueError("incomplete geometry")
        with (dst / "lots").open("wb") as h:
            pickle.dump(data, h)
        report["status"] = "fetched"
    except Exception as e:
        report["gap"] = str(e) if isinstance(e, ValueError) else type(e).__name__
        print(code, "gap", type(e).__name__, str(e)[:70], flush=True)
    save(out, report)


if __name__ == "__main__":
    for op in sys.argv[2:]:
        globals()[op](sys.argv[1])
