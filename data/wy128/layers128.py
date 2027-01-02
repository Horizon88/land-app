from official128 import *


def fetch(key, service, fields, where="1=1"):
    r = query(
        key,
        service + "/query",
        dict(
            f="geojson",
            where=where,
            geometryType="esriGeometryEnvelope",
            geometry=load("sources")["BLM"]["bounds"],
            inSR=4326,
            outSR=4326,
            geometryPrecision=10,
            outFields=fields,
            spatialRel="esriSpatialRelIntersects",
        ),
    )
    if r:
        d = r.json()
        print(
            key, len(d.get("features", [])), d.get("error", {}).get("code"), flush=True
        )
        if "features" in d and not d.get("exceededTransferLimit"):
            (m.W / key).write_text(json.dumps(d["features"]))


if __name__ == "__main__":
    layer("elrs", read(m.W / "functional")[2][1])
    r = query("viewer", read(m.W / "state")[0][1])
    if r:
        print(
            [
                u[:170]
                for u in re.findall(r'https://[^ "<]+', r.text)
                if "arcgis" in u or "wyoleg" in u or "wyo.gov" in u and "maps." in u
            ][:8],
            flush=True,
        )
    fetch("countyLines", info["sources"]["roads"], "control", "control='County Road'")
    fetch("A", info["sources"]["county"], "pidn", "pidn='19820210000500'")
    fetch(
        "stateSurface",
        load("sources")["stateLayers"]["url"] + "/13",
        "OBJECTID",
        "SurfaceOwn='Y' AND IsActive=1",
    )
    fetch("cases", load("sources")["BLM"]["url"].removesuffix("/query"), "CSE_DISP")
