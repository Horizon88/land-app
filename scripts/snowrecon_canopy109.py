"""Query the USFS NLCD imagery service and Gallatin observation layers."""

from snowrecon_reach109 import stage, base, read, save, W, D, prior
import json

TCC = "https://imagery.geoplatform.gov/iipp/rest/services/Vegetation/USFS_EDW_NLCD_TCC_CONUS/ImageServer"
OBS = "https://services.arcgis.com/9ecg2KpMLcsUv1Oh/arcgis/rest/services/Avalanche_Observation_Map/FeatureServer"


def sources():
    folder = stage("canopy")
    get = base.meter.fetch
    x, y, X, Y = read(prior / "dossier.json")["native"]["bounds"]
    bbox = ",".join(map(str, [x, y, X, Y]))
    params = dict(
        bbox=bbox,
        bboxSR=32612,
        imageSR=32612,
        size=f"{X-x},{Y-y}",
        format="tiff",
        pixelType="U8",
        interpolation="RSP_NearestNeighbor",
        time="1719792000000",
        renderingRule=json.dumps(dict(rasterFunction="None")),
        f="image",
    )
    blob = get("USFS NLCD TCC 2024", TCC + "/exportImage", params)
    if blob:
        print(len(blob))
        if blob[:2] in [b"II", b"MM"]:
            (folder / "tree.tif").write_bytes(blob)
    result = []
    for i in [1, 2]:
        u = OBS + f"/{i}/query"
        args = dict(
            f="json",
            geometry=bbox,
            inSR=32612,
            geometryType="esriGeometryEnvelope",
            spatialRel="esriSpatialRelIntersects",
            where="1=1",
            returnCountOnly="true",
        )
        data = get("Avalanche observations" if i == 1 else "Advisory areas", u, args)
        result.append(
            dict(url=u, count=json.loads(data).get("count") if data else None)
        )
    print(result)
    save(
        D / "hazard.json",
        dict(
            bounds=[x, y, X, Y],
            epsg=32612,
            observations=result,
            path_atlas="unresolved",
        ),
    )


def verify():
    stage("verify")
    params = dict(
        f="json",
        time="1719792000000",
        geometry="482000,5039300",
        geometryType="esriGeometryPoint",
        inSR=32612,
        returnGeometry="false",
        outFields="name,beginyear,endyear",
    )
    data = json.loads(base.meter.fetch("USFS year", TCC + "/query", params))
    attrs = data["features"][0]["attributes"]
    assert attrs["beginyear"] == attrs["endyear"] == 2024
    save(
        D / "canopy.json", dict(product=attrs["name"], year=attrs["beginyear"], url=TCC)
    )


if __name__ == "__main__":
    sources()
    verify()
