"""Only publish layer hit counts and review flags."""

from ledger64 import *
from shapely.geometry import mapping


def zones():
    results = {}
    for b, services in [
        ("anchorage", [("Subdivisions_Hosted", 0), ("Zoning", 0), ("Zoning", 1)]),
        ("kenai", [("City_of_Homer_Zoning", 0), ("Seward_Subdivisions", 0)]),
    ]:
        root = SOURCES[b]["url"].split("services/")[0] + "services/"
        row = rows(b)[0]
        results[b] = {}
        for name, n in services:
            url = root + name + "/FeatureServer/" + str(n)
            info = results[b][url] = {}
            for i, p in zip(row["parcel"].split(" + "), row["parcels"]):
                try:
                    bounds = shape(p).bounds
                    box = dict(
                        geometry=",".join(map(str, bounds)),
                        geometryType="esriGeometryEnvelope",
                        inSR=4326,
                        spatialRel="esriSpatialRelIntersects",
                    )
                    r = guarded(
                        url + "/query",
                        params=dict(
                            f="geojson",
                            where="1=1",
                            outFields="*",
                            outSR=4326,
                            returnGeometry="true",
                            **box
                        ),
                        timeout=45,
                    )
                    r.raise_for_status()
                    data = r.json()
                    if "error" in data or data.get("properties", {}).get(
                        "exceededTransferLimit"
                    ):
                        raise ValueError
                    hits = [
                        f
                        for f in data["features"]
                        if f["geometry"]
                        and sh.make_valid(shape(f["geometry"]))
                        .intersection(shape(p))
                        .area
                        > 0
                    ]
                    info[i] = dict(
                        hits=len(hits),
                        resort_indicator=any(
                            re.search(r"\b(SKI|RESORT|CLUB)\b", str(v), re.I)
                            for f in hits
                            for v in f["properties"].values()
                        ),
                    )
                except (ValueError, requests.RequestException) as ex:
                    info[i] = {"pending_retry": type(ex).__name__}
            print(name, n, info, flush=True)
    save(D / "zones.json", results)


if __name__ == "__main__":
    zones()
