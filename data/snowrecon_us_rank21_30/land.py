from windows import *
from snowrecon_top_leads import SMA
import meter

meter.WORK = WORK / "land"
meter.WORK.mkdir(exist_ok=True)
IDL = "https://services2.arcgis.com/1cvrwLhZRFh3okEF/arcgis/rest/services/State_Ownership/FeatureServer/0"


def land(rank):
    _, g = inputs(rank)
    box = sh.union_all(list(g.values())).envelope.buffer(0.005)
    for key, url, fields, where in (
        [
            (
                "pad",
                PAD,
                "OBJECTID,Mang_Name,Unit_Nm",
                "Own_Type <> 'PVT' OR Own_Type IS NULL",
            ),
            ("state", STATE, "OBJECTID", "1=1"),
        ]
        if rank in (25, 29, 30)
        else [
            (
                "pad",
                PAD,
                "OBJECTID,Mang_Name,Unit_Nm",
                "Own_Type <> 'PVT' OR Own_Type IS NULL",
            ),
            ("sma", SMA, "ADMIN_AGENCY_CODE", "1=1"),
        ]
        + ([("idl", IDL, "OBJECTID", "1=1")] if rank == 21 else [])
    ):
        path = WORK / f"{rank}.{key}"
        if path.exists():
            continue
        try:
            r = guarded(
                url + "/query",
                params=dict(
                    f="geojson",
                    returnZ="false",
                    returnM="false",
                    where=where,
                    outFields=fields,
                    outSR=4326,
                    geometry=",".join(map(str, box.bounds)),
                    geometryType="esriGeometryEnvelope",
                    inSR=4326,
                    spatialRel="esriSpatialRelIntersects",
                ),
                timeout=35,
            )
            r.raise_for_status()
            data = r.json()
            assert not data.get("exceededTransferLimit") and not data.get(
                "properties", {}
            ).get("exceededTransferLimit")
            rows = []
            for f in data["features"]:
                if not f["geometry"]:
                    continue
                pg = sh.make_valid(sh.geometry.shape(f["geometry"])).intersection(box)
                if pg.is_empty:
                    continue
                props = f["properties"]
                rows.append(
                    dict(
                        geom=sh.geometry.mapping(pg),
                        forest=props.get("Mang_Name") == "USFS"
                        or props.get("ADMIN_AGENCY_CODE") in ["USFS", "FS"],
                        agency=props.get("ADMIN_AGENCY_CODE"),
                    )
                )
            save(path, rows)
            print(rank, key, len(rows), sum(x["forest"] for x in rows), flush=True)
        except Exception as err:
            print(rank, key, type(err).__name__, flush=True)


if __name__ == "__main__":
    for rank in sites:
        land(rank)
